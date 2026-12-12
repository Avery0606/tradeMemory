"""Deterministic protocol, history and cancellation checks using loopback only."""

import base64
import json
import logging
import subprocess
import sys
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest.mock import patch
from uuid import uuid4

from PIL import Image

from tradememory.desktop import DesktopBridge, create_window
from tradememory.model_client import TOOLS, TokenArgs
from tradememory.model_settings import ModelSettings
from tradememory.sessions import SessionStore
from tradememory.storage import initialize_data_dir


def frame(content=None, *, calls=None, end=None):
    delta = {"content": content}
    if calls:
        delta["tool_calls"] = calls
    return {"choices": [{"index": 0, "delta": delta, "finish_reason": end}]}


def tool(index, name, args, uid):
    return {"index": index, "id": uid, "type": "function", "function": {"name": name, "arguments": args}}


@contextmanager
def endpoint():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            server.requests.append((self.path, self.headers["Authorization"], payload))
            code, chunks = server.respond(payload)
            self.send_response(code)
            streaming = payload.get("stream") and code == 200
            self.send_header("Content-Type", "text/event-stream" if streaming else "application/json")
            self.end_headers()
            try:
                if streaming:
                    for chunk in chunks:
                        self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
                        self.wfile.flush()
                else:
                    self.wfile.write(json.dumps(chunks).encode())
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.requests = []
    server.url = f"http://127.0.0.1:{server.server_port}/gateway/v1"
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


def wait(predicate):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.025)
    raise AssertionError("timed out waiting for expected state")


