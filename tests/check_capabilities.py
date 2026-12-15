"""Agent controls on the real dispatch path, isolated Chat Completions and MCP servers."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from support.endpoint import endpoint, frame, tool, wait
from tradememory.desktop import DesktopBridge
from tradememory.models.client import marker_image
from tradememory.models.settings import ModelConfig
from tradememory.workspace.sessions import SessionStore
from tradememory.workspace.storage import initialize_data_dir


def check(root, model, local):
    def start():
        bridge = DesktopBridge(SessionStore(initialize_data_dir(root) / "sessions"))
        bridge._settings.config = lambda: ModelConfig(model.url, "fixture", "fixture-key")
        return bridge

    bridge = start()
    default = bridge.agent_preferences()
    assert len(default["skills"]) == 9 and len(default["tools"]) == 9
    assert not default["values"]["mcp"] and "error" in bridge.dictate_once()
    for patch in ({"mcp":"http://example.org/mcp"}, {"mcp":"http://127.0.0.1:8080/mcp?token=bad"},
                  {"style":"arbitrary"}, {"disabled_tools":["unknown"]}, {"visual":1}):
        assert "error" in bridge.agent_preferences(patch)
    assert bridge.agent_preferences() == default
    prefs = dict(disabled_skills=["case-retrieval"], disabled_tools=["write","read"],
                 style="brief",visual=False,dictate=True,speak=True,mcp=local.url)
    assert bridge.agent_preferences(prefs)["values"] == prefs
    bridge = start()
    assert bridge.agent_preferences()["values"] == prefs
    sid = bridge.create_session()["id"]
    image = bridge.import_material("fixture.png", marker_image("A").split(",")[1])
    ref = bridge.send(sid,"核对截图",False,[image["id"]])["user"]["turn"]
    wait(lambda: bridge.reply_state(sid,ref)["status"]=="failed")
    assert not model.requests and "截图识别" in bridge.reply_state(sid,ref)["error"]

    def respond(payload):
        last = payload["messages"][-1]
        if last["role"] == "user":
            name, args = {
                "禁用技能":("load_skill",{"skill":"case-retrieval"}),
                "发现":("discover_tools",{"group":"files"}),
                "禁用工具":("write",{"path":"reviews/a.md","content":"test"}),
                "外部":("mcp",{"tool":"fixture","arguments":{"value":"hi"}}),
            }[last["content"]]
            return 200,[frame(calls=[tool(0,name,json.dumps(args),"c")],end="tool_calls")]
        return 200,[frame("ok",end="stop")]

    def rpc(data):
        method = data["method"]
        if method == "notifications/initialized":
            return 202,{}
        result = {"initialize":{"protocolVersion":"2025-06-18"},
                  "tools/list":{"tools":[{"name":"fixture","inputSchema":{"type":"object"}}]},
                  "tools/call":{"content":[{"type":"text","text":"confirmed"}]}}[method]
        return 200,dict(jsonrpc="2.0",id=data["id"],result=result)

    model.respond = respond
    local.respond = rpc
    assert bridge.inspect_mcp(local.url) == {"tools":["fixture"]}
    assert all(not auth for _,auth,_ in local.requests)
    assert [row[-1]["method"] for row in local.requests]==["initialize","notifications/initialized","tools/list"]

    def send(text, approve=None):
        uid = bridge.send(sid,text,False)["user"]["turn"]
        state = lambda: bridge.reply_state(sid,uid)
        if approve is not None:
            wait(lambda: "approval" in state())
            card = state()["approval"]
            assert card["path"] == local.url and "hi" in card["preview"]
            assert bridge.decide_file(sid,uid,card["attempt"],card["id"],approve)["ok"]
        wait(lambda: state()["status"]!="running")
        assert state()["status"]=="complete",state().get("error")
        return model.requests[-1][-1]

    for text in ("禁用技能","禁用工具","发现"):
        payload = send(text)
        names = {t["function"]["name"] for t in payload["tools"]}
        loader = next(t["function"] for t in payload["tools"] if t["function"]["name"]=="load_skill")
        assert "case-retrieval" not in loader["parameters"]["properties"]["skill"]["enum"]
        assert "read" not in names and "write" not in names
        system = payload["messages"][0]["content"]
        assert "用简洁中文回复" in system and "case-retrieval " not in system
        if text == "发现":
            assert "edit" in names
        else:
            assert "停用" in payload["messages"][-1]["content"]
    bridge.approval_mode("review")
    send("外部",False)
    assert len(local.requests)==3
    result = send("外部",True)
    assert "confirmed" in result["messages"][-1]["content"]
    assert local.requests[-1][-1]["params"]=={"name":"fixture","arguments":{"value":"hi"}}
    assert bridge.agent_preferences(default["values"]) == default
    assert start().agent_preferences() == default
    print("Agent preferences, restart, image gate, disabled skills/tools, style, MCP listing, rejection and approval passed")


if __name__=="__main__":
    with TemporaryDirectory() as folder, endpoint() as model, endpoint() as local:
        check(Path(folder),model,local)
