<script setup lang="ts">
import { canMove, play, highlight } from '../ui/motion'
import { api, type Material } from '../bridge'
import { computed, nextTick, onUnmounted, ref } from 'vue'
import { ChevronLeft, ChevronRight, Copy, FileText, Image, X } from 'lucide-vue-next'
import ImagePreview from './ImagePreview.vue'
import IconButton from '../ui/IconButton.vue'

const dialog = ref<HTMLDialogElement>()
const preview = ref<InstanceType<typeof ImagePreview>>()
const mark = ref<HTMLElement>()
const file = ref<Material>()
const content = ref('')
const error = ref('')
const copied = ref('')
const loaded = ref(false)
const line = ref(1)
const requestedLine = ref(1)
const lines = computed(() => content.value.split(/\r\n|[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]/))
const group = ref<Material[]>([])
const index = computed(() => group.value.findIndex(item => item.id === file.value?.id))
let origin: HTMLElement | null = null
let generation = 0
let flight: Animation | undefined
let sourceId = ''
onUnmounted(()=>flight?.cancel())
function thumbnail() {
  const img = origin?.querySelector('img')
  if (!img?.isConnected) return
  const rect = img.getBoundingClientRect()
  if (!rect.width || rect.right <= 0 || rect.left >= innerWidth || rect.top >= innerHeight || rect.bottom <= 0) return
  for (let parent = img.parentElement; parent; parent = parent.parentElement) {
    if (getComputedStyle(parent).overflow === 'visible') continue
    const box = parent.getBoundingClientRect()
    if (rect.bottom <= box.top || rect.top >= box.bottom || rect.left >= box.right || rect.right <= box.left) return
  }
  return rect
}
function fly(back = false) {
  const panel = dialog.value
  if (!panel || file.value?.kind !== 'image' || !canMove()) return
  const stage = panel.querySelector<HTMLElement>('.original-image')
  const from = (back && stage ? stage : panel).getBoundingClientRect()
  const to = file.value.id === sourceId ? thumbnail() : undefined
  const small = to ? {
    transform: 'translate(' + (to.left + to.width/2 - from.left - from.width/2) + 'px,' +
      (to.top + to.height/2 - from.top - from.height/2) + 'px) scale(' + Math.min(to.width/from.width,to.height/from.height) + ')',
    opacity: .35
  } : {opacity:0}
  flight?.cancel()
  if (!back) {
    flight = play(panel,[small,{}],220)
    return
  }
  // Release the native dialog and focus immediately. Only the image travels back.
  const image = stage?.querySelector('img')
  if (!image || !stage) return
  const ghost = document.createElement('div')
  const copy = document.createElement('img')
  const rect = image.getBoundingClientRect()
  copy.src = image.src
  Object.assign(copy.style,{position:'absolute',left:rect.left-from.left+'px',top:rect.top-from.top+'px',
    width:rect.width+'px',height:rect.height+'px',maxWidth:'none',maxHeight:'none'})
  ghost.append(copy)
  ghost.setAttribute('aria-hidden','true')
  Object.assign(ghost.style,{position:'fixed',pointerEvents:'none',overflow:'hidden',background:'#171817',
    zIndex:'10',borderRadius:'12px',left:from.left+'px',top:from.top+'px',width:from.width+'px',height:from.height+'px'})
  document.body.append(ghost)
  flight = play(ghost,[{}, {...small,opacity:0}],to?220:120)
  if (flight) flight.finished.then(()=>ghost.remove(),()=>ghost.remove())
  else ghost.remove()
}
function dismiss() {
  fly(true)
  dialog.value?.close()
}

