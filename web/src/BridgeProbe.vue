<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { CircleCheck, CircleX, Image, LoaderCircle, Text, Wrench } from 'lucide-vue-next'
import type { Profile } from './conversations'

const props = defineProps<{ profile?: Profile; editing: boolean }>()
defineEmits<{ configure: [] }>()
const checks = [
  { id: 'text', label: '文本连接', icon: Text },
  { id: 'image', label: '图片输入', icon: Image },
  { id: 'tools', label: '工具调用', icon: Wrench },
]
const pending = ref('')
const results = ref<Record<string, { ok: boolean; message: string }>>({})
const ready = ref(false)
const value = ref('TradeMemory')
const result = ref('')
const error = ref('')
const echoPending = ref(false)

function checkBridge() {
  ready.value = typeof window.pywebview?.api?.echo === 'function'
}
onMounted(() => {
  window.addEventListener('pywebviewready', checkBridge)
  checkBridge()
})
onUnmounted(() => window.removeEventListener('pywebviewready', checkBridge))
watch(() => props.profile, () => { results.value = {} })

async function probe(id: string) {
  if (pending.value || !props.profile?.has_key || props.editing) return
  const profile = props.profile
  pending.value = id
  delete results.value[id]
  try {
    const response = await window.pywebview!.api!.probe_model(id)
    if (profile === props.profile) results.value[id] = response
  } catch {
    if (profile === props.profile) results.value[id] = { ok: false, message: '检测失败，请重试。' }
  } finally { pending.value = '' }
}

async function echo() {
  const api = window.pywebview?.api
  if (!api || echoPending.value) return
  echoPending.value = true
  error.value = result.value = ''
  try { result.value = await api.echo(value.value) }
  catch { error.value = '通信失败，请重新测试。' }
  finally { echoPending.value = false }
}
</script>

<template>
  <div id="diagnostics">
    <h3>模型检测<span v-if="profile">{{ profile.label }}</span></h3>
    <p v-if="!profile?.has_key">请先 <button class="configure" @click="$emit('configure')">配置模型与密钥</button>。</p>
    <p v-else>每次测试都会向当前使用的模型发送测试内容，可能产生费用。</p>
    <div v-for="check in checks" :key="check.id" class="model-check">
      <span><component :is="check.icon" :size="16" />{{ check.label }}</span>
      <output :class="{ failed: results[check.id]?.ok === false }" :data-result="check.id">
        <component v-if="results[check.id]" :is="results[check.id].ok ? CircleCheck : CircleX" :size="15" />
        {{ results[check.id]?.message }}
      </output>
      <button class="outline" :data-probe="check.id" :aria-label="'测试' + check.label"
        :disabled="!!pending || editing || !profile?.has_key" @click="probe(check.id)">
        <LoaderCircle v-if="pending === check.id" class="spin" :size="14" />{{ pending === check.id ? '检测中' : '测试' }}
      </button>
    </div>
    <h3>桌面连接</h3>
    <p v-if="ready">发送一段文本，检查本机桌面服务能否原样返回。</p>
    <form v-if="ready" class="probe" @submit.prevent="echo">
      <input id="probe-input" aria-label="测试文本" v-model="value" autocomplete="off" :disabled="echoPending" @input="result = error = ''">
      <button id="probe-submit" class="outline" :disabled="echoPending || !value.length">
        {{ echoPending ? '等待返回…' : '测试连接' }}
      </button>
      <span v-if="error" class="failed" role="alert">{{ error }}</span>
      <output id="probe-result" aria-label="桌面返回值">{{ result }}</output>
    </form>
    <p v-else>请在桌面窗口中测试连接。</p>
  </div>
</template>

<style scoped>
h3 { font-size: 15px; margin: 24px 0 7px; overflow-wrap: anywhere }
h3:first-child { margin-top: 6px }
h3 span { color: var(--muted); font-weight: normal; margin-left: 10px }
p { color: var(--muted); font-size: 13px; line-height: 1.65; margin: 0 0 10px }
.configure { color: var(--accent) }
.model-check { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 12px; padding: 11px 0; border-bottom: 1px solid var(--border) }
span, output { display: flex; align-items: center; gap: 8px; overflow-wrap: anywhere }
h3 span { display: inline }
output { color: var(--success); font-size: 13px; justify-content: flex-end }
output svg { flex: none }
.failed { color: var(--danger) }
.probe { display: grid; grid-template-columns: minmax(0,1fr) auto; gap: 10px }
.probe input { width: 100%; min-width: 0 }
.probe output, .probe span { grid-column: 1 / -1; justify-content: start }
.spin { animation: rotation .9s linear infinite }
@keyframes rotation { to { transform: rotate(360deg) } }
@media (max-width: 540px) {
  .model-check { grid-template-columns: minmax(0,1fr) auto }
  .model-check output { grid-area: 2 / 1 / 3 / -1; justify-content: start }
  .model-check output:empty { display: none }
}
</style>
