"""Exercise the real desktop bridge, local journal and loopback model, without user data."""
import base64
import json
import os
import time
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import webview
from PIL import Image, ImageDraw

from check_conversations import DesktopCheck
from check_model_protocol import endpoint, frame, tool, wait
from tradememory.desktop import DesktopBridge, create_window
from tradememory.model_settings import ModelConfig
from tradememory.workspace_files import FileError


def check(root, server):
    window = create_window(root)
    bridge = window._js_api
    bridge._settings.config = lambda: ModelConfig(server.url, "deepseek-flash", "loopback-only", protocol="deepseek")
    bridge.approval_mode("review")
    pending, errors = [], []
    today = date.today().isoformat()

    def respond(payload):
        if not payload.get("stream"):
            assert payload["thinking"]["type"]=="disabled"
            answer = json.dumps(dict(risk="low", reason="fixture"))
            return 200, {"choices":[{"message":{"role":"assistant","content":answer},"finish_reason":"stop"}]}
        assert payload["thinking"]["type"]=="enabled"
        if pending:
            args = pending.pop(0)
            prelude=[]
            if args["operation"]=="get":
                for part in ("测试片段", "一"):
                    chunk=frame()
                    chunk["choices"][0]["delta"]["thinking_content"]=part
                    prelude.append(chunk)
                prelude.append(frame("🔎 先查记录。"))
            if args["operation"]=="update":
                for part in ("测试片段", "二"):
                    chunk=frame()
                    chunk["choices"][0]["delta"]["reasoning_content"]=part
                    prelude.append(chunk)
                prelude.append(frame("现在写入："))
            return 200, [*prelude,frame(calls=[tool(0,"trade_journal",json.dumps(args),str(len(pending)))],end="tool_calls")]
        return 200, [frame("done",end="stop")]

    server.respond = respond

    def verify():
        t = DesktopCheck(window, root)
        def click(text):
            t.js("Array.from(document.querySelectorAll('button')).find(b=>b.textContent.trim()==="+json.dumps(text)+" && b.offsetWidth).click()")
        def complete():
            t.wait("statusOfReply()==='complete'")
        def snap(label):
            if path := os.getenv("TRADEMEMORY_SCREENSHOTS"):
                time.sleep(.65)
                (Path(path)/(label+".png")).write_bytes(base64.b64decode(t.cdp("Page.captureScreenshot")["data"]))
        try:
            t.setup()
            click("复盘库")
            t.wait("document.querySelector('.journal .zero')?.textContent.includes('第一笔')")
            click("对话记单")
            t.wait("d().value.includes('记一单')")
            images=[]
            for n in range(2):
                img = Image.new("RGB",(640,400),"#19262d")
                draw = ImageDraw.Draw(img)
                for x in range(0,640,8):
                    y = 320-x*(.34 if not n else .2)+((x*41)%73)-25
                    color = "#62cdb1" if x%24 else "#e97664"
                    draw.line((x,y-24,x,y+24),fill=color)
                    draw.rectangle((x-2,y-14,x+2,y+14),fill=color)
                buf=BytesIO()
                img.save(buf,format="PNG")
                images.append(bridge.import_material(f"chart{n}.png",base64.b64encode(buf.getvalue()).decode())["id"])
            pending.append(dict(operation="create",symbol="BTC/USDT",unit="USDT",day=today,side="多",
                                entry=95200,exit=96840,pnl=328,tags=["回踩前高"],images=images,cover=images[1]))
            sid=t.js("current()")
            turn=bridge.send(sid,"复盘库记单",False,images)
            wait(lambda:bridge.reply_state(sid,turn["user"]["turn"])["status"]!="running")
            assert bridge.list_trades(), bridge.get_session(sid)["turns"][-1]["reply"]
            item=bridge.list_trades()[0]
            uid=item["trade_id"]
            assert item["cover"]==images[1] and len(item["files"])==2
            journal=bridge._journal
            for i,(name,pnl) in enumerate([("ARB/USDT",-84),("SOL/USDT",128),("SUI/USDT",None)]):
                args=dict(operation="create",symbol=name,unit="USDT",
                          day=(date.today()-timedelta(days=i+1)).isoformat(),side="空",pnl=pnl,
                          tags=["区间突破"],entry=[3680,218.4,4.21][i],exit=[3722,212,4.05][i],
                          images=images[:1] if i==0 else [])
                journal.execute(args,journal.plan(args,sid,str(i),set(images)))
            stat=json.loads(journal.execute(dict(operation="statistics"),{})["data"])[0]
            assert stat["known"]==3 and stat["pnl"]==372 and stat["count"]==4
            alt=dict(operation="create",symbol="TEST",unit="USD",day=today,pnl=100)
            journal.execute(alt,journal.plan(alt,sid,"test",set()))
            assert len(json.loads(journal.execute(dict(operation="statistics"),{})["data"]))==2
            assert len(json.loads(journal.execute(dict(operation="calendar",unit="USDT"),{})["data"]))==4
            click("复盘库")
            t.wait("!!document.querySelector('.range select')")
            t.js("const unit=document.querySelector('.range select');unit.value='USDT';unit.dispatchEvent(new Event('change'))")
            t.wait("document.querySelectorAll('.tile').length===4")
            t.wait("!!document.querySelector('.tile img')")
            for width in (1440,1024,768,390):
                t.cdp("Emulation.setDeviceMetricsOverride",width=width,height=900,deviceScaleFactor=1,mobile=False)
                for name in ("盈亏日历","数据分析","交易收藏"):
                    click(name)
                    time.sleep(.3)
                    assert t.js("document.querySelector('.journal').scrollWidth<=document.querySelector('.journal').clientWidth"),(width,name)
                    if name=="数据分析":
                        assert t.js("getComputedStyle(document.querySelector('.plot')).color===getComputedStyle(document.querySelector('.metrics strong')).color")
                    if width==1440:
                        snap({"盈亏日历":"journal-calendar","数据分析":"journal-analysis","交易收藏":"journal"}[name])
                if width==390:
                    snap("journal-narrow")
            t.cdp("Emulation.clearDeviceMetricsOverride")
            click("盈亏日历")
            t.click(f'.calendar button[aria-label^="{today}"]')
            t.wait("document.querySelectorAll('.tile').length===1")
            t.click("#trade-"+uid)
            t.wait("document.querySelectorAll('.strip button').length===2")
            t.click(".strip button")
            t.click(".large")
            t.wait("!!document.querySelector('.material-viewer[open]')")
            t.key("Escape",27)
            t.wait("!document.querySelector('.material-viewer[open]')")
            click("让 AI 编辑")
            t.wait("!!document.querySelector('#composer .trade-ref')")
            pending.extend([dict(operation="get",trade_id=uid),dict(operation="update",trade_id=uid,revision=1,pnl=350)])
            t.send("改成盈利350")
            complete()
            assert t.js("Array.from(lastReply().querySelectorAll('.stages,.reply-text,.actions'),e=>e.classList[0])")==[
                "stages","reply-text","actions","stages","reply-text","actions","reply-text"]
            t.click(".stages summary")
            assert t.js("document.querySelector('.stages .steps').textContent")=="测试片段一"
            assert t.js("Array.from(lastReply().querySelectorAll('.reply-text'),e=>e.textContent.trim())")==[
                "🔎 先查记录。","现在写入：","done"]
            saved=bridge.get_session(t.js("current()"))["turns"][-1]["reply"]
            assert saved["thoughts"]["0"]["text"]=="测试片段一"
            assert saved["thoughts"]["1"]["text"]=="测试片段二"
            assert t.js("lastReply().querySelectorAll('.stages .steps')[1].textContent")=="测试片段二"
            assert server.requests[-1][2]["messages"][-2]["reasoning_content"]=="测试片段二"
            assert "测试片段二" not in str(bridge.run_records(t.js("current()"),saved["turn"]))
            assert "测试片段一" not in str(server.requests)
            from tradememory.runs import restore_text_offsets
            for action in saved["actions"]:
                action.pop("text_offset")
            restore_text_offsets(bridge._files,t.js("current()"),saved)
            assert [a["text_offset"] for a in saved["actions"]]==[len("🔎 先查记录。"),len("🔎 先查记录。现在写入：")]
            assert any("trade_id="+uid in str(r[2]["messages"]) for r in server.requests)
            assert next(r for r in DesktopBridge(bridge._store).list_trades() if r["trade_id"]==uid)["pnl"]==350, bridge.get_session(t.js("current()"))["turns"][-1]["reply"]
            t.click(".reply button.outline")
            t.wait("document.querySelector('.journal dialog[open]')?.textContent.includes('350.00')")
            click("让 AI 编辑")
            t.wait("!!document.querySelector('#composer .trade-ref')")
            update=dict(operation="update",trade_id=uid,revision=2)
            remove=dict(update,remove_images=[images[1]])
            plan=journal.plan(remove,sid,"remove",set())
            assert plan["sensitive"]
            journal.execute(remove,plan)
            assert json.loads(journal.execute(dict(operation="get",trade_id=uid),{})["data"])["cover"]==images[0]
            try:
                journal.execute(remove,plan)
                raise AssertionError("stale approval accepted")
            except FileError:
                pass
            add=dict(update,revision=3,add_images=[images[1]],cover=images[1])
            journal.execute(add,journal.plan(add,sid,"add",set(images)))
            assert len(json.loads(journal.execute(dict(operation="get",trade_id=uid),{})["data"])["images"])==2
            for approve in (False,True):
                pending.append(dict(operation="delete",trade_id=uid,revision=4))
                t.send("删除这笔交易")
                t.wait("!!lastReply().querySelector('.approval')")
                click("仅批准这次" if approve else "拒绝")
                complete()
                assert len(bridge.list_trades())==(4 if approve else 5)
            assert bridge.read_material(images[0],True)
            pending.append(dict(operation="search"))
            t.send("复盘库里有哪些复盘")
            complete()
            t.wait("lastReply().querySelectorAll('.trade-links button').length===4")
            pending.append(dict(operation="search",symbol="ARBUSDT"))
            t.send("看看ARB那条的详细记录发我")
            complete()
            t.wait("lastReply().querySelector('.trade-links button')?.textContent.includes('ARB/USDT')")
            assert "ARB/USDT" in server.requests[-1][2]["messages"][0]["content"]
            snap("journal-links")
            t.js("lastReply().querySelector('.log-link').click()")
            t.wait("document.querySelector('.logs .ob-flow [data-role=assistant]')?.textContent.includes('done')")
            assert t.js("Array.from(document.querySelectorAll('.logs .ob-flow > li'),el=>el.dataset.role)")==[
                "user","tool","assistant"]
            t.click(".logs .ob-flow .execution summary")
            t.wait("document.querySelector('.logs .ob-flow .arguments')?.textContent.includes('ARB/USDT')")
            snap("journal-flow")
            t.key("Escape",27)
            t.wait("!document.querySelector('.logs[open]')")
            t.js("lastReply().querySelector('.trade-links button').click()")
            t.wait("document.querySelector('.journal dialog[open]')?.textContent.includes('84.00')")
            t.key("Escape",27)
            t.click('.journal [aria-label="返回对话"]')
            t.click('.refresh-title')
            t.wait("document.querySelector('.topbar h1').textContent==='done'")
            t.wait("document.querySelector('.thread[aria-current]').textContent.includes('done')")
            assert bridge.get_session(t.js("current()"))["summary"]["title"] == "done"
            print("Journal desktop, attachment gallery, statistics, reference, persistence and approval passed")
        except Exception as exc:
            errors.append(exc)
        finally:
            window.destroy()
    webview.start(verify,gui="edgechromium")
    if errors:
        raise errors[0]


if __name__=="__main__":
    with TemporaryDirectory() as folder, endpoint() as server:
        check(Path(folder),server)
