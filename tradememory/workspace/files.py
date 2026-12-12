"""Workspace-relative documents, source references and atomic version publication."""
import base64
import difflib
import json
import os
import re
import stat
from pathlib import Path, PureWindowsPath
from uuid import UUID, uuid4

from .storage import atomic, digest, put_json
from .materials import MaterialStore, decode_text
from .sessions import timestamp
from ..models.client import ModelError


class FileError(ModelError):
    pass


RULE = re.compile(r"(?<![A-Za-z0-9_-])R-\d+(?![A-Za-z0-9_-])", re.I)
UUID_RE = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
SOURCE = re.compile(r"(?:material:(" + UUID_RE + r")(?:#L([0-9]+))?|message:(" + UUID_RE + r")/(" + UUID_RE + r"))")


class WorkspaceFiles:
    def __init__(self, store):
        self.store = store
        self.root = store.directory.parent.resolve()
        self.materials = MaterialStore(self.root / "materials")

    def safe(self, relative):
        parts = relative.replace("\\", "/").split("/")
        if any(not p or p in (".", "..") or p.endswith((" ", ".")) or
               re.search(r'[<>:"|?*~\x00-\x1f]', p) or PureWindowsPath(p).is_reserved() for p in parts):
            raise FileError("路径必须是工作区内的精确相对路径。")
        path = self.root
        for part in parts:
            path = path / part
            try:
                info = path.lstat()
            except FileNotFoundError:
                continue
            if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or
                    stat.S_ISLNK(info.st_mode) or stat.S_ISREG(info.st_mode) and info.st_nlink != 1):
                raise FileError("无法操作链接或重定向的文件。")
        if not path.resolve().is_relative_to(self.root):
            raise FileError("目标位于工作区之外。")
        return path

    def internal(self, name):
        return self.safe(".trade-state/" + name)

    def document(self, raw):
        path = self.safe(raw)
        parts = path.relative_to(self.root).parts
        if raw == ".env":
            return path
        if (any(p.startswith(".") for p in parts) or path.suffix.lower() != ".md" or
                len(parts) > 1 and parts[0].lower() not in ("rules", "reviews", "notes")):
            raise FileError("请选择工作区 Markdown 文档，或使用资料、消息、版本引用。")
        return path

    def manifest(self):
        path = self.internal("index.json")
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"active": "", "versions": []}
        journal = self.internal("pending.json")
        if journal.exists():
            pending = json.loads(journal.read_text(encoding="utf-8"))
            if not any(v["id"] == pending["id"] for v in state["versions"]):
                target = self.document(pending["path"])
                if pending["before"] is None:
                    target.unlink(missing_ok=True)
                else:
                    atomic(target, base64.b64decode(pending["before"]))
            journal.unlink()
        return state

    def mode(self, value=None):
        with self.store.transaction():
            path = self.internal("mode.json")
            if value is not None:
                if value not in ("ask", "review"):
                    raise FileError("未知审批模式。")
                put_json(path, value)
            return json.loads(path.read_text()) if path.exists() else "ask"

    def current(self, *, pin=False):
        with self.store.transaction():
            state = self.manifest()
            path = state["active"]
            if not path:
                return {"path": "", "version": "", "content": ""}
            try:
                data = self.document(path).read_bytes()
                body = data.decode("utf-8-sig")
            except (OSError, UnicodeError) as exc:
                raise FileError("已登记的交易系统读取失败，请恢复原文件后重试。") from exc
            latest = self.latest(state, path)
            version = latest["version"]
            if digest(data) != latest["hash"]:
                if pin and body.strip():
                    uid = str(uuid4())
                    atomic(self.internal(uid + ".md"), data)
                    latest = self.record(state, path, uid, data)
                    state["versions"].append(latest)
                    put_json(self.internal("index.json"), state)
                    version = latest["version"]
                else:
                    version += "-" + digest(data)[:10]
            return {"path": path, "version": version, "content": body,
                    "id": latest["id"] if version == latest["version"] else None}

    @staticmethod
    def latest(state, path):
        return next((v for v in reversed(state["versions"]) if v["path"].casefold() == path.casefold()), {})

    def source(self, path, locator=None, *, content=True, verify_line=False):
        """Resolve canonical references without using a model-supplied physical path."""
        match = SOURCE.fullmatch(path)
        if not match:
            raise FileError("无效来源引用。")
        material, line, session, mid = match.groups()
        if material:
            folder = f"materials/{UUID(material)}"
            meta = json.loads(self.safe(folder + "/info.json").read_text(encoding="utf-8"))
            original = self.safe(folder + "/" + Path(meta["path"]).name)
            if meta["id"] != str(UUID(material)):
                raise FileError("资料标识无效。")
            info = self.materials.describe(material)
            if line and locator and int(line) != locator:
                raise FileError("引用行与所选行不一致。")
            selected = int(line) if line else locator
            if info["kind"] == "image" and selected:
                raise FileError("图片不支持按行定位。")
            data = self.materials.read(material, False) if content or selected and verify_line else ""
            if selected and (content or verify_line):
                data = self.line(data, selected)
            return {"stamp": self.file_stamp(original), "material": info, "line": selected, "kind": info["kind"], "data": data}
        if locator:
            raise FileError("消息按消息 ID 定位。")
        if not self.safe(f"sessions/{UUID(session)}.jsonl").exists():
            archive = self.internal(f"evidence/{UUID(session)}.json")
            if archive.is_file():
                row = json.loads(archive.read_text(encoding="utf-8")).get(mid)
                if row:
                    return {"session": session, "message": mid, "kind": "text",
                            "data": row["text"], "archived": True, "attachments": row.get("attachments", [])}
            raise FileError("引用的消息不存在。")
        for row in self.store.read(session)[1:]:
            if row["role"] == "user" and row.get("id", row["turn"]) == mid:
                return {"session": session, "message": mid, "kind": "text", "data": row["text"]}
        raise FileError("引用的消息不存在。")

    @staticmethod
    def line(body, number):
        lines = body.splitlines()
        if not 1 <= number <= len(lines):
            raise FileError("引用行超出原文范围。")
        return lines[number - 1]

    def validate_sources(self, body):
        for ref in re.finditer(r"(?:material|message):", body):
            match = SOURCE.match(body, ref.start())
            if not match or re.match(r"[\w#/\-]", body[match.end():match.end()+1], flags=re.ASCII):
                raise FileError("文档含有格式无效的证据引用。")
            self.source(match.group(), content=False, verify_line=True)

    @staticmethod
    def stamp(info):
        return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]

    def file_stamp(self, path):
        return self.stamp(path.stat())

    def historical_rules(self, path):
        with self.store.transaction():
            state = self.manifest()
            return {rule for v in state["versions"] if v["path"].casefold() == path.casefold() and v["hash"]
                    for rule in RULE.findall(self.snapshot(state, v["id"]).decode("utf-8-sig"))}

    def workflow_receipt(self, key):
        with self.store.transaction():
            return next((v for v in self.manifest()["versions"] if v.get("workflow") == key), None)

    def plan(self, name, args, expected_version=None):
        with self.store.transaction():
            state = self.manifest()
            if expected_version:
                latest = self.latest(state, args["path"])
                if (state["active"] != args["path"] or latest.get("id") != expected_version
                        or digest(self.document(args["path"]).read_bytes()) != latest["hash"]):
                    raise FileError("规则版本冲突，请按现行规则重新发起收盘复盘。")
            return self._plan(state, name, args)

    def _plan(self, state, name, args):
        raw = args["path"]
        locator = args.get("locator")
        if name == "read" and raw.startswith("reviews:"):
            terms = raw[8:].split()
            if locator or not terms or len(terms) > 12 or len(raw) > 320:
                raise FileError("复盘检索需要简短的关键词。")
            latest = {v["path"].casefold(): v for v in state["versions"] if v["path"].casefold().startswith("reviews/")}
            return {"path": raw, "stamp": [v["id"] for v in latest.values() if v["hash"]],
                    "preview": "检索已发布复盘：" + "、".join(terms), "sensitive": False}
        if name == "read" and raw.startswith(("message:", "material:", "version:")):
            if raw.startswith("version:"):
                version = self.version(state, raw[8:])
                stamp = version["hash"]
            else:
                source = self.source(raw, locator, content=False)
                stamp = json.dumps({k:v for k,v in source.items() if k != "data"}, sort_keys=True)
            return {"path": raw, "stamp": stamp, "preview": raw, "sensitive": False}
        path = self.document(raw)
        raw = path.relative_to(self.root).as_posix()
        if path.is_dir():
            raise FileError("文件工具只操作单个文件。")
        sensitive = raw == ".env"
        if sensitive and name != "read":
            raise FileError("敏感配置文件只支持经批准的读取。")
        if name == "read":
            if not path.is_file():
                raise FileError("目标文件不存在。")
            return {"path": raw, "stamp": self.file_stamp(path), "preview": raw, "sensitive": sensitive}
        old = path.read_bytes() if path.exists() else None
        previous = old.decode("utf-8-sig") if old is not None else ""
        latest = self.latest(state, raw)
        stamp = [digest(old) if old is not None else None, latest.get("id"), state["active"]]
        main = path.name.casefold() == "交易系统.md" and raw.casefold().startswith("rules/")
        if main and state["active"] and Path(state["active"]) != Path(raw) and name != "read":
            raise FileError("工作区已有生效主文档，请使用当前路径。")
        if name == "write":
            if old is not None and not (state["active"] == raw and not previous.strip()):
                raise FileError("目标已存在，请使用 edit。")
            after = args["content"]
            preview = after
        elif old is None:
            raise FileError("目标文件不存在。")
        elif name == "edit":
            needle = args["old_text"]
            if not needle or previous.count(needle) != 1:
                raise FileError("旧文字必须在原文中恰好匹配一处。")
            after = previous.replace(needle, args["new_text"], 1)
            if previous == after:
                raise FileError("修改前后相同。")
            preview = "\n".join(difflib.unified_diff(previous.splitlines(), after.splitlines(),
                                                      fromfile="修改前", tofile="修改后", lineterm=""))
            if not preview:
                preview = f"仅修改换行符：{needle!r} → {args['new_text']!r}"
        elif name == "delete":
            after = None
            preview = f"删除 {raw}，保留历史快照，可从文档版本申请恢复。"
            if main:
                preview += " 删除后工作区将没有生效交易系统。"
        else:
            raise FileError("未知文件操作。")
        if after is not None:
            self.validate_sources(after)
        after_hash = digest(after.encode()) if after is not None else None
        restoring = after_hash is not None and any(
            v["path"].casefold() == raw.casefold() and v["hash"] == after_hash for v in state["versions"]
        )
        return {"path": raw, "stamp": stamp, "preview": preview, "after": after, "main": main,
                "version": latest.get("version", ""), "sensitive": restoring or main and not (after or "").strip()}

    @staticmethod
    def version(state, uid):
        for v in state["versions"]:
            if v["id"] == uid and v["hash"] is not None:
                return v
        raise FileError("版本不存在。")

    def snapshot(self, state, uid):
        version = self.version(state, uid)
        data = self.internal(version["id"] + ".md").read_bytes()
        if digest(data) != version["hash"]:
            raise FileError("版本快照已损坏，无法读取。")
        return data

    def execute(self, name, args, proposal, permit, workflow=None, *, attribution=None):
        with self.store.transaction():
            state = self.manifest()
            identity = digest(json.dumps([name, args, proposal["stamp"]], sort_keys=True).encode())
            receipt = next((v for v in state["versions"] if v["id"] == permit), None)
            if receipt:
                if receipt.get("operation") != identity:
                    raise FileError("审批记录与调用不匹配。")
                return self.committed(receipt)
            if workflow and any(v.get("workflow") == workflow for v in state["versions"]):
                raise FileError("本次复盘操作已提交。")
            if workflow and name == "edit" and self.latest(state, args["path"]).get("id") != proposal["stamp"][1]:
                raise FileError("规则版本冲突，请按现行规则重新发起收盘复盘。")
            current = self._plan(state, name, args)
            if current != proposal:
                raise FileError("文件或版本已改变，请重新读取并审核新提案。")
            path = current["path"]
            if name == "read":
                if path.startswith("reviews:"):
                    terms = set(path[8:].casefold().split())
                    candidates = []
                    active = set(current["stamp"])
                    for v in reversed(state["versions"]):
                        if v["id"] not in active:
                            continue
                        body = self.snapshot(state, v["id"]).decode("utf-8-sig").casefold()
                        summary = " ".join(line for line in body.splitlines() if "标签" in line or "摘要" in line)
                        title = v["path"].casefold()
                        score = sum((3 if term in title else 0) + (2 if term in summary else 0)
                                    + (1 if term in body else 0) for term in terms)
                        if score:
                            candidates.append((score, {"id": v["id"], "path": v["path"], "version": v["version"]}))
                    candidates.sort(key=lambda hit: -hit[0])
                    return {"kind": "text", "data": json.dumps([v for _, v in candidates[:3]], ensure_ascii=False)}
                if path.startswith(("material:", "message:")):
                    return self.source(path, args.get("locator"))
                if path.startswith("version:"):
                    data = self.snapshot(state, path[8:])
                else:
                    with self.document(path).open("rb") as file:
                        info = os.fstat(file.fileno())
                        if self.stamp(info) != proposal["stamp"]:
                            raise FileError("目标已改变，请重新审批。")
                        data = file.read()
                text = decode_text(data)
                if args.get("locator"):
                    text = self.line(text, args["locator"])
                return {"kind": "text", "data": text}
            target = self.document(path)
            old = target.read_bytes() if target.exists() else None
            after = current["after"]
            latest = self.latest(state, path)
            # Preserve a directly created document too, including before its first deletion.
            if old is not None and digest(old) != latest.get("hash"):
                previous = str(uuid4())
                atomic(self.internal(previous + ".md"), old)
                state["versions"].append(self.record(state, path, previous, old))
            data = after.encode() if after is not None else None
            if data is not None:
                atomic(self.internal(permit + ".md"), data)
            version = self.record(state, path, permit, data)
            version.update(origin="对话修改", reason="", evidence=[])
            if attribution:
                for field in ("origin", "reason", "evidence"):
                    if field in attribution:
                        version[field] = attribution[field]
            restored = next((v for v in reversed(state["versions"]) if data is not None
                             and v["path"].casefold() == path.casefold() and v["hash"] == version["hash"]), None)
            if restored:
                version.update(origin="恢复历史版本", restored=restored["id"])
                if attribution and attribution.get("restored"):
                    version["restored"] = attribution["restored"]
            version["operation"] = identity
            if workflow:
                version["workflow"] = workflow
            state["versions"].append(version)
            if current["main"]:
                state["active"] = path if data is not None else ""
            journal = self.internal("pending.json")
            put_json(journal, {"id": permit, "path": path, "before": base64.b64encode(old).decode() if old is not None else None})
            if data is None:
                target.unlink()
            else:
                atomic(target, data)
            put_json(self.internal("index.json"), state)
            journal.unlink()
            return self.committed(version)

    @staticmethod
    def committed(version):
        return {"kind": "text", "data": f"已提交 {version['path']} {version['version']}", "version": version}

    @staticmethod
    def record(state, path, uid, data):
        n = 1 + sum(v["path"].casefold() == path.casefold() for v in state["versions"])
        return {"id": uid, "path": path, "version": f"v{n}", "hash": digest(data) if data is not None else None,
                "updated": timestamp(), "origin": "本地编辑", "parent": WorkspaceFiles.latest(state, path).get("id")}
