"""Destructive cases run only on synthetic data in disposable workspaces."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from uuid import uuid4

import webview

from check_conversations import DesktopCheck
from check_model_protocol import endpoint, frame, tool, wait
from tradememory.desktop import DesktopBridge, create_window
from tradememory.model_client import marker_image
from tradememory.model_settings import ModelConfig
from tradememory.sessions import SessionStore
from tradememory.storage import initialize_data_dir


def complete(text="ok"):
    return 200, [frame(text, end="stop"), {"choices": [], "usage": {
        "prompt_tokens": 400, "completion_tokens": 2, "total_tokens": 402}}]


def check(root, server):
    store = SessionStore(initialize_data_dir(root) / "sessions")
    bridge = DesktopBridge(store)
    limit = None
    bridge._settings.config = lambda: ModelConfig(server.url, "fixture", "fake", limit=limit)
    a, b = [bridge.create_session()["id"] for _ in range(2)]
    image = bridge.import_material("test.png", marker_image("1234").split(",")[1])
    server.respond = lambda _: complete()

    def finish(session, turn):
        wait(lambda: bridge.reply_state(session, turn)["status"] != "running")
        return bridge.reply_state(session, turn)

    def send(session, text, files=None):
        msg = bridge.send(session, text, False, files)["user"]
        return finish(session, msg["turn"])

    first = send(a, "同名", [image["id"]])
    send(b, "同名", [image["id"]])
    old = bridge.deletion_preview(a)
    assert old["title"] == bridge.deletion_preview(b)["title"]
    assert len(DesktopBridge(store).list_sessions()) == 2
    ref = f"message:{a}/{first['turn']}"
    material = "material:" + image["id"]
    rules = "R-01 验收规则全文\n" + ref + "\n" + material
    args = {"path": "rules/demo/交易系统.md", "content": rules}
    files = bridge._files
    version = files.execute("write", args, files.plan("write", args), str(uuid4()))["version"]
    assert "error" in bridge.delete_session(a, old["revision"])
    server.respond = lambda _: (200, [frame(calls=[tool(0, "write", json.dumps({
        "path": "notes/pending.md", "content": "pending"}), "one")], end="tool_calls")])
    turn = bridge.send(a, "unreferenced", False)["user"]["turn"]
    wait(lambda: bridge.reply_state(a, turn).get("approval"))
    card = bridge.reply_state(a, turn)["approval"]
    preview = bridge.deletion_preview(a)
    assert preview["running"] and preview["waiting"] and preview["references"] == preview["cited"] == 1
    assert preview["documents"] == [args["path"]]
    for _ in range(2):
        assert bridge.delete_session(a, preview["revision"])["deleted"]
    wait(lambda: not bridge._workers)
    assert "error" in bridge.decide_file(a, turn, card["attempt"], card["id"], True)
    assert not (root / "notes/pending.md").exists()
    assert not store.path(a).exists() and not list(files.internal(f"runs/{a}").rglob("*.json"))
    restart = DesktopBridge(store)
    assert [s["id"] for s in restart.list_sessions()] == [b]
    assert restart.open_source(ref)["evidence"] == "同名"
    assert restart.open_source(material)["material"]["id"] == image["id"]
    assert restart.open_version(version["id"])["content"] == rules
    assert turn not in files.internal(f"evidence/{a}.json").read_text(encoding="utf-8")
    print("066–068 preview, stale confirmation, revoked approval, shared image and archived evidence passed")

    server.respond = lambda _: complete("历史回答" * 1000)
    long_turn = send(b, "旧输入" * 1300)
    limit = 5200
    def paired(payload):
        if payload["messages"][-1]["role"] == "tool":
            return complete()
        return 200, [frame(calls=[tool(0, "get_test_token", "{}", "pair")], end="tool_calls")]
    server.respond = paired
    reply = send(b, "当前输入", [image["id"]])
    assert reply["status"] == "complete", reply.get("error")
    assert reply["context"]["prompt"] == 400 and reply["context"]["tools"] > 0
    request = server.requests[-1][2]["messages"]
    assert rules in request[0]["content"] and "历史对话摘录" in request[1]["content"]
    assert request[-2]["tool_calls"][0]["id"] == request[-1]["tool_call_id"]
    assert request[-3]["content"][-1]["type"] == "image_url"
    run, = restart.run_records(b, reply["turn"])
    budget = run["requests"][-1]["budget"]
    assert long_turn["attempt"] in str(budget["sources"])
    assert budget["estimated"] + budget["reserve"] <= limit
    assert len(bridge.get_session(b)["turns"][1]["reply"]["text"]) == 4000
    gate = Event()
    def slow(_):
        gate.wait(5)
        return complete()
    server.respond = slow
    count = len(server.requests)
    sent = bridge.send(b, "取消", False)
    wait(lambda: len(server.requests) > count)
    stopped = bridge.stop(b, sent["user"]["turn"], sent["reply"]["attempt"])
    gate.set()
    assert stopped["status"] == "stopped" and stopped["context"]["compressed"]
    print("078–079 usage, local compression, rules, image, tool pairing and cancellation passed")
    count = len(server.requests)
    oversized = send(b, "很长" * 5000)
    assert oversized["recovery"] == "context" and len(server.requests) == count
    for status, code, reason in [(402, "payment", "balance"), (429, "insufficient_quota", "balance"),
                                 (400, "context_length_exceeded", "context")]:
        server.respond = lambda _: (status, {"error": {"code": code, "message": "test"}})
        count = len(server.requests)
        failed = send(b, "异常测试")
        assert failed["recovery"] == reason and len(server.requests) == count + 1
        server.respond = lambda _: complete()
        bridge.retry(b, failed["turn"])
        assert finish(b, failed["turn"])["status"] == "complete"
        attempts = bridge.run_records(b, failed["turn"])
        assert len(attempts) == 2
        assert attempts[0]["requests"][0]["budget"] == attempts[1]["requests"][0]["budget"]
    print("080 local overflow, 402, provider quota and context errors, explicit retry passed")


def window_check(root, server):
    window = create_window(root)
    bridge = window._js_api
    profiles = [dict(id=name, model=name, label=name, base_url=server.url, limit=limit, effort="default",
                     efforts=[], protocol="default") for name, limit in [("A", 8000), ("B", 16000)]]
    bridge._settings.path.write_text(json.dumps(dict(active="A", profiles=profiles)))
    def config():
        active = bridge._settings.profiles()["active"]
        return ModelConfig(server.url, active, "fixture", active, limit=8000 if active == "A" else 16000)
    bridge._settings.config = config
    server.respond = lambda _: (402, {"error":{"message":"payment"}})
    errors = []

    def verify():
        try:
            t = DesktopCheck(window, root)
            t.setup()
            first = t.js("current()")
            t.send("保存草稿")
            t.wait("statusOfReply()==='failed' && d().value==='保存草稿'")
            t.click(".selector")
            t.click("[data-model=B]")
            t.wait("document.querySelector('[data-model=B]').ariaPressed==='true'")
            server.respond = lambda _: complete()
            t.click(".retry")
            t.wait("statusOfReply()==='complete' && d().value===''")
            t.wait("!document.querySelector('.context-meter')")
            assert server.requests[-1][2]["model"] == "B"
            t.click(".new-chat")
            t.wait(f"current() !== '{first}'")
            second = t.js("current()")
            t.send("保存草稿")
            t.wait("statusOfReply()==='complete'")
            message = bridge.get_session(second)["turns"][0]["user"]["turn"]
            args = dict(path="notes/example.md", content=f"message:{second}/{message}")
            files = bridge._files
            files.execute("write", args, files.plan("write", args), str(uuid4()))

            def prompt():
                t.click(".thread-row.active .more")
                t.click(".thread-row.active .delete-thread")
                t.wait("document.querySelector('.delete-confirm').open")
            prompt()
            t.click(".delete-confirm .outline")
            assert t.js("current()") == second
            prompt()
            t.click(".confirm-delete")
            t.wait(f"current()==='{first}' && document.querySelectorAll('.thread').length===1")
            t.click("#model-settings")
            t.click("[data-tab=data]")
            t.wait("!!document.querySelector('.documents')")
            t.click(".documents")
            t.wait("document.querySelector('dialog[open][aria-label=文档版本] div button') !== null")
            t.click("dialog[open][aria-label=文档版本] div button")
            t.wait("document.querySelector('dialog[open][aria-label=文档版本] section button')?.textContent.includes('message:')")
            t.click("dialog[open][aria-label=文档版本] section button")
            t.wait("document.querySelector('.archive').open && document.querySelector('.archive pre').textContent==='保存草稿'")
            t.js("document.querySelectorAll('dialog[open]').forEach(d => d.close())")
            prompt()
            t.click(".confirm-delete")
            t.wait("document.querySelectorAll('.thread').length===1 && !document.querySelector('article') && !document.querySelector('.delete-confirm').open")
            assert t.js("current()") not in (first, second)
            print("Desktop draft, model switch, clean composer, cancellation and last-session replacement passed")
        except Exception as exc:
            errors.append(exc)
        finally:
            window.destroy()
    webview.start(verify, gui="edgechromium")
    if errors:
        raise errors[0]


if __name__ == "__main__":
    with TemporaryDirectory() as folder, endpoint() as server:
        check(Path(folder) / "api", server)
        window_check(Path(folder) / "desktop", server)
