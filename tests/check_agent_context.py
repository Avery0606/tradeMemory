"""Prompt invariants, old DB upgrade, archive batches and actual on-wire schema changes."""
import asyncio
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from support.endpoint import endpoint, frame, tool, wait
from tradememory.agent import archive
from tradememory.desktop import DesktopBridge
from tradememory.models.context import estimate
from tradememory.models.settings import ModelConfig
from tradememory.workspace.memory import Memory
from tradememory.workspace.sessions import SessionStore
from tradememory.workspace.storage import initialize_data_dir


def check(root, server):
    bridge = DesktopBridge(SessionStore(initialize_data_dir(root) / "sessions"))
    config = ModelConfig(server.url, "fixture", "local")
    bridge._settings.config = lambda: config
    memory = bridge._memory
    with memory.db() as db:
        db.execute("DROP INDEX notes_scope")
        db.execute("ALTER TABLE notes DROP COLUMN scope")
        db.execute("INSERT INTO notes VALUES ('old','old','偏好','历史普通偏好','[]',0,0,'0')")
    memory = bridge._memory = Memory(bridge._files)
    assert memory.search("历史")[0]["id"] == "old"
    sid = bridge.create_session()["id"]
    source = sid + "/" + str(uuid4())
    memory.edit(dict(operation="remember", scope="profile", body="称呼小杉"), source, None)
    uid = memory.notes()[0]["id"]
    for op, expected in (("mute", False), ("unmute", True), ("correct", True), ("forget", False)):
        memory.edit(dict(operation=op, id=uid, body="改称小禾"), source, memory.settings()["epoch"])
        profile = memory.snapshot()[0]
        assert bool(profile) == expected
        if op == "correct":
            assert profile == ["改称小禾"]
    with memory.db() as db:
        memory.insert(db, "copy", "偏好", "改称小禾", [], scope="profile")
        memory.insert(db, "auto", "观察", "未经证实的推测", [], scope="profile")
        for i in range(50):
            memory.insert(db, str(i), "偏好", str(i) + "习惯" * 50, [], manual=True)
    assert not memory.snapshot()[0]
    memory.edit(dict(operation="remember", scope="pinned", body="必须保留的偏好"), source,
                memory.settings()["epoch"])
    path = "rules/样本/交易系统.md"
    args = dict(path=path, content="核心理念：先确认\nR-01 机密阈值734\n" + "样本" * 4000)
    files = bridge._files
    files.execute("write", args, files.plan("write", args), str(uuid4()))
    sent = []
    def respond(payload):
        messages = payload["messages"]
        names = {t["function"]["name"] for t in payload["tools"]}
        sent.append((messages[0]["content"], names))
        if messages[-1]["content"] == "查看案例":
            return 200, [frame(calls=[tool(0,"load_skill",'{"skill":"case-retrieval"}',"c")], end="tool_calls")]
        return 200, [frame("ok", end="stop")]
    server.respond = respond
    def send(text):
        turn = bridge.send(sid, text, False)["user"]["turn"]
        wait(lambda: bridge.reply_state(sid, turn)["status"] != "running")
        assert bridge.reply_state(sid, turn)["status"] == "complete"
        return turn
    with patch.object(memory, "search", side_effect=AssertionError), patch.object(
            bridge._journal, "list", side_effect=AssertionError):
        for text in ("hi", "随机字串-45", "讨论止损", "查看案例", "另一个话题"):
            turn = send(text)
    assert len(sent) == 6 and len({prompt for prompt, _ in sent}) == 1
    prompt = sent[0][0]
    assert estimate(prompt) <= 2000 and "必须保留的偏好" in prompt and "先确认" in prompt
    assert not any(token in prompt for token in ("734", sid, "改称小禾", "未经证实", "历史普通偏好"))
    base = {"read", "load_skill", "search_memory", "discover_tools"}
    assert all(names == base for _, names in sent[:4] + sent[-1:])
    assert sent[4][1] == base | {"trade_journal", "show"}
    budget = bridge.run_records(sid, turn)[0]["requests"][0]["budget"]
    assert set(budget["tool_names"]) == base and len(budget["system_sections"]) == 7
    assert budget["tool_definitions"] > 0
    print("Old DB, suppression, active scope, stable system, lazy tools and request trace passed")


async def test_pages():
    config = ModelConfig("local", "fixture", "local", limit=6000)
    notes = [dict(source=str(i), body="重复样本" * 100, kind="经历", manual=False) for i in range(50)]
    seen = []
    async def output(config, instruction, content, schema):
        rows = json.loads(content)["notes"]
        ids = [row[0] for row in rows]
        seen.extend(ids)
        if len(ids) == 1:
            return schema(observations=[])
        return schema(observations=[dict(body="有依据", sources=ids[:2]),
                                    dict(body="无依据", sources=[ids[0], "invalid"])],
                      strategy=ids[0], reason="不一致", sources=ids[:1])
    with patch.object(archive, "archive_output", output):
        patterns, draft, count = await archive.synthesize(config, {"content": ""}, [], notes)
    assert count > 1 and draft is None and seen == [str(i) for i in range(50)]
    assert len(patterns) == 1 and len(patterns[0]["evidence"]) == 14
    print("Complete bounded archive pagination, cross-page dedup and conflicting proposals passed")


if __name__ == "__main__":
    with TemporaryDirectory() as folder, endpoint() as server:
        check(Path(folder), server)
    asyncio.run(test_pages())
