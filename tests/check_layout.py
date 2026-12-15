"""Visual regression smoke test for the production bundle. Uses only isolated browser fixtures."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright

bundle = Path(__file__).resolve().parents[1] / 'web/dist/index.html'
with TemporaryDirectory() as folder, sync_playwright() as driver:
    folder = os.getenv("TRADEMEMORY_SCREENSHOTS", folder)
    args = ['--allow-file-access-from-files']
    if os.getenv('TRADEMEMORY_NO_WEBGL'):
        args.append('--disable-webgl')
    browser = driver.chromium.launch(channel='msedge', args=args)
    page = browser.new_page(reduced_motion='reduce')
    page.clock.set_fixed_time('2026-11-24T10:15:00+08:00')
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.add_init_script("""const session={id:'a',title:'收盘复盘',updated:new Date().toISOString()}
    const run={session:'a',title:session.title,created:session.updated,turn:'b',attempt:'c',status:'complete',
      model:'Test',profile:'a',total_ms:850,first_ms:300,usage:{total_tokens:120},requests:[],
      actions:[{id:'one',name:'read',status:'complete',result:'完成',offset_ms:320,duration_ms:50}]}
    const values={visual:true,dictate:false,speak:false,style:'default',disabled_tools:[],disabled_skills:[],mcp:''}
    window.pywebview={api:{
      agent_preferences:async patch=>({values:Object.assign(values,patch),skills:{review:'收盘复盘'},tools:{read:'读取文档'}}),
      inspect_mcp:async()=>({tools:['fixture']}),
      is_maximized:async()=>false,
      window_action:async action=>{window.action=action},
      close_preference:async()=> 'ask',
      memory_library:async()=>['MEMORY.md','USER.md','EXPERIENCE.md'].map(name=>({name,version:'v',body:'## 交易偏好\\n\\n先确认收盘。'})),
      rewrite_memory_document:async()=>({body:'## 改写草稿'}),
      save_memory_document:async(name,body)=>({document:{name,body,version:'v2'}}),
      strategy_state:async()=>({current:{id:'two',version:'v2'},versions:[
        {id:'two',version:'v2',origin:'AI 自动整理',updated:session.updated,reason:'按照用户反思补充确认条件'},
        {id:'one',version:'v1'}]}),
      open_version:async id=>({id,content:'# 我的交易策略\\n'+(id==='two'?'等待确认':'先观察')}),
      strategy_diff:async()=>[{kind:'修改',before:'先观察',after:'等待确认'}],
      decide_strategy:async(op,base,target)=>{window.restore=[op,base,target];return {ok:true}},
      approval_mode:async()=> 'ask', echo:async value=>value,
      versions:async()=>[],
      storage_location:async()=>({root:'C:/TradeMemory',enabled:true,pending:'',notice:''}),
      change_location:async cancel=>({root:'C:/TradeMemory',enabled:true,pending:cancel?'':'D:/'+'资料'.repeat(50),notice:''}),
      memory_status:async()=>({auto:false,pending:3,materials:1}),
      archive_memory:async()=>({running:false,completed:3,total:3,pending:0,materials:0}),
      auto_memory:async auto=>({auto,pending:3,materials:1}),
      list_sessions:async()=>[session], get_session:async()=>({turns:[{user:{turn:'b',text:'回顾今天的交易'},reply:{...run,
        memory_refs:["msg1","trade:t","version:v","material:m"],
        actions:[{...run.actions[0],name:'search_memory',text_offset:2},
          {id:'two',name:'show',status:'complete',text_offset:2,display:{statistics:[{unit:'USDT',known:0,count:1,wins:0,losses:0,pnl:'0'}]}}],
        text:'📎好## 复盘\\n已经完成。',stages:['已加载 1 个附件'],thoughts:{0:{text:'测试模型输出',summary:false}}}}]}),
      run_index:async()=>[run],run_records:async()=>[run],model_settings:async()=>({}),
      model_profiles:async()=>({active:'a',profiles:[{id:'a',label:'用于测试超长模型名称的配置 · Very long model name for narrow screens',model:'Test',protocol:'deepseek',efforts:['high'],effort:'high'}]}),
      update_profile:async(action,values)=>({active:'a',profiles:[{id:'a',label:'用于测试超长模型名称的配置 · Very long model name for narrow screens',model:'Test',protocol:'deepseek',efforts:['off','high','max'],...values}]})
    }}""")
    page.goto(bundle.as_uri())
    page.set_default_timeout(4000)
    page.locator('.reply').wait_for()
    assert not page.locator('.reply .references, .reply summary:has-text("相关资料")').count()
    assert 'NaN' not in page.locator('.presentation').inner_text()
    assert page.locator('.reply-text').first.inner_text() == '📎好'
    assert page.locator('.actions').first.inner_text().startswith('检索记忆')
    assert page.locator('.actions + .presentation + .reply-text h2').inner_text() == '复盘'
    def check(label):
        page.wait_for_timeout(120)
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), label
        assert not errors, errors
        page.screenshot(caret='hide', animations='disabled', path=str(Path(folder)/f'{label}.png'))
    for width in [1440,1024,768,390]:
        page.set_viewport_size(dict(width=width,height=820))
        page.locator('#draft').fill('保留输入')
        check(f'chat{width}')
        assert page.locator('.compose-tools').evaluate('e=>e.scrollWidth<=e.clientWidth')
        assert page.locator('.selector span').evaluate('e=>e.clientWidth>40')
        page.locator('.selector').click()
        page.keyboard.press('Escape')
        page.locator('.thinking-trigger').click()
        check(f'thinking{width}')
        assert page.locator('.thinking-menu').evaluate('e=>e.getBoundingClientRect().right<=innerWidth')
        page.locator('[data-effort=off]').click()
        page.locator('.thinking-trigger[aria-label*="关闭"]').wait_for()
        page.locator('.thinking-trigger').click()
        page.locator('[data-effort=high]').click()
        page.locator('.thinking-trigger[aria-label*="高"]').wait_for()
        page.locator('.reply').hover()
        page.locator('.log-link').click()
        page.locator('.logs .ob-track').first.wait_for()
        check(f'drawer{width}')
        page.keyboard.press('Escape')
        if width<800:
            page.locator('#nav-toggle').click()
        page.get_by_role('button',name='可观测平台',exact=True).click()
        page.locator('.ob-metrics').wait_for()
        check(f'ob{width}')
        assert page.evaluate('document.querySelector(".ob-page").scrollWidth<=document.querySelector(".ob-page").clientWidth'), width
        for tab in page.locator('.ob-page .ob-tabs button').all():
            tab.click()
            assert not errors, errors
        page.locator('.ob-page .ob-tabs button').first.click()
        page.locator('[aria-label=返回对话]').click()
        assert page.locator('#draft').input_value()=='保留输入'
        if width<800:
            page.locator('#nav-toggle').click()
        page.locator('#model-settings').click()
        check(f'settings{width}')
        assert page.locator('.model-settings .tabs').evaluate('e=>e.scrollWidth<=e.clientWidth')
        page.locator('[data-tab=general]').click()
        assert page.locator('.model-settings .tabs button').count()==2
        assert not page.locator('.model-settings #approval-mode, .model-settings #model-name, .model-settings .library-open').count()
        check(f'general{width}')
        page.locator('.shortcuts summary').click()
        page.locator('.shortcuts kbd').first.wait_for()
        page.locator('.shortcuts summary').click()
        page.locator('[data-tab=data]').click()
        page.get_by_role('button',name='选择文件夹').click()
        page.get_by_text('关闭所有窗口后重新启动',exact=False).wait_for()
        check(f'storage{width}')
        page.get_by_role('button',name='取消迁移').click()
        page.get_by_role('button',name='选择文件夹').wait_for()
        page.keyboard.press('Escape')
        page.locator('#agent-hub').click()
        assert page.locator('[data-region]').count()==6
        page.wait_for_function("""() => [...document.querySelectorAll('.agent-hub img, .agent-hub canvas')]
          .some(e=>e instanceof HTMLImageElement ? e.naturalWidth>0 : getComputedStyle(e).visibility==='visible')""")
        check(f'hub{width}')
        if '--disable-webgl' in args:
            assert page.locator('.lens img').is_visible()
        box = page.locator('.cortex .model').bounding_box()
        x,y = box['x']+box['width']/2,box['y']+box['height']/2
        page.mouse.move(x,y)
        page.mouse.down()
        page.mouse.move(x+72,y)
        page.mouse.up()
        page.get_by_role('button',name='回到正面').click()
        page.mouse.click(x+box['width']*1.44/6.5,y-box['height']*.06/6.5)
        page.locator('.library-open').wait_for()
        page.locator('.hub-back').click()
        for area in ('input','output','skills','tools','model'):
            page.locator(f'[data-region={area}]').click()
            assert page.locator('.inspector').evaluate('e=>e.scrollWidth<=e.clientWidth')
            if area=='tools':
                page.locator('#approval-mode:enabled').wait_for()
                page.get_by_label('MCP 地址').fill('http://127.0.0.1:8000/mcp')
                page.get_by_text('查看工具',exact=True).click()
                page.get_by_text('可用工具 · fixture').wait_for()
                page.get_by_label('MCP 地址').fill('')
            if area=='model':
                check(f'model{width}')
                page.locator('.inspector .thinking-trigger').click()
                page.locator('.inspector [data-effort=off]').click()
                page.locator('.inspector .thinking-trigger[aria-label*="关闭"]').wait_for()
                break
            page.locator('.inspector input[type=checkbox]').first.click()
            page.locator('.hub-back').click()
        page.locator('[data-tab=diagnostics]').click()
        page.locator('#probe-submit').click()
        assert page.locator('#probe-result').inner_text() == 'TradeMemory'
        check(f'diagnostics{width}')
        page.locator('.hub-back').click()
        page.locator('[data-region=memory]').click()
        page.locator('.memory-options input').check()
        page.locator('.memory-options .primary').click()
        page.get_by_text('已归档 3 项').wait_for()
        page.locator('.library-open').click()
        page.locator('.library .markdown h2').wait_for()
        check(f'memory{width}')
        page.locator('.library nav button').nth(1).click()
        page.locator('.library .actions button').first.click()
        page.locator('.library textarea').fill('## 新标题')
        page.locator('.library .actions button').first.click()
        assert page.locator('.library .markdown h2').inner_text()=='新标题'
        page.locator('.library form input').fill('改写')
        page.locator('.library form button').click()
        page.get_by_text('改写草稿',exact=True).wait_for()
        page.get_by_text('撤销改写',exact=True).click()
        assert page.locator('.library .markdown h2').inner_text()=='新标题'
        page.locator('.library .actions .primary').click()
        page.get_by_text('已保存',exact=True).wait_for()
        page.keyboard.press('Escape')
        page.keyboard.press('Escape')
        page.locator('.hub-close').click()
        page.get_by_role('button',name='交易策略',exact=True).click()
        page.locator('.strategy ins').wait_for()
        check(f'strategy{width}')
        assert page.locator('.strategy-body').evaluate('e=>e.scrollWidth<=e.clientWidth')
        page.locator('.strategy nav button').last.click()
        page.locator('.strategy footer .primary').click()
        page.locator('.strategy footer .primary').click()
        page.wait_for_function('window.restore?.join() === "restore,two,one"')
        page.keyboard.press('Escape')
        page.keyboard.press('Control+k')
        page.locator('.search input').fill('收盘')
        page.keyboard.press('Enter')
        print(width,'passed')
    page.emulate_media(reduced_motion='no-preference')
    page.locator('.stages summary').click()
    assert page.locator('.stages').evaluate("e => e.open")
    page.locator('.actions summary').first.click()
    assert page.locator('.actions details').first.evaluate("e => e.open")
    page.locator('.selector').click()
    assert page.locator('.popup:popover-open').evaluate("e=>getComputedStyle(e).animationName") == 'appear'
    page.keyboard.press('Escape')
    assert page.locator('.selector').evaluate('e=>document.activeElement===e')
    page.emulate_media(reduced_motion='reduce')
    page.locator('.selector').click()
    assert page.locator('.popup:popover-open').evaluate("e=>getComputedStyle(e).animationName") == 'none'
    assert not errors, errors
    browser.close()
