"""Markdown views of active memories. Layout references notes so removal stays effective."""
import json
import re
from collections import defaultdict
from uuid import uuid4

from .files import FileError
from .memory import encode, fingerprint
from .memory_policy import refresh
from .sessions import timestamp

DOCUMENTS = ("MEMORY.md", "USER.md", "EXPERIENCE.md")


def document_name(row):
    if row["kind"] != "偏好":
        return "EXPERIENCE.md"
    return "USER.md" if row["scope"] == "profile" else "MEMORY.md"


def title(row):
    if row["state"] == "held":
        return "待核对（未用于对话）"
    if row["kind"] != "偏好":
        return {"经历": "交易经历", "经验": "复盘心得", "观察": "观察与反思",
                "决策前图": "决策前的图表", "事后图": "事后回看"}.get(row["kind"], row["kind"])
    if row["scope"] == "profile":
        return "个人档案"
    return "交易偏好" if row["manual"] else "归档偏好"


def read(db, name):
    if name not in DOCUMENTS:
        raise FileError("无法识别记忆文档。")
    rows = {r["id"]: r for r in db.execute(
        """SELECT n.*,i.state FROM notes n LEFT JOIN note_info i ON n.id=i.id
           WHERE muted=0 AND (state IS NULL OR state IN ('active','held'))
           ORDER BY manual DESC,updated DESC,n.id""")
        if document_name(r) == name}
    stored = db.execute("SELECT layout,updated FROM memory_documents WHERE name=?", (name,)).fetchone()
    updated = max([r["updated"] for r in rows.values()] + [stored["updated"] if stored else ""])
    parts = []
    remaining = dict(rows)
    if stored:
        for part in json.loads(stored["layout"]):
            if isinstance(part, str):
                parts.append(part)
            else:
                matches = [remaining.pop(uid) for uid in part if uid in remaining]
                if matches:
                    parts.append(matches[0]["body"])
    groups = defaultdict(dict)
    for row in remaining.values():
        groups[title(row)][row["body"]] = None
    sections = ["".join(parts)]
    for heading, texts in groups.items():
        paragraphs = []
        for text in texts:
            if paragraphs and len(paragraphs[-1]) + len(text) < 280 and paragraphs[-1].endswith(("。", "！", "？")):
                paragraphs[-1] += text
            else:
                paragraphs.append(text)
        sections.append("## " + heading + "\n\n" + "\n\n".join(paragraphs))
    body = "\n\n".join(s for s in sections if s)
    version = fingerprint([body, sorted((uid, r["updated"]) for uid, r in rows.items())])
    return dict(name=name, body=body, updated=updated, version=version), rows


def library(memory):
    with memory.db() as db:
        return [read(db, name)[0] for name in DOCUMENTS]


def validate(name, body):
    if name not in DOCUMENTS or not isinstance(body, str) or "\x00" in body:
        raise FileError("记忆文档格式无效。")
    if len(body) > 500_000:
        raise FileError("文档超过 50 万字，请精简后保存。")


def save(memory, name, body, version):
    validate(name, body)
    body = body.replace("\r\n", "\n")
    with memory.db() as db:
        current, rows = read(db, name)
        if current["version"] != version:
            raise FileError("记忆已在其他窗口或归档中更新。请先复制草稿，再重新打开文档。")
        if current["body"] == body:
            return current

        # Preserve sources for unchanged passages, including multiple records of the same fact.
        originals = defaultdict(list)
        for uid, row in rows.items():
            originals[row["body"]].append(uid)
        layout = []
        additions = []
        scope = {"MEMORY.md": "pinned", "USER.md": "profile"}.get(name, "normal")
        kind = "经验" if name == "EXPERIENCE.md" else "偏好"

        def add(text):
            if not text:
                return
            if not text.strip() or re.fullmatch(r"#{1,6}\s+.*", text):
                layout.append(text)
                return
            # Keep long prose searchable and eligible for bounded prompt projection.
            while text:
                end = min(len(text), 160)
                if end < len(text):
                    end = max(text.rfind(c, 0, end) for c in "。！？；， ") + 1 or end
                chunk, text = text[:end], text[end:]
                clean = chunk.strip()
                if not clean:
                    layout.append(chunk)
                    continue
                uid = str(uuid4())
                additions.append((uid, clean))
                layout.extend([chunk[:len(chunk) - len(chunk.lstrip())], [uid], chunk[len(chunk.rstrip()):]])

        # Match complete old passages before parsing newly authored Markdown.
        start = 0
        spans = []
        for text in sorted(originals, key=len, reverse=True):
            at = body.find(text)
            while at >= 0:
                end = at + len(text)
                left = not at or body[at-1] in "\n。！？"
                right = end == len(body) or body[end] == "\n" or text.endswith(("。", "！", "？"))
                if left and right and not any(a < end and at < b for a, b, _ in spans):
                    spans.append((at, end, text))
                    break
                at = body.find(text, at + 1)
        for at, end, text in sorted(spans):
            for piece in re.split(r"(\n+)", body[start:at]):
                add(piece)
            layout.append(originals.pop(text))
            start = end
        for piece in re.split(r"(\n+)", body[start:]):
            add(piece)

        # snapshot() ranks newer entries first. Keep consecutive new paragraphs in reading order.
        for uid, clean in reversed(additions):
            source = "editor:" + uid
            memory.insert(db, source, kind, clean, [source], manual=True, uid=uid, scope=scope)

        changed = set()
        for text, ids in originals.items():
            memory.suppress(db, text, history_only=True)
            for uid in ids:
                row = rows[uid]
                changed.add(row["source"])
                for ref in json.loads(row["evidence"]):
                    memory.put(db, "corrected:" + ref, True)
                db.execute("DELETE FROM notes WHERE id=?", (uid,))
        for row in db.execute("SELECT id,evidence FROM notes WHERE source='derived'").fetchall():
            if changed.intersection(json.loads(row["evidence"])):
                db.execute("DELETE FROM notes WHERE id=?", (row["id"],))
        memory.put(db, "proposal", None)
        memory.put(db, "dirty", True)
        memory.put(db, "epoch", str(uuid4()))
        db.execute("INSERT OR REPLACE INTO memory_documents VALUES (?,?,?)", (name, encode(layout), timestamp()))
        refresh(db)
        saved = read(db, name)[0]
        if saved["body"] != body:
            raise FileError("保存校验失败，未更改原文。")
        return saved
