<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'

declare global {
  interface Window {
    pywebview?: { api?: { echo: (value: string) => Promise<string> } }
  }
}

const value = ref('')
const result = ref('')
const error = ref('')
const pending = ref(false)
const ready = ref(false)

function checkBridge() {
  ready.value = typeof window.pywebview?.api?.echo === 'function'
}

onMounted(() => {
  window.addEventListener('pywebviewready', checkBridge)
  checkBridge()
})
onUnmounted(() => window.removeEventListener('pywebviewready', checkBridge))

async function probe() {
  const api = window.pywebview?.api
  if (!api || pending.value) return
  pending.value = true
  error.value = ''
  result.value = ''
  try {
    result.value = await api.echo(value.value)
  } catch {
    error.value = '通信失败，请重新测试。'
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <details id="diagnostics">
    <summary>连接诊断</summary>
    <form v-if="ready" class="probe" @submit.prevent="probe">
      <label for="probe-input">发送给 Python 的文本</label>
      <input id="probe-input" v-model="value" autocomplete="off">
      <button id="probe-submit" class="outline" :disabled="pending || !value.length">
        {{ pending ? '等待返回…' : '测试连接' }}
      </button>
      <span v-if="error" role="alert">{{ error }}</span>
      <output id="probe-result" aria-label="Python 返回值">{{ result }}</output>
    </form>
    <p v-else>请在桌面窗口中测试 Python 连接。</p>
  </details>
</template>
