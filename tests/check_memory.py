"""Cross-session learning, version changes and presentation with a loopback model."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from threading import Event
from uuid import uuid4

from support.endpoint import endpoint, frame, tool, wait
from tradememory.agent.recall import recall
from tradememory.desktop import DesktopBridge
from tradememory.models.client import marker_image
from tradememory.models.settings import ModelConfig
from tradememory.workspace.sessions import SessionStore
from tradememory.workspace.storage import initialize_data_dir
from tradememory.workspace.strategy import changes
from tradememory.desktop.conversations import new_reply


def check(root, server):
    store = SessionStore(initialize_data_dir(root) / "sessions")
    config = ModelConfig(server.url, "fixture", "loopback-only")
    bridge = DesktopBridge(store)
    bridge._settings.config = lambda: config
    bridge.approval_mode("review")
    pending, inputs = [], []
    strategy = "# 我的交易方法\n等价格确认"
    fail = False
    hold, entered = Event(), Event()
    hold.set()

    def respond(payload):
        system, *rest = payload["messages"]
        prompt = system["content"]
        content = rest[-1]["content"]
        if payload.get("stream"):
            if pending and rest[-1]["role"] == "user":
                name, args = pending.pop()
                return 200, [frame(calls=[tool(0, name, json.dumps(args), "tool")], end="tool_calls")]
            return 200, [frame("完成", end="stop")]
        if "整理交易记忆" in prompt:
            entered.set()
            hold.wait(8)
            if fail:
                return 500, {}
            findings = []
            for part in content:
                if part["type"] != "text":
                    continue
                doc = json.loads(part["text"])
                if "image" in doc:
                    findings.append(dict(source=doc["source"], image=doc["image"], kind="决策前图", body="BTC 箱体突破"))
                elif "text" in doc["data"]:
                    text = doc["data"]["text"]
                    inputs.append(text)
                    findings.append(dict(source=doc["source"], kind="偏好", body=text))
            body = dict(findings=findings)
        elif "整合交易记忆" in prompt:
            data = json.loads(content)
            keys = list(dict.fromkeys(n[0] for n in data["notes"]))
            observations = [dict(body="多次提到确认", sources=keys[:2])] if len(keys) >= 2 else []
            body = dict(observations=observations, strategy=strategy, reason="用户明确要求", sources=keys[:1])
        elif "提取当前图" in prompt:
            body = dict(features="BTC 箱体突破")
        elif "逐图核实" in prompt:
            assert len([p for p in content if p["type"] == "image_url"]) == 2
            body = dict(similar="均为箱体", different="周期未确认")
        elif "逐项核对截图" in prompt:
            body = dict(checks=[dict(rule="L2",status="命中",evidence="确认",image="IMG1")],
                        keywords=["箱体"],question="")
        else:
            assert "风险审核" in prompt
            body = dict(risk="low", reason="测试")
        return 200, {"choices":[{"message":{"role":"assistant","content":json.dumps(body)},"finish_reason":"stop"}]}

    server.respond = respond

    def send(sid, text, action=None, images=None, approve=False):
        if action:
            pending.append(action)
        key = bridge.send(sid, text, False, images)["user"]["turn"]
        def reply():
            return bridge.reply_state(sid, key)
        if approve:
            wait(lambda: reply().get("approval"))
            card = reply()["approval"]
            assert bridge.decide_file(sid, key, card["attempt"], card["id"], True)["ok"]
        wait(lambda: reply()["status"] != "running")
        assert reply()["status"] == "complete", ascii(reply())
        return reply()

    def archive(sid="", error=False):
        bridge.archive_memory(sid)
        wait(lambda: not bridge.memory_status()["running"])
        status = bridge.memory_status()
        assert bool(status["error"]) == error, ascii(status)
        return status

    a, b = [bridge.create_session()["id"] for _ in range(2)]
    send(a, "记住只用价格结构", ("memory", dict(operation="remember",body="只用价格结构")))
    send(b, "聊聊我的习惯")
    assert "只用价格结构" in server.requests[-1][2]["messages"][0]["content"]
    first = bridge._memory.notes()[0]
    send(a, "请更正", ("memory", dict(operation="correct",id=first["id"],body="只看走势")))
    old = bridge.import_material("old.png", marker_image("OLD").split(",")[1])["id"]
    now = bridge.import_material("now.png", marker_image("NEW").split(",")[1])["id"]
    send(a, "开仓前等待确认", images=[old])
    after = bridge.import_material("after.png", marker_image("AFTER").split(",")[1])["id"]
    send(a, "收盘后截图", images=[after])
    assert archive(a)["last"] == ""
    assert inputs == ["开仓前等待确认", "收盘后截图"]
    assert all(after not in str(n) for n in bridge._memory.search("BTC"))
    assert bridge.strategy_state()["current"]["version"] == "v1"
    original = strategy
    strategy += "\nMA90 确认"
    send(a, "不添加其他条件")
    archive(a)
    assert bridge.strategy_state()["current"]["version"] == "v1"
    assert bridge.strategy_state()["proposal"] is None
    strategy = original
    result = send(b, "判断入场", images=[now])
    assert "material:" + old in result["memory_refs"] and "material:" + after not in result["memory_refs"]
    assert "逐图核实" in server.requests[-2][2]["messages"][0]["content"]
    assert "周期未确认" in str(server.requests[-1][2]["messages"])
    strategy += "\n观察区间"
    send(a, "记录新增经验")
    fail = True
    assert archive(error=True)["pending"] == 2
    fail = False
    assert archive()["last"]
    assert inputs.count("开仓前等待确认") == 1 and inputs.count("记录新增经验") == 1
    bridge.update_session(a, "改标题", None)
    count = len(server.requests)
    assert archive()["total"] == 0 and len(server.requests) == count
    state = bridge.strategy_state()
    v2, v1 = state["versions"]
    assert v2["parent"] == v1["id"] and v2["updated"]
    assert bridge.strategy_diff(v1["id"], v2["id"])[0]["kind"] == "新增"
    assert changes("R-01 一\nR-02 二", "R-02 三\nR-01 一")[0]["kind"] == "修改"
    assert bridge.decide_strategy("restore",v2["id"],v1["id"])["ok"]
    assert "error" in bridge.decide_strategy("restore",v2["id"],v1["id"])
    send(b, "恢复 v2", ("restore_strategy", dict(version="v2")), approve=True)
    assert bridge.strategy_state()["current"]["version"] == "v4"
    strategy += "\n保持耐心"
    archive()
    assert bridge.strategy_state()["proposal"] and bridge.strategy_state()["current"]["version"] == "v4"
    send(b, "忘记这条偏好", ("memory", dict(operation="forget", id=first["id"])), approve=True)
    bridge = DesktopBridge(store)
    bridge._settings.config = lambda: config
    assert not any(n["body"] == "只看走势" for n in bridge._memory.notes())
    send(b, "测试归档期间删除这段新对话")
    entered.clear()
    hold.clear()
    bridge.archive_memory(b)
    wait(entered.is_set)
    bridge.archive_memory(b)
    assert bridge.delete_session(b, bridge.deletion_preview(b)["revision"])["deleted"]
    hold.set()
    wait(lambda: not bridge.memory_status()["running"])
    assert not any(n["source"].startswith(b) for n in bridge._memory.notes())
    bridge.auto_memory(True)
    bridge._memory.set("last_check", 0)
    send(a, "归档测试")
    bridge._archive.tick()
    wait(lambda: not bridge.memory_status()["running"])
    assert not bridge.memory_status()["error"] and bridge.memory_status()["pending"] == 0
    assert inputs.count("归档测试") == 1
    bridge._archive.tick()
    assert not bridge.memory_status()["running"]
    draft = bridge.strategy_state()["proposal"]
    assert bridge.decide_strategy("reject", draft["base"], draft["content"])["ok"]
    send(a, "再次整理")
    archive()
    assert not bridge.strategy_state()["proposal"]
    bridge.auto_memory(False)
    # Simulate a previously populated workspace without requiring 23 model replies.
    legacy = bridge.create_session()["id"]
    def append_turns(start, count):
        with store.transaction():
            rows = store.read(legacy)
            for index in range(start, start + count):
                turn = str(uuid4())
                reply = new_reply(turn)
                reply.update(status="complete")
                rows.extend([dict(id=turn, role="user", turn=turn, text=f"历史{index}", attachments=[]), reply])
            if start == 0:
                del rows[0]["memory_revision"]
            else:
                rows[0]["memory_revision"] = reply["attempt"]
            store.write(rows)

    append_turns(0, 20)
    archive(legacy)
    assert inputs[-20:] == [f"历史{i}" for i in range(20)]
    append_turns(20, 3)
    before = len(inputs)
    archive()
    assert inputs[before:] == ["历史20", "历史21", "历史22"]
    assert bridge.delete_session(legacy, bridge.deletion_preview(legacy)["revision"])["deleted"]
    user_note = next(n for n in bridge._memory.notes() if n["body"] == "开仓前等待确认")
    send(a, "停止提醒", ("memory", dict(operation="mute",id=user_note["id"])))
    assert all(n["id"] != user_note["id"] for n in bridge._memory.search(""))
    assert any(n["id"] == user_note["id"] for n in bridge._memory.notes(True))
    send(a, "恢复提醒", ("memory", dict(operation="unmute",id=user_note["id"])))
    assert any(n["id"] == user_note["id"] for n in bridge._memory.notes())
    print("Immediate edit, incremental archive, retry, visual matching, rollback, restart and deletion passed")

    journal = bridge._journal
    for i in range(100):
        args = dict(operation="create", symbol="BTC", day="2026-01-01", unit="USDT",
                    note="箱体突破", pnl=1 if i < 10 else -1)
        result = journal.execute(args, journal.plan(args, a, str(uuid4()), set()))
    data = recall(bridge, "BTC 箱体突破")
    assert data["matched"] == 100 and data["statistics"][0]["wins"] == 10
    assert {r["pnl"] for r in data["trades"]} == {1, -1}
    sid = bridge.create_session()["id"]
    for message in ("hi", "Hi 👋!", "你好！", "谢谢", "👍", "天气如何"):
        assert not send(sid, message).get("memory_refs")
        assert "相关资料（关键词匹配" not in server.requests[-1][2]["messages"][0]["content"]
    before = server.requests[-1][2]["messages"][0]["content"]
    assert send(sid, "你好，开仓前需要等待确认吗？",
                ("search_memory", dict(query="开仓前等待确认"))).get("memory_refs")
    assert before == server.requests[-1][2]["messages"][0]["content"]
    result_chat = send(sid, "这张图跟以往有什么相似处", images=[now])
    assert any(key.startswith("trade:") for key in result_chat["memory_refs"])
    assert "MA90" not in str(server.requests[-1][2]["messages"])
    for view, ids in [("trades",[result["trade_id"]]),("statistics",[]),("strategy",[]),("images",[old,now])]:
        response = send(a, "展示", ("show", dict(view=view,ids=ids)), images=[now] if view=="images" else [])
        assert response["actions"][-1]["display"]["view"] == view
    print("100-trade retrieval with counterexamples and four presentation tools passed")


def archive_failures(root, server):
    bridge = DesktopBridge(SessionStore(initialize_data_dir(root) / "sessions"))
    bridge._settings.config = lambda: ModelConfig(server.url, "fixture", "loopback-only")
    session = bridge.create_session()["id"]
    stages = []

    def respond(payload):
        if payload.get("stream"):
            return 200, [frame("ok", end="stop")]
        if payload.get("response_format"):
            return 400, {"error": {"message": "response_format is unsupported"}}
        system = payload["messages"][0]["content"]
        phase = "extract" if "整理交易记忆" in system else "merge"
        stages.append(phase)
        attempt = stages.count(phase)
        finish = "stop"
        if attempt <= 2:
            if phase == "extract":
                body = {"findings":[{"kind":"观察","source":"private","body":"private"}, {"private":"private"}]}
            else:
                body = {"observations":[]}
                finish = "length"
        elif phase == "extract":
            key = json.loads(payload["messages"][-1]["content"][0]["text"])["source"]
            body = {"findings":[{"kind":"偏好","body":"仅看走势","source":key,"image":None}]}
        else:
            body = {"observations":[], "strategy":None, "reason":None, "sources":None}
        return 200, {"choices":[{"message":{"role":"assistant","content":json.dumps(body)},"finish_reason":finish}]}

    server.respond = respond
    key = bridge.send(session, "仅看走势", False)["user"]["turn"]
    wait(lambda: bridge.reply_state(session, key)["status"] == "complete")

    def archive():
        bridge.archive_memory()
        wait(lambda: not bridge.memory_status()["running"])
        return bridge.memory_status()

    failed = archive()
    assert failed["pending"] == 1 and not failed["last"] and not bridge._memory.notes()
    assert "提取记忆失败" in failed["error"] and "private" not in failed["error"]
    assert stages == ["extract", "extract"]
    partial = archive()
    assert partial["pending"] == 0 and not partial["last"] and partial["dirty"]
    assert "整合记忆失败" in partial["error"] and "截断" in partial["error"]
    done = archive()
    assert done["last"] and not done["dirty"] and not done["error"]
    assert stages == ["extract"] * 3 + ["merge"] * 3 and len(bridge._memory.notes()) == 1
    print("JSON fallback, bounded retry, atomic failure, redaction and resume passed")


if __name__ == "__main__":
    with TemporaryDirectory() as folder, endpoint() as server:
        check(Path(folder), server)
        archive_failures(Path(folder) / "retry", server)
