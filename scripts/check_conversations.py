"""Verify tasks 008–021 across three launches of the Windows desktop app."""

import json
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import webview

from tradememory.desktop import create_window


class DesktopCheck:
    def __init__(self, window, root):
        self.window = window
        self.root = root
        self.js = window.evaluate_js

    def wait(self, expression):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if self.js(expression):
                return
            time.sleep(0.05)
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

    def create_sessions(self):
        self.js("document.querySelector('.new-chat').click(); document.querySelector('.new-chat').click()")
        self.wait("document.querySelectorAll('.thread').length === 3")
        a, b = self.js("[...document.querySelectorAll('.thread')].slice(0,2).map(el=>el.dataset.session)")
        assert a != b
        self.select(a)
        self.select(b)
        (self.root / "ids.json").write_text(json.dumps([a, b]))
        print("008 distinct sessions selectable after double click")

    def edit_messages(self, a, b):
        self.wait("document.querySelectorAll('.thread').length === 3")
        self.select(b)
        self.select(a)
        print("009 both IDs survived a desktop restart")
        self.wait("document.activeElement === d()")
        for character in "中文":
            self.cdp("Input.insertText", text=character)
        self.key("ArrowLeft", 37)
        # Exercise the paste event and its native insertion without touching the user's clipboard.
        paste = self.js("""
            const data = new DataTransfer();
            data.setData('text/plain', '交易观察');
            const event = new ClipboardEvent('paste', {clipboardData:data, bubbles:true, cancelable:true});
            d().dispatchEvent(event) ? event.clipboardData.getData('text/plain') : null
        """)
        assert paste == "交易观察"
        self.cdp("Input.insertText", text=paste)
        self.wait("d().value === '中交易观察文' && d().selectionStart === 5")
        self.key("Backspace", 8)
        self.wait("d().value === '中交易观文' && d().selectionStart === 4")
        print("010 Chinese typing, paste event, native insertion, deletion and caret")

        self.fill("")
        self.cdp("Input.imeSetComposition", text="复盘", selectionStart=2, selectionEnd=2)
        self.key("Enter", 13)
        self.cdp("Input.insertText", text="复盘")
        self.wait("d().value === '复盘' && !document.querySelector('article')")
        self.key("Enter", 13, modifiers=8, text="\r")
        self.wait(r"d().value === '复盘\n'")
        self.cdp("Input.insertText", text="A")
        self.key("Enter", 13, text="\r")
        self.wait("document.querySelectorAll('article').length === 1 && d().value === ''")
        print("011 composition confirmation, Shift+Enter and single Enter send")
        self.wait("statusOfReply() === 'complete'")
        self.fill("   ")
        self.wait("document.querySelector('.send').disabled")
        self.key("Enter", 13, text="\r")
        rows = [r for r in self.read(a) if r.get("role") == "user"]
        assert len(rows) == 1 and rows[0]["text"] == "复盘\nA"
        print("012 JSONL contains exactly one user message; whitespace rejected")
        self.select(b)
        self.send("B 的观察")
        self.wait("statusOfReply() === 'complete'")

    def exercise_turns(self, a, b):
        self.select(a)
        self.wait(r"document.querySelector('.user-message').textContent === '复盘\nA'")
        self.select(b)
        self.wait("document.querySelector('.user-message').textContent === 'B 的观察'")
        print("013 each session restored its own messages after restart")
        self.select(a)
        self.send("第二条观察")
        self.wait(f"document.querySelector('.thread').dataset.session === {json.dumps(a)} && document.querySelector('h1').textContent === '复盘 A'")
        print("014 title retained and active conversation moved first")
        self.fill("A 草稿")
        self.select(b)
        self.fill("B 草稿")
        self.select(a)
        self.wait("d().value === 'A 草稿'")
        self.select(b)
        self.wait("d().value === 'B 草稿'")
        print("015 independent drafts")

        self.send("长消息。\n" * 90)
        self.js("document.querySelector('#stream').scrollTop = 90")
        self.wait("document.querySelector('#stream').scrollTop === 90")
        self.select(a)
        self.select(b)
        self.wait("document.querySelector('#stream').scrollTop === 90")
        self.wait("statusOfReply() === 'complete'")
        self.wait("document.querySelector('#stream').scrollTop === 90")
        print("016 reading position retained across switching and completion")

        self.select(a)
        self.send("三段文字")
        self.js("window.sameBubble = lastReply()")
        fragments = ["已收到你的交易观察。", "消息已保存到本地会话。", "你可以接着补充当时的想法。"]
        for i in range(1, 4):
            expected = json.dumps("".join(fragments[:i]))
            self.wait(f"lastReply() === sameBubble && lastReply().querySelector('.reply-text').textContent.trimEnd() === {expected}")
        turn = self.js("lastReply().parentElement.dataset.turn")
        saved = [r for r in self.read(a) if r.get("role") == "assistant" and r["turn"] == turn]
        assert len(saved) == 1 and saved[0]["text"] == "".join(fragments)
        print("017 three ordered fragments, one bubble and one stored answer")

        self.send("后台回复 A")
        self.wait("document.querySelector('article:last-child .actions')?.textContent.includes('进行中')")
        background_turn = self.js("lastReply().parentElement.dataset.turn")
        self.select(b)
        deadline = time.monotonic() + 8
        while not any(r.get("turn") == background_turn and r.get("status") == "complete" for r in self.read(a)):
            if time.monotonic() >= deadline:
                raise AssertionError("A did not finish in the background")
            time.sleep(0.1)
        self.wait("!document.querySelector('#stream').textContent.includes('后台回复 A')")
        self.select(a)
        self.wait("statusOfReply() === 'complete'")
        self.select(b)
        self.wait("document.querySelectorAll('article').length === 2")
        self.select(a)
        print("018 late completion belongs to originating session")
        self.click("article:first-child .turn-details summary")
        self.wait("document.querySelector('.actions').textContent.includes('复盘 A')")
        self.click("article:last-child .turn-details summary")
        self.wait("document.querySelector('article:last-child .actions').textContent.includes('后台回复 A') && document.querySelector('.actions').textContent.includes('已完成')")
        print("019 independently selectable per-turn actions and results")

        self.send("停止测试")
        self.wait("lastReply().textContent.includes('消息已保存到本地会话。')")
        self.click(".stop")
        self.wait("statusOfReply() === 'stopped'")
        time.sleep(0.9)
        turn = self.js("lastReply().parentElement.dataset.turn")
        stopped = [r for r in self.read(a) if r.get("role") == "assistant" and r["turn"] == turn]
        assert len(stopped) == 1 and stopped[0]["text"] == "".join(fragments[:2])
        self.wait("!lastReply().textContent.includes('你可以接着')")
        print("020 cancellation retains partial reply and rejects late fragment")

        self.js("document.querySelector('#diagnostics').open = true")
        self.click(".simulate input")
        self.send("失败重试")
        self.fill("下一条草稿")
        self.wait("statusOfReply() === 'failed'")
        turn = self.js("lastReply().parentElement.dataset.turn")
        self.click(".retry")
        self.wait("statusOfReply() === 'complete' && d().value === '下一条草稿'")
        rows = [r for r in self.read(a) if r.get("turn") == turn]
        assert [r["role"] for r in rows] == ["user", "assistant"] and rows[1]["status"] == "complete"
        print("021 retry reuses user turn, preserves draft and saves one final reply")


def launch(root, phase):
    window = create_window(root, sample=True)
    failures = []
    finished = []

    def check():
        try:
            test = DesktopCheck(window, root)
            test.setup()
            if phase == "create":
                test.create_sessions()
            else:
                ids = json.loads((root / "ids.json").read_text())
                if phase == "edit":
                    test.edit_messages(*ids)
                else:
                    test.exercise_turns(*ids)
            finished.append(True)
        except Exception as error:
            failures.append(error)
        finally:
            window.destroy()

    webview.start(check, gui="edgechromium")
    if failures:
        raise failures[0]
    assert finished, "Window closed before checks finished"


if __name__ == "__main__":
    if len(sys.argv) == 3:
        launch(Path(sys.argv[1]), sys.argv[2])
    else:
        with TemporaryDirectory() as directory:
            for phase in ("create", "edit", "turns"):
                subprocess.run([sys.executable, __file__, directory, phase], check=True, timeout=100)
