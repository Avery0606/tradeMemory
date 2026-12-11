"""Exercise chapter five through WebView2 with the saved model and disposable data."""
import base64
import json
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import webview
from check_live_model import LiveCheck
from tradememory.desktop import create_window
from tradememory.model_client import marker_image
from tradememory.model_settings import ModelSettings
from tradememory.storage import default_data_dir


def run(root, phase):
    config = ModelSettings(default_data_dir()).config()
    assert config.base_url and config.key and config.model, "请先保存桌面模型配置"
    main = root / "rules/样例/交易系统.md"
    marker = (root / "marker.txt").read_text()
    with patch.object(ModelSettings, "config", return_value=config):
        window = create_window(root)
        errors = []

        def verify():
            t = LiveCheck(window, root)

            def chat(prompt, decisions, clarification=None):
                t.send(prompt)
                seen = []
                index = 0
                started = time.monotonic()
                while time.monotonic() - started < 150:
                    reply = window._js_api.get_session(t.js("current()"))["turns"][-1]["reply"]
                    card = reply.get("approval")
                    if card and card["id"] not in seen:
                        if (card["tool"] == "read" and card["path"] != ".env" and
                                index < len(decisions) and decisions[index][0] != "read" and
                                (card["path"].startswith(("material:", "message:", "version:")) or
                                 card["path"] in ("rules/样例/交易系统.md", "reviews/样例.md"))):
                            approve = True
                        else:
                            expected, approve = decisions[index]
                            assert expected == card["tool"], (expected, card["tool"])
                            index += 1
                        seen.append(card["id"])
                        t.wait("!!lastReply().querySelector('.approval')")
                        t.click(".approval button:nth-last-child(" + ("2" if approve else "1") + ")")
                    if reply["status"] != "running":
                        assert reply["status"] == "complete", reply.get("error")
                        if index < len(decisions) and clarification:
                            t.wait("statusOfReply()==='complete'")
                            return chat(clarification, decisions[index:])
                        assert index == len(decisions), ascii((reply["text"][:600], [(a.get("path"), a["result"]) for a in reply["actions"]]))
                        t.wait("statusOfReply()==='complete'")
                        print("Verified", [a["name"] for a in reply["actions"]], flush=True)
                        return reply
                    time.sleep(.15)
                raise AssertionError("模型或审批超时")

            try:
                t.setup()
                if phase == "create":
                    chat("我想建立交易系统，请先问我一个问题。", [])
                    reply = chat("我已经有一套方法。请问我可以提供什么材料？", [])
                    assert any(word in reply["text"] for word in ("材料","案例","交易","截图","笔记"))
                    image = root / "案例.png"
                    image.write_bytes(base64.b64decode(marker_image(marker).split(",")[1]))
                    memo = root / "入场笔记.txt"
                    memo.write_text("只在两根 K 线确认后入场。", encoding="utf-8")
                    t.pick(image)
                    t.count(1)
                    t.pick(memo)
                    t.count(2)
                    chat("我先上传本次案例图和笔记，请只回复已收到。", [])
                    reply = chat("材料已齐全，我已确认要写入系统。用 read 读取 material:ID 原图一次，成功后立即用 write 建立 rules/样例/交易系统.md。"
                                 "入场要求两根 K 线确认。风控规则为连续亏损两次暂停。把原图数字写为案例代号，并引用图片和笔记。其他未知条件标为待确认，现在可以写入。",
                                 [("read", True), ("write", True)], "引用随 read 附上的实际原图和笔记，按上条已确认条件创建文档。")
                    body = main.read_text(encoding="utf-8")
                    assert marker in body and "material:" in body and "待确认" in body, ascii((marker, body))
                    chat("请用 write 在 reviews/样例.md 新建普通笔记，标题必须是 # 复盘笔己（保留错字），正文仅写等待确认。", [("write", True)])
                else:
                    t.click(".new-chat")
                    t.wait("!lastReply()")
                    reply = chat("当前系统的案例代号是什么？仅回答代号。", [])
                    assert marker in reply["text"] and not reply["actions"]
                print("Live desktop passed:", phase, flush=True)
            except Exception as exc:
                errors.append(exc)
            finally:
                window.destroy()
        webview.start(verify, gui="edgechromium")
        if errors:
            raise errors[0]


if __name__ == "__main__":
    if len(sys.argv) == 3:
        run(Path(sys.argv[1]), sys.argv[2])
    else:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "marker.txt").write_text("5824")
            for phase in ("create", "restart"):
                subprocess.run([sys.executable, __file__, folder, phase], check=True, timeout=600)
