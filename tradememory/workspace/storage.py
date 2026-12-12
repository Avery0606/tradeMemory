import hashlib
import json
from contextlib import contextmanager
from tempfile import NamedTemporaryFile
import os
from pathlib import Path


def default_data_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    return (Path(local) if local else Path.home() / "AppData" / "Local") / "TradeMemory"


def initialize_data_dir(root: Path) -> Path:
    root = root.expanduser().resolve()
    for name in ("materials", "sessions", "rules"):
        (root / name).mkdir(parents=True, exist_ok=True)
    return root


@contextmanager
def replacement(path, **options):
    """Publish a complete file by replacing it on the same volume after close."""
    file = NamedTemporaryFile(dir=path.parent, delete=False, **options)
    tmp = Path(file.name)
    try:
        with file:
            yield file
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with replacement(path) as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())


def put_json(path, value):
    atomic(path, json.dumps(value, ensure_ascii=False).encode())


def digest(value):
    return hashlib.sha256(value).hexdigest()
