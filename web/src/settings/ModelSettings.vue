<script setup lang="ts">
import { play } from '../ui/motion'
import { api, desktop, type CloseChoice, type Profiles, type StorageLocation } from '../bridge'
import { computed, nextTick, ref } from 'vue'
import { Folder, Brain, Activity, Check, HardDrive, Server, Settings, SlidersHorizontal, X } from 'lucide-vue-next'
import IconButton from '../ui/IconButton.vue'
import MemoryLibrary from './MemoryLibrary.vue'
import MemorySettings from './MemorySettings.vue'
import BridgeProbe from './BridgeProbe.vue'
import ModelEditor from './ModelEditor.vue'
import { usePreferences } from './usePreferences'

const props = defineProps<{ profiles: Profiles }>()
const emit = defineEmits<{ documents:[]; changed: [profiles: Profiles] }>()
const tabs = [
  { id: 'models', title: '模型与服务商', short: '模型', icon: Server },
  { id: 'general', title: '通用', icon: SlidersHorizontal },
  { id: 'memory', title: '记忆', icon: Brain },
  { id: 'data', title: '本地数据', icon: HardDrive },
  { id: 'diagnostics', title: '连接诊断', icon: Activity },
] as const
const palettes = [{ id: 'warm', label: '暖灰' }, { id: 'neutral', label: '清白' }] as const
const sizes = [15, 16, 18] as const
type Tab = typeof tabs[number]['id']
const tab = ref<Tab>('models')
const dialog = ref<HTMLDialogElement>()
const body = ref<HTMLElement>()
const editor = ref<InstanceType<typeof ModelEditor>>()
const confirmDialog = ref<HTMLDialogElement>()
const confirmation = ref<{ title: string; detail: string; action: string; accept: () => void }>()
const active = computed(() => props.profiles.profiles.find(p => p.id === props.profiles.active))
const { preferences, volatile } = usePreferences()

const closeChoice=ref<CloseChoice>('ask')
const closeError=ref('')
async function preference(event?:Event){
  if(!desktop()?.close_preference)return
  try{
    closeChoice.value=await api().close_preference((event?.target as HTMLSelectElement)?.value as CloseChoice)
    closeError.value=''
  }catch{
    closeError.value='无法读取或保存关闭偏好。'
    if(event)(event.target as HTMLSelectElement).value=closeChoice.value
  }
}
const mode = ref('')
const modeError = ref('')
const updatingMode = ref(false)
const storage = ref<{ sessions: number; versions: number }>()
const loading = ref(false)

async function approvalMode(event?: Event) {
  const selector = event?.target as HTMLSelectElement | undefined
  updatingMode.value = true
  modeError.value = ''
  try { mode.value = await api().approval_mode(selector?.value) }
  catch {
    modeError.value = selector ? '更改失败，审批方式未更新。' : '未能读取审批方式。'
    if (selector) selector.value = mode.value
  } finally { updatingMode.value = false }
}
const location = ref<StorageLocation>()
const choosing = ref(false)
const folder=ref<HTMLElement>()
const locationError = ref('')
async function changeLocation(cancel: boolean) {
  choosing.value = true
  locationError.value = ''
  try {
    const next = await api().change_location(cancel)
    location.value = next
    if (!next.notice && !next.pending) locationError.value = cancel ? '已取消迁移，继续使用当前目录。' : '未选择新目录，存储位置未变。'
    if (!cancel && next.pending && !next.notice) {
      play(folder.value,[{}, {transform:'perspective(180px) rotateX(-38deg)'},{}],240)
    }
  }
  catch { locationError.value = '无法更改位置，请重试。' }
  finally { choosing.value = false }
}
async function loadStorage() {
  if (loading.value) return
  loading.value = true
  storage.value = undefined
  locationError.value = ''
  location.value = undefined
  try {
    const [sessions, versions, current] = await Promise.all([
      api().list_sessions(), api().versions(), api().storage_location()
    ])
    location.value = current
    storage.value = { sessions: sessions.length, versions: versions.length }
  } catch { /* Show an explicit retry instead of empty counts. */ }
  finally { loading.value = false }
}
function select(target: Tab) {
  if(target==='general')void preference()
  tab.value = target
  if (target === 'data') void loadStorage()
  if (body.value) body.value.scrollTop = 0
}
function open(target: Tab = 'models') {
  if (dialog.value?.open) {
    select(target)
    return
  }
  editor.value?.reset(props.profiles.active)
  select(target)
  if (!updatingMode.value) void approvalMode()
  dialog.value?.showModal()
}
async function confirm(title: string, detail: string, action: string, accept: () => void) {
  confirmation.value = { title, detail, action, accept }
  await nextTick()
  confirmDialog.value?.showModal()
}
function close() {
  if (editor.value?.pending) return
  if (editor.value?.dirty) {
    void confirm('放弃尚未保存的更改？', '模型表单中的修改尚未保存。', '放弃更改', () => dialog.value?.close())
  } else dialog.value?.close()
}
function resetEditor() {
  if (!dialog.value?.open) editor.value?.reset(props.profiles.active)
}
defineExpose({ open })
</script>

