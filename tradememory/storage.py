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
