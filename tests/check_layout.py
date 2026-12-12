"""Visual regression smoke test for the production bundle. Uses only isolated browser fixtures."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright

bundle = Path(__file__).resolve().parents[1] / 'web/dist/index.html'
with TemporaryDirectory() as folder, sync_playwright() as driver:
    folder = os.getenv("TRADEMEMORY_SCREENSHOTS", folder)
    browser = driver.chromium.launch(channel='msedge', args=['--allow-file-access-from-files'])
    page = browser.new_page(reduced_motion='reduce')
    page.clock.set_fixed_time('2026-11-24T10:15:00+08:00')
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.add_init_script("""const session={id:'a',title:'收盘复盘',updated:new Date().toISOString()}
    const run={session:'a',title:session.title,created:session.updated,turn:'b',attempt:'c',status:'complete',
      model:'Test',profile:'a',total_ms:850,first_ms:300,usage:{total_tokens:120},requests:[],
      actions:[{id:'one',name:'read',status:'complete',result:'完成',offset_ms:320,duration_ms:50}]}
    window.pywebview={api:{
      list_sessions:async()=>[session], get_session:async()=>({turns:[{user:{turn:'b',text:'回顾今天的交易'},reply:{...run,text:'## 复盘\\n已经完成。',stages:['已加载 1 个附件'],thoughts:{0:{text:'测试模型输出',summary:false}}}}]}),
      run_index:async()=>[run],run_records:async()=>[run],model_settings:async()=>({}),
      model_profiles:async()=>({active:'a',profiles:[{id:'a',label:'Test',model:'Test',protocol:'deepseek',efforts:['high'],effort:'high'}]}),
      update_profile:async(action,values)=>({active:'a',profiles:[{id:'a',label:'Test',model:'Test',protocol:'deepseek',efforts:['off','high','max'],...values}]})
    }}""")
    page.goto(bundle.as_uri())
    page.set_default_timeout(4000)
    page.locator('.reply').wait_for()
    def check(label):
        page.wait_for_timeout(120)
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), label
        assert not errors, errors
        page.screenshot(caret='hide', animations='disabled', path=str(Path(folder)/f'{label}.png'))
    for width in [1440,1024,768,390]:
        page.set_viewport_size(dict(width=width,height=820))
        page.locator('#draft').fill('保留输入')
        check(f'chat{width}')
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
        page.locator('aside footer button').first.click()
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
        page.keyboard.press('Escape')
        page.keyboard.press('Control+k')
        page.locator('.search input').fill('收盘')
        page.keyboard.press('Enter')
        print(width,'passed')
    page.emulate_media(reduced_motion='no-preference')
    page.locator('.stages summary').click()
    assert page.locator('.stages').evaluate("e => e.open")
    page.locator('.actions summary').click()
    assert page.locator('.actions details').evaluate("e => e.open")
    page.locator('.selector').click()
    assert page.locator('.popup:popover-open').evaluate("e=>getComputedStyle(e).animationName") == 'appear'
    page.keyboard.press('Escape')
    assert page.locator('.selector').evaluate('e=>document.activeElement===e')
    page.emulate_media(reduced_motion='reduce')
    page.locator('.selector').click()
    assert page.locator('.popup:popover-open').evaluate("e=>getComputedStyle(e).animationName") == 'none'
    assert not errors, errors
    browser.close()