async function locate(n: number) {
  line.value = Math.max(1, Math.min(lines.value.length, Math.trunc(n) || 1))
  requestedLine.value = line.value
  await nextTick()
  mark.value?.scrollIntoView({ block: 'center' })
  highlight(mark.value)
}
async function load(material: Material, targetLine = 1) {
  const request = ++generation
  file.value = material
  requestedLine.value = targetLine
  loaded.value = false
  content.value = error.value = copied.value = ''
  try {
    const data = await api().read_material(material.id, false)
    if (request !== generation) return
    content.value = data
    loaded.value = true
    if (material.kind === 'text') await locate(targetLine)
  } catch {
    if (request === generation) error.value = '读取原件失败。请确认文件仍存在。'
  }
}
async function open(material: Material, event: MouseEvent | HTMLElement, targetLine = 1, files: Material[] = []) {
  flight?.cancel()
  sourceId = material.id
  origin = event instanceof HTMLElement ? event : event.currentTarget as HTMLElement
  group.value = material.kind === 'image' ? files.filter(item => item.kind === 'image') : []
  dialog.value?.showModal()
  const loading = load(material, targetLine)
  await nextTick()
  if (file.value?.id === material.id && dialog.value?.open) fly()
  await loading
}
function change(offset: number) {
  const next = group.value[index.value + offset]
  if (next) void load(next)
}
function keys(event: KeyboardEvent) {
  if (file.value?.kind !== 'image') return
  if (event.key === 'PageDown' || event.key === 'PageUp') {
    event.preventDefault()
    change(event.key === 'PageDown' ? 1 : -1)
  } else preview.value?.keys(event)
}
async function copy() {
  const request = generation
  try {
    await navigator.clipboard.writeText(content.value)
    if (request === generation) copied.value = '已复制'
  } catch {
    if (request === generation) copied.value = '请手动复制'
  }
}
function closed() {
  if (dialog.value?.open) return
  generation++
  content.value = ''
  group.value = []
  loaded.value = false
  if (!document.activeElement?.closest(".message-source")) origin?.focus({ preventScroll: true })
}
defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="material-viewer reader" :class="{ 'image-dialog': file?.kind === 'image' }"
    aria-labelledby="material-title" @close="closed" @cancel.prevent="dismiss" @pointerdown="flight?.cancel()" @wheel="flight?.cancel()" @keydown.esc.stop @keydown="keys">
    <header>
      <component :is="file?.kind === 'image' ? Image : FileText" :size="17" />
      <h2 id="material-title" :title="file?.name">{{ file?.name }}</h2>
      <IconButton class="exit" label="关闭预览" autofocus @click="dismiss"><X :size="18" /></IconButton>
      <template v-if="group.length > 1 && index >= 0">
        <IconButton label="上一张 (PageUp)" :disabled="index === 0" @click="change(-1)"><ChevronLeft :size="17" /></IconButton>
        <span>{{ index + 1 }} / {{ group.length }}</span>
        <IconButton label="下一张 (PageDown)" :disabled="index === group.length - 1" @click="change(1)"><ChevronRight :size="17" /></IconButton>
      </template>
    </header>
    <p v-if="error" role="alert">{{ error }} <button class="outline" @click="file && load(file, requestedLine)">重试</button></p>
    <p v-else-if="!loaded" role="status">正在读取原件…</p>
    <ImagePreview v-else-if="file?.kind === 'image'" ref="preview" :key="file.id" :src="content" :name="file.name" />
    <template v-else>
      <form class="line-jump" @submit.prevent="locate(requestedLine)">
        <label>原文行号 <input v-model.number="requestedLine" type="number" min="1" :max="lines.length" required></label>
        <button class="outline">定位</button>
        <span role="status">{{ copied }}</span>
        <IconButton label="复制原文" @click="copy"><Copy :size="16" /></IconButton>
      </form>
      <pre class="source-text" tabindex="0"><span v-if="line > 1">{{ lines.slice(0, line - 1).join('\n') + '\n' }}</span><mark ref="mark" :data-line="line">{{ lines[line - 1] }}</mark><span v-if="line < lines.length">{{ '\n' + lines.slice(line).join('\n') }}</span></pre>
    </template>
  </dialog>
</template>

<style scoped>
.reader[open] { display: flex; flex-direction: column; width: min(840px, 94vw); height: min(760px, 90dvh); padding: 18px; overflow: hidden }
.reader.image-dialog[open] { animation:none; background: #222321; border-color: #363735; color: #fcfcfc; width: 96vw; max-width: 96vw; height: 94dvh; max-height: 94dvh; padding: 12px 14px }
.reader.image-dialog::backdrop { background: #121311ce }
.reader.image-dialog header :deep(button) { color: inherit }
.reader.image-dialog header :deep(button:hover) { background: #ffffff20 }
.reader header, .line-jump { display: flex; align-items: center; gap: 8px; margin: 0 0 14px; font-size: 13px }
.reader header h2 { font-size: 16px; font-weight: 550; margin: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; flex: 1 }
.reader header .exit { order: 2 }
.reader p { margin: auto; font-size: 14px }
.source-text { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; background: var(--canvas); border: 1px solid var(--border); padding: 20px; font: 14px/1.8 Consolas, monospace; overflow: auto; min-height: 0; flex: 1; border-radius: 12px }
.source-text mark { background: #ffdfa8; color: var(--ink); border-radius: 3px }
.line-jump { flex-wrap: wrap }
.line-jump input { width: 78px; padding: 6px }
.line-jump span { margin-left: auto; color: var(--muted) }
</style>
