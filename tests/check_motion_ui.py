"""Exercise motion triggers against the production UI with local, deterministic bridge data."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

bundle = Path(__file__).resolve().parents[1] / "web/dist/index.html"
fixture = """
const historySession = {id:'old', title:'历史复盘', updated:new Date().toISOString()}
const fresh = {...historySession, id:'new', title:'新对话'}
const trade = {trade_id:'btc', symbol:'BTC', day:'2026-11-24', session:'old', turn:'t',
  side:'多', unit:'USDT', entry:68000, exit:68840, pnl:84, tags:['回踩'], files:[], images:[],
  note:'复盘记录：突破后等待回踩，收盘再确认。'}
const reply = {attempt:'one',status:'complete',text:'回踩后收盘确认。', actions:[
  {id:'a',name:'trade_journal',status:'complete',path:'检索交易',trades:[trade]}]}
const archive = {running:false,session:'',completed:0,total:0,pending:3,materials:0,auto:false}
let index = 0
window.fixture={archive,fresh,reply}
const run={session:'old',turn:'t',title:historySession.title,created:historySession.updated,
  attempt:'second',status:'complete',model:'Test',profile:'a',total_ms:850,first_ms:300,
  usage:{total_tokens:120},requests:[{id:'q',kind:'对话',status:'complete',offset_ms:0,
    duration_ms:300,input_count:1,messages:[{role:'user',content:'上次的突破是怎么处理的？'},
      {role:'assistant',content:'回踩后收盘确认。'}]}],
  actions:[{id:'one',name:'memory',status:'complete',result:'完成',offset_ms:320,duration_ms:50}]}
const failed={...run,attempt:'first',status:'failed',error:'超时',first_ms:undefined,
  requests:[],actions:[{id:'two',name:'memory',status:'failed',result:'超时'}]}
