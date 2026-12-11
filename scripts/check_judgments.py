"""Exercise 043–049 in WebView2 with disposable data. --live uses saved model settings."""
import base64
import json
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import webview
from check_live_model import LiveCheck
from check_model_protocol import endpoint
from tradememory.desktop import DesktopBridge, create_window
from tradememory.model_client import marker_image
from tradememory.model_settings import ModelConfig, ModelSettings
from tradememory.storage import default_data_dir


def run(root, server):
    window = create_window(root)
    bridge = window._js_api
    config = ModelConfig(server.url, "fixture", "local") if server else ModelSettings(default_data_dir()).config()
    assert config.key and config.base_url and config.model, "请先配置桌面模型"
    bridge._settings.config = lambda: config
    rule_path = "rules/样例/交易系统.md"
    errors = []

    def publish(name, **args):
        return bridge._files.execute(name, args, bridge._files.plan(name, args), str(uuid4()))["version"]

    v1 = publish("write", path=rule_path, content="R-01 在演示图上，只有 CLOSE 收盘价大于 100 才接受，否则拒绝。如果图上没有 CLOSE 数值则需要补图。")
    inputs = []
    for label in ("CLOSE 120", "CLOSE 80", "HIGH 150"):
        path = root / (str(len(inputs)) + ".png")
        path.write_bytes(base64.b64decode(marker_image(label).split(",")[1]))
        inputs.append(path)
    sequence = iter(("命中", "违反", "证据不足", "命中"))
    comparisons = []
    if server:
        def respond(payload):
            messages = payload["messages"]
            assert not payload.get("tools")
            if isinstance(messages[-1]["content"], list):
                status = next(sequence)
                refs = [part["text"] for part in messages[-1]["content"] if part.get("text", "").startswith("material:")]
                if status == "命中" and len(refs) == 1:
                    assert "大于 100" in messages[0]["content"]
                    publish("edit", path=rule_path, old_text="大于 100", new_text="大于 110")
                else:
                    assert "大于 110" in messages[0]["content"]
                if len(refs) == 2:
                    assert "上轮待补信息" in messages[-1]["content"][0]["text"] and "上轮核对" in messages[-1]["content"][0]["text"]
                body = dict(checks=[dict(rule="R-01", status=status, image=refs[-1], evidence="图中收盘标签或其缺失")],
                            keywords=["突破"], question="请补充收盘价。" if status == "证据不足" else "")
            else:
                comparisons.append(messages[-1]["content"])
                body = dict(similar="均按收盘价确认。", different="本次阈值不同。")
            return 200, {"choices":[{"message":{"role":"assistant","content":json.dumps(body, ensure_ascii=False)}, "finish_reason":"stop"}]}
        server.respond = respond

    def verify():
        try:
            t = LiveCheck(window, root)
            t.setup()
            sid = t.js("current()")

            def state():
                return bridge.get_session(sid)["turns"][-1]["reply"]

            def check_chart(path, text, outcome):
                t.pick(path)
                t.count(1)
                t.send(text)
                t.wait("statusOfReply() !== 'running'")
                reply = state()
                assert reply["status"] == "complete", reply.get("error")
                assert reply["assessment"]["outcome"] == outcome, reply["text"]
                assert all(c["rule"] == "R-01" for c in reply["assessment"]["checks"])
                return reply

            hit = check_chart(inputs[0], "按规则核对截图。", "接受")
            assert hit["rules_id"] == v1["id"]
            if server:
                assert bridge._files.current()["id"] != hit["rules_id"]
            rejected = check_chart(inputs[1], "按规则核对截图。", "拒绝")
            assert rejected["rules_id"] == bridge._files.current()["id"]
            partial = check_chart(inputs[2], "按规则核对截图。", "待补证")
            assert partial["assessment"]["question"]
            completed = check_chart(inputs[0], "补图了，继续。", "接受")
            assert completed["rules_id"] == partial["rules_id"] and len(completed["assessment"]["images"]) == 2
            durable = DesktopBridge(bridge._store).get_session(sid)["turns"]
            assert durable[0]["reply"]["assessment"] == hit["assessment"]
            assert durable[1]["reply"]["assessment"] == rejected["assessment"]
            if t.js("document.querySelector('#inspector-toggle').getAttribute('aria-expanded') === 'true'"):
                t.click("#inspector-toggle")
            t.click(".rule-ref")
            t.wait("document.querySelector('dialog[aria-label=文档版本] pre')?.textContent.includes('大于 100')")
            assert t.js("document.querySelector('dialog[open] mark').textContent") == "R-01"
            t.js("document.querySelector('dialog[open]').close()")
            t.click(".evidence-ref")
            t.wait("!!document.querySelector('dialog[open] img')")
            t.js("document.querySelector('dialog[open]').close()")
            print("043–046/049 accepted, violated, insufficient, supplemented, durable rule/image citations passed", flush=True)

            terms = completed["assessment"]["keywords"]
            case = publish("write", path="reviews/成交复盘.md", content="# 摘要\n本例基于收盘价确认。\n标签：" + "、".join(terms))
            publish("write", path="reviews/无关.md", content="周末整理文具")

            def approve(path):
                t.wait("!!lastReply().querySelector('.approval')")
                assert state()["approval"]["path"].startswith(path)
                t.click(".approval button:nth-last-child(2)")
                t.wait("!lastReply().querySelector('.approval') || !lastReply().querySelector('.approval').textContent.includes(" + json.dumps(path) + ")")

            t.send("以前有过类似的吗？")
            approve("reviews:")
            approve("version:")
            t.wait("statusOfReply()==='complete'")
            reply = state()
            assert [v["id"] for v in reply["cases"]] == [case["id"]]
            assert [a["name"] for a in reply["actions"]] == ["read", "read"]
            assert "相似点" in reply["text"] and "差异" in reply["text"]
            t.click(".case-ref")
            t.wait("document.querySelector('dialog[open] pre')?.textContent.includes('本例基于收盘价确认')")
            t.js("document.querySelector('dialog[open]').close()")
            publish("delete", path=case["path"])
            t.send("以前有过类似的吗？")
            approve("reviews:")
            t.wait("statusOfReply()==='complete'")
            assert "没有找到" in state()["text"]
            if server:
                assert len(comparisons) == 1
            print("047–049 ranked review, approved original, comparison, empty recall and inline citation passed", flush=True)
        except Exception as exc:
            errors.append(exc)
        finally:
            window.destroy()
    webview.start(verify, gui="edgechromium")
    if errors:
        raise errors[0]


def reopen(root):
    window = create_window(root)
    errors = []

    def verify():
        try:
            t = LiveCheck(window, root)
            t.setup()
            t.wait("document.querySelectorAll('.assessment').length === 4")
            t.click(".rule-ref")
            t.wait("document.querySelector('dialog[open] mark')?.textContent === 'R-01'")
            assert "大于 100" in t.js("document.querySelector('dialog[open] pre').textContent")
            t.js("document.querySelector('dialog[open]').close()")
            t.click(".case-ref")
            t.wait("document.querySelector('dialog[open] pre')?.textContent.includes('本例基于收盘价确认')")
            print("046/049 fresh desktop process reopened the original rule and historical review", flush=True)
        except Exception as exc:
            errors.append(exc)
        finally:
            window.destroy()
    webview.start(verify, gui="edgechromium")
    if errors:
        raise errors[0]


if __name__ == "__main__":
    if "--reopen" in sys.argv:
        reopen(Path(sys.argv[-1]))
    else:
        with TemporaryDirectory() as folder, (nullcontext(None) if "--live" in sys.argv else endpoint()) as server:
            run(Path(folder), server)
            subprocess.run([sys.executable, __file__, "--reopen", folder], check=True, timeout=90)
