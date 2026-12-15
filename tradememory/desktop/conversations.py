"""Shared session, attachment and reply lifecycle for the desktop bridge."""

from copy import deepcopy
from threading import RLock, Timer
from uuid import uuid4

from ..workspace.sessions import SessionStore, timestamp
from ..workspace.materials import MaterialStore


def new_reply(turn: str) -> dict:
    return {
        "role": "assistant", "created": timestamp(), "turn": turn, "attempt": str(uuid4()),
        "text": "", "status": "running", "actions": [],
    }


class Conversations:
    def __init__(self, store: SessionStore):
        self._store = store
        self._materials = MaterialStore(store.directory.parent / "materials")
        self._lock = RLock()
        self._active: dict[str, dict] = {}

    def list_sessions(self) -> list:
        with self._store.transaction():
            return self._store.summaries()

    def create_session(self) -> dict:
        with self._store.transaction():
            return self._store.create()

    def update_session(self, session: str, title: str | None, pinned: bool | None) -> dict:
        """Only mutate sidebar metadata, retaining the actual last-message time."""
        if title is not None:
            title = " ".join(title.split())
            if not 1 <= len(title) <= 100:
                raise ValueError("会话标题需为 1 至 100 个字符。")
        if pinned is not None and type(pinned) is not bool:
            raise ValueError("无效的置顶状态。")
        with self._lock, self._store.transaction():
            records = self._store.read(session)
            summary = records[0]
            if title is not None:
                summary.update(title=title, renamed=True)
            if pinned is not None:
                summary["pinned"] = pinned
            self._store.write(records)
            return summary

    def get_session(self, session: str) -> dict:
        with self._lock:
            with self._store.transaction():
                summary, *messages = self._store.read(session)
            replies = {m["turn"]: m for m in messages if m["role"] == "assistant"}
            live = self._active.get(session)
            turns = []
            for user in messages:
                if user["role"] != "user":
                    continue
                turn = user["turn"]
                reply = live if live and live["turn"] == turn else replies.get(turn)
                if not reply:
                    reply = {**new_reply(turn), "status": "failed", "error": "上次生成中断，可重试本轮。"}
                if reply is not live and reply["status"] == "running":
                    reply.update(status="failed", error="上次审批或生成中断，可重试本轮。")
                    reply.pop("approval", None)
                    self._recover_actions(reply)
                turns.append({"user": user, "reply": deepcopy(reply) if reply is live else reply})
            return {"summary": summary, "turns": turns}

    def import_material(self, name: str, encoded: str) -> dict:
        return self._materials.import_file(name, encoded)

    def read_material(self, material_id: str, thumbnail: bool) -> str:
        return self._materials.read(material_id, thumbnail)

    def send(self, session: str, text: str, fail: bool, attachment_ids: list | None = None, judgment: bool = False, trade_id: str | None = None) -> dict:
        with self._lock:
            attachments = [self._materials.describe(i) for i in dict.fromkeys(attachment_ids or [])]
            if not text.strip() and not attachments:
                raise ValueError("请输入消息或添加附件。")
            if session in self._active:
                raise ValueError("请等待本轮回复完成。")
            message_id = str(uuid4())
            user = {"role": "user", "created": timestamp(), "id": message_id, "turn": message_id, "text": text, "attachments": attachments, "judgment": judgment}
            if trade_id:
                trade = next((r for r in self._journal.list() if r["trade_id"] == trade_id), None)
                if not trade:
                    raise ValueError("引用的交易已不存在。")
                user["trade"] = {"id": trade_id, "label": trade["symbol"]+" · "+trade["day"]}
            with self._store.transaction():
                records = self._store.read(session)
                summary = records[0]
                if len(records) == 1 and not summary.get("renamed"):
                    summary["title"] = (" ".join(text.split()) or attachments[0]["name"])[:32]
                summary["updated"] = timestamp()
                self._store.write([*records, user])
            reply = self._start(session, user, fail)
            return {"summary": summary, "user": user, "reply": reply}

    def retry(self, session: str, turn: str) -> dict:
        with self._lock:
            if session in self._active:
                raise ValueError("请等待本轮回复完成。")
            for item in self.get_session(session)["turns"]:
                if item["user"]["turn"] == turn and item["reply"]["status"] == "failed":
                    return self._start(session, item["user"], False, item["reply"])
            raise ValueError("该轮无法重试。")

    def echo(self, value: str) -> str:
        return value

    def _start(self, session, user, fail, previous=None):
        reply = new_reply(user["turn"])
        if previous and previous.get("close_review"):
            self._recover_actions(previous)
            reply["close_review"] = previous["close_review"]
            reply["actions"] = [a for a in previous["actions"] if a["status"] == "complete"]
        self._active[session] = reply
        self._launch(session, user, reply, fail)
        return deepcopy(reply)

    def _launch(self, session, user, reply, fail):
        raise NotImplementedError

    def _recover_actions(self, reply):
        for action in reply["actions"]:
            if action["status"] in ("running", "waiting"):
                action.update(status="stopped", result="上次操作中断", decision="已失效")

    def _save_reply(self, session, reply):
        with self._store.transaction():
            records = self._store.read(session)
            records = [r for r in records if not (
                r.get("role") == "assistant" and r["turn"] == reply["turn"]
            )]
            if reply["status"] == "complete":
                records[0]["memory_revision"] = reply["attempt"]
            self._store.write([*records, reply])

    def _finish(self, session: str, reply: dict, status: str) -> None:
        reply["status"] = status
        try:
            self._save_reply(session, reply)
        except OSError:
            reply.update(status="failed", error="回复保存失败，请检查本地目录后重试。")
            return
        del self._active[session]

    def reply_state(self, session: str, turn: str) -> dict:
        with self._lock:
            live = self._active.get(session)
            if live and live["turn"] == turn:
                result = deepcopy(live)
                if live["status"] == "failed":
                    del self._active[session]
                return result
            for item in self.get_session(session)["turns"]:
                if item["user"]["turn"] == turn:
                    return item["reply"]
            raise ValueError("找不到该轮消息。")

    def stop(self, session: str, turn: str, attempt: str) -> dict:
        with self._lock:
            reply = self._active.get(session)
            if reply and reply["turn"] == turn and reply["attempt"] == attempt and reply["status"] == "running":
                for action in reply["actions"]:
                    if action["status"] == "running":
                        action.update(status="stopped", result="已停止")
                self._finish(session, reply, "stopped")
            return self.reply_state(session, turn)


