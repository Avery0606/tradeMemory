"""Whole-document editing, provenance, isolation, restart and model drafts."""
from pathlib import Path
from tempfile import TemporaryDirectory

from support.endpoint import endpoint
from tradememory.agent.context import sections
from tradememory.desktop import DesktopBridge
from tradememory.models.settings import ModelConfig
from tradememory.workspace.sessions import SessionStore
from tradememory.workspace.storage import initialize_data_dir


def check(root, server):
    store = SessionStore(initialize_data_dir(root) / "sessions")
    bridge = DesktopBridge(store)
    memory = bridge._memory
    with memory.db() as db:
        memory.insert(db, "trade:1", "经历", "等待收盘后入场。", ["trade:1"])
        memory.insert(db, "session/a", "偏好", "只看日线。", ["session/a"])
        memory.insert(db, "session/b", "偏好", "称呼小杉。", ["session/b"], scope="profile")
        memory.insert(db, "session/c", "偏好", "已停用内容", [], muted=True)
    main, user, history = bridge.memory_library()
    assert "称呼" in user["body"] and "入场" in history["body"]
    assert "日线" in main["body"] and "已停用" not in str([main, user, history])
    assert bridge.save_memory_document("../USER.md", "禁止跨路径", main["version"]).get("error")
    original = "## 交易计划\n\n只看日线。\n\n## 复盘\n\n**先核实**，再记录。\n\n" + "长段落。" * 90
    saved = bridge.save_memory_document("MEMORY.md", original, main["version"])["document"]
    assert saved["body"] == original
    assert memory.search("日线")[0]["source"] == "session/a"
    assert "先核实" in sections(memory, bridge._files.current())["MEMORY"]
    assert bridge.save_memory_document("MEMORY.md", "", main["version"]).get("error")
    assert DesktopBridge(store).memory_library()[0] == saved
    assert bridge.memory_library()[1:] == [user, history]
    bridge._settings.config = lambda: ModelConfig(server.url, "fixture", "local")
    draft = "## 交易计划\n\n不只看日线。"
    server.respond = lambda payload: (200, {"choices": [
        {"message": {"role": "assistant", "content": draft}, "finish_reason": "stop"}]})
    result = bridge.rewrite_memory_document("MEMORY.md", original, "修正周期")
    assert result == {"body": draft}, result
    request = server.requests[-1][-1]
    assert "tools" not in request and "称呼小杉" not in str(request) and "等待收盘" not in str(request)
    assert bridge.memory_library()[0] == saved
    server.respond = lambda payload: (200, {"choices": [
        {"message": {"role": "assistant", "content": "截断"}, "finish_reason": "length"}]})
    assert bridge.rewrite_memory_document("MEMORY.md", original, "改写").get("error")
    assert bridge.memory_library()[0] == saved
    updated = bridge.save_memory_document("MEMORY.md", draft, saved["version"])["document"]
    assert memory.snapshot()[1] == ["不只看日线。"]
    assert memory.stale_evidence(["session/a"]) == ["session/a"]
    memory.edit(dict(operation="remember", body="记录周期。"), "session/new", memory.settings()["epoch"])
    assert "记录周期。" in bridge.memory_library()[0]["body"]
    assert bridge.save_memory_document("MEMORY.md", "", updated["version"]).get("error")
    current = bridge.memory_library()[0]
    assert not bridge.save_memory_document("MEMORY.md", "", current["version"])["document"]["body"]
    assert not memory.snapshot()[1] and memory.snapshot()[0] == ["称呼小杉。"]
    print("Document round trip, isolation, source tracking, conflicts and draft-only AI passed")


if __name__ == "__main__":
    with TemporaryDirectory() as folder, endpoint() as server:
        check(Path(folder), server)
