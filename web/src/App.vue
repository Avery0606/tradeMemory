<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import BridgeProbe from './BridgeProbe.vue'
import ModelSettings from './ModelSettings.vue'
import MaterialCard from './MaterialCard.vue'
import MaterialViewer from './MaterialViewer.vue'
import { useConversations, type Status } from './conversations'

const { summaries, active, view, ready, error, failNext, running, selected, choose, create, send, control, importFiles } = useConversations()
const hasModelSettings = computed(() => ready.value && typeof window.pywebview?.api?.model_settings === 'function')
const picker = ref<HTMLInputElement>()
const viewer = ref<InstanceType<typeof MaterialViewer>>()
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
const labels: Record<Status, string> = { running: '进行中', complete: '已完成', failed: '失败', stopped: '已停止' }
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
          :aria-current="s.id === active ? 'page' : undefined" :title="s.title" @click="choose(s.id)">{{ s.title }}</button>
      </nav>
      <footer>
        <span class="workspace-label">个人工作区</span>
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
              <p class="reply-text">{{ t.reply.text }}</p>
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
            <button v-if="running" class="stop outline" :disabled="view.busy" @click="control(running, 'stop')">停止生成</button>
            <button v-else class="send" :disabled="!view || view.busy || !!view.importing || (!view.draft.trim() && !view.attachments.length)" @click="send">发送 ↑</button>
          </div>
        </div>
      </div>
    </main>
    <aside v-show="actionsOpen" id="inspector" aria-label="本轮动作">
      <header><h2>本轮动作</h2><button id="close-inspector" ref="actionClose" class="icon" aria-label="收起本轮动作" @click="toggleActions">›</button></header>
      <ol v-if="selected" class="actions" :data-turn="selected.user.turn">
        <li v-for="action in selected.reply.actions" :key="action.name"><strong>{{ action.name }}</strong>
          <small>{{ labels[action.status] }}</small><div>{{ action.result }}</div></li>
      </ol>
      <p v-if="!selected">发出消息后，可以在这里查看本轮动作。</p>
      <p v-else-if="!selected.reply.actions.length">{{ selected.reply.error }}</p>
      <section v-if="selected" class="sources">
        <h3>本轮来源</h3>
        <button class="outline message-link" @click="locateMessage(selected.user.id ?? selected.user.turn)">定位原始消息</button>
        <button v-for="file in selected.user.attachments" :key="file.id" class="outline source-link" :data-material="file.id"
          @click="viewer?.open(file, $event, file.line)">{{ file.name }}{{ file.kind === 'text' ? ' · 第 ' + file.line + ' 行' : ' · 原图' }}</button>
      </section>
    </aside>
    <MaterialViewer ref="viewer" />
  </div>
</template>
