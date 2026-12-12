"""Per-attempt local request records, isolated from the model's conversation history."""
from collections import Counter
from contextvars import ContextVar
from copy import deepcopy
from functools import wraps
import json
import os
import re
import stat
from time import perf_counter_ns
from uuid import UUID, uuid4

from .workspace.sessions import timestamp
from .workspace.storage import put_json

current_run = ContextVar("current_run", default=None)


def elapsed(start):
    return round((perf_counter_ns() - start) / 1_000_000, 3)


def while_active(method):
    @wraps(method)
    def invoke(self, *args, **kwargs):
        with self.lock:
            if self.data["status"] == "running":
                return method(self, *args, **kwargs)
    return invoke


class Run:
    def __init__(self, files, session, reply, config, lock):
        self.lock = lock
        self.reply = reply
        self.origins = {}
        self.history_ids = []
        self.files = files
        self.path = f"runs/{UUID(session)}/{UUID(reply['turn'])}/{UUID(reply['attempt'])}.json"
        self.start = perf_counter_ns()
        self.wait_start = None
        self.request = None
        # A close-review retry can reuse a previously committed document.
        # Keep its receipt visible in chat but don't count the original tool twice.
        self.action_start = len(reply["actions"])
        self.action_clocks = {}
        self.call_origins = {}
        self.partial = []
        self.secrets = {config.key} if config.key else set()
        self.sensitive = False
        self.data = dict(session=session, turn=reply["turn"], attempt=reply["attempt"], created=timestamp(),
                         model=self.clean(config.model), profile=self.clean(config.label), profile_id=config.profile,
                         effort=config.effort, protocol=config.protocol, status="running",
                         requests=[], wait_ms=0, generation_ms=0, first_ms=None, actions=[])

    def mark(self, message, original=None):
        # Keep the object alive so a later tool result cannot reuse its identity.
        when = original.get("created") if original is not None else timestamp()
        images = [f["id"] for f in (original or {}).get("attachments", []) if f["kind"] == "image"]
        self.origins[id(message)] = (message, when, images)

    @while_active
    def stage(self, text):
        self.reply.setdefault("stages", []).append(self.clean(text))

    def clean(self, value):
        if isinstance(value, list):
            return [self.clean(x) for x in value]
        if isinstance(value, dict):
            return {k:self.clean(v) for k,v in value.items() if k not in ("reasoning_content","thinking_content","reasoning")}
        if isinstance(value, str):
            if value.startswith("data:image/"):
                return "[图片见原消息或工具原件]"
            for secret in self.secrets:
                value = value.replace(secret, "[已隐藏]")
            return re.sub(r"(?im)((?:api[_-]?key|password|secret|authorization|access_token)\s*[:=]\s*)[^\n]+", r"\1[已隐藏]", value)
        return value

    def save(self):
        self.data["total_ms"] = elapsed(self.start)
        self.data["actions"] = self.clean(self.reply["actions"][self.action_start:])
        try:
            put_json(self.files.internal(self.path), self.data)
        except (OSError, ValueError):
            self.reply["record_error"] = True

    def snapshot(self):
        """Caller holds the run lock. Include live spans without inventing end times."""
        row = deepcopy(self.data)
        row["actions"] = self.clean(self.reply["actions"][self.action_start:])
        row["total_ms"] = elapsed(self.start)
        if self.wait_start is not None:
            row["wait_ms"] += elapsed(self.wait_start)
        return row

    def _end_action(self, action):
        start = self.action_clocks.pop(id(action), None)
        if start is not None:
            action.update(ended=timestamp(), duration_ms=elapsed(start))

    @while_active
    def thinking(self, content, summary=False):
        # Include structured responses such as screenshot checks, never internal approval decisions.
        if self.sensitive or not self.request or self.request["kind"] == "风险审核":
            return
        if not isinstance(content, str) or not content:
            return
        thoughts = self.reply.setdefault("thoughts", {})
        thoughts[str(len(self.reply["actions"]))] = dict(text=self.clean(content), summary=summary)

    @while_active
    def action(self, event):
        """Measure dispatch through completion, including risk review and approval."""
        actions = self.reply["actions"]
        for action in reversed(actions):
            if (id(action) in self.action_clocks and action["id"] == event["id"]
                    and action.get("approval_id") == event.get("approval_id")):
                action.update(event)
                break
        else:
            action = dict(event, created=timestamp(), offset_ms=elapsed(self.start),
                          text_offset=len(self.reply["text"]))
            actions.append(action)
            parent = self.call_origins.pop(event["id"], None)
            if parent:
                action["request_id"] = parent
            if event["status"] in ("running", "waiting"):
                self.action_clocks[id(action)] = perf_counter_ns()
        if event["status"] not in ("running", "waiting"):
            self._end_action(action)
        elif event["status"] == "waiting":
            # Preserve the last known state in case of an interrupted approval.
            self.save()

    @while_active
    def begin(self, kind, messages, budget):
        self.partial.clear()
        now = timestamp()
        rows = []
        for m in messages:
            row = self.clean(m)
            _, row["created"], images = self.origins.get(id(m), (None, now, []))
            if images and isinstance(row["content"], list):
                parts = (p for p in row["content"] if p["type"] == "image_url")
                for part, uid in zip(parts, images):
                    part["image_url"]["url"] = "material:" + uid
            if self.sensitive and row["role"] in ("tool","assistant"):
                row["content"] = "[敏感读取后的内容已隐藏]"
                row.pop("tool_calls", None)
            rows.append(row)
        label = {"Assessment":"截图核对", "Comparison":"历史对照", "CloseNote":"收盘复盘"}.get(kind, kind)
        self.stage(f"第 {len(self.data['requests']) + 1} 次请求 · {label} · {len(rows)} 条消息")
        if budget.get("sources"):
            self.stage(f"已压缩较早的 {len(budget['sources'])} 轮对话，原文保留在会话中")
        if kind != "风险审核":
            self.reply["context"] = dict(profile=self.data["profile_id"], model=self.data["model"],
                                         created=now, prompt=None, tools=budget["tool_estimate"],
                                         compressed=len(budget.get("sources", [])))
        self.request = dict(budget=self.clean(budget), id=str(uuid4()), kind=kind, created=timestamp(),
                            messages=rows, input_count=len(rows), first_ms=None,
                            usage=None, status="running")
        if kind == "风险审核" and self.action_clocks:
            self.request["parent_action_id"] = self.reply["actions"][-1]["id"]
        self.data["requests"].append(self.request)
        self.save()
        # Exclude writing the preflight snapshot from measured provider latency.
        self.request.update(created=timestamp(), offset_ms=elapsed(self.start))
        self.started = perf_counter_ns()

    @while_active
    def observe(self, response):
        usage = getattr(response, "usage", None)
        if usage:
            self.request["usage"] = self.clean(usage.model_dump(exclude_none=True))
            if self.request["kind"] != "风险审核":
                self.reply["context"]["prompt"] = usage.prompt_tokens

    @while_active
    def fragment(self, text):
        if not self.sensitive:
            self.partial.append(text)
        if self.request["first_ms"] is None:
            self.request["first_ms"] = elapsed(self.started)
            self.request["first_at"] = timestamp()
            if self.data["first_ms"] is None and self.request["kind"] != "风险审核":
                self.data["first_ms"] = elapsed(self.start)

    @while_active
    def end(self, status, text="", calls=None):
        if self.request is None:
            return
        duration = elapsed(self.started)
        self.data["generation_ms"] += duration
        self.request.update(status=status, duration_ms=duration, ended=timestamp())
        text = text or "".join(self.partial)
        self.partial.clear()
        if text or calls:
            for call in calls or []:
                self.call_origins[call["id"]] = self.request["id"]
            answer = dict(role="assistant", created=self.request.get("first_at", timestamp()), content=text, tool_calls=calls or [])
            if self.sensitive:
                answer.update(content="[敏感读取后的内容已隐藏]", tool_calls=[])
            self.request["messages"].append(self.clean(answer))
        counters = Counter()
        for request in self.data["requests"]:
            usage = request["usage"]
            if not usage:
                counters.clear()
                break
            for key, value in usage.items():
                if type(value) is int:
                    counters[key] += value
                elif isinstance(value, dict):
                    for name, count in value.items():
                        if type(count) is int:
                            counters[f"{key}.{name}"] += count
        self.data["usage"] = dict(counters)
        self.request = None
        self.save()

    @while_active
    def waiting(self, value):
        if value:
            self.wait_start = perf_counter_ns()
        elif self.wait_start is not None:
            self.data["wait_ms"] += elapsed(self.wait_start)
            self.wait_start = None

    @while_active
    def finish(self, reply, status):
        self.waiting(False)
        actions = reply["actions"][self.action_start:]
        for action in actions:
            if action["status"] in ("running", "waiting"):
                action.update(status="stopped" if status == "stopped" else "failed",
                              result=reply.get("error") or "操作中断")
            self._end_action(action)
        self.end(status)
        label = {"complete":"完成","failed":"失败","stopped":"已停止"}.get(status, status)
        self.stage(f"{label} · {len(actions)} 次工具调用")
        self.data.update(status=status, stages=reply["stages"], ended=timestamp(), error=self.clean(reply.get("error","")))
        self.save()


