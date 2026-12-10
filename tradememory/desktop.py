from pathlib import Path

import webview


class DesktopBridge:
    def echo(self, value: str) -> str:
        return value


def create_window() -> webview.Window:
    entry = Path(__file__).resolve().parents[1] / "web" / "dist" / "index.html"
    if not entry.is_file():
        raise FileNotFoundError("Frontend build missing. Run npm --prefix web run build first.")
    return webview.create_window(
        "TradeMemory",
        str(entry),
        js_api=DesktopBridge(),
        width=1440,
        height=900,
        min_size=(560, 420),
    )


def run_desktop() -> None:
    create_window()
    webview.start(gui="edgechromium")