<template>
  <button class="nav-link" id="model-settings" aria-label="设置" title="设置" @click="open()"><Settings :size="18" /><span>设置</span></button>
  <Teleport to="body">
    <dialog ref="dialog" class="model-settings" aria-label="设置" @close="resetEditor" @cancel.prevent="close"
      @keydown.esc.stop @click.self="close">
      <div class="settings-frame">
        <nav class="tabs" aria-label="设置分类">
          <h2>设置</h2>
          <button v-for="item in tabs" :key="item.id" :data-tab="item.id"
            :aria-current="tab === item.id ? 'page' : undefined" @click="select(item.id)">
            <component :is="item.icon" :size="16" /><span>{{ item.title }}</span><span class="compact">{{ 'short' in item ? item.short : item.title }}</span>
          </button>
        </nav>
        <section class="pane" aria-labelledby="model-title">
          <header>
            <h2 id="model-title">{{ tabs.find(item => item.id === tab)?.title }}</h2>
            <IconButton label="关闭设置" :disabled="editor?.pending" @click="close"><X :size="18" /></IconButton>
          </header>
          <div class="contents" ref="body">
            <ModelEditor ref="editor" v-show="tab === 'models'" :profiles="profiles"
              @confirm="confirm" @changed="emit('changed', $event)" @diagnose="select('diagnostics')" />
            <div v-show="tab === 'general'" class="tab-content">
              <label class="row">操作审批
                <select id="approval-mode" :value="mode" :disabled="updatingMode || !mode" @change="approvalMode">
                  <option value="" disabled>未读取</option>
                  <option value="ask">始终询问</option><option value="review">帮我审批</option>
                </select>
              </label>
              <p v-if="modeError" role="alert">{{ modeError }} <button class="outline" @click="approvalMode()">重试</button></p>
              <p>“帮我审批”允许 AI 放行低风险操作。高风险或无法判断时仍会询问你。</p>
              <p>读取 .env、删除生效策略仍需你批准。</p>
              <label v-if="desktop()?.close_preference" class="row">关闭窗口时
                <select id="close-action" :value="closeChoice" @change="preference">
                  <option value="ask">每次询问</option>
                  <option value="tray">最小化到系统托盘</option>
                  <option value="exit">直接退出</option>
                </select>
              </label>
              <p v-if="closeError" role="alert">{{closeError}}</p>
              <h3>外观</h3>
              <div class="row">配色
                <div class="options" role="group" aria-label="配色">
                  <button v-for="item in palettes" :key="item.id" :aria-pressed="preferences.palette === item.id"
                    @click="preferences.palette = item.id"><Check v-if="preferences.palette === item.id" :size="14" />{{ item.label }}</button>
                </div>
              </div>
              <div class="row">对话字号
                <div class="options" role="group" aria-label="对话字号">
                  <button v-for="size in sizes" :key="size" :aria-pressed="preferences.size === size" @click="preferences.size = size">{{ size }} px</button>
                </div>
              </div>
              <div class="preview">说说你的交易想法…</div>
              <label class="row">减少动态效果<input class="toggle" type="checkbox" role="switch" v-model="preferences.reduced"></label>
              <p>关闭时跟随系统设置。</p>
              <p v-if="volatile" role="alert">无法存储偏好，本次更改仅对当前窗口有效。</p>
              <details class="shortcuts">
                <summary>快捷键</summary>
                <div class="row">搜索会话<kbd>Ctrl + K</kbd></div>
                <div class="row">发送消息<kbd>Enter</kbd></div>
                <div class="row">换行<kbd>Shift + Enter</kbd></div>
                <div class="row">粘贴截图<kbd>Ctrl + V</kbd></div>
              </details>
            </div>
            <template v-if="tab==='memory'">
              <MemoryLibrary/>
              <MemorySettings/>
            </template>
            <div v-show="tab === 'data'" class="tab-content">
              <template v-if="storage">
                <div class="row">本地会话<strong>{{ storage.sessions }}</strong></div>
                <button class="row documents" @click="emit('documents')">已保存文档与版本<strong>{{ storage.versions }} ›</strong></button>
              </template>
              <p v-else-if="loading">正在读取本地数据…</p>
              <p v-else role="alert">读取失败。 <button class="outline" @click="loadStorage">重试</button></p>
              <template v-if="location">
                <h3>存储位置</h3>
                <div class="path current-path"><span ref="folder"><Folder/></span>当前目录 · {{ location.root }}</div>
                <p v-if="choosing" role="status">{{location.pending?'正在取消迁移…':'正在选择并检查目录…'}}</p>
                <p>会话、附件、复盘、策略和记忆保存在一起。</p>
                <template v-if="location.enabled">
                  <p v-if="location.pending" role="status" class="path">关闭所有窗口后重新启动，将自动迁移至 {{ location.pending }}</p>
                  <p v-else>请选择专用的本地空文件夹。下次启动时自动迁移，校验通过后清理原文件。</p>
                  <button class="outline" :disabled="choosing" @click="changeLocation(!!location.pending)">
                    {{ location.pending ? '取消迁移' : '选择文件夹' }}
                  </button>
                </template>
                <p v-if="locationError || location.notice" role="status" class="path">{{ locationError || location.notice }}</p>
              </template>
              <h3>数据保留</h3>
              <p>删除对话后，文档引用的原始消息和附件仍会保留。</p>

            </div>
            <BridgeProbe v-show="tab === 'diagnostics'" :profile="active" :editing="!!editor?.pending" @configure="select('models')" />
          </div>
        </section>
      </div>
    </dialog>
    <dialog class="confirm-settings" ref="confirmDialog" aria-labelledby="settings-confirm-title" @keydown.esc.stop @close="confirmation = undefined">
      <template v-if="confirmation">
        <h2 id="settings-confirm-title">{{ confirmation.title }}</h2>
        <p>{{ confirmation.detail }}</p>
        <div>
          <button class="outline" autofocus @click="confirmDialog?.close()">取消</button>
          <button class="primary" @click="confirmation.accept(); confirmDialog?.close()">{{ confirmation.action }}</button>
        </div>
      </template>
    </dialog>
  </Teleport>
