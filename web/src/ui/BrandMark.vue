<script lang="ts">
let heroSeen = false
let railSeen = false
</script>
<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { canMove, play } from './motion'

const props = defineProps<{ hero?: boolean; ready: boolean }>()
const mark = ref<SVGSVGElement>()
const fine = matchMedia('(pointer: fine)')
let frame = 0
function reveal() {
  const svg = mark.value
  if (!svg || !props.ready || (props.hero ? heroSeen : railSeen)) return
  if (props.hero) heroSeen = true
  railSeen = true
  if (!canMove() || !CSS.supports('transform', 'perspective(480px) translateZ(1px)')) return
  if (props.hero) {
    svg.querySelectorAll('g path').forEach((bar, i) => {
      const z = [12, -9, 7, -5][i]
      play(bar, [{
        transform: 'perspective(480px) translate3d(0,' + z / 4 + 'px,' + z + 'px) rotateY(' + z + 'deg)',
        filter: 'drop-shadow(1px 2px 1px #81360f50)', opacity: .58
      }, {transform: 'none', filter: 'none', opacity: 1}], 228, i * 24)
    })
  }
  play(svg.lastElementChild, [{strokeDashoffset: 1}, {strokeDashoffset: 0}], 240, props.hero ? 120 : 0)
}
let x = 0, y = 0
function follow(e: PointerEvent) {
  if (!props.hero || !fine.matches || !canMove()) return
  x = e.clientX
  y = e.clientY
  if (frame) return
  frame = requestAnimationFrame(() => {
    frame = 0
    const svg = mark.value
    if (!svg || !canMove()) return
    const rect = svg.getBoundingClientRect()
    const dx = x - rect.left - rect.width / 2
    const dy = y - rect.top - rect.height / 2
    const radius = Math.max(1, rect.width / 2, Math.hypot(dx, dy))
    svg.style.setProperty('--shift', dx / radius + 'px ' + dy / radius + 'px')
    svg.style.setProperty('--back', -dx / radius + 'px ' + -dy / radius + 'px')
  })
}
function reset() {
  cancelAnimationFrame(frame)
  frame = 0
  mark.value?.style.removeProperty('--shift')
  mark.value?.style.removeProperty('--back')
}
watch(() => props.ready, reveal, {flush:'post'})
onMounted(() => {
  reveal()
  document.addEventListener('motionstop', reset)
  fine.addEventListener('change', reset)
})
onUnmounted(() => {
  reset()
  document.removeEventListener('motionstop', reset)
  fine.removeEventListener('change', reset)
})
</script>
<template>
  <svg ref="mark" class="brandmark" viewBox="0 0 40 40" fill="none" aria-hidden="true"
    @pointermove="follow" @pointerleave="reset" @pointercancel="reset">
    <g stroke="currentColor" stroke-width="4.8" stroke-linecap="round">
      <path d="M5 22v8"/><path d="M15 13v13"/><path d="M25 17v12"/><path d="M35 6v14"/>
    </g>
    <path d="M5 17 15 8l10 4 9-10" pathLength="1" stroke-dasharray="1" stroke="currentColor"
      stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" transform="translate(0 1)"/>
  </svg>
</template>
<style scoped>
svg{cursor:default}
g,svg>path{transition:translate 160ms var(--ease)}
g{translate:var(--back,0 0)}
svg>path{translate:var(--shift,0 0)}
g path{transform-box:fill-box;transform-origin:center}
</style>
