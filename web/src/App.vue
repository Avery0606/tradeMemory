<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import ChatMarkdown from './ChatMarkdown.vue'
import BridgeProbe from './BridgeProbe.vue'
import RunRecords from './RunRecords.vue'
import type { Profiles, Deletion, Material } from './conversations'
import ModelSettings from './ModelSettings.vue'
import MaterialCard from './MaterialCard.vue'
import MaterialViewer from './MaterialViewer.vue'
import { useConversations, type Turn, type Snapshot, type Version, type Status } from './conversations'

const { removeSession, views, summaries, active, view, ready, error, failNext, running, choose, create, send, control, importFiles } = useConversations()
const hasModelSettings = computed(() => ready.value && typeof window.pywebview?.api?.model_settings === 'function')
const profiles = ref<Profiles>({ active:'', profiles:[] })
const records = ref<InstanceType<typeof RunRecords>>()
const profile = computed(() => profiles.value.profiles.find(p => p.id === profiles.value.active))
const lastContext = computed(() => view.value?.turns
  .map(t => t.reply.context)
  .filter(c => c && c.profile === profile.value?.id && c.model === profile.value?.model)
  .sort((a,b) => b!.created.localeCompare(a!.created))[0])
const percentage = computed(() => {
  const count = lastContext.value?.prompt
  const limit = profile.value?.limit
  return count == null || !limit ? '' : ' · ' + (100 * count / limit).toFixed(1) + '%'
})
const draftEstimate = computed(() => Math.ceil(new TextEncoder().encode(view.value?.draft ?? '').length / 3))
const attachmentEstimate = computed(() => {
  const files = view.value?.attachments ?? []
  return files.some(f => f.estimated == null) ? '未知' : files.reduce((total,f) => total + f.estimated!, 0)
})
const deletion = ref<Deletion>()
const deleteDialog = ref<HTMLDialogElement>()
const deleting = ref(false)
const deleteError = ref('')
const archive = ref<{ evidence?:string; attachments?:Material[] }>()
const archiveDialog = ref<HTMLDialogElement>()
async function previewDelete(id:string) {
  try {
    const info = await window.pywebview!.api!.deletion_preview(id)
    if (!info) throw new Error()
    deletion.value = info
    deleteError.value = ''
    deleteDialog.value?.showModal()
  } catch { error.value = '无法核对会话及引用，未删除对话。' }
}
async function confirmDelete() {
  const info = deletion.value
  if (!info || deleting.value) return
  deleting.value = true
  try {
    await removeSession(info)
    positions.delete(info.id)
    deleteDialog.value?.close()
    deletion.value = undefined
  } catch (e) { deleteError.value = e instanceof Error ? e.message : '删除失败，请检查工作区后重试。' }
  finally { deleting.value = false }
}
const switching = ref(false)
const levels: Record<string,string> = {off:'关闭',on:'开启',medium:'中',high:'高',xhigh:'Extra',max:'Max'}
watch(hasModelSettings, async enabled => {
  if (!enabled) return
  try { profiles.value = await window.pywebview!.api!.model_profiles() }
  catch { error.value = '读取模型配置失败' }
}, {immediate:true})
async function chooseProfile(event: Event, field: 'id' | 'effort') {
  const select = event.target as HTMLSelectElement
  switching.value = true
  try {
    const result = await window.pywebview!.api!.update_profile('select', {id:profiles.value.active, [field]:select.value})
    if ('error' in result) error.value = result.error
    else profiles.value = result
  } catch { error.value = '切换模型配置失败' }
  finally {
    select.value = profile.value?.[field] ?? ''
    switching.value = false
  }
}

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
    else if (item.evidence !== undefined) {
      archive.value = item
      archiveDialog.value?.showModal()
    } else if (item.session && item.message) {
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
  if (!event.repeat && !switching.value) void send()
}

const narrow = window.matchMedia('(max-width: 799px)')
const navigationOpen = ref(false)
const draft = ref<HTMLTextAreaElement>()
const navToggle = ref<HTMLButtonElement>()
const navClose = ref<HTMLButtonElement>()

function updateWidths() {
  navigationOpen.value = false
}

async function toggleNavigation() {
  navigationOpen.value = !navigationOpen.value
  await nextTick()
  ;(navigationOpen.value ? navClose : navToggle).value?.focus()
}

function dismissOverlay(event: KeyboardEvent) {
  if (event.key !== 'Escape') return
  if (navigationOpen.value) void toggleNavigation()
}

