import asyncio
from copy import deepcopy
from pathlib import Path
from threading import Thread

import webview
from .conversations import Conversations, SampleConversations, new_reply
from .model_client import ModelError, generate, history, probe, public_error, recovery_reason
from .close_review import close_trade
from .judgments import assess, compare, route
from .file_agent import FileAgent
from .workspace_files import WorkspaceFiles, SOURCE
from .model_settings import ModelSettings
from .sessions import SessionStore
from .deletion import impact, remove
from .runs import Run, current_run, records
from .storage import default_data_dir, initialize_data_dir


class DesktopBridge(Conversations):
    def __init__(self, store: SessionStore):
        super().__init__(store)
        self._settings = ModelSettings(store.directory.parent)
        self._workers = {}
        self._runs = {}
        self._pending = {}
        self._files = WorkspaceFiles(store)

    def approval_mode(self, mode=None):
        return self._files.mode(mode)

    def versions(self):
        with self._store.transaction():
            return list(reversed(self._files.manifest()["versions"]))

    def open_version(self, uid):
        with self._store.transaction():
            state = self._files.manifest()
            item = self._files.version(state, uid)
            body = self._files.snapshot(state, uid).decode("utf-8-sig")
            return {**item, "content": body, "sources": list(dict.fromkeys(m.group() for m in SOURCE.finditer(body)))}

    def open_source(self, ref):
        with self._store.transaction():
            source = self._files.source(ref, content=False)
            if source.get("archived"):
                source["evidence"] = source["data"]
            source.pop("data", None)
            return source

    def _recover_actions(self, reply):
        receipts = {v["id"]: v for v in self.versions()}
        for action in reply["actions"]:
            receipt = receipts.get(action.get("approval_id"))
            if receipt:
                action.update(status="complete", version=receipt["id"], result="已提交 " + receipt["version"])
        super()._recover_actions(reply)

    def _check_active(self, session, reply):
        if self._active.get(session) is not reply or reply["status"] != "running":
            raise asyncio.CancelledError

    async def _ask(self, session, reply, action, card, emit):
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        with self._lock:
            self._check_active(session, reply)
            action["status"] = "waiting"
            reply["approval"] = card
            emit("action", action.copy())
            self._save_reply(session, reply)
            self._pending[card["id"]] = (session, reply["turn"], reply["attempt"], loop, future)
        try:
            run = current_run.get()
            if run:
                run.waiting(True)
            approved = await future
            if run:
                run.waiting(False)
            action["status"] = "running"
            return approved
        finally:
            with self._lock:
                self._pending.pop(card["id"], None)

    def decide_file(self, session, turn, attempt, permit, approved):
        with self._lock:
            pending = self._pending.get(permit)
            reply = self._active.get(session)
            if (not pending or pending[:3] != (session, turn, attempt) or type(approved) is not bool
                    or not reply or reply.get("approval", {}).get("id") != permit):
                return {"error": "该审批已失效。"}
            del self._pending[permit]
            del reply["approval"]
            for action in reply["actions"]:
                if action.get("approval_id") == permit:
                    action.update(decision="本人批准" if approved else "本人拒绝", status="running")
            loop, future = pending[3:]
            loop.call_soon_threadsafe(lambda: None if future.done() else future.set_result(approved))
            return {"ok": True}

    def _shutdown(self):
        with self._lock:
            for session, reply in list(self._active.items()):
                card = reply.pop("approval", None)
                if card:
                    self._pending.pop(card["id"], None)
                for action in reply["actions"]:
                    if action["status"] in ("running", "waiting"):
                        action.update(status="stopped", decision="已失效", result="操作中断")
                reply["error"] = "上次审批或生成中断，可重试本轮。"
                self._finish(session, reply, "failed")
                worker = self._workers.get(reply["attempt"])
                if worker:
                    worker[0].call_soon_threadsafe(worker[1].cancel)

    def deletion_preview(self, session):
        with self._lock, self._store.transaction():
            return impact(self._files, session, self._active.get(session))[0]

    def delete_session(self, session, revision):
        with self._lock:
            active = self._active.get(session)
            with self._store.transaction():
                info, retained = impact(self._files, session, active)
                if info is None:
                    return {"deleted": True}
                if info["id"] != session or revision != info["revision"]:
                    return {"error": "会话或引用已变化，请重新确认删除范围。"}
                if active:
                    permit = active.pop("approval", {}).get("id")
                    self._pending.pop(permit, None)
                    worker = self._workers.get(active["attempt"])
                    if worker:
                        loop, task = worker
                        loop.call_soon_threadsafe(task.cancel)
                    self._active.pop(session)
                    active["status"] = "stopped"
                    run = self._runs.pop(active["attempt"], None)
                    if run:
                        run.finish(active, "stopped")
                return remove(self._files, session, retained)

    def model_profiles(self):
        return self._settings.profiles()

    def update_profile(self, action, values):
        try:
            return self._settings.update(action, values)
        except ValueError as exc:
            return {"error": str(exc)}
        except Exception:
            return {"error": "更新失败，请检查配置文件和系统凭据库。"}

    def run_records(self, session, turn):
        with self._lock:
            if not self._store.path(session).exists():
                return []
            rows = records(self._files, session, turn)
            for row in rows:
                if row["status"] == "running" and row["attempt"] not in self._runs:
                    row.update(status="failed", error="上次运行中断，耗时仅统计到最后一次记录。")
                    for request in row["requests"]:
                        if request["status"] == "running":
                            request["status"] = "failed"
            return rows

    def _finish(self, session, reply, status):
        run = self._runs.pop(reply["attempt"], None)
        if run:
            run.finish(reply, status)
            reply["elapsed_ms"] = run.data["total_ms"]
        super()._finish(session, reply, status)

    def model_settings(self):
        config = self._settings.config()
        return {"base_url": config.base_url, "model": config.model, "has_key": bool(config.key)}

    def save_model_settings(self, url, model, key):
        try:
            self._settings.save(url, model, key)
            return self.model_settings()
        except ValueError as exc:
            return {"error": str(exc)}
        except Exception:
            return {"error": "保存失败，请检查工作区和 Windows 凭据管理器。"}

    def probe_model(self, kind):
        try:
            asyncio.run(probe(self._settings.config(), kind))
            return {"ok": True, "message": "验证通过"}
        except Exception as exc:
            return {"ok": False, "message": public_error(exc)}

    def _start(self, session, user, fail):
        reply = new_reply(user["turn"])
        with self._store.transaction():
            old = next((r for r in reversed(self._store.read(session)) if r.get("role") == "assistant"
                        and r["turn"] == user["turn"]), {})
        if old.get("close_review"):
            reply["close_review"] = old["close_review"]
            self._recover_actions(old)
            reply["actions"] = [action for action in old["actions"] if action["status"] == "complete"]
        self._active[session] = reply
        try:
            config = self._settings.config()
        except Exception:
            reply["error"] = "读取模型配置失败，请检查设置和系统凭据库。"
            self._finish(session, reply, "failed")
            return deepcopy(reply)
        reply["model"] = config.model or "模型回复"
        self._runs[reply["attempt"]] = Run(self._files, session, reply, config, self._lock)
        Thread(target=lambda: asyncio.run(self._run(session, reply, fail, config)), daemon=True).start()
        return deepcopy(reply)

    async def _run(self, session, reply, fail, config):
        attempt = reply["attempt"]

        def emit(event, data):
            with self._lock:
                if self._active.get(session) is not reply or reply["status"] != "running":
                    raise asyncio.CancelledError
                if event == "text":
                    reply["text"] += data
                else:
                    for action in reversed(reply["actions"]):
                        if (action.get("approval_id") == data.get("approval_id") and
                                action.get("id") == data["id"] and action["status"] in ("waiting", "running")):
                            action.update(data)
                            break
                    else:
                        reply["actions"].append(data)
        try:
            with self._lock:
                if self._active.get(session) is not reply:
                    return
                self._workers[attempt] = (asyncio.get_running_loop(), asyncio.current_task())
                current_run.set(self._runs[attempt])
            turns = self.get_session(session)["turns"]
            with self._lock:
                reply["model"] = config.model or "模型回复"
            if fail:
                raise ModelError("模拟请求失败，可重试本轮。")
            index = next(i for i, t in enumerate(turns) if t["user"]["turn"] == reply["turn"])
            user = turns[index]["user"]
            agent = FileAgent(self, session, user, reply, config, turns)
            mode, prior, images = route(user, turns[:index])
            if mode == "close":
                await close_trade(agent, prior, emit)
            elif mode == "assess":
                await assess(agent, prior, images, emit)
            elif mode == "compare":
                await compare(agent, prior, emit)
            else:
                messages = history(turns, reply["turn"], self._materials)
                run = current_run.get()
                if reply.get("rules_version"):
                    run.stage(f"交易系统 · {reply['rules_version']}")
                if user.get("attachments"):
                    run.stage(f"已加载 {len(user['attachments'])} 个附件")
                answer = await generate(config, messages, emit, file_agent=agent)
                images = agent.reply_images(answer)
                with self._lock:
                    self._check_active(session, reply)
                    reply["source_images"] = images
            status = "complete"
        except asyncio.CancelledError:
            return
        except Exception as exc:
            status = "failed"
            with self._lock:
                if self._active.get(session) is reply:
                    reply["error"] = public_error(exc)
                    if reason := recovery_reason(exc):
                        reply["recovery"] = reason
        finally:
            with self._lock:
                self._workers.pop(attempt, None)
        with self._lock:
            if self._active.get(session) is reply and reply["status"] == "running":
                self._finish(session, reply, status)

    def stop(self, session, turn, attempt):
        with self._lock:
            reply = self._active.get(session)
            if reply and (turn, attempt) == (reply["turn"], reply["attempt"]) and "approval" in reply:
                self._pending.pop(reply.pop("approval")["id"], None)
                for action in reply["actions"]:
                    if action["status"] == "waiting":
                        action.update(status="stopped", decision="已取消", result="已停止")
            result = super().stop(session, turn, attempt)
            worker = self._workers.get(attempt)
            if worker and result["attempt"] == attempt and result["status"] == "stopped":
                loop, task = worker
                loop.call_soon_threadsafe(task.cancel)
            return result


def create_window(data_dir: Path | None = None, *, sample=False) -> webview.Window:
    entry = Path(__file__).resolve().parents[1] / "web" / "dist" / "index.html"
    if not entry.is_file():
        raise FileNotFoundError("Frontend build missing. Run npm --prefix web run build first.")
    bridge = (SampleConversations if sample else DesktopBridge)(
        SessionStore(initialize_data_dir(data_dir or default_data_dir()) / "sessions"))
    window = webview.create_window(
        "TradeMemory",
        str(entry),
        js_api=bridge,
        text_select=True,
        width=1440,
        height=900,
        min_size=(560, 420),
    )
    if not sample:
        window.events.closed += bridge._shutdown
    return window


def run_desktop(data_dir: Path) -> None:
    create_window(data_dir)
    webview.start(gui="edgechromium")
