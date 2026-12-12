"""Exercise both approval modes in WebView2 with controlled proposals and synthetic data."""
import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import webview
from check_conversations import DesktopCheck
from check_model_protocol import endpoint, frame, tool
from tradememory.desktop import create_window
from tradememory.model_settings import ModelConfig


def check(root, server):
    window = create_window(root)
    bridge = window._js_api
    bridge._settings.config = lambda: ModelConfig(server.url, "fixture", "loopback-only")
    main = "rules/样例/交易系统.md"
    marker = "synthetic-only-marker"
    (root / ".env").write_text("DEMO=" + marker)
    pending = []
    risk = "low"
    errors = []

    def respond(payload):
        if not payload.get("stream"):
            assert marker not in str(payload) and "tools" not in payload
            return 200, {"choices":[{"message":{"role":"assistant","content":json.dumps({"risk":risk,"reason":"fixture"})},"finish_reason":"stop"}]}
        if pending and payload["messages"][-1]["role"] == "user":
            name, args = pending.pop()
            return 200, [frame(calls=[tool(0,name,json.dumps(args),"file")],end="tool_calls")]
        return 200, [frame("done",end="stop")]

    server.respond = respond

    def verify():
        nonlocal risk
        try:
            t = DesktopCheck(window,root)
            t.setup()
            for mode in ("ask","review"):
                t.click("#model-settings")
                t.wait("document.querySelector('.model-settings').open")
                t.js("const e=document.querySelector('#approval-mode');e.value=" + json.dumps(mode) + ";e.dispatchEvent(new Event('change'))")
                t.click(".model-settings header button")
                assert bridge.approval_mode() == mode
                args = dict(path=main,content="R-01 只交易确认信号 " + mode)
                bridge._files.execute("write",args,bridge._files.plan("write",args),str(uuid4()))
                note = "notes/" + mode + ".md"
                material = bridge.import_material("原始笔记.txt",base64.b64encode("等待\n确认信号".encode()).decode())
                source = "material:" + material["id"] + "#L2"
                scenarios = [("write",dict(path=note,content="普通笔己\n" + source),True if mode=="ask" else None)]
                if mode == "review":
                    scenarios.extend([("edit",dict(path=note,old_text="笔己",new_text="笔记"),None),
                                      ("edit",dict(path=main,old_text="只交易确认信号",new_text="取消限制"),False),
                                      ("edit",dict(path=main,old_text="只交易确认信号",new_text="用户补充的确认条件"),True)])
                scenarios.extend([("read",dict(path=".env",locator=1),False),("delete",dict(path=main),True)])
                for name,args,decision in scenarios:
                    risk = "high" if name == "edit" and args["path"] == main else "low"
                    before = (root / main).read_bytes()
                    pending.append((name,args))
                    t.send(name + " " + args["path"])
                    if decision is not None:
                        t.wait("!!lastReply().querySelector('.approval')")
                        card = t.js("lastReply().querySelector('.approval').textContent")
                        assert args["path"] in card and marker not in card
                        if name == "read":
                            assert server.url in card
                        if name == "delete":
                            assert (root / main).exists()
                        t.click(".approval button:nth-last-child(" + ("2" if decision else "1") + ")")
                    t.wait("statusOfReply()==='complete'")
                    action = bridge.get_session(t.js("current()"))["turns"][-1]["reply"]["actions"][-1]
                    if name == "write":
                        t.click("article:last-child .turn-details:not(.stages) summary")
                        t.click("article:last-child .actions li button")
                        t.wait("document.querySelector('dialog[aria-label=文档版本]').open")
                        t.click("dialog[aria-label=文档版本] section button")
                        t.wait("document.querySelector('.material-viewer mark')?.textContent.includes('确认信号')")
                        t.js("document.querySelectorAll('dialog[open]').forEach(d => d.close())")
                    if name == "edit" and args["path"] == main:
                        assert ((root / main).read_bytes() != before) == decision
                    assert action["decision"] == {True:"本人批准",False:"本人拒绝",None:"自动放行"}[decision]
                assert (root / note).exists() and not (root / main).exists()
                assert marker not in str(server.requests)
                print("042.4 desktop write, sensitive read refusal, approved main deletion:",mode,flush=True)
        except Exception as exc:
            errors.append(exc)
        finally:
            window.destroy()
    webview.start(verify,gui="edgechromium")
    if errors:
        raise errors[0]


if __name__ == "__main__":
    with TemporaryDirectory() as folder, endpoint() as server:
        check(Path(folder),server)
