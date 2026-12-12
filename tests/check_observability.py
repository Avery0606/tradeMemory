"""Exercise migration, per-attempt snapshots and request logs against local fixtures."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch
from uuid import uuid4

from support.endpoint import endpoint, frame, tool, wait
from tradememory.desktop import DesktopBridge
from tradememory.workspace.sessions import SessionStore
from tradememory.workspace.storage import initialize_data_dir


def check(root, server):
    store = SessionStore(initialize_data_dir(root) / "sessions")
    bridge = DesktopBridge(store)
    settings = bridge._settings
    settings.path.write_text(json.dumps(dict(base_url="https://api.deepseek.com/v1", model="deepseek-flash")))
    legacy = settings._load()["profiles"][0]
    assert legacy["protocol"] == "deepseek" and legacy["effort"] == "default"
    assert legacy["efforts"] == ["off","high","max"]
    settings.path.write_text(json.dumps(dict(base_url=server.url, model="old")))
    settings.vault.set_password(settings.account(server.url), "api-key", "legacy-fixture")
    session = bridge.create_session()["id"]
    assert bridge.run_index() == []
    summary = bridge.update_session(session, "  测试\n面板  ", True)
    assert summary["title"] == "测试 面板" and summary["pinned"]
    for bad_title in (" ", "x" * 101):
        try:
            bridge.update_session(session, bad_title, None)
            raise AssertionError("invalid title accepted")
        except ValueError:
            pass
    gate = Event()

    def finish(turn):
        wait(lambda: bridge.reply_state(session, turn)["status"] != "running")
        return bridge.reply_state(session, turn)

    usage = {"choices": [], "usage": {"prompt_tokens": 8, "completion_tokens": 3, "total_tokens": 11,
             "prompt_tokens_details": {"cached_tokens": 4}, "completion_tokens_details": {"reasoning_tokens": 1}}}

    def respond(payload):
        assert payload["stream_options"] == {"include_usage": True}
        if payload["messages"][-1]["role"] == "user":
            gate.wait(5)
            return 200, [frame(calls=[tool(0, "get_test_token", "{}", "abc")], end="tool_calls"), usage]
        result = frame("ok", end="stop")
        result["choices"][0]["delta"].update(reasoning_content="PRIVATE_FIXTURE", reasoning_summary="public summary")
        return 200, [result, usage]

    try:
        assert settings.config().key == "legacy-fixture"
        profile = dict(label="Second", model="new", base_url=server.url, protocol="effort",
                       efforts=["off", "medium", "high", "xhigh"], limit=32000)
        uid = settings.update("save", dict(profile, key="second-fixture"))["active"]
        assert uid != "legacy" and settings.config().key == "second-fixture"
        assert "error" in bridge.update_profile("select", dict(id=uid, effort="max"))
        settings.update("select", dict(id=uid, protocol="thinking", effort="off"))
        assert settings.config().protocol == "thinking" and settings.config().effort == "off"
        assert "error" in bridge.update_profile("select", dict(id=uid, protocol="thinking", effort="max"))
        settings.update("select", dict(id=uid, protocol="effort", effort="xhigh"))
        server.respond = respond
        user = bridge.send(session, "hello", False)["user"]
        wait(lambda: len(server.requests) == 1)
        pending, = bridge.run_index()
        assert pending["status"] == "running" and pending["request_count"] == 1
        assert pending["title"] == "测试 面板" and "hello" not in str(pending)
        assert DesktopBridge(store).run_index()[0]["status"] == "failed"
        settings.update("select", dict(id="legacy"))
        gate.set()
        reply = finish(user["turn"])
        assert reply["status"] == "complete" and "public summary" in str(reply["stages"])
        assert all(auth == "Bearer second-fixture" and p["model"] == "new" and p["reasoning_effort"] == "xhigh"
                   for _, auth, p in server.requests)
        run, = DesktopBridge(store).run_records(session, user["turn"])
        first, second = run["requests"]
        assert first["messages"][first["input_count"]]["tool_calls"][0]["id"] == "abc"
        assert second["messages"][second["input_count"]]["content"] == "ok"
        assert first["id"] != second["id"] and second["messages"][-2]["tool_call_id"] == "abc"
        assert second["messages"][1]["created"] == user["created"]
        assert run["usage"]["total_tokens"] == 22 and run["usage"]["prompt_tokens_details.cached_tokens"] == 8
        assert run["usage"]["completion_tokens_details.reasoning_tokens"] == 2
        assert run["total_ms"] >= run["generation_ms"] > 0 and run["first_ms"] > 0
        assert "PRIVATE_FIXTURE" not in str(run) and run["profile"] == "Second"
        action, = run["actions"]
        assert action["request_id"] == first["id"] and action["id"] == "abc"
        assert first["ended"] <= action["created"] <= action["ended"] <= second["created"]
        assert first["offset_ms"] <= action["offset_ms"] < second["offset_ms"]
        assert 0 <= action["duration_ms"] <= run["total_ms"]
        projected, = bridge.run_index()
        assert projected["status"] == "complete" and projected["usage"] == run["usage"]
        assert projected["actions"][0]["duration_ms"] == action["duration_ms"]
        assert "requests" not in projected and not projected["actions"][0]["result"]
        before_title = bridge.list_sessions()[0]["updated"]
        server.respond = lambda p: (200, [frame("“自动标题”", end="stop")])
        titled = bridge.generate_title(session)
        assert titled["title"] == "自动标题" and titled["pinned"] and titled["updated"] == before_title
        payload = server.requests[-1][2]
        assert "tools" not in payload and "hello" in str(payload["messages"]) and "ok" in str(payload["messages"])
        def rename_during_request(payload):
            bridge.update_session(session, "已改名", None)
            return 200, [frame("不可覆盖", end="stop")]
        server.respond = rename_during_request
        assert "error" in bridge.generate_title(session)
        bridge.update_session(session, None, False)
        with patch("tradememory.runs._read_record", side_effect=AssertionError("cache miss")):
            assert bridge.run_index()[0]["title"] == "已改名"
        original = DesktopBridge(store).get_session(session)
        assert not original["summary"]["pinned"] and original["turns"][0]["user"] == user
        server.respond = lambda p: (400, {"error":{"message":"unsupported stream_options"}}) if "stream_options" in p else (200, [frame("ok", end="stop")])
        turn = bridge.send(session, "again", False)["user"]["turn"]
        assert finish(turn)["status"] == "complete"
        assert server.requests[-1][1] == "Bearer legacy-fixture"
        assert "reasoning_effort" not in server.requests[-1][2]
        assert bridge.run_records(session, turn)[0]["requests"][-1]["usage"] is None
        server.respond = lambda p: (400, {"error":{"message":"unsupported reasoning_effort"}})
        for level in profile["efforts"]:
            settings.update("select", dict(id=uid, effort=level))
            failed = finish(bridge.send(session, "reject", False)["user"]["turn"])
            assert "思考参数" in failed["error"]
            assert server.requests[-1][2]["reasoning_effort"] == ("none" if level == "off" else level)
        settings.update("save", dict(profile, id=uid, protocol="deepseek", efforts=["off","max"]))
        for level in ("off", "max"):
            settings.update("select", dict(id=uid, effort=level))
            finish(bridge.send(session, "switch", False)["user"]["turn"])
            body = server.requests[-1][2]
            assert body["thinking"]["type"] == ("enabled" if level == "max" else "disabled")
            assert body.get("reasoning_effort") == ("max" if level == "max" else None)
        for path in root.rglob("*.json*"):
            data = path.read_text(encoding="utf-8")
            assert all(value not in data for value in ("second-fixture", "legacy-fixture", "PRIVATE_FIXTURE"))
        failed_turn = failed["turn"]
        server.respond = lambda p: (200, [frame("ok", end="stop")])
        bridge.retry(session, failed_turn)
        assert finish(failed_turn)["status"] == "complete"
        attempts = [item for item in bridge.run_index() if item["turn"] == failed_turn]
        assert [x["status"] for x in attempts] == ["complete", "failed"]
        assert all(not x.get("usage") for x in attempts)

        # A reviewed tool includes the nested audit request and the user's wait.
        bridge.approval_mode("review")

        def reviewed(payload):
            if not payload.get("stream"):
                decision = json.dumps(dict(risk="high", reason="review"))
                return 200, {"choices":[{"message":{"role":"assistant","content":decision}, "finish_reason":"stop"}]}
            if payload["messages"][-1]["role"] == "user":
                args = json.dumps({"path":"notes/pending.md", "content":"fixture"})
                return 200, [frame(calls=[tool(0,"write",args,"reviewed")], end="tool_calls")]
            return 200, [frame("refused", end="stop")]

        server.respond = reviewed
        review_turn = bridge.send(session, "review", False)["user"]["turn"]
        wait(lambda: bridge.reply_state(session, review_turn).get("approval"))
        prompt = bridge.reply_state(session, review_turn)["approval"]
        live, = bridge.run_records(session, review_turn)
        assert live["actions"][0]["status"] == "waiting" and "duration_ms" not in live["actions"][0]
        assert live["requests"][1]["parent_action_id"] == "reviewed" and live["wait_ms"] > 0
        assert bridge.decide_file(session, review_turn, prompt["attempt"], prompt["id"], False)["ok"]
        assert finish(review_turn)["status"] == "complete"
        audited, = bridge.run_records(session, review_turn)
        action, = audited["actions"]
        request, review, _ = audited["requests"]
        assert action["request_id"] == request["id"] and action["status"] == "failed"
        assert action["duration_ms"] >= review["duration_ms"] + audited["wait_ms"]
        assert action["offset_ms"] <= review["offset_ms"] and not (root / "notes/pending.md").exists()

        # A pre-instrumentation attempt with no timing must remain unmodified.
        folder = bridge._files.internal(f"runs/{session}/{user['turn']}")
        old = {**run, "attempt": str(uuid4()), "actions": [{"id":"old","status":"complete","name":"read"}]}
        archived = folder / (old["attempt"] + ".json")
        archived.write_text(json.dumps(old), encoding="utf-8")
        (folder / f"{uuid4()}.json").write_text("{", encoding="utf-8")
        legacy, = [r for r in bridge.run_index() if r["attempt"] == old["attempt"]]
        assert "duration_ms" not in legacy["actions"][0] and json.loads(archived.read_text()) == old
        assert len(bridge.run_records(session, user["turn"])) == 2
        assert bridge.delete_session(session, bridge.deletion_preview(session)["revision"])["deleted"]
        assert not bridge.run_index() and not bridge.run_records(session, user["turn"])
        print("069-077 migration, isolated keys, in-flight switch, effort, timestamps, summaries and usage passed")
        print("Index, data minimisation, tool span parentage, live overlay, retry, legacy logs, rename, pin and deletion passed")
    finally:
        gate.set()
        for item in settings.profiles()["profiles"]:
            settings.update("delete", item)
            assert not settings.vault.get_password(settings._account(item), "api-key")


if __name__ == "__main__":
    with TemporaryDirectory() as folder, endpoint() as server:
        check(Path(folder), server)
