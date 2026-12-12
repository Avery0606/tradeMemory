<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
defineProps<{ src: string; name: string }>()
const stage = ref<HTMLElement>()
const photo = ref<HTMLImageElement>()
const scale = ref(1), x = ref(0), y = ref(0)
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
  const next = Math.max(0.02, Math.min(16, scale.value * factor))
  const ratio = next / scale.value
  x.value = px - (px - x.value) * ratio
  y.value = py - (py - y.value) * ratio
  scale.value = next
  bound()
}
function wheel(e: WheelEvent) {
  const rect = stage.value!.getBoundingClientRect()
  zoom(e.deltaY < 0 ? 1.2 : 1 / 1.2, e.clientX - rect.left - rect.width / 2, e.clientY - rect.top - rect.height / 2)
}
function start(e: PointerEvent) {
  if (e.button !== 0 || pointer !== null) return
  pointer = e.pointerId
  stage.value!.setPointerCapture(pointer)
  lastX = e.clientX; lastY = e.clientY
}
function move(e: PointerEvent) {
  if (e.pointerId !== pointer) return
  x.value += e.clientX - lastX; y.value += e.clientY - lastY
  lastX = e.clientX; lastY = e.clientY
  bound()
}
onMounted(() => { observer = new ResizeObserver(fit); observer.observe(stage.value!) })
onUnmounted(() => observer?.disconnect())
</script>
<template>
  <div ref="stage" class="original-image" @wheel.prevent="wheel" @pointerdown="start" @pointermove="move"
    @lostpointercapture="pointer = null" @dblclick="fit">
    <img ref="photo" :src="src" :alt="name" draggable="false" @load="fit"
      :style="{ transform: 'translate(-50%, -50%) translate(' + x + 'px,' + y + 'px) scale(' + scale + ')' }">
  </div>
  <div class="zoom-tools">
    <button aria-label="缩小图片" @click="zoom(1/1.2)">−</button>
    <output>{{ Math.round(scale * 100) }}%</output>
    <button aria-label="放大图片" @click="zoom(1.2)">＋</button>
    <button @click="fit">适应窗口</button>
  </div>
</template>
<style scoped>
.original-image { position:relative; flex:1; min-height:0; max-height:none; overflow:hidden; background:#1e201f; touch-action:none; cursor:grab; user-select:none }
.original-image:active { cursor:grabbing }
.original-image img { position:absolute; top:50%; left:50%; width:auto; height:auto; max-width:none; max-height:none; pointer-events:none }
.zoom-tools { display:flex; align-items:center; justify-content:center; gap:12px; padding-top:8px }
.zoom-tools output { font-variant-numeric:tabular-nums }
</style>