class SampleConversations(Conversations):
    def agent_preferences(self, patch=None):
        from ..agent.capabilities import AgentSettings
        with self._lock:
            return AgentSettings(self._store.directory.parent).update(patch)

    def inspect_mcp(self, endpoint):
        return {"error": "示例模式不连接 MCP 服务。"}

    def dictate_once(self):
        return {"error": "示例模式不使用麦克风。"}

    def storage_location(self):
        return dict(root=str(self._store.directory.parent), enabled=False, pending="", notice="示例模式")

    def change_location(self, cancel):
        return self.storage_location()

    def strategy_state(self):
        return dict(current=dict(path="", content="", version=""), versions=[], proposal=None)

    def strategy_diff(self, before, after):
        return []

    def decide_strategy(self, operation, base, target):
        return {"error": "示例模式不发布版本。"}

    def memory_status(self):
        return dict(running=False, completed=0, total=0, error="", session="", auto=False,
                    last="", pending=0, materials=0, dirty=False)

    def archive_memory(self, session=""):
        return {**self.memory_status(), "error": "示例模式不归档。"}

    def auto_memory(self, enabled):
        return self.memory_status()

    def _launch(self, session, user, reply, fail):
        reply["actions"].append({"name": "读取本轮消息", "status": "running", "result": ""})
        self._schedule(session, reply["attempt"], user["text"], fail, 0)

    def _schedule(self, session: str, attempt: str, text: str, fail: bool, step: int) -> None:
        timer = Timer(0.7, self._advance, args=(session, attempt, text, fail, step))
        timer.daemon = True
        timer.start()

    def _advance(self, session: str, attempt: str, text: str, fail: bool, step: int) -> None:
        with self._lock:
            reply = self._active.get(session)
            if not reply or reply["attempt"] != attempt or reply["status"] != "running":
                return
            actions = reply["actions"]
            if step == 0:
                actions[0].update(status="complete", result=" ".join(text.split())[:48])
                actions.append({"name": "生成示例回复", "status": "running", "result": ""})
                reply["text"] = "已收到你的交易观察。"
            elif fail:
                actions[-1].update(status="failed", result="模拟请求失败")
                reply["error"] = "示例请求失败，可重试本轮。"
                self._finish(session, reply, "failed")
                return
            elif step == 1:
                reply["text"] += "消息已保存到本地会话。"
            else:
                reply["text"] += "你可以接着补充当时的想法。"
                actions[-1].update(status="complete", result="已生成三段示例文本")
                self._finish(session, reply, "complete")
                return
            self._schedule(session, attempt, text, fail, step + 1)
