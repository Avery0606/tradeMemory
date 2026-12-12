"""Resolve a per-user workspace and relocate it before desktop writers start."""
import hashlib
import json
import msvcrt
import os
import shutil
import stat
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .storage import default_data_dir, initialize_data_dir, put_json


def _check_entry(path):
    info = path.lstat()
    if (info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode) and info.st_nlink == 1)):
        raise OSError("工作区含链接或特殊文件，无法安全迁移。")


def _inventory(root):
    entries = []
    for path in root.iterdir():
        _check_entry(path)
        entries.append(path)
        if path.is_dir():
            entries.extend(_inventory(path))
    return entries


def _hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def _validate(source, target):
    _check_entry(source)
    _check_entry(target)
    if (not target.is_absolute() or target.resolve(strict=True) != target
            or target.drive.startswith("\\") or target == target.parent
            or source.is_relative_to(target) or target.is_relative_to(source)):
        raise OSError("请选择工作区以外的本地空文件夹。")
    if any(target.iterdir()):
        raise OSError("目标文件夹已有内容，请新建一个空文件夹。")


class Location:
    def __init__(self):
        self.original = default_data_dir().resolve()
        self.config = self.original.with_name("TradeMemory.location.json")
        self.root = self.original
        self.pending = None
        self.notice = ""

    def _read(self):
        try:
            state = json.loads(self.config.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except ValueError as exc:
            raise OSError("存储位置配置损坏。") from exc
        if not isinstance(state, dict) or not isinstance(state.get("root"), str):
            raise OSError("存储位置配置损坏。")
        self.root = Path(state["root"])
        if self.root != self.original:
            if (not self.root.is_absolute() or self.root.resolve(strict=True) != self.root
                    or not (self.root / "sessions").is_dir()
                    or (self.root / ".workspace-id").read_text() != state["identity"]):
                raise OSError("原数据盘不可用，请检查工作区位置。")
        self.pending = Path(state["pending"]) if state.get("pending") else None

    def schedule(self, target):
        if target:
            _validate(self.root, target)
        identity = "" if self.root == self.original else (self.root / ".workspace-id").read_text()
        put_json(self.config, dict(root=str(self.root), identity=identity,
                                   pending=str(target) if target else None))
        self.pending = target

    def _move(self):
        source, target = self.root, self.pending
        _validate(source, target)
        if not (source / "sessions").is_dir():
            raise OSError("源工作区不完整。")
        entries = _inventory(source)
        created = []
        checksums = {}
        try:
            for path in entries:
                dest = target / path.relative_to(source)
                if path.is_dir():
                    dest.mkdir()
                    created.append(dest)
                else:
                    with path.open("rb") as reader, dest.open("xb") as writer:
                        created.append(dest)
                        shutil.copyfileobj(reader, writer)
                        writer.flush()
                        os.fsync(writer.fileno())
                    checksums[path] = _hash(dest)
            if (set(created) != set(_inventory(target))
                    or set(entries) != set(_inventory(source)) or any(
                        _hash(path) != value for path, value in checksums.items())):
                raise OSError("迁移校验失败，请关闭其他写入程序。")
            marker = target / ".workspace-id"
            if not marker.exists():
                with marker.open("x") as handle:
                    created.append(marker)
                    handle.write(uuid4().hex)
            identity = marker.read_text(encoding="ascii")
            put_json(self.config, dict(root=str(target), identity=identity))
        except Exception:
            for path in reversed(created):
                try:
                    path.rmdir() if path.is_dir() else path.unlink()
                except OSError:
                    pass
            raise
        self.root, self.pending = target, None
        self.notice = "数据已迁移并校验。"
        for path in reversed(entries):
            try:
                if path in checksums:
                    _check_entry(path)
                    dest = target / path.relative_to(source)
                    _check_entry(dest)
                    if _hash(path) != checksums[path] or _hash(dest) != checksums[path]:
                        raise OSError
                    path.unlink()
                else:
                    path.rmdir()
            except OSError:
                self.notice = f"迁移已完成，旧位置仍有部分文件，请检查 {source}。"

    @contextmanager
    def open(self):
        # Byte zero serializes startup. Each live desktop holds one additional byte.
        self.config.parent.mkdir(parents=True, exist_ok=True)
        with self.config.with_suffix(".lock").open("a+b") as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            self._read()
            if self.pending:
                lock.seek(1)
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 128)
                except OSError:
                    self.notice = "请关闭所有窗口再启动，以完成迁移。"
                else:
                    try:
                        self._move()
                    except OSError as exc:
                        self.notice = f"迁移未完成，仍使用原位置。{exc}"
                        self.schedule(None)
                    finally:
                        lock.seek(1)
                        msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 128)
            for slot in range(1, 129):
                lock.seek(slot)
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    continue
            else:
                raise OSError("打开的工作区窗口过多。")
            root = initialize_data_dir(self.root)
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            yield root