</template>

<style>
:root[data-palette=neutral] {
  --canvas: #fafafa; --surface: #fff; --sidebar: #f0f1f3; --ink: #1d2027;
  --muted: #585e69; --border: #dfe1e6;
}
:root[data-motion=reduce] *, :root[data-motion=reduce] *::before, :root[data-motion=reduce] *::after,
:root[data-motion=reduce] dialog::backdrop {
  animation: none !important;
  transition: none !important;
  scroll-behavior: auto !important;
}
</style>

<style scoped>
.model-settings { width: min(810px, 94vw); height: min(618px, 90dvh); padding: 0; overflow: hidden }
.settings-frame { height: 100%; display: grid; grid-template-columns: 196px minmax(0, 1fr); grid-template-rows: minmax(0, 1fr) }
.settings-frame h2, .confirm-settings h2 { font-size: 19px; font-weight: 600; margin: 0; line-height: 1.4 }
.tabs { padding: 26px 13px; overflow: auto; background: var(--sidebar); display: flex; flex-direction: column; gap: 5px }
.tabs .compact { display:none }
.tabs h2 { margin: 0 11px 18px }
.tabs button { display: flex; align-items: center; gap: 11px; font-size: 14px; padding: 10px 12px; color: var(--muted); border-radius: 9px; white-space: nowrap }
.tabs button:hover { color: var(--ink); background: var(--canvas) }
.tabs button[aria-current] { color: var(--ink); background: var(--surface); box-shadow: 0 1px 3px #30240f0a }
.tabs button[aria-current] svg { color: var(--accent) }
.pane { display: flex; flex-direction: column; min-height: 0; min-width: 0; background: var(--surface); font-size: 14px }
.pane header { display: flex; justify-content: space-between; align-items: center; margin: 0; padding: 22px 24px 20px 30px }
.contents { padding: 4px 30px 26px; overflow: auto; overscroll-behavior: contain }
.contents > div { animation: reveal 170ms ease-out }
@keyframes reveal { from { opacity: 0; transform: translateY(3px) } }
.pane h3 { margin: 26px 0 6px; font-size: 15px; font-weight: 600 }
.pane p, .confirm-settings p { color: var(--muted); font-size: 13px; line-height: 1.75; margin: 9px 0; overflow-wrap: anywhere }
.pane [role=alert] { color: var(--danger) }
.row { display: flex; gap: 8px; align-items: center; justify-content: space-between; flex-wrap: wrap; padding: 13px 0; border-bottom: 1px solid var(--border) }
kbd, .options { display: flex; padding: 3px; border-radius: 9px; background: var(--sidebar); font-size: 13px }
kbd { border-radius: 5px; padding: 3px 6px; font-family: inherit }
.options button { display: flex; align-items: center; gap: 4px; padding: 6px 10px; font-size: 13px; color: var(--muted); border-radius: 7px }
.options button[aria-pressed=true] { background: var(--surface); color: var(--ink); box-shadow: 0 1px 4px #30240f11 }
.current-path{padding:10px 12px;border-radius:8px;background:var(--canvas)}
.current-path span{display:inline-block;color:var(--accent);margin-right:8px;transform-origin:bottom}
.path { overflow-wrap: anywhere; user-select: text }
.shortcuts { margin-top: 20px }
.shortcuts summary { cursor: pointer; font-weight: 500 }
.preview { margin: 12px 0; padding: 14px; font-size: var(--message-size,16px); border-radius: 12px; background: var(--canvas) }
input.toggle { appearance: none; margin: 0; padding: 3px; cursor: pointer; border: 0; width: 38px; height: 22px; background: var(--muted); border-radius: 20px; transition: background 160ms }
.toggle::before { content: ''; display: block; border-radius: 50%; width: 16px; height: 16px; transition: transform 160ms; background: white }
input.toggle:checked { background: var(--accent) }
.toggle:checked::before { transform: translateX(16px) }
.confirm-settings { width: min(390px, 94vw); padding: 24px; overflow-wrap: anywhere }
.confirm-settings > div { margin-top: 20px; display: flex; gap: 10px; justify-content: flex-end }
.confirm-settings .primary { background: var(--danger) }
@media (max-width: 720px) {
  .settings-frame { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(0, 1fr) }
  .tabs { flex-direction: row; padding: 8px; flex-wrap: wrap; gap: 2px }
  .tabs h2, .tabs svg, .tabs button span:first-of-type { display: none }
  .tabs .compact { display:inline }
  .tabs button { font-size: 13px; padding: 8px 6px }
  .pane header { padding: 14px 18px 10px }
  .contents { padding: 4px 18px 18px }
}
</style>