window.pywebview={api:{
 run_index:async()=>[run,failed],run_records:async()=>[run,failed],
 list_sessions:async()=>[fresh,historySession],
 get_session:async id=>({turns:id==='old'?[{user:{turn:'t',text:'上次的突破是怎么处理的？'},reply}]:[]}),
 model_settings:async()=>({}), model_profiles:async()=>({active:'',profiles:[]}),
 approval_mode:async()=>'ask',list_trades:async()=>[trade],
 memory_status:async()=>{
   if(!archive.running)return {...archive}
   const completed=[0,2,2,3][index++]
   return {...archive,total:3,completed,running:completed<3,pending:3-completed}
 },
 archive_memory:async()=>{archive.running=true;return {...archive}},
 import_material:async name=>({id:name,name,kind:'image'}),
 read_material:async()=> 'data:image/svg+xml,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="80" height="60"><rect width="80" height="60" fill="#435b59"/></svg>'),
 send:async()=>{throw Error('发送未被接受')}
}}
const animate = Element.prototype.animate
window.plays=[]
Element.prototype.animate=function(frames,timing){
  plays.push([this.getAttribute('class'),timing.duration,timing.delay])
  return animate.call(this,frames,timing)
}
"""


def verify(p):
    p.set_default_timeout(5000)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.add_init_script(fixture)
    p.goto(bundle.as_uri())
    p.wait_for_selector(".thread[aria-current]")
    assert p.evaluate("plays.filter(x=>x[1]===228).map(x=>x[2])") == [0, 24, 48, 72]
    assert p.evaluate("document.activeElement.id==='draft'")
    p.evaluate("document.documentElement.dataset.motion='reduce'")
    p.wait_for_function("!document.getAnimations().length")
    p.evaluate("document.documentElement.dataset.motion='system'")
    p.wait_for_timeout(400)
    p.set_input_files('#composer input[type=file]', [
        dict(name=name, mimeType="image/png", buffer=b"fixture") for name in ("1.png", "2.png")
    ])
    p.wait_for_selector(".draft-files img")
    assert p.evaluate("plays.filter(x=>x[0]==='open-material').length") == 2, p.evaluate("plays")
    p.locator(".open-material").first.click()
    p.wait_for_selector(".original-image img")
    p.wait_for_timeout(250)
    p.keyboard.press("+")
    p.wait_for_function("document.querySelector('.zoom-tools output').textContent==='120%'")
    p.keyboard.press("Escape")
    p.wait_for_function("document.activeElement.classList.contains('open-material')")
    p.wait_for_function("!document.querySelector('body>div[aria-hidden=true]')")
    assert p.evaluate("plays.filter(x=>x[1]===220).length") == 2
    p.fill("#draft", "保留草稿")
    p.keyboard.press("Enter")
    p.wait_for_selector(".toast")
    assert p.input_value("#draft") == "保留草稿"
    assert p.locator(".draft-files img").count() == 2
    p.click(".toast button")
    p.click('[data-session=old]')
    p.wait_for_selector(".trade-links")
    assert not p.evaluate("plays.some(x=>x[0]==='message-source'||x[0]==='reply-text markdown')")
    p.click(".trade-links button")
    p.wait_for_selector(".trade-note")
    assert p.inner_text(".metrics strong >> nth=0") == "+84.00"
    p.wait_for_timeout(850)
    p.keyboard.press("Escape")
    p.click('.journal [aria-label="返回对话"]')
    p.click('[aria-label="归档本次会话的记忆"]')
    p.click('.memory-confirm .outline')
    assert p.evaluate("document.activeElement.ariaLabel==='归档本次会话的记忆'")
    assert not p.evaluate("fixture.archive.running")
    p.click('[data-session=new]')
    p.wait_for_selector(".empty")
    assert p.evaluate("plays.filter(x=>x[1]===228).length") == 4
    assert p.evaluate("plays.filter(x=>x[0]==='open-material').length") == 2
    p.evaluate("""()=>{
        const api=window.pywebview.api
        const {fresh,reply}=window.fixture
        api.send=async(id,text)=>({summary:fresh,user:{turn:'2',text},reply:{...reply,actions:[],text:'',status:'running'}})
        api.reply_state=async()=>reply
    }""")
    p.keyboard.press("Enter")
    p.wait_for_selector('.reply[data-status=complete]')
    assert p.evaluate("plays.filter(x=>x[0]==='message-source'&&x[1]===180).length") == 1
    assert p.evaluate("plays.filter(x=>x[0]==='reply-text markdown').length") == 1
    p.click("#agent-hub")
    p.click("[data-region=memory]")
    p.click(".memory-options .primary")
    p.wait_for_selector(".papers.open")
    assert "/" not in p.inner_text(".memory-options [role=status]")
    p.get_by_text("2 / 3", exact=False).wait_for()
    p.wait_for_timeout(450)
    if os.getenv("TRADEMEMORY_SCREENSHOTS"):
        p.screenshot(path=Path(os.environ["TRADEMEMORY_SCREENSHOTS"]) / "papers.png")
    p.wait_for_selector(".papers.done")
    assert p.inner_text(".memory-options [role=status]") == "已归档 3 项"
    assert p.evaluate("plays.filter(x=>x[1]===160&&x[0]===null).length") == 1
    p.wait_for_timeout(450)
    p.keyboard.press("Escape")
    p.click(".hub-close")
    p.get_by_role("button", name="可观测平台").click()
    p.get_by_role("button", name="首字延迟 P50", exact=False).click()
    p.wait_for_selector(".contributor")
    assert p.locator(".contributor").count() == 1
    p.select_option('[aria-label="时间范围"]', "all")
    movement = p.evaluate("""() => document.querySelector('.ob-chart').getAnimations({subtree:true})
        .filter(a=>a.effect.target.tagName==='I').flatMap(a=>a.effect.getKeyframes())
        .filter(frame=>'transform' in frame || 'height' in frame)""")
    assert not movement, movement
    p.locator("button.ob-entry").first.click()
    p.wait_for_selector(".ob-flow .markdown")
    bars = p.locator("button.ob-track i")
    geometry = bars.evaluate_all("bars=>bars.map(b=>[b.offsetLeft,b.offsetWidth])")
    p.locator("button.ob-track").last.click()
    assert geometry == bars.evaluate_all("bars=>bars.map(b=>[b.offsetLeft,b.offsetWidth])")
    p.click(".ob-all")
    p.wait_for_selector(".ob-flow .related[data-role=tool]")
    assert "回踩后收盘确认" in p.inner_text(".ob-flow")
    p.select_option('[aria-label="切换重试记录"]', "first")
    p.wait_for_selector(".trace-alert")
    assert not bars.count()
    p.click(".ob-attempt .ob-link")
    p.wait_for_function("document.activeElement.id==='message-t'")
    p.emulate_media(reduced_motion="reduce")
    p.evaluate("plays.length=0")
    p.click('[data-session=old]')
    p.click(".trade-links button")
    p.wait_for_selector(".trade-note")
    assert p.evaluate("!plays.length&&!document.getAnimations().length")
    assert not errors, errors
    print("Brand, motion interruption, import, refusal, history, trade, archive and trace passed")


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="msedge", args=["--allow-file-access-from-files"])
        size = dict(width=1152, height=760)
        options = {}
        if os.getenv("TRADEMEMORY_VIDEO"):
            options = dict(record_video_dir=os.environ["TRADEMEMORY_VIDEO"], record_video_size=size)
        context = browser.new_context(viewport=size, reduced_motion="no-preference", **options)
        page = context.new_page()
        verify(page)
        context.close()
        if options:
            page.video.path().replace(Path(options["record_video_dir"]) / "evidence-archive.webm")
        browser.close()
