"""Exercise the built Vue UI in the same Windows WebView2 host as the app."""

import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import webview

from support.desktop import run_window
from tradememory.desktop import create_window


def verify(window: webview.Window) -> None:
    def wait_for(expression: str) -> None:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if window.evaluate_js(expression):
                return
            time.sleep(0.1)
        raise AssertionError(expression)

    def visible(selector: str) -> str:
        return f"document.querySelector('{selector}')?.getClientRects().length > 0"

    def click(selector: str) -> None:
        window.evaluate_js(f"document.querySelector('{selector}').click()")

    wait_for("!!window.pywebview?.api?.echo && !!document.querySelector('#draft')")
    wait_for("innerWidth >= 1200")
    wait_for(visible("#navigation"))
    wait_for("!document.querySelector('#inspector')")

    click("#agent-hub")
    wait_for(visible("[data-region=model]"))
    click("[data-region=model]")
    click("[data-tab=diagnostics]")
    wait_for(visible("#probe-input"))
    for value in ("TradeMemory-001", "第二次回传 42"):
        window.evaluate_js(f"""
            const input = document.querySelector('#probe-input');
            input.value = {json.dumps(value)};
            input.dispatchEvent(new Event('input', {{bubbles: true}}));
        """)
        click("#probe-submit")
        wait_for(f"document.querySelector('#probe-result')?.textContent === {json.dumps(value)}")

    click(".hub-close")
    window.evaluate_js("""
        const paragraph = document.createElement('p');
        paragraph.textContent = '交易复盘记录。'.repeat(8000);
        document.querySelector('#stream').append(paragraph);
    """)
    wait_for("document.querySelector('#stream').scrollHeight > innerHeight")
    window.evaluate_js("document.querySelector('#stream').scrollTop = 500")
    wait_for("document.querySelector('#stream').scrollTop > 0")
    wait_for("document.querySelector('#composer').getBoundingClientRect().bottom <= innerHeight")

    window.resize(1100, 900)
    wait_for("innerWidth >= 800 && innerWidth < 1200")
    wait_for(visible("#navigation"))
    wait_for(f"!({visible('#inspector')})")
    window.resize(760, 900)
    wait_for("innerWidth < 800")
    wait_for(f"!({visible('#navigation')})")
    click("#nav-toggle")
    wait_for(visible("#navigation"))
    click("#close-navigation")
    wait_for(f"!({visible('#navigation')})")
    wait_for(visible("#composer"))


def main(directory: Path) -> None:
    window = create_window(directory, sample=True)
    run_window(window, lambda: verify(window))
    print("Desktop build, bridge, scroll and responsive controls passed.")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        main(Path(directory))
