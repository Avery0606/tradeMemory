<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import BridgeProbe from './BridgeProbe.vue'
import ModelSettings from './ModelSettings.vue'
import MaterialCard from './MaterialCard.vue'
import MaterialViewer from './MaterialViewer.vue'
import { useConversations, type Turn, type Snapshot, type Version, type Status } from './conversations'

const { views, summaries, active, view, ready, error, failNext, running, selected, choose, create, send, control, importFiles } = useConversations()
const hasModelSettings = computed(() => ready.value && typeof window.pywebview?.api?.model_settings === 'function')
const picker = ref<HTMLInputElement>()
const viewer = ref<InstanceType<typeof MaterialViewer>>()
const historyDialog = ref<HTMLDialogElement>()
const versions = ref<Version[]>([])
const snapshot = ref<Snapshot>()
const focusRule = ref('')
const ruleMark = ref<HTMLElement>()
const snapshotParts = computed(() => {
  const body = snapshot.value?.content ?? ''
  const match = Array.from(body.matchAll(/(?<![A-Za-z0-9_-])R-\d+(?![A-Za-z0-9_-])/gi))
    .find(item => item[0].toUpperCase() === focusRule.value)
  if (!match) return { before: body, rule: '', after: '' }
  const start = match.index!
  return { before: body.slice(0, start), rule: match[0], after: body.slice(start + match[0].length) }
})
async function showVersions(id?: string, rule = '') {
  try {
    const api = window.pywebview!.api!
    versions.value = await api.versions()
    snapshot.value = id ? await api.open_version(id) : undefined
    focusRule.value = rule
    historyDialog.value?.showModal()
    await nextTick()
    ruleMark.value?.scrollIntoView({ block: 'center' })
  } catch { error.value = '读取历史版本失败' }
}
async function source(ref: string, event: MouseEvent, line?: number) {
  const origin = event.currentTarget as HTMLElement
  try {
    const item = await window.pywebview!.api!.open_source(ref)
    if (item.material) await viewer.value?.open(item.material, origin, line ?? item.line)
    else if (item.session && item.message) {
      historyDialog.value?.close()
      await choose(item.session)
      await locateMessage(item.message)
    }
  } catch { error.value = '无法打开原始来源' }
}
async function decide(t: Turn, approved: boolean) {
  const card = t.reply.approval
  if (!card) return
  try {
    const result = await window.pywebview!.api!.decide_file(active.value, t.user.turn, t.reply.attempt, card.id, approved)
    if (result.error) error.value = result.error
  } catch { error.value = '审批提交失败' }
}
function restoreDraft() {
  if (!snapshot.value || !view.value) return
  view.value.draft += ' 请将 ' + snapshot.value.path + ' 恢复到 version:' + snapshot.value.id + ' 的完整正文。'
  historyDialog.value?.close()
}
const latestJudgment = computed(() => view.value?.turns.filter(t => t.reply.status === 'complete' && t.reply.assessment).at(-1)?.user.turn)
function beginCloseReview() {
  if (!view.value) return
  if (!view.value.draft.startsWith('收盘复盘：')) view.value.draft = '收盘复盘：' + view.value.draft
  draft.value?.focus()
}
let pickerSession = ''

function pick() {
  pickerSession = active.value
  picker.value?.click()
}
function picked(event: Event) {
  const input = event.target as HTMLInputElement
  void importFiles(Array.from(input.files ?? []), pickerSession || active.value)
  input.value = ''
}
function drop(event: DragEvent) {
  if (!event.dataTransfer?.types.includes('Files')) return
  event.preventDefault()
  void importFiles(Array.from(event.dataTransfer?.files ?? []))
}
function paste(event: ClipboardEvent) {
  const images = Array.from(event.clipboardData?.files ?? []).filter(file => file.type.startsWith('image/'))
  if (!images.length) return
  event.preventDefault()
  void importFiles(images)
}
async function locateMessage(id: string) {
  if (!wide.matches) actionsOpen.value = false
  await nextTick()
  const message = document.getElementById('message-' + id)
  message?.focus({ preventScroll: true })
  message?.scrollIntoView({ block: 'center' })
}
const title = computed(() => summaries.value.find(s => s.id === active.value)?.title ?? '新对话')
const labels: Record<Status | "waiting", string> = { waiting: "等待审批", running: '进行中', complete: '已完成', failed: '失败', stopped: '已停止' }
const risks: Record<string, string> = { low: "低风险", high: "高风险", unknown: "风险待判断", ask: "逐次询问" }
const stream = ref<HTMLElement>()
const positions = new Map<string, { top: number; bottom: boolean }>()
let reading = ''
let composing = false

function trackPosition() {
  const el = stream.value
  if (reading && el) positions.set(reading, {
    top: el.scrollTop, bottom: el.scrollHeight - el.clientHeight - el.scrollTop <= 6,
  })
}

