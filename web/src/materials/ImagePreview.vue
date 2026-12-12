<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { Maximize, Minus, Plus } from 'lucide-vue-next'
import IconButton from '../ui/IconButton.vue'

defineProps<{ src: string; name: string }>()
const stage = ref<HTMLElement>()
const photo = ref<HTMLImageElement>()
const scale = ref(1), x = ref(0), y = ref(0)
const dragging = ref(false)
const failed = ref(false)
let pointer: number | null = null
let lastX = 0, lastY = 0
let observer: ResizeObserver | undefined
const clamp = (n: number, limit: number) => Math.max(-limit, Math.min(n, limit))
function bound() {
  if (!stage.value || !photo.value) return
  x.value = clamp(x.value, Math.max(0, (photo.value.naturalWidth * scale.value - stage.value.clientWidth) / 2))
  y.value = clamp(y.value, Math.max(0, (photo.value.naturalHeight * scale.value - stage.value.clientHeight) / 2))
}
function fit() {
  if (!stage.value || !photo.value?.naturalWidth) return
  scale.value = Math.min(1, stage.value.clientWidth / photo.value.naturalWidth, stage.value.clientHeight / photo.value.naturalHeight)
  x.value = y.value = 0
}
function zoom(factor: number, px = 0, py = 0) {
  if (!photo.value?.naturalWidth || !scale.value) return
  const next = Math.max(.01, Math.min(16, scale.value * factor))
  const ratio = next / scale.value
  x.value = px - (px - x.value) * ratio
  y.value = py - (py - y.value) * ratio
  scale.value = next
  bound()
}
function wheel(e: WheelEvent) {
  if (!e.deltaY) return
  const rect = stage.value!.getBoundingClientRect()
  zoom(e.deltaY < 0 ? 1.2 : 1 / 1.2, e.clientX - rect.left - rect.width / 2, e.clientY - rect.top - rect.height / 2)
}
function start(e: PointerEvent) {
  if (e.button !== 0 || pointer !== null) return
  pointer = e.pointerId
  stage.value!.setPointerCapture(pointer)
  lastX = e.clientX; lastY = e.clientY
  dragging.value = true
}
function move(e: PointerEvent) {
  if (e.pointerId !== pointer) return
  x.value += e.clientX - lastX; y.value += e.clientY - lastY
  lastX = e.clientX; lastY = e.clientY
  bound()
}
function keys(e: KeyboardEvent) {
  if (e.ctrlKey || e.metaKey || e.altKey || failed.value) return
  switch (e.key) {
    case '+': case '=': zoom(1.2); break
    case '-': zoom(1 / 1.2); break
    case '0': fit(); break
    case '1': zoom(1 / scale.value); break
    case 'ArrowLeft': x.value += 60; break
    case 'ArrowRight': x.value -= 60; break
    case 'ArrowUp': y.value += 60; break
    case 'ArrowDown': y.value -= 60; break
    default: return
  }
  e.preventDefault()
  bound()
}
defineExpose({ keys })
onMounted(() => { observer = new ResizeObserver(fit); observer.observe(stage.value!) })
onUnmounted(() => observer?.disconnect())
</script>

<template>
  <div ref="stage" class="original-image" :class="{ dragging }" @wheel.prevent="wheel" @pointerdown="start" @pointermove="move"
    @lostpointercapture="pointer = null; dragging = false" @dblclick="fit">
    <span v-if="failed" role="alert">无法显示图片，请检查原件。</span>
    <img v-else ref="photo" :src="src" :alt="name" draggable="false" @load="fit" @error="failed = true"
      :style="{ transform: 'translate(-50%, -50%) translate(' + x + 'px,' + y + 'px) scale(' + scale + ')' }">
  </div>
  <div v-if="!failed" class="zoom-tools">
    <IconButton label="缩小图片 (−)" :disabled="scale <= .01" @click="zoom(1/1.2)"><Minus :size="17" /></IconButton>
    <button title="原始大小 (1)" aria-label="原始大小" @click="zoom(1/scale)"><output>{{ Math.round(scale * 100) }}%</output></button>
    <IconButton label="放大图片 (+)" :disabled="scale >= 16" @click="zoom(1.2)"><Plus :size="17" /></IconButton>
    <IconButton label="适应窗口 (0)" @click="fit"><Maximize :size="15" /></IconButton>
  </div>
</template>

<style scoped>
.original-image { position: relative; flex: 1; min-height: 0; overflow: hidden; background: #171817; border-radius: 12px; touch-action: none; cursor: grab; user-select: none; display: grid; place-items: center }
.original-image.dragging { cursor: grabbing }
.original-image img { position: absolute; top: 50%; left: 50%; width: auto; height: auto; max-width: none; max-height: none; pointer-events: none }
.original-image:not(.dragging) img { transition: transform 120ms ease-out }
.zoom-tools { display: flex; align-items: center; justify-content: center; gap: 8px; padding-top: 12px }
.zoom-tools button { color: inherit; padding: 6px; border-radius: 8px }
.zoom-tools button:hover { background: #ffffff20 }
.zoom-tools output { font-variant-numeric: tabular-nums; min-width: 54px; display: block; font-size: 13px }
</style>
