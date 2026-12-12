"""Exercise migration, per-attempt snapshots and request logs against local fixtures."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from check_model_protocol import endpoint, frame, tool, wait
from tradememory.desktop import DesktopBridge
from tradememory.sessions import SessionStore
from tradememory.storage import initialize_data_dir


def check(root, server):
    store = SessionStore(initialize_data_dir(root) / "sessions")
    bridge = DesktopBridge(store)
    settings = bridge._settings
    settings.path.write_text(json.dumps(dict(base_url=server.url, model="old")))
    settings.vault.set_password(settings.account(server.url), "api-key", "legacy-fixture")
    session = bridge.create_session()["id"]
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
        settings.update("select", dict(id=uid, effort="xhigh"))
        server.respond = respond
        user = bridge.send(session, "hello", False)["user"]
        wait(lambda: len(server.requests) == 1)
        settings.update("select", dict(id="legacy"))
        gate.set()
        reply = finish(user["turn"])
        assert reply["status"] == "complete" and "public summary" in str(reply["stages"])
        assert all(auth == "Bearer second-fixture" and p["model"] == "new" and p["reasoning_effort"] == "xhigh"
                   for _, auth, p in server.requests)
        run, = DesktopBridge(store).run_records(session, user["turn"])
        first, second = run["requests"]
        assert first["id"] != second["id"] and second["messages"][-2]["tool_call_id"] == "abc"
        assert second["messages"][1]["created"] == user["created"]
        assert run["usage"]["total_tokens"] == 22 and run["usage"]["prompt_tokens_details.cached_tokens"] == 8
        assert run["usage"]["completion_tokens_details.reasoning_tokens"] == 2
        assert run["total_ms"] >= run["generation_ms"] > 0 and run["first_ms"] > 0
        assert "PRIVATE_FIXTURE" not in str(run) and run["profile"] == "Second"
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
        print("069-077 migration, isolated keys, in-flight switch, effort, timestamps, summaries and usage passed")
    finally:
        gate.set()
        for item in settings.profiles()["profiles"]:
            settings.update("delete", item)
            assert not settings.vault.get_password(settings._account(item), "api-key")


if __name__ == "__main__":
    with TemporaryDirectory() as folder, endpoint() as server:
        check(Path(folder), server)
