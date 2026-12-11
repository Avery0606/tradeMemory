<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import type { Material } from './conversations'

const dialog = ref<HTMLDialogElement>()
const mark = ref<HTMLElement>()
const file = ref<Material>()
const content = ref('')
const error = ref('')
const loaded = ref(false)
const zoom = ref(false)
const line = ref(1)
const requestedLine = ref(1)
const lines = computed(() => content.value.split(/\r\n|[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]/))
let origin: HTMLElement | null = null
let generation = 0

async function locate(n: number) {
  line.value = Math.max(1, Math.min(lines.value.length, Math.trunc(n) || 1))
  requestedLine.value = line.value
  await nextTick()
  mark.value?.scrollIntoView({ block: 'center' })
}
async function open(material: Material, event: MouseEvent | HTMLElement, targetLine = 1) {
  const request = ++generation
  origin = event instanceof HTMLElement ? event : event.currentTarget as HTMLElement
  file.value = material
  loaded.value = false
  content.value = error.value = ''
  zoom.value = false
  dialog.value?.showModal()
  try {
    const data = await window.pywebview!.api!.read_material(material.id, false)
    if (request !== generation) return
    content.value = data
    loaded.value = true
    if (material.kind === 'text') await locate(targetLine)
  } catch (e) {
    if (request === generation) error.value = '读取原件失败：' + String(e)
  }
}
function closed() {
  // A queued native close event may arrive after another source has opened.
  if (dialog.value?.open) return
  generation++
  content.value = ''
  loaded.value = false
  origin?.focus({ preventScroll: true })
}
defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="material-viewer" aria-labelledby="material-title" @close="closed" @keydown.esc.stop>
    <header><h2 id="material-title">{{ file?.name }}</h2>
      <button autofocus class="outline" @click="dialog?.close()">关闭</button></header>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!loaded">正在读取原件…</p>
    <template v-else-if="file?.kind === 'image'">
      <button class="outline" @click="zoom = !zoom">{{ zoom ? '适应窗口' : '原始尺寸' }}</button>
      <div class="original-image"><img :src="content" :alt="file.name" :class="{ zoom }"></div>
    </template>
    <template v-else>
      <form class="line-jump" @submit.prevent="locate(requestedLine)">
        <label>原文行号 <input v-model.number="requestedLine" type="number" min="1" :max="lines.length" required></label>
        <button class="outline">定位</button>
      </form>
      <pre class="source-text"><span v-if="line > 1">{{ lines.slice(0, line - 1).join('\n') + '\n' }}</span><mark ref="mark" :data-line="line">{{ lines[line - 1] }}</mark><span v-if="line < lines.length">{{ '\n' + lines.slice(line).join('\n') }}</span></pre>
    </template>
  </dialog>
</template>
