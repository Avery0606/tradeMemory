"""Chapter five regressions using an isolated workspace and loopback model."""
import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from support.endpoint import endpoint, frame, tool, wait
from tradememory.workspace import files as workspace_files
from tradememory.desktop import DesktopBridge
from tradememory.models.settings import ModelConfig
from tradememory.workspace.sessions import SessionStore
from tradememory.workspace.storage import initialize_data_dir
from tradememory.workspace.files import FileError


def verify(root, server):
    store = SessionStore(initialize_data_dir(root) / "sessions")
    bridge = DesktopBridge(store)
    bridge._settings.config = lambda: ModelConfig(server.url, "fixture", "loopback-only")
    files = bridge._files
    a, b = [bridge.create_session()["id"] for _ in range(2)]
    main = "rules/样例/交易系统.md"
    content = "# 系统\nR-01 验证两根K线\n尾标记"
    plan = []
    risk = ["low", "普通工作区笔记"]
    secret = "sample-secret-value"
    (root / ".env").write_text("ID=first\nKEY=" + secret)

    def respond(payload):
        if not payload.get("stream"):
            assert "tools" not in payload and secret not in str(payload)
            body = json.dumps(dict(zip(("risk", "reason"), risk))) if risk else "?"
            return 200, {"choices": [{"message": {"role":"assistant", "content":body}, "finish_reason":"stop"}],
                         "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10}}
        if payload["messages"][-1]["role"] == "user" and plan:
            calls = [tool(i, name, json.dumps(args), str(i)) for i, (name,args) in enumerate(plan)]
            plan.clear()
            return 200, [frame(calls=calls, end="tool_calls")]
        if secret in str(payload):
            return 200, [frame("sample-secret-"),frame("value", end="stop")]
        return 200, [frame("done", end="stop")]

    server.respond = respond

    def send(*calls, session=a, judgment=False):
        plan.extend(calls)
        turn = bridge.send(session, "准备资料", False, [], judgment)["user"]["turn"]
        return lambda: bridge.reply_state(session, turn)

    def card(state):
        wait(lambda: state().get("approval") or state()["status"] != "running")
        assert "approval" in state(), ascii(state())
        return state()["approval"]

    def decide(c, ok):
        return bridge.decide_file(c["session"], c["turn"], c["attempt"], c["id"], ok)

    def finish(state):
        wait(lambda: state()["status"] != "running")
        return state()

    def commit(op, **args):
        return files.execute(op, args, files.plan(op, args), str(uuid4()))

    assert files.current()["path"] == "" and bridge.approval_mode() == "ask"
    state = send(("write", dict(path=main, content=content)))
    c = card(state)
    assert c["preview"] == content and not (root / main).exists()
    assert "整理已有方法" in server.requests[-1][2]["messages"][0]["content"]
    assert finish(send(session=b))["status"] == "complete"
    assert "error" in bridge.decide_file(b, c["turn"], c["attempt"], c["id"], True)
    bridge.approval_mode("review")
    assert card(state)["id"] == c["id"] and not (root / main).exists()
    assert decide(c, True)["ok"] and "error" in decide(c, True)
    assert finish(state)["actions"][0]["decision"] == "本人批准"
    prompt = server.requests[-1][2]["messages"][0]["content"]
    assert content not in prompt and main in prompt and "v1" in prompt and "整理已有方法" not in prompt
    first = bridge.versions()[0]
    assert bridge.open_version(first["id"])["content"] == content
    restarted = DesktopBridge(store)
    assert restarted.approval_mode() == "review" and restarted._files.current()["version"] == "v1"
    print("036 prompt transition, workspace persistence, 039 approval identity and 040 session isolation passed")

    risk[:] = ["low", "纠错"]
    edit = ("edit", dict(path=main, old_text="两根", new_text="一根"))
    reply = finish(send(edit, judgment=True))
    assert reply["rules_version"] == "v1" and prompt == server.requests[-1][2]["messages"][0]["content"]
    assert files.current()["version"] == "v2" and "一根" in files.current()["content"]
    assert finish(send(("write", dict(path="reviews/n.md", content="复盘"))))["actions"][0]["decision"] == "自动放行"
    restore = ("edit", dict(path=main, old_text="一根", new_text="两根"))
    for ok in (False, True):
        s = send(restore)
        assert decide(card(s), ok)["ok"]
        assert finish(s)["actions"][0]["status"] == ("complete" if ok else "failed")
    assert files.current()["version"] == "v3"
    for op in [("edit",dict(path=main, old_text=content,new_text="  ")), ("delete",dict(path=main))]:
        s = send(op)
        assert card(s)["risk"] == "high"
        decide(card(s), False)
        assert finish(s)["actions"][-1]["status"] == "failed"
    for ok in (False, True):
        start = len(server.requests)
        s = send(("read", dict(path=".env", locator=2)))
        c = card(s)
        assert secret not in str(c) and c["line"] == 2 and c["endpoint"] == server.url
        assert decide(c, ok)["ok"]
        reply = finish(s)
        assert secret not in str(reply)
        record, = bridge.run_records(a, c["turn"])
        assert secret not in str(record) and record["wait_ms"] > 0
        assert any(r["kind"] == "风险审核" and r["usage"]["total_tokens"] == 10 for r in record["requests"])
        assert (secret in str(server.requests[start:])) == ok
        if ok:
            assert "ID=first" not in str(server.requests[start:])
    assert secret not in store.path(a).read_text(encoding="utf-8")
    print("036 pinned judgment, 039 low/high decisions and sensitive read redaction, 041 version restore passed")

    bridge.approval_mode("ask")
    s = send(("read",dict(path=main)),edit,("write",dict(path="notes/n.md",content="batch")))
    for name in ("read","edit","write"):
        c = card(s)
        wait(lambda: s().get("approval", {}).get("tool") == name)
        decide(card(s), True)
    assert [act["name"] for act in finish(s)["actions"]] == ["read","edit","write"]
    assert [m["tool_call_id"] for m in server.requests[-1][2]["messages"] if m["role"]=="tool"] == ["0","1","2"]

    write = ("write",dict(path="notes/conflict.md",content="stale"))
    s = send(write)
    c = card(s)
    commit("write",path=write[1]["path"], content="newer")
    decide(c, True)
    assert finish(s)["actions"][0]["status"] == "failed" and (root / write[1]["path"]).read_text() == "newer"
    s = send(("delete",dict(path=main)))
    c = card(s)
    orphan = restarted.get_session(a)["turns"][-1]["reply"]
    assert orphan["status"] == "failed" and "approval" not in orphan
    assert bridge.stop(a,c["turn"],c["attempt"])["status"] == "stopped" and "error" in decide(c,True)
    assert (root / main).exists()
    s = send(("read",dict(path=main)))
    c = card(s)
    bridge._shutdown()
    assert "error" in decide(c, True)
    plan.append(("read",dict(path=main)))
    retry = bridge.retry(a,c["turn"])
    new = card(s)
    assert new["id"] != c["id"] and retry["attempt"] == new["attempt"]
    decide(new,True)
    assert finish(s)["status"] == "complete"
    print("040 ordered batch, stale decision, stop/restart/retry and 041 concurrent edit conflict passed")

    bridge.approval_mode("review")
    risk.clear()
    s = send(("read",dict(path=main)))
    assert card(s)["risk"] == "unknown"
    decide(card(s),False)
    finish(s)
    invalid = ["../x.md","C:/x.md","rules/*","sessions/one.jsonl","settings.json","notes","CON.md"]
    for path in invalid:
        try:
            files.plan("delete",dict(path=path))
        except (FileError, OSError):
            continue
        raise AssertionError(path)
    for name, args in [("write",dict(path=main,content="x")), ("edit",dict(path=main,old_text="missing",new_text="x")),
                       ("write",dict(path="notes/bad.md",content="material:missing"))]:
        try:
            files.plan(name,args)
        except FileError:
            continue
        raise AssertionError(name)
    material = bridge.import_material("证据.txt", base64.b64encode("相同\n相同".encode()).decode())
    ref = "material:" + material["id"]
    for n in (1, 2):
        result = commit("read", path=ref + "#L" + str(n))
        assert result["data"] == "相同" and result["line"] == n
    for row in bridge.get_session(a)["turns"][:2]:
        source = "message:" + a + "/" + row["user"]["turn"]
        assert bridge.open_source(source)["message"] == row["user"]["id"]
    try:
        files.plan("write", dict(path="reviews/invalid.md", content=ref + "#L3"))
    except FileError:
        pass
    else:
        raise AssertionError("Invalid line accepted")
    review = commit("write", path="reviews/cited.md", content="# 摘要\n标签：入场\n" + ref + "#L2 " + source)
    snapshot = restarted.open_version(review["version"]["id"])
    assert snapshot["sources"] == [ref + "#L2", source]
    assert restarted.open_source(snapshot["sources"][0])["line"] == 2

    def reject_edit(path, old, new):
        original = (root / path).read_bytes()
        try:
            files.plan("edit",dict(path=path, old_text=old,new_text=new))
        except FileError:
            pass
        else:
            raise AssertionError("Ambiguous edit accepted")
        assert original == (root / path).read_bytes()

    commit("write",path="notes/two.md",content="K K")
    reject_edit("notes/two.md","K","B")
    alias = root / "notes/alias.md"
    alias.hardlink_to(root / main)
    try:
        try:
            files.plan("read",dict(path="notes/alias.md"))
        except FileError:
            pass
        else:
            raise AssertionError("Hard link accepted")
    finally:
        alias.unlink()
    assert files.plan("delete",dict(path=main.upper()))["sensitive"]
    print("037 exact sources, Windows aliases and 038 evidence validation and durable review passed")
    current = files.current()
    original_publish = workspace_files.put_json
    for after_commit in (False, True):
        uid = str(uuid4())
        args = dict(path=main, old_text="一根", new_text="三根")
        proposal = files.plan("edit",args)

        def interrupt(path, value):
            if path.name != "index.json":
                return original_publish(path,value)
            if after_commit:
                original_publish(path,value)
            raise OSError("simulated interruption")

        with patch.object(workspace_files,"put_json",interrupt):
            try:
                files.execute("edit",args,proposal,uid)
            except OSError:
                pass
        recovered = restarted._files.current()
        assert ("三根" in recovered["content"]) == after_commit
        assert any(v["id"] == uid for v in bridge.versions()) == after_commit
        if after_commit:
            count = len(bridge.versions())
            assert files.execute("edit", args, proposal, uid)["version"]["id"] == uid
            assert len(bridge.versions()) == count
    commit("delete",path=main)
    assert not files.current()["path"]
    commit("write",path=main,content=current["content"])
    (root / main).unlink()
    before = len(server.requests)
    assert "恢复原文件" in finish(send())["error"] and len(server.requests) == before
    (root / main).write_text("  ",encoding="utf-8")
    assert finish(send())["status"] == "complete" and "整理已有方法" in server.requests[-1][2]["messages"][0]["content"]
    server.respond = lambda p: (400, {"error":{"code":"context_length_exceeded","message":"too many tokens"}})
    assert "上下文长度" in finish(send())["error"]
    print("036 invalid/blank/oversize systems, 037 invalid targets, 039 uncertain review, 041 crash recovery passed")


if __name__ == "__main__":
    with TemporaryDirectory() as directory, endpoint() as server:
        verify(Path(directory),server)
