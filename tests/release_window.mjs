// Drive only the disposable release-test window launched by check_release.py.
import { join } from 'node:path'

const [port, phase, folder, modelUrl] = process.argv.slice(2)
const delay = ms => new Promise(resolve => setTimeout(resolve, ms))
async function until(get, name) {
  const end = Date.now() + 60000
  while (Date.now() < end) {
    const value = await get()
    if (value) return value
    await delay(100)
  }
  throw Error('Timed out: ' + name)
}
const page = await until(async () => {
  try {
    const tabs = await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()
    return tabs.find(t => t.type === 'page' && /index.html/.test(t.url))
  } catch { return false }
}, 'packaged WebView2 frontend')
const ws = new WebSocket(page.webSocketDebuggerUrl)
await new Promise((resolve,reject) => { ws.onopen = resolve; ws.onerror = reject })
let sequence = 0
const inflight = new Map()
ws.onmessage = ({data}) => {
  const msg = JSON.parse(data)
  const resolve = inflight.get(msg.id)
  if (resolve) { inflight.delete(msg.id); resolve(msg) }
}
async function rpc(method, params) {
  const id = ++sequence
  const result = await new Promise(resolve => {
    inflight.set(id, resolve)
    ws.send(JSON.stringify({id, method, params}))
  })
  if (result.error) throw Error(result.error.message)
  return result.result
}
async function js(expression) {
  const result = await rpc('Runtime.evaluate', {expression, awaitPromise:true, returnByValue:true})
  if (result.exceptionDetails) throw Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text)
  return result.result.value
}
const q = s => 'document.querySelector(' + JSON.stringify(s) + ')'
const click = s => js(q(s) + '.click()')
async function fill(s, value) {
  await js('(()=>{const el=' + q(s) + ';el.value=' + JSON.stringify(value) + ';el.dispatchEvent(new Event("input",{bubbles:true}))})()')
}
async function attach(name) {
  const {root} = await rpc('DOM.getDocument', {})
  const {nodeId} = await rpc('DOM.querySelector', {nodeId:root.nodeId,selector:'input[type=file]'})
  await rpc('DOM.setFileInputFiles', {nodeId,files:[join(folder,name)]})
  await until(() => js(q('.draft-files .material-card') + ' !== null'), 'file import')
}
async function send(text, decisions=[]) {
  const count = await js('document.querySelectorAll("article").length')
  await fill('#draft', text)
  await click('.send')
  await until(() => js('document.querySelectorAll("article").length > ' + count), 'send')
  for (const target of decisions) {
    const card = '.messages article:last-child .approval'
    await until(() => js(q(card) + '?.textContent.includes(' + JSON.stringify(target) + ')'), 'approval ' + target)
    await click(card + ' button')
  }
  await until(() => js('document.querySelector(".messages article:last-child .reply")?.dataset.status !== "running"'), 'complete')
  if (!await js('document.querySelector(".messages article:last-child .reply")?.dataset.status === "complete"'))
    throw Error('Reply failed: ' + await js('document.querySelector(".messages article:last-child .reply").textContent'))
}
async function check(expression, label) { await until(() => js(expression),label) }
try {
  await check('!!document.querySelector(".thread[aria-current]")','bridge session')
  if (await js('window.pywebview.api.echo("desktop")') !== 'desktop') throw Error('bridge echo failed')
  await check('document.querySelectorAll(".window-buttons button").length===3','native window controls')
  const preference = await js('window.pywebview.api.close_preference()')
  if (preference !== (phase === 'first' ? 'ask' : 'exit')) throw Error('Incorrect saved close preference')
  if (phase === 'first') {
    await click('.window-buttons button:last-child')
    await check(q('.close-window') + '.open','close choices')
    await click('.close-window .outline')
    await js("Array.from(document.querySelectorAll('#navigation button')).find(b=>b.textContent.trim()==='复盘库').click()")
    await check("document.querySelector('.journal .zero')?.textContent.includes('记下第一笔交易')", 'packaged journal')
    await click('.journal [aria-label="返回对话"]')
    await check('!!document.querySelector(".thread[aria-current]")','return from journal')
    await click('#agent-hub')
    await check(q('.agent-hub') + '.open','settings')
    await check('document.querySelectorAll("[data-region]").length===6 && (document.querySelector(".lens img")?.naturalWidth>0 || document.querySelector(".lens canvas")?.style.visibility==="visible")','packaged Agent navigation and brain')
    await click('[data-region=model]')
    await fill('#model-url', modelUrl)
    await fill('#model-name','release-fixture')
    await fill('#model-key','release-fixture-key')
    await click('.agent-hub form button')
    await check(q('.agent-hub [role=status]') + '.textContent.includes("已保存")','save settings')
    await click('.hub-close')
    await click('.thinking-trigger')
    await click('[data-protocol=deepseek]')
    await check('!!document.querySelector("[data-effort=high]:enabled")','thinking levels')
    await click('[data-effort=high]')
    await check(q('[data-effort=high]')+'.ariaPressed==="true"','select high')
    await attach('history.md')
    await send('请导入这份历史复盘，建立交易系统并保存复盘。',['rules/首版/交易系统.md','reviews/历史.md'])
    await check(q('.stages .steps')+'?.textContent==="测试模型思考字段"','DeepSeek thought')
    await click('.stages summary')
    await check(q('.stages')+'.open','expand thought')
    await attach('chart.png')
    await send('按规则核对截图。')
    await check(q('.assessment') + '.textContent.includes("接受")','first judgment')
    await send('以前有过类似的吗？',['reviews:','version:'])
    await click('.case-ref')
    await check(q('dialog[open] pre') + '?.textContent.includes("突破")','review reference')
    await click('dialog[open] section button')
    await check(q('.source-text mark') + '?.textContent.includes("突破")','original import citation')
    await js('document.querySelectorAll("dialog[open]").forEach(d=>d.close())')
    await attach('close.png')
    await send('收盘复盘：收盘回落，确认改为大于130。',['reviews/收盘-','rules/首版/交易系统.md'])
    const parts = await js(`Array.from(document.querySelectorAll(
      '.messages article:last-child .reply-text, .messages article:last-child .actions'
    ), el => [el.classList[0], el.textContent])`)
    if (parts.map(p=>p[0]).join(',') !== 'actions,actions,reply-text,actions,reply-text'
        || !parts[0][1].includes('读取收盘资料') || !parts[2][1].includes('收盘复盘已保存') || !parts[4][1].includes('v2'))
      throw Error('Unexpected close-review order: '+JSON.stringify(parts))
  } else {
    await check('document.querySelectorAll("article").length === 4','restored conversation')
    await check(q('[data-effort=high]') + '?.ariaPressed==="true"','restored effort')
    await check(q('.stages .steps')+'?.textContent==="测试模型思考字段"','restored thought')
    await click('.log-link')
    await check(q('.logs') + '.open && ' + q('.logs') + '.querySelector(".ob-track i.tool")','restored tool log')
    await click('.logs header button:last-child')
    await click('.rule-ref')
    await check(q('dialog[open] pre') + '?.textContent.includes("大于100")','v1 original')
    await js('document.querySelector("dialog[open]").close()')
    await click('.evidence-ref')
    await check(q('dialog[open] img') + '?.naturalWidth > 0','original screenshot')
    await js('document.querySelector("dialog[open]").close()')
    await attach('chart.png')
    await send('按规则核对截图。')
    await check(q('.messages article:last-child .assessment') + '.textContent.includes("拒绝")','second judgment')
    await click('.messages article:last-child .rule-ref')
    await check(q('dialog[open] pre') + '?.textContent.includes("大于130")','v2 current')
  }
  await js("window.pywebview.api.close_preference('exit')")
  console.log('Packaged native window passed:', phase)
} finally { ws.close() }
