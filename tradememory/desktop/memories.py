"""Background work is scoped to a desktop window and locked across windows."""
import asyncio
import msvcrt
import time
from threading import Event, Thread

from ..agent.archive import inventory, process, consolidate
from ..models.client import public_error
from ..workspace.memory import fingerprint
from ..workspace.sessions import timestamp
from ..workspace.strategy import strategy_rows, changes, publication, restoration, publish
from ..workspace.files import FileError


class Archive:
    def __init__(self, bridge):
        self.bridge = bridge
        self.closed = False
        self.stop = Event()
        self.state = dict(running=False, completed=0, total=0, error="", session="")
        self.retry_after = 0

    def schedule(self):
        while not self.stop.wait(60):
            try:
                self.tick()
            except Exception:
                self.state["error"] = "自动整理暂时不可用，请稍后重试。"

    def tick(self):
        meta = self.bridge._memory.settings()
        if (meta.get("auto") and not self.bridge._active and not self.closed
                and time.time() >= max(self.retry_after, meta.get("last_check", 0) + 86400)):
            self.retry_after = time.time() + 900
            self.start("", True)

    def pending(self):
        progress = self.bridge._memory.progress()
        items = inventory(self.bridge)
        return {key: value for key, value in items.items() if value and progress.get(key) != value}

    def status(self):
        meta = self.bridge._memory.settings()
        pending = self.pending()
        count = sum(not key.startswith(("trade:", "reviews/")) for key in pending)
        return dict(self.state, auto=bool(meta.get("auto")), last=meta.get("last", ""),
                    pending=count, materials=len(pending)-count, dirty=bool(meta.get("dirty")))

    def start(self, session, auto=False):
        with self.bridge._lock:
            if self.state["running"] or self.closed:
                return self.status()
            self.state = dict(running=True, completed=0, total=0, error="", session=session)
            Thread(target=self.worker, args=(session, auto), daemon=True).start()
            return self.status()

    def worker(self, session, auto):
        try:
            with self.bridge._files.internal("archive.lock").open("a+b") as lock:
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError:
                    self.state["error"] = "另一个窗口正在归档记忆。"
                    return
                asyncio.run(self.run(session, auto))
        except Exception as exc:
            self.state["error"] = public_error(exc)
        finally:
            self.state["running"] = False

    async def run(self, session, auto):
        bridge = self.bridge
        memory = bridge._memory
        pending = self.pending()
        if session:
            if session in bridge._active:
                raise FileError("请等本轮回复完成后再归档。")
            pending = {key: val for key, val in pending.items() if key == session}
        self.state["total"] = len(pending)
        if not pending and not memory.settings().get("dirty"):
            if not session:
                memory.set("last_check", time.time())
            return
        config = bridge._settings.config()
        for owner, revision in pending.items():
            if self.closed or auto and (bridge._active or not memory.settings().get("auto")):
                return
            if owner in bridge._active:
                self.state["error"] = "有对话正在生成，完成后请再归档。"
                continue
            try:
                await process(bridge, config, owner, revision)
                self.state["completed"] += 1
            except Exception as exc:
                self.state["error"] = public_error(exc)
        if auto and (bridge._active or not memory.settings().get("auto")):
            return
        if not self.closed and not self.state["error"]:
            await consolidate(bridge, config)
            if not session:
                with memory.db() as db:
                    if not memory.get(db, "dirty"):
                        memory.put(db, "last", timestamp())
                        memory.put(db, "last_check", time.time())


class MemoryApi:
    def memory_status(self):
        return self._archive.status()

    def archive_memory(self, session=""):
        return self._archive.start(session)

    def auto_memory(self, enabled):
        if type(enabled) is bool:
            self._memory.set("auto", enabled)
        return self.memory_status()

    def strategy_state(self):
        current, rows = strategy_rows(self._files)
        if any(row.get("evidence") for row in rows):
            valid = set(inventory(self))
            refs = {ref for row in rows for ref in row.get("evidence", [])}
            disputed = set(self._memory.stale_evidence(refs))
            for row in rows:
                row["missing"] = [ref for ref in row.get("evidence", [])
                                  if ref.removeprefix("message:").split("/")[0] not in valid
                                  and ref not in valid]
                row["review"] = bool(row["missing"] or disputed.intersection(row.get("evidence", [])))
        proposal = self._memory.settings().get("proposal")
        if proposal and proposal["base"] != current.get("id"):
            proposal = None
        return dict(current=current, versions=rows, proposal=proposal)

    def strategy_diff(self, before, after):
        old = self.open_version(before)["content"] if before else ""
        if after:
            new = self.open_version(after)["content"]
        else:
            proposal = self.strategy_state()["proposal"]
            new = proposal["content"] if proposal else ""
        return changes(old, new)

    def decide_strategy(self, operation, base, target):
        try:
            with self._lock:
                if operation == "restore":
                    plan, info = restoration(self._files, target, base)
                    publish(self._files, plan, info)
                    self._memory.set("rollback", True)
                else:
                    draft = self.strategy_state()["proposal"]
                    if not draft or draft["base"] != base or target != draft["content"]:
                        raise FileError("提案已变化，请刷新后重试。")
                    if operation == "reject":
                        self._memory.set("rejected", fingerprint(target))
                    elif operation == "accept":
                        publish(self._files, publication(self._files, base, target),
                                dict(origin="采纳建议", reason=draft["reason"], evidence=draft["evidence"]))
                    else:
                        raise FileError("未知操作。")
                self._memory.set("proposal", None)
                return {"ok": True}
        except Exception as exc:
            return {"error": public_error(exc)}