def check(root, server, other):
    bridge = DesktopBridge(SessionStore(initialize_data_dir(root) / "sessions"))
    cfg = ModelSettings(root)
    assert not any((cfg.config().base_url, cfg.config().model, cfg.config().key))
    bridge._settings = cfg
    key = "test-marker-not-a-paid-key"
    accounts = [cfg.account(s.url) for s in (server, other)]

    def finish(session, sent):
        turn = sent["user"]["turn"]
        wait(lambda: bridge.reply_state(session, turn)["status"] != "running")
        return bridge.reply_state(session, turn)

    def send(session, text, files=None):
        return finish(session, bridge.send(session, text, False, files))

    try:
        bridge.save_model_settings(server.url, "model-a", key)
        assert bridge.model_settings() == {"base_url": server.url, "model": "model-a", "has_key": True}
        assert "error" in bridge.save_model_settings("no host", "model-a", "")
        assert "error" in bridge.save_model_settings(server.url, " ", "")
        assert cfg.config().model == "model-a"
        subprocess.run([sys.executable, "-c",
                        "import sys; from pathlib import Path; from tradememory.model_settings import ModelSettings;"
                        "c=ModelSettings(Path(sys.argv[1])).config(); assert c.key=='test-marker-not-a-paid-key' and c.model=='model-a'",
                        str(root)], check=True)
        bridge.save_model_settings(other.url, "model-b", "")
        assert not cfg.config().key
        bridge.save_model_settings(other.url, "model-b", "test-b")
        other.respond = lambda p: (401, {"error": {"message": "test-b"}})
        assert "401" in bridge.probe_model("text")["message"] and other.requests[-1][1] == "Bearer test-b"
        bridge.save_model_settings(server.url, "model-a", "")
        assert cfg.config().key == key
        a = bridge.create_session()["id"]
        b = bridge.create_session()["id"]
        release = Event()

        def text_reply(payload):
            def chunks():
                if payload["messages"][-1]["content"] == "A first":
                    release.wait(5)
                yield frame("answer", end="stop")
            return 200, chunks()
        server.respond = text_reply
        first = bridge.send(a, "A first", False)
        wait(lambda: len(server.requests) == 1)
        assert send(b, "B first")["status"] == "complete"
        assert bridge.reply_state(a, first["user"]["turn"])["status"] == "running"
        release.set()
        finish(a, first)
        assert send(a, "A again")["text"] == "answer"
        path, auth, payload = server.requests[-1]
        assert path == "/gateway/v1/chat/completions" and auth == "Bearer " + key
        assert payload["model"] == "model-a" and [m["content"] for m in payload["messages"][1:]] == ["A first","answer","A again"]
        assert [m["role"] for m in payload["messages"]] == ["system","user","assistant","user"]
        assert payload["tools"][0]["function"]["parameters"]["type"] == "object"
        print("Config persistence, endpoint-bound vault, HTTP path, isolated context and concurrent replies passed")

        gates = [Event(), Event()]
        def stepped(p):
            def chunks():
                yield frame("one")
                gates[0].wait(5)
                yield frame("two")
                gates[1].wait(5)
                yield frame("three", end="stop")
            return 200, chunks()
        server.respond = stepped
        sent = bridge.send(a, "fragments", False)
        turn = sent["user"]["turn"]
        wait(lambda: bridge.reply_state(a, turn)["text"] == "one")
        gates[0].set()
        wait(lambda: bridge.reply_state(a, turn)["text"] == "onetwo")
        gates[1].set()
        assert finish(a, sent)["text"] == "onetwothree"
        assert sum(r.get("turn") == turn and r.get("role") == "assistant" for r in bridge._store.read(a)) == 1

        for fmt, suffix in (("PNG", "png"), ("JPEG", "jpg")):
            buf = BytesIO()
            Image.new("RGB", (37, 19), "red").save(buf, fmt)
            material = bridge.import_material("chart." + suffix, base64.b64encode(buf.getvalue()).decode())
            assert send(a, "image", [material["id"]])["status"] == "complete"
            record, = bridge.run_records(a, bridge.get_session(a)["turns"][-1]["user"]["turn"])
            assert "data:image/" not in str(record) and "material:" + material["id"] in str(record)
            parts = server.requests[-1][2]["messages"][-1]["content"]
            header, data = parts[1]["image_url"]["url"].split(",")
            assert header == f"data:image/{fmt.lower()};base64" and base64.b64decode(data) == buf.getvalue()
        server.respond = lambda p: (400, {"error":{"message": key}}) if isinstance(p["messages"][-1]["content"], list) else (
            200, {"choices":[{"index":0,"message":{"role":"assistant","content":p["messages"][-1]["content"]},"finish_reason":"stop"}]})
        assert bridge.probe_model("text")["ok"]
        image_result = bridge.probe_model("image")
        assert not image_result["ok"] and "400" in image_result["message"] and key not in str(image_result)

        def tool_reply(p):
            calls = sum(m["role"] == "tool" for m in p["messages"])
            if not calls:
                return 200, [frame(calls=[tool(0,"get_test_token","{","one"),tool(1,"unknown","{}","two")]),
                             frame(calls=[tool(0,"","}","")], end="tool_calls")]
            if calls == 2:
                assert [m["tool_call_id"] for m in p["messages"][-2:]] == ["one","two"]
                assert p["messages"][-3]["tool_calls"][0]["function"]["arguments"] == "{}"
                return 200, [frame(calls=[tool(0,"get_test_token",'{"bad":1}',"three")],end="tool_calls")]
            return 200, [frame("1"),frame("2"),frame("3",end="stop")]
        server.respond = tool_reply
        reply = send(a, "tool check")
        assert reply["text"] == "123" and [x["status"] for x in reply["actions"]] == ["complete","failed","failed"]
        server.respond = lambda p: (200, [frame(calls=[tool(0,"get_test_token","{}",str(len(server.requests)))],end="tool_calls")])
        assert "上限" in send(a, "loop")["error"]

        started, release = Event(), Event()
        def slow():
            started.set()
            release.wait(5)
            return "late"
        with patch.dict(TOOLS, {"get_test_token": (TokenArgs, slow, "test")}):
            sent = bridge.send(a, "stop tool", False)
            assert started.wait(5)
            count = len(server.requests)
            bridge.stop(a, sent["user"]["turn"], sent["reply"]["attempt"])
            release.set()
            wait(lambda: not bridge._workers)
            assert len(server.requests) == count and bridge.reply_state(a,sent["user"]["turn"])["status"] == "stopped"

        for code in (401,429):
            server.respond = lambda p: (code, {"error":{"message":key}})
            reply = send(a, "error")
            assert str(code) in reply["error"] and key not in reply["error"]
        failed_image = bridge.send(a, "retry with image", False, [material["id"]])
        assert finish(a, failed_image)["status"] == "failed"
        failed_payload = server.requests[-1][2]["messages"]
        server.respond = lambda p: (200, [frame("ok",end="stop")])
        assert send(a, "subsequent turn")["status"] == "complete"
        retry = bridge.retry(a, failed_image["user"]["turn"])
        assert retry["attempt"] != failed_image["reply"]["attempt"]
        assert finish(a, failed_image)["status"] == "complete"
        assert server.requests[-1][2]["messages"] == failed_payload
        logs = bridge.run_records(a, failed_image["user"]["turn"])
        assert [r["status"] for r in logs] == ["complete", "failed"]
        assert all(key not in str(log) for log in logs)
        matching = [r for r in bridge._store.read(a) if r.get("turn") == failed_image["user"]["turn"]]
        assert len(matching) == 2 and matching[0]["attachments"][0]["id"] == material["id"]
        server.respond = lambda p: (200, [frame("partial")])
        reply = send(a, "early EOF")
        assert reply["status"] == "failed" and reply["text"] == "partial"
        def delayed(p):
            time.sleep(.5)
            return 200, [frame("late",end="stop")]
        server.respond = delayed
        with patch("tradememory.model_client.REQUEST_TIMEOUT", .1):
            assert "超时" in send(a, "timeout")["error"]
        assert all(key not in path.read_text(encoding="utf-8") for path in [cfg.path, *cfg.path.parent.glob("sessions/*.jsonl")])
        print("Original images, capability errors, fragmented calls, multiple rounds, cap, tool cancellation and safe failures passed")
    finally:
        for account in accounts:
            if cfg.vault.get_password(account,"api-key"):
                cfg.vault.delete_password(account,"api-key")


