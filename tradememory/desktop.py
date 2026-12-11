import asyncio
from copy import deepcopy
from pathlib import Path
from threading import Thread

import webview
from .conversations import Conversations, SampleConversations, new_reply
from .model_client import ModelError, generate, history, probe, public_error
from .model_settings import ModelSettings
from .sessions import SessionStore
from .storage import default_data_dir, initialize_data_dir


class DesktopBridge(Conversations):
    def __init__(self, store: SessionStore):
        super().__init__(store)
        self._settings = ModelSettings(store.directory.parent)
        self._workers = {}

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
        reply["model"] = "模型回复"
        self._active[session] = reply
        Thread(target=lambda: asyncio.run(self._run(session, reply, fail)), daemon=True).start()
        return deepcopy(reply)

    async def _run(self, session, reply, fail):
        attempt = reply["attempt"]

        def emit(event, data):
            with self._lock:
                if self._active.get(session) is not reply or reply["status"] != "running":
                    raise asyncio.CancelledError
                if event == "text":
                    reply["text"] += data
                elif data["status"] == "running":
                    reply["actions"].append(data)
                else:
                    for action in reply["actions"]:
                        if action.get("id") == data["id"]:
                            action.update(data)
                            break
        try:
            with self._lock:
                if self._active.get(session) is not reply:
                    return
                self._workers[attempt] = (asyncio.get_running_loop(), asyncio.current_task())
            config = self._settings.config()
            turns = self.get_session(session)["turns"]
            messages = history(turns, reply["turn"], self._materials)
            with self._lock:
                reply["model"] = config.model or "模型回复"
            if fail:
                raise ModelError("模拟请求失败，可重试本轮。")
            await generate(config, messages, emit)
            status = "complete"
        except asyncio.CancelledError:
            return
        except Exception as exc:
            status = "failed"
            with self._lock:
                if self._active.get(session) is reply:
                    reply["error"] = public_error(exc)
        finally:
            with self._lock:
                self._workers.pop(attempt, None)
        with self._lock:
            if self._active.get(session) is reply and reply["status"] == "running":
                self._finish(session, reply, status)

    def stop(self, session, turn, attempt):
        with self._lock:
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
    return webview.create_window(
        "TradeMemory",
        str(entry),
        js_api=(SampleConversations if sample else DesktopBridge)(
            SessionStore(initialize_data_dir(data_dir or default_data_dir()) / "sessions")),
        width=1440,
        height=900,
        min_size=(560, 420),
    )


def run_desktop(data_dir: Path) -> None:
    create_window(data_dir)
    webview.start(gui="edgechromium")
