"""Verify the production Vue bundle and real pywebview memory bridge together."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from support.desktop import DesktopCheck, run_window
from support.endpoint import endpoint, frame, tool
from tradememory.desktop import create_window
from tradememory.models.settings import ModelConfig


def check(root, server):
    window = create_window(root)
    bridge = window._js_api
    bridge._settings.config = lambda: ModelConfig(server.url, "fixture", "loopback-only")
    journal = bridge._journal
    bridge.approval_mode("review")
    show = []
    global_attempts = []
    first = "# 交易习惯\n先确认"
    second = first + "\n再记录"
    def respond(payload):
        last = payload["messages"][-1]
        system = payload["messages"][0]["content"]
        if payload.get("stream"):
            if show:
                args = show.pop()
                return 200, [frame(calls=[tool(0,"show",json.dumps(args),"show")], end="tool_calls")]
            return 200, [frame("收到",end="stop")]
        if "整理交易记忆" in system:
            source = json.loads(last["content"][0]["text"])["source"]
            if global_attempts:
                global_attempts.append(source)
                if len(global_attempts) == 2:
                    return 200, {"choices":[{"message":{"role":"assistant","content":'{"findings":['},"finish_reason":"stop"}]}
                finding = dict(source=source, kind="经历", body="观察箱体", image=None)
                wrapped = "整理如下\n```JSON\n" + json.dumps(dict(findings=[finding])) + "\n```"
                return 200, {"choices":[{"message":{"role":"assistant","content":wrapped},"finish_reason":"stop"}]}
            result = dict(findings=[dict(source=source,kind="偏好",body="先确认")])
        elif "整合交易记忆" in system:
            source = json.loads(last["content"])["notes"][0][0]
            result = dict(observations=[],strategy=first,reason="用户原话",sources=[source])
        else:
            result = dict(risk="low", reason="测试")
        return 200, {"choices":[{"message":{"role":"assistant","content":json.dumps(result)},"finish_reason":"stop"}]}

    server.respond = respond

    def verify():
        t = DesktopCheck(window, root)
        t.setup()
        t.click(".first-steps button")
        t.wait("d().value.includes('交易习惯')")
        t.send("我喜欢先确认")
        t.wait("statusOfReply()==='complete'")
        t.click('[aria-label="归档本次会话的记忆"]')
        t.wait("document.querySelector('.memory-confirm').open")
        t.click(".memory-confirm .primary")
        t.wait("document.querySelector('.progress')?.textContent.includes('已归档')")
        assert bridge.strategy_state()["current"]["content"] == first
        args = dict(path=bridge._files.current()["path"],old_text=first,new_text=second)
        bridge._files.execute("edit", args, bridge._files.plan("edit",args), str(uuid4()))
        t.js("Array.from(document.querySelectorAll('.nav-link')).find(b=>b.textContent.includes('交易策略')).click()")
        t.wait("document.querySelector('.strategy ins')?.textContent.includes('再记录')")
        t.click(".strategy nav button:last-child")
        t.wait("!!document.querySelector('.strategy footer .primary:not(:disabled)')")
        t.click(".strategy footer .primary")
        t.wait("document.querySelector('.strategy footer .primary').textContent==='确认恢复'")
        t.click(".strategy footer .primary")
        t.wait("document.querySelector('.strategy header span').textContent.includes('v3')")
        assert bridge._files.current()["content"] == first
        t.click('.strategy header button')
        t.send("观察箱体")
        t.wait("statusOfReply()==='complete'")
        t.click("#agent-hub")
        t.click("[data-region=memory]")
        t.wait("!!document.querySelector('.memory-options input:not(:disabled)')")
        t.click(".memory-options input")
        t.wait("document.querySelector('.memory-options input').checked")
        t.wait("!!document.querySelector('.memory-options .primary:not(:disabled)')")
        assert bridge.memory_status()["auto"]
        global_attempts.append("start")
        t.click(".memory-options .primary")
        t.wait("document.querySelector('.memory-options dd')?.textContent!=='尚未归档' && "
               "document.querySelector('.memory-options [role=status]')?.textContent.includes('已归档 1 项')")
        assert bridge.memory_status()["last"] and not bridge.memory_status()["pending"]
        assert len(global_attempts) == 3 and global_attempts[1] == global_attempts[2]
        assert sum(n["body"] == "观察箱体" for n in bridge._memory.notes()) == 1
        t.key("Escape", 27)
        t.click(".hub-close")
        t.wait("!document.querySelector('.agent-hub[open]')")
        args = dict(operation="create",symbol="BTC",unit="USDT",pnl=42,day="2026-01-01")
        result = journal.execute(args,journal.plan(args,t.js("current()"),str(uuid4()),set()))
        for view, expected in [("trades","BTC"), ("statistics","42"), ("strategy","再记录")]:
            show.append(dict(view=view,ids=[result["trade_id"]] if view=="trades" else []))
            t.send("展示" + view)
            t.wait("statusOfReply()==='complete'")
            t.wait("lastReply().querySelector('.presentation')?.textContent.includes("+json.dumps(expected)+")")
        print("Desktop memory guide, manual archive, actual version restore, displays and settings passed")

    run_window(window, verify)


if __name__ == "__main__":
    with TemporaryDirectory() as folder, endpoint() as server:
        check(Path(folder), server)
