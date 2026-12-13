"""Run WebView2 checks on the callback thread and propagate failures to the CLI."""
import json
import time
from concurrent.futures import Future

import webview


def run_window(window, verify):
    result = Future()

    def check():
        try:
            result.set_result(verify())
        except BaseException as exc:
            result.set_exception(exc)
        finally:
            if hasattr(window._js_api, "_shell"):
                window._js_api._shell.exiting = True
            window.destroy()

    webview.start(check, gui="edgechromium")
    if not result.done():
        raise RuntimeError("Window closed before checks finished")
    result.result()


class DesktopCheck:
    timeout = 8
    interval = .05

    def __init__(self, window, root):
        self.window = window
        self.root = root
        self.js = window.evaluate_js

    def wait(self, expression):
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            if self.js(expression):
                return
            time.sleep(self.interval)
        raise AssertionError(expression)

    def click(self, selector):
        self.js(f"document.querySelector({json.dumps(selector)}).click()")

    def read(self, session):
        path = self.root / "sessions" / f"{session}.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def select(self, session):
        self.click(f'[data-session="{session}"]')
        self.wait(f"current() === {json.dumps(session)}")

    def cdp(self, method, **params):
        from System import Action
        results = []

        def call():
            core = self.window.native.webview.CoreWebView2
            results.append(core.CallDevToolsProtocolMethodAsync(method, json.dumps(params)))
        self.window.native.Invoke(Action(call))
        return json.loads(results[0].GetAwaiter().GetResult())

    def key(self, key, code, modifiers=0, text=""):
        kind = "keyDown" if text else "rawKeyDown"
        params = dict(key=key, windowsVirtualKeyCode=code, modifiers=modifiers)
        self.cdp("Input.dispatchKeyEvent", type=kind, text=text, **params)
        self.cdp("Input.dispatchKeyEvent", type="keyUp", **params)

    def fill(self, value):
        self.js(f"""
            d().value = {json.dumps(value)};
            d().dispatchEvent(new Event('input', {{bubbles:true}}));
        """)

    def send(self, value):
        count = self.js("document.querySelectorAll('article').length")
        self.fill(value)
        self.click(".send")
        self.wait(f"document.querySelectorAll('article').length === {count + 1}")

    def setup(self):
        self.wait("!!document.querySelector('.thread[aria-current]') && !document.querySelector('.new-chat').disabled")
        self.js("""
            window.d = () => document.querySelector('#draft');
            window.current = () => document.querySelector('.thread[aria-current]').dataset.session;
            window.lastReply = () => [...document.querySelectorAll('.reply')].at(-1);
            window.statusOfReply = () => lastReply()?.dataset.status;
        """)

    def pick(self, *paths):
        root = self.cdp("DOM.getDocument")["root"]["nodeId"]
        node = self.cdp("DOM.querySelector", nodeId=root, selector="input[type=file]")["nodeId"]
        self.cdp("DOM.setFileInputFiles", nodeId=node, files=[str(p) for p in paths])

    def count(self, n):
        self.wait(f"document.querySelectorAll('.draft-files .material-card').length === {n}")


class LiveCheck(DesktopCheck):
    timeout = 55
    interval = .1