def _read_record(path, session, turn):
    """Unfinished disk snapshots are interrupted. The bridge overlays live runs."""
    row = json.loads(path.read_text(encoding="utf-8"))
    if row["session"] != session or row["turn"] != turn or row["attempt"] != path.stem:
        raise ValueError("运行记录与会话不匹配。")
    if row["status"] == "running":
        row.update(status="failed", error="上次运行中断，耗时仅统计到最后一次记录。")
        for item in [*row["requests"], *row["actions"]]:
            if item["status"] in ("running", "waiting"):
                item["status"] = "failed"
    return row


def restore_text_offsets(files, session, reply):
    """Recover legacy boundaries only when the complete trace matches the transcript."""
    actions = reply.get("actions", [])
    if not actions or not reply.get("text") or any("text_offset" in a for a in actions):
        return
    if not all(a.get("request_id") for a in actions):
        return
    from .workspace.files import FileError
    try:
        turn, attempt = UUID(reply["turn"]), UUID(reply["attempt"])
        path = files.internal(f"runs/{UUID(session)}/{turn}/{attempt}.json")
        record = _read_record(path, session, str(turn))
        text, calls = "", []
        for request in record["requests"]:
            if request["kind"] != "对话":
                continue
            answer = request["messages"][-1]
            if answer["role"] != "assistant":
                return
            text += answer.get("content") or ""
            calls.extend((request["id"], c["id"], len(text)) for c in answer.get("tool_calls", []))
        if text != reply["text"] or len(calls) != len(actions):
            return
        if all((a["request_id"], a["id"]) == c[:2] for a,c in zip(actions,calls)):
            for action, (_, _, offset) in zip(actions,calls):
                action["text_offset"] = offset
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, FileError):
        return