watch(active, async (id) => {
  trackPosition()
  reading = ''
  navigationOpen.value = false
  composing = false
  await nextTick()
  if (!stream.value || active.value !== id) return
  const saved = positions.get(id)
  stream.value.scrollTop = !saved || saved.bottom ? stream.value.scrollHeight : saved.top
  reading = id
  draft.value?.focus({ preventScroll: true })
  trackPosition()
})

watch(() => [view.value?.turns.length, running.value?.reply.text, running.value?.reply.status], async () => {
  const id = active.value
  if (reading !== id || positions.get(id)?.bottom === false) return
  await nextTick()
  if (reading === id && stream.value) stream.value.scrollTop = stream.value.scrollHeight
})

function onKey(event: KeyboardEvent) {
  if (event.key !== 'Enter' || event.shiftKey || composing || event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  if (!event.repeat) void send()
}

function inspect(turn: string) {
  if (!view.value) return
  view.value.selected = turn
  actionsOpen.value = true
}

const wide = window.matchMedia('(min-width: 1200px)')
const narrow = window.matchMedia('(max-width: 799px)')
const actionsOpen = ref(wide.matches)
const navigationOpen = ref(false)
const draft = ref<HTMLTextAreaElement>()
const navToggle = ref<HTMLButtonElement>()
const actionToggle = ref<HTMLButtonElement>()
const navClose = ref<HTMLButtonElement>()
const actionClose = ref<HTMLButtonElement>()

function updateWidths() {
  actionsOpen.value = wide.matches
  navigationOpen.value = false
}

async function toggleNavigation() {
  navigationOpen.value = !navigationOpen.value
  actionsOpen.value = false
  await nextTick()
  ;(navigationOpen.value ? navClose : navToggle).value?.focus()
}

async function toggleActions() {
  actionsOpen.value = !actionsOpen.value
  navigationOpen.value = false
  await nextTick()
  ;(actionsOpen.value ? actionClose : actionToggle).value?.focus()
}

function dismissOverlay(event: KeyboardEvent) {
  if (event.key !== 'Escape') return
  if (navigationOpen.value) void toggleNavigation()
  else if (actionsOpen.value && !wide.matches) void toggleActions()
}

onMounted(() => {
  wide.addEventListener('change', updateWidths)
  narrow.addEventListener('change', updateWidths)
  window.addEventListener('keydown', dismissOverlay)
  draft.value?.focus()
})
onUnmounted(() => {
  wide.removeEventListener('change', updateWidths)
  narrow.removeEventListener('change', updateWidths)
  window.removeEventListener('keydown', dismissOverlay)
})
</script>

<template>
  <div class="workspace" :class="{ 'actions-open': actionsOpen, 'nav-open': navigationOpen }"
    @dragover="($event.dataTransfer?.types.includes('Files')) && $event.preventDefault()" @drop="drop">
    <aside id="navigation" aria-label="会话侧栏">
      <header class="brand">
        <i class="brandmark" aria-hidden="true"><b/><b/><b/></i>
        <strong>TradeMemory</strong>
        <button id="close-navigation" ref="navClose" class="icon" aria-label="收起会话栏" @click="toggleNavigation">×</button>
      </header>
      <button class="new-chat outline" :disabled="!ready" @click="create">＋ 新对话</button>
      <div class="nav-label">最近会话</div>
      <nav aria-label="会话历史">
        <button v-for="s in summaries" :key="s.id" class="thread" :data-session="s.id"
          :aria-current="s.id === active ? 'page' : undefined" :title="s.title" @click="choose(s.id)">{{ s.title }} <small v-if="views[s.id]?.turns.some(t => t.reply.approval)">等待审批</small></button>
      </nav>
      <footer>
        <span class="workspace-label">个人工作区</span>
        <button v-if="hasModelSettings" class="outline" @click="showVersions()">文档版本</button>
        <ModelSettings v-if="hasModelSettings"/>
        <BridgeProbe><label v-if="ready" class="simulate"><input v-model="failNext" type="checkbox">模拟下一次请求失败</label></BridgeProbe>
      </footer>
    </aside>
    <main @paste="paste">
      <header class="topbar">
        <div class="heading">
          <button id="nav-toggle" ref="navToggle" class="icon" aria-controls="navigation" :aria-expanded="navigationOpen" aria-label="打开会话栏" @click="toggleNavigation">☰</button>
          <div><p class="breadcrumb">个人工作区　/　对话</p><h1 :title="title">{{ title }}</h1></div>
        </div>
        <button id="inspector-toggle" ref="actionToggle" class="outline" aria-controls="inspector" :aria-expanded="actionsOpen" @click="toggleActions">
          {{ actionsOpen ? '收起动作栏' : '本轮动作' }}
        </button>
      </header>
      <section id="stream" ref="stream" aria-label="对话消息" @scroll="trackPosition">
        <div v-if="!view?.turns.length" class="empty">
          <i class="brandmark" aria-hidden="true"><b/><b/><b/></i>
          <h2>聊聊这笔交易</h2>
          <p>贴一张行情截图，或写下刚才的交易观察。</p>
        </div>
        <div v-else class="messages">
          <article v-for="t in view.turns" :key="t.user.turn" :data-turn="t.user.turn">
            <div class="message-source" :id="'message-' + (t.user.id ?? t.user.turn)" tabindex="-1">
              <p v-if="t.user.text" class="user-message">{{ t.user.text }}</p>
              <div v-if="t.user.attachments?.length" class="message-files">
                <MaterialCard v-for="file in t.user.attachments" :key="file.id" :file="file" @open="viewer?.open(file, $event)" />
              </div>
            </div>
            <div class="reply" :data-status="t.reply.status">
              <header><strong>{{ t.reply.model || '示例回复' }}</strong>
                <button @click="inspect(t.user.turn)" :aria-pressed="selected?.user.turn === t.user.turn">本轮动作 ↗</button>
              </header>
              <section v-if="t.reply.assessment" class="assessment" aria-label="截图规则核对">
                <strong>{{ t.reply.assessment.outcome }}</strong>
                <div v-for="check in t.reply.assessment.checks" :key="check.rule">
                  <button class="outline rule-ref" @click="showVersions(t.reply.assessment.version_id, check.rule)">{{ check.rule }} · {{ t.reply.rules_version }}</button>
                  {{ check.status }} · {{ check.evidence }}
                  <button class="outline evidence-ref" @click="source(check.image, $event)">查看截图</button>
                </div>
                <p v-if="t.reply.assessment.question">{{ t.reply.assessment.question }}</p>
                <button v-if="t.user.turn === latestJudgment" class="outline" :disabled="!!running" @click="beginCloseReview">收盘复盘</button>
              </section>
              <p v-else class="reply-text">{{ t.reply.text }}</p>
              <section v-if="t.reply.close_review" aria-label="收盘复盘记录">
                <button v-if="t.reply.close_review.note_id" class="outline" @click="showVersions(t.reply.close_review.note_id)">打开收盘复盘</button>
                <button class="outline" @click="showVersions(t.reply.close_review.judgment_version)">判断时的规则</button>
                <button class="outline" @click="showVersions(t.reply.close_review.base)">变更前版本</button>
                <button v-if="t.reply.close_review.published" class="outline" @click="showVersions(t.reply.close_review.published)">已发布版本</button>
                <p v-for="change in t.reply.close_review.changes" :key="change.rule">
                  {{ change.rule }} · {{ change.kind }} · {{ change.before || '（新增）' }} → {{ change.after || '（停用）' }}
                  <br>{{ change.reason }} · 「{{ change.quote }}」
                </p>
                <button v-for="(ref, i) in t.reply.close_review.refs" :key="ref" class="outline" @click="source(ref, $event)">
                  {{ i === 0 ? '原判断所在轮' : i === 1 ? '收盘说明' : '证据 ' + (i - 1) }}
                </button>
              </section>
              <button v-for="item in t.reply.cases" :key="item.id" class="outline case-ref" @click="showVersions(item.id)">{{ item.path }} · {{ item.version }}</button>
              <section v-if="t.reply.approval" class="approval">
                <strong>等待审批 · {{ t.reply.approval.tool }} · {{ risks[t.reply.approval.risk] }}</strong>
                <p>{{ t.reply.approval.path }} {{ t.reply.approval.base }} {{ t.reply.approval.line ? '第 ' + t.reply.approval.line + ' 行' : '' }}</p>
                <p>{{ t.reply.approval.reason }}</p>
                <p v-if="t.reply.approval.tool === 'read'">读取结果将发送至 {{ t.reply.approval.endpoint }}</p>
                <details><summary>查看完整提案</summary><pre>{{ t.reply.approval.preview }}</pre></details>
                <button class="outline" @click="decide(t, true)">仅批准这次</button>
                <button class="outline" @click="decide(t, false)">拒绝</button>
              </section>
              <small v-if="t.reply.status !== 'complete'" role="status">{{ t.reply.error || labels[t.reply.status] }}</small>
              <button v-if="t.reply.status === 'failed'" class="outline retry" :disabled="!!running || view.busy" @click="control(t, 'retry')">重试本轮</button>
            </div>
          </article>
        </div>
      </section>
      <div class="compose-wrap">
        <div id="composer">
          <p v-if="error" role="alert">{{ error }} <button @click="error = ''">关闭</button></p>
          <div v-if="view?.attachments.length" class="draft-files">
            <MaterialCard v-for="(file, i) in view.attachments" :key="file.id" :file="file" removable
              @remove="view.attachments.splice(i, 1)" @open="viewer?.open(file, $event)" />
          </div>
          <div v-if="view?.importErrors.length" class="import-errors" role="alert">
            <p v-for="(message, i) in view.importErrors" :key="i">{{ message }}</p>
            <button @click="view.importErrors = []">关闭提示</button>
          </div>
          <small v-if="view?.importing" role="status">正在导入附件…</small>
          <textarea v-if="view" :key="active" id="draft" ref="draft" v-model="view.draft" rows="2" aria-label="消息"
            placeholder="发一张行情截图，或说说这笔交易" @keydown="onKey"
            @compositionstart="composing = true" @compositionend="composing = false"></textarea>
          <textarea v-else id="draft" rows="2" aria-label="消息" readonly placeholder="在桌面窗口中开始对话"></textarea>
          <div class="compose-tools">
            <input ref="picker" hidden type="file" multiple accept=".png,.jpg,.jpeg,.txt,.md" @change="picked">
            <button :disabled="!ready" @click="pick">＋ 附件</button>
            <label v-if="view && hasModelSettings"><input type="checkbox" v-model="view.judgment">按规则核对截图（固定版本）</label>
            <button v-if="running" class="stop outline" :disabled="view.busy" @click="control(running, 'stop')">停止生成</button>
            <button v-else class="send" :disabled="!view || view.busy || !!view.importing || (!view.draft.trim() && !view.attachments.length)" @click="send">发送 ↑</button>
          </div>
        </div>
      </div>
    </main>
    <aside v-show="actionsOpen" id="inspector" aria-label="本轮动作">
      <header><h2>本轮动作</h2><button id="close-inspector" ref="actionClose" class="icon" aria-label="收起本轮动作" @click="toggleActions">›</button></header>
      <ol v-if="selected" class="actions" :data-turn="selected.user.turn">
        <li v-for="action in selected.reply.actions" :key="action.id ?? action.name"><strong>{{ action.name }}</strong>
          <small>{{ labels[action.status] }}</small><div>{{ action.path }} {{ action.base }} {{ action.risk ? risks[action.risk] : '' }} {{ action.decision }} {{ action.reason }}</div><div>{{ action.result }}</div>
          <button v-if="action.version" @click="showVersions(action.version)">查看版本</button>
          <button v-if="action.source" @click="source(action.source, $event, action.line)">打开原件</button></li>
      </ol>
      <p v-if="!selected">发出消息后，可以在这里查看本轮动作。</p>
      <p v-else-if="!selected.reply.actions.length">{{ selected.reply.error }}</p>
      <section v-if="selected" class="sources">
        <h3>本轮来源</h3>
        <button v-if="selected.reply.rules_id" class="outline" @click="showVersions(selected.reply.rules_id)">交易系统 · {{ selected.reply.rules_version }}</button>
        <small v-else-if="selected.reply.rules_version">{{ selected.reply.rules_path }} · {{ selected.reply.rules_version }}</small>
        <button class="outline message-link" @click="locateMessage(selected.user.id ?? selected.user.turn)">定位原始消息</button>
        <button v-for="file in selected.user.attachments" :key="file.id" class="outline source-link" :data-material="file.id"
          @click="viewer?.open(file, $event, file.line)">{{ file.name }}{{ file.kind === 'text' ? ' · 第 ' + file.line + ' 行' : ' · 原图' }}</button>
      </section>
    </aside>
    <dialog v-if="hasModelSettings" ref="historyDialog" class="material-viewer" aria-label="文档版本">
      <header><h2>文档版本</h2><button @click="historyDialog?.close()">关闭</button></header>
      <p v-if="!versions.length">工作区还没有已提交的文件。</p>
      <div v-for="v in versions" :key="v.id"><button :disabled="!v.hash" @click="showVersions(v.id)">{{ v.path }} · {{ v.version }} {{ v.hash ? '' : '已删除' }}</button></div>
      <section v-if="snapshot"><h3>{{ snapshot.path }} · {{ snapshot.version }}</h3><pre>{{ snapshotParts.before }}<mark v-if="snapshotParts.rule" ref="ruleMark">{{ snapshotParts.rule }}</mark>{{ snapshotParts.after }}</pre>
        <button v-for="ref in snapshot.sources" :key="ref" @click="source(ref, $event)">{{ ref }}</button>
        <button @click="restoreDraft">在对话中申请恢复</button></section>
    </dialog>
    <MaterialViewer ref="viewer" />
  </div>
</template>

<style scoped>
.approval { border: 1px solid currentColor; padding: 1rem; border-radius: .5rem }
pre { white-space: pre-wrap; overflow-wrap: anywhere; max-height: 48vh; overflow: auto }
</style>
