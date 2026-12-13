"""Use the configured real endpoint and a disposable workspace. No user chats are opened."""
import base64
import json
import secrets
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from support.desktop import LiveCheck, run_window
from support.live import active_config
from tradememory.desktop import create_window
from tradememory.models.client import marker_image
from tradememory.models.settings import ModelSettings


class ModelCheck(LiveCheck):
    def answer(self, text, expected):
        self.send(text)
        self.wait("statusOfReply() === 'complete'")
        assert expected in self.js("lastReply().querySelector('.reply-text').textContent")

    def settings(self):
        self.click("#model-settings")
        self.wait("document.querySelector('.model-settings').open")

    def close_settings(self):
        self.click(".model-settings header button")

    def first(self, marker):
        self.settings()
        self.click(".model-settings form button")
        self.wait("document.querySelector('.model-settings [role=status]').textContent === '已保存'")
        self.click("[data-tab=diagnostics]")
        for kind in ("text", "image", "tools"):
            self.click(f'[data-probe="{kind}"]')
            self.wait(f"""document.querySelector('[data-result="{kind}"]').textContent.trim() === '验证通过'""")
        self.close_settings()
        self.answer(f"本会话的项目代号为 {marker}，只回复这个代号。", marker)
        self.answer("刚才的项目代号是什么？只回复代号。", marker)
        print("Settings saved; live text, image, tool probes and two-turn chat passed", flush=True)

    def second(self, marker):
        self.answer("重启前我告诉你的项目代号是什么？只回复代号。", marker)
        image_marker = str(secrets.randbelow(900000) + 100000)
        path = self.root / "probe.png"
        path.write_bytes(base64.b64decode(marker_image(image_marker).split(",")[1]))
        self.pick(path)
        self.count(1)
        self.answer("只回复图片上的数字。", image_marker)
        self.answer("请调用 discover_tools 工具，group 传 sources，只回复返回的今天日期。", "")
        self.wait("lastReply().querySelector('.actions')?.textContent.includes('discover_tools')")
        rows = self.read(self.js("current()"))
        tool = next(a for a in rows[-1]["actions"] if a["name"] == "discover_tools")
        assert tool["status"] == "complete" and tool["result"] == "sources"
        self.send("从1开始逐行列出500个正整数，每个数字独占一行。")
        self.wait("statusOfReply()==='running' && lastReply().querySelector('.reply-text')?.textContent.length > 0")
        self.click(".stop")
        self.wait("statusOfReply()==='stopped'")
        settings = ModelSettings(self.root)
        original = settings.config()
        self.settings()
        self.js("""
            const input=document.querySelector('#model-key');
            input.value='invalid-live-probe';
            input.dispatchEvent(new Event('input',{bubbles:true}));
        """)
        self.click(".model-settings form button")
        self.wait("document.querySelector('.model-settings [role=status]').textContent === '已保存'")
        self.click("[data-tab=diagnostics]")
        self.click('[data-probe="text"]')
        self.wait("document.querySelector('[data-result=text]').textContent.includes('401')")
        self.close_settings()
        self.send("只回复 OK")
        self.wait("statusOfReply()==='failed' && lastReply().textContent.includes('401')")
        self.fill("下一条草稿")
        cfg = settings.config()
        assert cfg.key == "invalid-live-probe"
        settings.save(original.base_url, original.model, original.key)
        self.click(".retry")
        self.wait("statusOfReply()==='complete' && d().value === '下一条草稿'")
        print("Restart context, original image, live tool action, cancellation, 401 and original-turn retry passed", flush=True)


def launch(root, phase, marker):
    window = create_window(root)

    def verify():
        test = ModelCheck(window, root)
        test.setup()
        if phase == "first":
            test.first(marker)
        elif phase == "second":
            test.second(marker)
        else:
            test.wait("document.querySelectorAll('.reply[data-status=stopped]').length === 1 && statusOfReply()==='complete'")
            rows = test.read(test.js("current()"))
            assert len([r for r in rows if r.get("text") == "只回复 OK"]) == 1
            assert "invalid-live-probe" not in json.dumps(rows)
            print("Final states and retry identity survived restart", flush=True)

    run_window(window, verify)


if __name__ == "__main__":
    if len(sys.argv) == 4:
        launch(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
    else:
        source = active_config()
        if not (source.base_url and source.model and source.key):
            raise SystemExit("请先在默认工作区的模型设置中保存端点、模型名和 API Key。")
        with TemporaryDirectory() as directory:
            settings = ModelSettings(Path(directory))
            account = settings.account(source.base_url)
            marker = "TM" + secrets.token_hex(3)
            try:
                settings.save(source.base_url, source.model, source.key)
                for phase in ("first", "second", "verify"):
                    subprocess.run([sys.executable, __file__, directory, phase, marker], check=True, timeout=300)
            finally:
                if settings.vault.get_password(account, "api-key"):
                    settings.vault.delete_password(account, "api-key")