def settings_window(root, url, phase):
    import webview
    from check_conversations import DesktopCheck

    if phase == "reload":
        store = SessionStore(root / "sessions")
        summary = store.create()
        summary.update(title="Legacy", updated="2000-01-01T00:00:00+00:00")
        rows = [summary]
        for i in range(500):
            turn = str(uuid4())
            rows.extend([dict(role="user", turn=turn, text=str(i)),
                         dict(role="assistant", turn=turn, text="old", actions=[], status="complete")])
        store.write(rows)
    window = create_window(root)
    failures = []
    done = []

    def verify():
        try:
            t = DesktopCheck(window, root)
            t.setup()
            t.click("#model-settings")
            t.wait("document.querySelector('.model-settings').open")

            def edit(selector, value):
                t.js(f"""const e=document.querySelector({json.dumps(selector)});
                         e.value={json.dumps(value)};e.dispatchEvent(new Event('input',{{bubbles:true}}));""")

            if phase == "save":
                edit("#model-url", "invalid address")
                edit("#model-name", "fixture")
                t.click(".model-settings form button")
                t.wait("document.querySelector('.model-settings [role=status]').textContent.includes('Base URL')")
                edit("#model-url", url)
                edit("#model-name", "")
                t.click(".model-settings form button")
                t.wait("!document.querySelector('#model-name').validity.valid")
                edit("#model-name", "fixture")
                edit("#model-key", "fixture-only")
                t.click(".model-settings form button")
                t.wait("document.querySelector('.model-settings [role=status]').textContent === '已保存'")
            else:
                assert t.js("document.querySelector('#model-url').value") == url
                assert t.js("document.querySelector('#model-name').value") == "fixture"
                assert t.js("document.querySelector('#model-key').value") == ""
                t.click("[data-tab=diagnostics]")
                t.click('[data-probe="text"]')
                t.wait("document.querySelector('[data-result=text]').textContent.trim() === '验证通过'")
                t.click('[data-probe="image"]')
                t.wait("document.querySelector('[data-result=image]').textContent.includes('400')")
                assert t.js("document.querySelector('[data-result=text]').textContent.trim()") == "验证通过"
                t.click(".model-settings header button")
                t.send("test action")
                t.wait("statusOfReply()==='complete'")
                t.wait("document.querySelector('.actions').textContent.includes('失败') && document.querySelector('.actions').textContent.includes('未知工具')")
                assert not t.js("!!document.querySelector('.stages')")
                t.click(".log-link")
                t.wait("document.querySelector('.logs').open && document.querySelector('.logs').textContent.includes('未知工具')")
                assert "fixture-only" not in t.js("document.querySelector('.logs').textContent")
                t.click(".logs button.trace-alert")
                t.wait("document.querySelector('[data-result-id=test]')?.open")
                t.click(".logs [aria-label=在可观测平台打开]")
                t.wait("!!document.querySelector('.ob-page .ob-track')")
                t.click(".ob-page [aria-label=返回列表]")
                t.wait("!!document.querySelector('button.ob-entry')")
                t.click("button.ob-entry")
                t.wait("document.querySelector('.ob-page').textContent.includes('未知工具')")
                t.click(".ob-page [aria-label=返回对话]")
                t.js("document.querySelectorAll('.thread')[1].click()")
                t.wait("document.querySelectorAll('article').length===500")
                t.click(".log-link")
                t.wait("document.querySelector('.logs').textContent.includes('未记录')")
                t.click(".logs header button:last-child")
            done.append(True)
        except Exception as exc:
            failures.append(exc)
        finally:
            window.destroy()
    webview.start(verify, gui="edgechromium")
    if failures:
        raise failures[0]
    assert done


if __name__ == "__main__" and len(sys.argv) == 4:
    settings_window(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
elif __name__ == "__main__":
    logs = StringIO()
    logging.basicConfig(stream=logs, level=logging.INFO)
    with TemporaryDirectory() as directory, endpoint() as one, endpoint() as two:
        check(Path(directory), one, two)
        def ui_reply(p):
            last = p["messages"][-1]
            if p.get("stream"):
                return (200, [frame("done", end="stop")]) if last["role"] == "tool" else (
                    200, [frame(calls=[tool(0,"unknown","{}","test")],end="tool_calls")])
            if isinstance(last["content"], list):
                return 400, {"error":{"message":"unsupported image"}}
            return 200, {"choices":[{"index":0,"message":{"role":"assistant","content":last["content"]},"finish_reason":"stop"}]}
        two.respond = ui_reply
        ui_root = initialize_data_dir(Path(directory) / "ui")
        temp_config = ModelSettings(ui_root)
        try:
            for phase in ("save", "reload"):
                subprocess.run([sys.executable, __file__, str(ui_root), two.url, phase], check=True, timeout=60)
        finally:
            account = temp_config.account(two.url)
            if temp_config.vault.get_password(account,"api-key"):
                temp_config.vault.delete_password(account,"api-key")
        print("Desktop settings edits, validation, restart, separate capability results and failed tool action passed")
    assert "test-marker-not-a-paid-key" not in logs.getvalue()
