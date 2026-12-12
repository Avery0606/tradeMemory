"""Per-attempt local request records, isolated from the model's conversation history."""
import json
from collections import Counter
import re
from contextvars import ContextVar
from functools import wraps
from time import perf_counter_ns
from uuid import UUID, uuid4

from .sessions import timestamp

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
            return {k:self.clean(v) for k,v in value.items() if k not in ("reasoning_content","reasoning")}
        if isinstance(value, str):
            if value.startswith("data:image/"):
                return "[图片见原消息或工具原件]"
            for secret in self.secrets:
                value = value.replace(secret, "[已隐藏]")
            return re.sub(r"(?im)((?:api[_-]?key|password|secret|authorization|access_token)\s*[:=]\s*)[^\n]+", r"\1[已隐藏]", value)
        return value

    def save(self):
        from .workspace_files import put_json
        self.data["total_ms"] = elapsed(self.start)
        try:
            put_json(self.files.internal(self.path), self.data)
        except (OSError, ValueError):
            self.reply["record_error"] = True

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
        self.request = dict(budget=self.clean(budget), id=str(uuid4()), kind=kind, created=now, messages=rows, first_ms=None,
                            usage=None, status="running")
        self.data["requests"].append(self.request)
        self.save()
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
        self.end(status)
        label = {"complete":"完成","failed":"失败","stopped":"已停止"}.get(status, status)
        self.stage(f"{label} · {len(reply['actions'])} 次工具调用")
        self.data.update(status=status, stages=reply["stages"], ended=timestamp(), actions=self.clean(reply["actions"]),
                         error=self.clean(reply.get("error","")))
        self.save()


def records(files, session, turn):
    folder = files.internal(f"runs/{UUID(session)}/{UUID(turn)}")
    rows = []
    for path in folder.glob("*.json"):
        item = json.loads(files.internal(f"runs/{UUID(session)}/{UUID(turn)}/{path.name}").read_text(encoding="utf-8"))
        if item["turn"] == turn and item["session"] == session:
            rows.append(item)
    return sorted(rows, key=lambda row: row["created"], reverse=True)
