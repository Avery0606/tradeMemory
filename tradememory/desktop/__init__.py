from pathlib import Path

from threading import Thread

import webview

from ..workspace.sessions import SessionStore
from ..workspace.storage import default_data_dir, initialize_data_dir
from .bridge import DesktopBridge
from .conversations import SampleConversations


def create_window(data_dir: Path | None = None, *, sample=False) -> webview.Window:
    entry = Path(__file__).resolve().parents[2] / "web" / "dist" / "index.html"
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
        Thread(target=bridge._archive.schedule, daemon=True).start()
        window.events.closed += bridge._shutdown
    return window


def run_desktop(data_dir: Path) -> None:
    create_window(data_dir)
    webview.start(gui="edgechromium")
