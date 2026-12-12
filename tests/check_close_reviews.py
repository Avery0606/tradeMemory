"""Regression checks for close-review publication, conflicts and failures."""
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from support.endpoint import endpoint, wait
from tradememory.desktop import DesktopBridge
from tradememory.models.client import marker_image
from tradememory.models.settings import ModelConfig, ModelSettings
from tradememory.workspace.sessions import SessionStore
from tradememory.workspace.storage import default_data_dir, initialize_data_dir


def check(root, server):
    store = SessionStore(initialize_data_dir(root) / "sessions")
    bridge = DesktopBridge(store)
    bridge._settings.config = lambda: ModelConfig(server.url, "fixture", "fixture")
    files = bridge._files
    path = "rules/样例/交易系统.md"
    args = dict(path=path, content="R-01 收盘大于100")
    v1 = files.execute("write", args, files.plan("write", args), str(uuid4()))["version"]
    image = bridge.import_material("close.png", marker_image("CLOSE 120").split(",")[1])
    plan = []

    def respond(payload):
        system, user = payload["messages"]
        if "整理收盘复盘" in system["content"]:
            assert any(p["type"] == "image_url" for p in user["content"])
            answer = dict(summary="按收盘价执行。", tags=["收盘"], changes=plan.copy())
        else:
            ids = json.loads(user["content"][0]["text"])["规则编号"]
            answer = dict(checks=[dict(rule=r, status="命中", evidence="收盘120", image="material:" + image["id"])
                                  for r in ids], question="", keywords=["收盘"])
        return 200, {"choices":[{"message":{"role":"assistant","content":json.dumps(answer)}, "finish_reason":"stop"}]}

    server.respond = respond

    def send(sid, text):
        turn = bridge.send(sid,text,False,[image["id"]])["user"]["turn"]
        return lambda: bridge.reply_state(sid,turn)

    def done(state):
        wait(lambda: state()["status"] != "running")
        return state()

    def approve(state, tool, yes=True):
        wait(lambda: state().get("approval",{}).get("tool") == tool or state()["status"] != "running")
        card = state()["approval"]
        assert bridge.decide_file(card["session"],card["turn"],card["attempt"],card["id"],yes)["ok"]

    def change(kind, rule="", before="", after=""):
        return dict(kind=kind,rule=rule,before=before,after=after,reason="用户在收盘说明中明确调整",quote="确认变更")

    sessions = [bridge.create_session()["id"] for _ in range(2)]
    a,b = sessions
    for sid in sessions:
        assert done(send(sid,"按规则判断截图"))["rules_id"] == v1["id"]
    plan[:] = [change("新增",after="有量确认")]
    first = send(a,"收盘复盘：确认变更")
    approve(first,"write")
    wait(lambda: first().get("approval",{}).get("tool") == "edit")
    other = send(b,"收盘复盘：确认变更")
    approve(other,"write")
    wait(lambda: other().get("approval",{}).get("tool") == "edit")
    approve(first,"edit")
    published = done(first)["close_review"]
    approve(other,"edit")
    conflict = done(other)
    assert "冲突" in conflict["error"] and conflict["close_review"]["note_id"]
    assert files.current()["id"] == published["published"]
    assert all(bridge.open_source(ref) for ref in published["refs"])
    assert "R-02 有量确认" in files.current()["content"]
    assert bridge.open_version(published["note_id"])["sources"]
    assert done(send(a,"按规则判断截图"))["rules_id"] == published["published"]
    print("050/051/055 linked close evidence, independent ID and concurrent version conflict passed")

    old_line = next(line for line in files.current()["content"].splitlines() if line.startswith("R-02"))
    plan[:] = [change("修改","R-02",old_line,"R-02 放量两倍")]
    modified = send(a,"收盘复盘：确认变更")
    approve(modified,"write")
    approve(modified,"edit")
    record = done(modified)["close_review"]
    assert "R-02 有量确认" in bridge.open_version(record["base"])["content"]
    assert "R-02 放量两倍" in files.current()["content"]
    old_line = next(line for line in files.current()["content"].splitlines() if line.startswith("R-02"))
    plan[:] = [change("停用","R-02",old_line)]
    retired = send(a,"收盘复盘：确认变更")
    approve(retired,"write")
    approve(retired,"edit")
    assert done(retired)["status"] == "complete"
    checks = done(send(a,"按规则判断截图"))["assessment"]["checks"]
    assert [c["rule"] for c in checks] == ["R-01"]
    base = files.current()["id"]
    plan.clear()
    unchanged = send(a,"收盘复盘：只记录执行结果")
    approve(unchanged,"write")
    assert done(unchanged)["close_review"]["note_id"] and files.current()["id"] == base
    print("052–054 preserved rule identity, retirement and no-change review passed")

    plan[:] = [change("新增",after="等待回踩")]
    failed = send(a,"收盘复盘：确认变更")
    approve(failed,"write")
    wait(lambda: failed().get("approval",{}).get("tool") == "edit")
    with patch.object(files, "execute", side_effect=OSError("test failure")):
        approve(failed,"edit")
        state = done(failed)
    assert state["status"] == "failed" and files.current()["id"] == base and bridge.open_version(base)
    assert state["close_review"]["note_id"]
    bridge.retry(a,state["turn"])
    approve(failed,"edit")
    assert done(failed)["status"] == "complete" and "R-03 等待回踩" in files.current()["content"]
    history = DesktopBridge(store).get_session(a)["turns"]
    assert history[0]["reply"]["rules_id"] == v1["id"] and history[2]["reply"]["rules_id"] == published["published"]
    assert all(bridge.open_version(t["reply"]["rules_id"]) for t in history if "assessment" in t["reply"])
    print("056/057 failed publication, retry and historical judgment snapshots passed")


def live(root):
    import time
    bridge = DesktopBridge(SessionStore(initialize_data_dir(root) / "sessions"))
    config = ModelSettings(default_data_dir()).config()
    assert config.key and config.model and config.base_url
    bridge._settings.config = lambda: config
    sid = bridge.create_session()["id"]
    file = bridge.import_material("chart.png", marker_image("CLOSE 120").split(",")[1])
    args = dict(path="rules/演示/交易系统.md", content="R-01 收盘价大于100才符合。")
    bridge._files.execute("write",args,bridge._files.plan("write",args),str(uuid4()))

    def send(text):
        turn = bridge.send(sid,text,False,[file["id"]])["user"]["turn"]
        end = time.monotonic() + 120
        while time.monotonic() < end:
            reply = bridge.reply_state(sid, turn)
            if reply["status"] != "running":
                assert reply["status"] == "complete", reply.get("error")
                return reply
            if reply.get("approval"):
                bridge.decide_file(sid,turn,reply["attempt"],reply["approval"]["id"],True)
            time.sleep(.1)
        raise AssertionError("live review timed out")

    assert send("按规则核对截图")["assessment"]["outcome"] == "接受"
    review = send("收盘复盘：原先的100过于宽松，这笔盘中突破后回落。请将 R-01 改为收盘价大于130才符合。")["close_review"]
    assert review["published"] and "130" in bridge.open_version(review["published"])["content"]
    assert send("按规则核对截图")["assessment"]["outcome"] == "拒绝"
    print("Live model completed judgment, evidence-backed retrospective edit and judgment on v2")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        if "--live" in sys.argv:
            live(Path(folder))
        else:
            with endpoint() as server:
                check(Path(folder),server)
