"""Local session transcripts. Each JSONL begins with its sidebar summary."""

import json
import msvcrt
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from .storage import replacement


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class SessionStore:
    def __init__(self, directory: Path):
        self.directory = directory

    def path(self, session_id: str) -> Path:
        return self.directory / f"{UUID(session_id)}.jsonl"

    @contextmanager
    def transaction(self):
        # All windows using this workspace serialize JSONL reads and replacements.
        with (self.directory / ".sessions.lock").open("a+b") as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)

    def create(self) -> dict:
        summary = {"id": str(uuid4()), "title": "新对话", "updated": timestamp(), "memory_revision": ""}
        self.write([summary])
        return summary

    def summaries(self) -> list:
        items = []
        for path in self.directory.glob("*.jsonl"):
            with path.open(encoding="utf-8") as file:
                items.append(json.loads(file.readline()))
        return sorted(items, key=lambda s: s["updated"], reverse=True)

    def read(self, session_id: str) -> list:
        with self.path(session_id).open(encoding="utf-8") as file:
            return [json.loads(line) for line in file]

    def write(self, records: list) -> None:
        path = self.path(records[0]["id"])
        with replacement(path, mode="w", encoding="utf-8") as file:
            for record in records:
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
