from pathlib import Path

import webview
from dotenv import dotenv_values
from .conversations import Conversations
from .sessions import SessionStore
from .storage import default_data_dir, initialize_data_dir


class DesktopBridge(Conversations):
    def __init__(self, store: SessionStore):
        super().__init__(store)
        env_file = Path(__file__).resolve().parents[1] / ".env"
        values = dotenv_values(env_file, interpolate=False, encoding="utf-8-sig")
        self._model_config = {
            key: values.get(key) or ""
            for key in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL")
        }

    def echo(self, value: str) -> str:
        return value


def create_window(data_dir: Path | None = None) -> webview.Window:
    entry = Path(__file__).resolve().parents[1] / "web" / "dist" / "index.html"
    if not entry.is_file():
        raise FileNotFoundError("Frontend build missing. Run npm --prefix web run build first.")
    return webview.create_window(
        "TradeMemory",
        str(entry),
        js_api=DesktopBridge(SessionStore(initialize_data_dir(data_dir or default_data_dir()) / "sessions")),
        width=1440,
        height=900,
        min_size=(560, 420),
    )


def run_desktop(data_dir: Path) -> None:
    create_window(data_dir)
    webview.start(gui="edgechromium")
