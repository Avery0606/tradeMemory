<script setup lang="ts">
import { computed, ref } from 'vue'
import type { RunLog, Turn } from './conversations'
const props = defineProps<{ sessions: {id:string; title:string}[] }>()
const dialog = ref<HTMLDialogElement>()
const session = ref(''), turn = ref(''), attempt = ref(''), notice = ref('')
const turns = ref<Turn[]>([]), runs = ref<RunLog[]>([])
const run = computed(() => runs.value.find(r => r.attempt === attempt.value))

const api = () => window.pywebview!.api!
let revision = 0
const time = (value?: string) => value ? new Date(value).toLocaleString('zh-CN', {hour12:false}) + '.' + value.slice(20,23) : '未记录'
const ms = (value?: number) => value == null ? '未知' : value.toFixed(1) + ' ms'
const state: Record<string,string> = {running:'进行中',failed:'失败',complete:'完成',stopped:'已停止'}
const names: Record<string,string> = { Assessment:'截图核对', Comparison:'历史对照', CloseNote:'收盘复盘' }
function sum(key: string) {
  const calls = run.value?.requests ?? []
  if (!calls.length || calls.some(r => r.usage?.[key] == null)) return '未知'
  return calls.reduce((total, r) => total + r.usage![key], 0)
}
async function load(id: string, target = '') {
  const request = ++revision
  notice.value = ''
  runs.value = []
  turns.value = []
  session.value = id
  try {
    const data = await api().get_session(id)
    if (request !== revision) return
    turns.value = data.turns
    turn.value = target || data.turns.at(-1)?.user.turn || ''
    if (!turn.value) { notice.value = '此会话暂无消息'; return }
    const items = await api().run_records(id, turn.value)
    if (request !== revision) return
    runs.value = items
    attempt.value = items[0]?.attempt ?? ''
    if (!items.length) notice.value = '此轮请求详情未记录'
  } catch { if (request === revision) notice.value = '运行记录读取失败' }
}
async function copyRecord() {
  try {
    await navigator.clipboard.writeText(JSON.stringify(run.value, null, 2))
    notice.value = '已复制本次记录，分享前请检查交易内容'
  } catch { notice.value = '无法写入剪贴板，请框选复制' }
}
function locate(id: string) {
  const match = Array.from(dialog.value!.querySelectorAll<HTMLDetailsElement>('[data-result-id]'))
    .find(el => el.dataset.resultId === id)
  if (!match) { notice.value = '此结果未回传模型，详见下方工具记录'; return }
  match.parentElement!.setAttribute('open','')
  match.open = true
  match.scrollIntoView({block:'center'})
}
function open(id: string, target = '') {
  dialog.value?.showModal()
  if (dialog.value) dialog.value.scrollTop = 0
  void load(id, target)
}
defineExpose({open})
</script>
<template>
  <dialog ref="dialog" @close="revision++; runs=[]; turns=[]" class="material-viewer logs" @keydown.esc.stop>
    <header><h2>运行记录</h2><button v-if="run" @click="copyRecord">复制 JSON</button><button @click="load(session,turn)">刷新</button><button @click="dialog?.close()">关闭</button></header>
    <div class="profile-bar">
      <select aria-label="会话" v-model="session" @change="load(session)">
        <option v-for="s in sessions" :key="s.id" :value="s.id">{{ s.title }} · {{ s.id.slice(0,6) }}</option>
      </select>
      <select aria-label="轮次" v-model="turn" @change="load(session,turn)">
        <option v-for="(t,i) in turns" :key="t.user.turn" :value="t.user.turn">{{ i+1 }} · {{ time(t.user.created) }}</option>
      </select>
      <select v-if="runs.length" aria-label="尝试" v-model="attempt">
        <option v-for="r in runs" :key="r.attempt" :value="r.attempt">{{ time(r.created) }} · {{ state[r.status] }}</option>
      </select>
    </div>
    <p v-if="notice">{{ notice }}</p>
    <template v-if="run">
      <p>{{ run.profile }} · {{ run.model }} · {{ run.effort }} · {{ state[run.status] }}</p>
      <p>首字 {{ ms(run.first_ms) }}　生成 {{ ms(run.generation_ms) }}　等待审批 {{ ms(run.wait_ms) }}　总计 {{ ms(run.total_ms) }}</p>
      <p>输入 {{ sum('prompt_tokens') }}　输出 {{ sum('completion_tokens') }}　合计 {{ sum('total_tokens') }} tokens</p>
      <small v-for="(n,key) in run.usage" :key="key"><template v-if="/cached|cache_|reasoning/.test(String(key))">{{ key }} {{ n }}　</template></small>
      <p v-for="a in run.actions.filter(a => a.status === 'failed')" :key="a.id">
        <button class="outline" @click="locate(a.id)">{{ a.name }} · {{ a.result }} · 定位结果</button>
      </p>
      <p v-if="run.error">{{ run.error }}</p>
      <details v-for="(r,i) in run.requests" :key="r.id" :open="i===0">
        <summary>{{ names[r.kind] || r.kind }} · {{ time(r.created) }} · {{ ms(r.duration_ms) }} · {{ r.usage?.total_tokens ?? '未知' }} tokens</summary>
        <small>请求 {{ r.id }} · 首字 {{ ms(r.first_ms) }} · {{ state[r.status] }}</small>
        <p v-if="r.budget?.limit">预计输入 {{ r.budget.estimated }} · 回复预留 {{ r.budget.reserve }} · 上限 {{ r.budget.limit }}</p>
        <details v-if="r.budget?.summary">
          <summary>压缩前的 {{ r.budget.sources?.length }} 轮及发送的摘录</summary>
          <pre>{{ r.budget.summary }}</pre>
          <pre>{{ JSON.stringify(r.budget.sources,null,2) }}</pre>
        </details>
        <pre v-if="r.usage">{{ JSON.stringify(r.usage,null,2) }}</pre>
        <details v-for="(m,j) in r.messages" :key="j" :data-result-id="m.tool_call_id">
          <summary>{{ m.role }} · {{ time(m.created) }} {{ m.tool_call_id }}</summary>
          <pre>{{ typeof m.content === 'string' ? m.content : JSON.stringify(m.content,null,2) }}</pre>
          <pre v-if="m.tool_calls">{{ JSON.stringify(m.tool_calls,null,2) }}</pre>
        </details>
      </details>
      <details v-if="run.actions.length"><summary>工具记录</summary><pre>{{ JSON.stringify(run.actions,null,2) }}</pre></details>
    </template>
  </dialog>
</template>
<style scoped>
.logs { width:min(1100px,94vw); font-size:14px; font-variant-numeric:tabular-nums }
.logs header h2 { margin-right:auto }
details { padding:8px 0; border-top:1px solid var(--border) }
details details { margin-left:16px }
summary { cursor:pointer }
pre { white-space:pre-wrap; overflow-wrap:anywhere; max-height:40vh; overflow:auto; background:var(--canvas); padding:12px }
</style>
