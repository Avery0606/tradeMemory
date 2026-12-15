"""Export transparent views of the live model for browsers without WebGL 2."""
import base64
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parent
url = (root / 'index.html').as_uri()
with sync_playwright() as driver:
    browser = driver.chromium.launch(channel='msedge')
    page = browser.new_page(viewport={'width': 1600, 'height': 980}, reduced_motion='reduce')
    page.add_init_script("""
        const get = HTMLCanvasElement.prototype.getContext
        HTMLCanvasElement.prototype.getContext = function(type, options) {
            if(type === 'webgl2') options = {...options, preserveDrawingBuffer: true}
            return get.call(this, type, options)
        }
    """)
    page.goto(url)
    page.wait_for_selector('#stage canvas')
    page.wait_for_timeout(500)
    for i in range(24):
        page.mouse.move(400, 500)
        page.mouse.down()
        page.mouse.move(400 + (i > 0) * 23.8, 500)
        page.wait_for_timeout(135)
        data = page.eval_on_selector('#stage canvas', "(c) => c.toDataURL('image/webp',.89)")
        page.mouse.up()
        content = base64.b64decode(data.split(',')[1])
        assert len(content) > 16000
        (root / f'view-{i:02}.webp').write_bytes(content)
    browser.close()