onMounted(() => {
  narrow.addEventListener('change', updateWidths)
  window.addEventListener('keydown', dismissOverlay)
  draft.value?.focus()
})
onUnmounted(() => {
  narrow.removeEventListener('change', updateWidths)
  window.removeEventListener('keydown', dismissOverlay)
})
</script>

<template>
  <div class="workspace" :class="{ 'nav-open': navigationOpen }"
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
        <div v-for="s in summaries" :key="s.id" class="thread-row">
          <button class="thread" :data-session="s.id"
          :aria-current="s.id === active ? 'page' : undefined" :title="s.title" @click="choose(s.id)">{{ s.title }} <small v-if="views[s.id]?.turns.some(t => t.reply.approval)">等待审批</small></button>
          <button v-if="hasModelSettings" class="delete-thread" :disabled="views[s.id]?.busy" title="删除对话"
            :aria-label="'删除对话 ' + s.title" @click="previewDelete(s.id)">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
              <path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"/>
            </svg>
          </button>
        </div>
      </nav>
      <footer>
        <span class="workspace-label">个人工作区</span>
        <button v-if="hasModelSettings" class="outline" @click="showVersions()" title="查看已保存的交易系统和复盘，或恢复旧版本">版本历史</button>
        <ModelSettings v-if="hasModelSettings" :profiles="profiles" @changed="profiles=$event" @logs="records?.open(active)"/>
        <BridgeProbe><label v-if="ready" class="simulate"><input v-model="failNext" type="checkbox">模拟下一次请求失败</label></BridgeProbe>
      </footer>
    </aside>
    <main @paste="paste">
      <header class="topbar">
        <div class="heading">
          <button id="nav-toggle" ref="navToggle" class="icon" aria-controls="navigation" :aria-expanded="navigationOpen" aria-label="打开会话栏" @click="toggleNavigation">☰</button>
          <div><p class="breadcrumb">个人工作区　/　对话</p><h1 :title="title">{{ title }}</h1></div>
        </div>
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
              <header><strong>Traderoor</strong>
                <button v-if="hasModelSettings" class="log-link" @click="records?.open(active,t.user.turn)">
                  {{ t.reply.elapsed_ms != null ? (t.reply.elapsed_ms/1000).toFixed(2)+' s · ' : '' }}{{ t.reply.record_error ? '记录保存异常' : '运行记录' }}
                </button>
              </header>
              <details v-if="t.reply.stages?.length" class="turn-details stages">
                <summary>处理摘要</summary>
                <p v-for="(stage,i) in t.reply.stages" :key="i">{{ stage }}</p>
              </details>
              <details class="turn-details">
                <summary>{{ t.reply.actions.length ? '工具与来源 · ' + t.reply.actions.length : '本轮来源' }}</summary>
      <ol v-if="t.reply.actions.length" class="actions" :data-turn="t.user.turn">
        <li v-for="action in t.reply.actions" :key="action.id ?? action.name"><strong>{{ action.name }}</strong>
          <small>{{ labels[action.status] }}</small><div>{{ action.path }} {{ action.base }} {{ action.risk ? risks[action.risk] : '' }} {{ action.decision }} {{ action.reason }}</div><div>{{ action.result }}</div>
          <details v-if="action.detail"><summary>查看结果</summary><pre>{{ action.detail }}</pre></details>
          <button v-if="action.version" @click="showVersions(action.version)">查看版本</button>
          <button v-if="action.source" @click="source(action.source, $event, action.line)">打开原件</button></li>
      </ol>
      <section class="sources">
        <h3>本轮来源</h3>
        <button v-if="t.reply.rules_id" class="outline" @click="showVersions(t.reply.rules_id)">交易系统 · {{ t.reply.rules_version }}</button>
        <small v-else-if="t.reply.rules_version">{{ t.reply.rules_path }} · {{ t.reply.rules_version }}</small>
        <button class="outline message-link" @click="locateMessage(t.user.id ?? t.user.turn)">定位原始消息</button>
        <button v-for="file in t.user.attachments" :key="file.id" class="outline source-link" :data-material="file.id"
          @click="viewer?.open(file, $event, file.line)">{{ file.name }}{{ file.kind === 'text' ? ' · 第 ' + file.line + ' 行' : ' · 原图' }}</button>
      </section>
              </details>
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
              <ChatMarkdown v-else :text="t.reply.text" />
              <div v-if="t.reply.source_images?.length" class="reply-images" aria-label="引用原图">
                <MaterialCard v-for="file in t.reply.source_images" :key="file.id" :file="file" @open="viewer?.open(file, $event)" />
              </div>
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
              <small v-if="t.reply.status !== 'complete'" role="status">{{ t.reply.error || (t.reply.status === 'running' ? (t.reply.approval ? '等待审批' : 'Agent思考中…') : labels[t.reply.status]) }}</small>
              <button v-if="t.reply.status === 'failed'" class="outline retry" :disabled="switching || !!running || view.busy" @click="control(t, 'retry')">重试本轮</button>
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
          <div v-if="profile" class="context-meter">
            <span>上下文 · 上次输入 {{ lastContext?.prompt ?? '未知' }} / {{ profile.limit ?? '未知' }} tokens{{ percentage }}</span>
            <span title="按文本字节数估算，每张图暂按 1024 tokens 估算。工具结果来自上次请求，已计入实际输入。">估算 · 草稿 {{ draftEstimate }}　附件 {{ attachmentEstimate }}　上次工具 {{ lastContext?.tools ?? '未知' }}</span>
            <span v-if="lastContext?.compressed">已压缩 {{ lastContext.compressed }} 轮</span>
          </div>
          <div class="compose-tools">
            <input ref="picker" hidden type="file" multiple accept=".png,.jpg,.jpeg,.txt,.md" @change="picked">
            <button :disabled="!ready" @click="pick">＋ 附件</button>
            <div v-if="profile" class="profile-bar">
              <select aria-label="对话模型" :disabled="switching" :value="profile.id" @change="chooseProfile($event,'id')">
                <option v-for="p in profiles.profiles" :key="p.id" :value="p.id">{{ p.label }}</option>
              </select>
              <select v-if="profile.efforts.length" aria-label="思考档位" :disabled="switching" :value="profile.effort" @change="chooseProfile($event,'effort')">
                <option value="default">思考 · 默认</option>
                <option v-for="e in profile.efforts" :key="e" :value="e">思考 · {{ levels[e] }}</option>
              </select>
            </div>
            <button v-if="running" class="stop outline" :disabled="view.busy" @click="control(running, 'stop')">停止生成</button>
            <button v-else class="send" :disabled="switching || !view || view.busy || !!view.importing || (!view.draft.trim() && !view.attachments.length)" @click="send">发送 ↑</button>
          </div>
        </div>
      </div>
    </main>
    <dialog ref="deleteDialog" @close="deletion = undefined" class="material-viewer delete-confirm" aria-labelledby="delete-title" @cancel="deleting && $event.preventDefault()">
      <template v-if="deletion">
        <h2 id="delete-title">删除对话「{{ deletion.title }}」？</h2>
        <small>会话 {{ deletion.id.slice(0,8) }} · {{ deletion.turns }} 轮</small>
        <p>将移除会话、草稿和运行记录，删除后无法恢复。</p>
        <p v-if="deletion.running">当前生成将停止。{{ deletion.waiting ? '待审批操作也会失效。' : '' }}</p>
        <p v-if="deletion.documents.length">保留文档引用的 {{ deletion.references }} 条原始消息和 {{ deletion.cited }} 份附件。</p>
        <ul><li v-for="name in deletion.documents" :key="name">{{ name }}</li></ul>
        <p v-if="deletion.materials">工作区中的 {{ deletion.materials }} 份附件原件将继续保留。</p>
        <p v-if="deleteError" role="alert">{{ deleteError }}</p>
        <footer><button autofocus class="outline" :disabled="deleting" @click="deleteDialog?.close()">取消</button>
          <button class="confirm-delete" :disabled="deleting" @click="confirmDelete">删除对话</button></footer>
      </template>
    </dialog>
    <dialog ref="archiveDialog" @close="archive = undefined" class="material-viewer archive" aria-label="保留的原始消息">
      <header><h2>原始消息 · 会话已删除</h2><button @click="archiveDialog?.close()">关闭</button></header>
      <pre>{{ archive?.evidence }}</pre>
      <MaterialCard v-for="file in archive?.attachments" :key="file.id" :file="file" @open="viewer?.open(file, $event)" />
    </dialog>
    <RunRecords v-if="hasModelSettings" ref="records" :sessions="summaries"/>
    <dialog v-if="hasModelSettings" ref="historyDialog" class="material-viewer" aria-label="文档版本">
      <header><h2>交易系统与复盘的版本历史</h2><button @click="historyDialog?.close()">关闭</button></header>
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