def _attempt_files(files, session, turn=None):
    """Scan only UUID-named, non-redirected directories. Validate each read via internal()."""
    prefix = f"runs/{UUID(session)}"
    root = files.internal(prefix)
    if not root.is_dir():
        return
    if turn:
        turns = [str(UUID(turn))]
    else:
        turns = []
        with os.scandir(root) as entries:
            for entry in entries:
                try:
                    name = str(UUID(entry.name))
                    info = entry.stat(follow_symlinks=False)
                except (FileNotFoundError, ValueError):
                    continue
                if (name == entry.name and stat.S_ISDIR(info.st_mode)
                        and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                    turns.append(name)
    for tid in turns:
        folder = files.internal(f"{prefix}/{tid}") if turn else root / tid
        if turn and not folder.is_dir():
            return
        with os.scandir(folder) as entries:
            for entry in entries:
                try:
                    if not entry.name.endswith(".json") or str(UUID(entry.name[:-5])) + ".json" != entry.name:
                        continue
                    info = entry.stat(follow_symlinks=False)
                except (FileNotFoundError, ValueError):
                    continue
                yield tid, f"{prefix}/{tid}/{entry.name}", (info.st_mtime_ns, info.st_size)


def records(files, session, turn):
    rows = []
    for _, name, _ in _attempt_files(files, session, turn):
        try:
            rows.append(_read_record(files.internal(name), session, turn))
        except (FileNotFoundError, ValueError, KeyError, TypeError):
            continue  # An unreadable attempt must not hide valid retries.
    return sorted(rows, key=lambda row: row["created"], reverse=True)


def overview(row):
    """Keep message bodies, tool arguments, approvals and raw results out of the index."""
    summary = {k: row[k] for k in (
        "session", "turn", "attempt", "created", "ended", "model", "profile", "profile_id",
        "effort", "status", "total_ms", "first_ms", "generation_ms", "wait_ms", "error", "usage",
    ) if k in row}
    summary["request_count"] = len(row["requests"])
    summary["actions"] = []
    for item in row["actions"]:
        action = {k: item[k] for k in ("id", "name", "status", "created", "ended", "offset_ms",
                                       "duration_ms", "request_id") if k in item}
        action["result"] = item.get("result", "") if item["status"] == "failed" else ""
        summary["actions"].append(action)
    return summary


class RunIndex:
    """In-memory projection. No second persistent copy of deleted conversations."""
    def __init__(self, files, lock):
        self.files = files
        self.lock = lock
        self.cache = {}

    def collect(self, sessions):
        # Don't hold the chat lock while walking an entire workspace. Atomic
        # replacements and the same lock as Run.save protect each file read.
        cache = {}
        for session in sessions:
            for turn, name, stamp in _attempt_files(self.files, session):
                cached = self.cache.get(name)
                if cached and cached[0] == stamp:
                    cache[name] = cached
                    continue
                try:
                    with self.lock:
                        row = _read_record(self.files.internal(name), session, turn)
                    cache[name] = stamp, overview(row)
                except (FileNotFoundError, ValueError, KeyError, TypeError):
                    continue
        self.cache = cache
        return {row["attempt"]: row for _, row in cache.values()}
