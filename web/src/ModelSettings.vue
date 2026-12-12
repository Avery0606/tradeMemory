<script setup lang="ts">
import { computed, ref } from 'vue'
import type { ModelSettings } from './conversations'

const dialog = ref<HTMLDialogElement>()
const saved = ref<ModelSettings>({base_url: '', model: '', has_key: false})
const url = ref(''), model = ref(''), key = ref(''), notice = ref('')
const results = ref<Record<string, string>>({})
const mode = ref('ask')
async function changeMode(event: Event) {
  try { mode.value = await api().approval_mode((event.target as HTMLSelectElement).value) }
  catch { notice.value = '审批偏好保存失败' }
}
const pending = ref(false)
const dirty = computed(() => url.value !== saved.value.base_url || model.value !== saved.value.model || !!key.value)
const checks = [{id:'text', label:'文本连接'}, {id:'image', label:'图片输入'}, {id:'tools', label:'工具调用'}]
const api = () => window.pywebview!.api!
function fill(value: ModelSettings) {
  saved.value = value
  url.value = value.base_url
  model.value = value.model
  key.value = ''
}
async function open() {
  notice.value = ''
  try {
    const config = await api().model_settings()
    if (config.base_url !== saved.value.base_url || config.model !== saved.value.model) results.value = {}
    fill(config)
    mode.value = await api().approval_mode()
  } catch { notice.value = '读取配置失败，请检查配置文件和系统凭据库。' }
  dialog.value?.showModal()
}
async function save() {
  pending.value = true
  try {
    const response = await api().save_model_settings(url.value, model.value, key.value)
    if ('error' in response) { notice.value = response.error; return }
    fill(response)
    results.value = {}
    notice.value = '已保存'
  } catch { notice.value = '保存失败' }
  finally { pending.value = false }
}
async function probe(id: string) {
  pending.value = true
  results.value[id] = '检测中…'
  try { results.value[id] = (await api().probe_model(id)).message }
  catch { results.value[id] = '检测失败，请重试。' }
  finally { pending.value = false }
}
</script>
<template>
  <button class="icon" id="model-settings" aria-label="模型设置" title="模型设置" @click="open">⚙</button>
  <dialog ref="dialog" class="material-viewer model-settings" aria-labelledby="model-title" @close="key = ''" @keydown.esc.stop>
    <header><h2 id="model-title">模型设置</h2><button class="outline" @click="dialog?.close()">关闭</button></header>
    <form @submit.prevent="save">
      <label>Base URL<input id="model-url" v-model="url" required></label>
      <label>模型名<input id="model-name" v-model="model" required></label>
      <label>API Key<input id="model-key" v-model="key" type="password" autocomplete="new-password" :placeholder="saved.has_key && url === saved.base_url ? '已配置，留空沿用' : '输入此端点的 Key'"></label>
      <button class="outline" :disabled="pending">保存配置</button><span role="status">{{ notice }}</span>
    </form>
    <label>文件工具审批 <select :value="mode" @change="changeMode">
      <option value="ask">始终询问</option><option value="review">帮我审批</option></select></label>
    <p>始终询问会逐次暂停。帮我审批时，AI 可放行普通笔记的新建，高风险或无法判断时由你决定。读取 .env、删除生效系统都要本人批准。</p>
    <p>每轮对话会将生效交易系统的完整正文发送到配置的模型端点。</p>
    <div v-for="check in checks" :key="check.id" class="model-check">
      <button class="outline" :data-probe="check.id" :disabled="pending || dirty || !saved.has_key" @click="probe(check.id)">测试{{ check.label }}</button>
      <output :data-result="check.id">{{ results[check.id] }}</output>
    </div>
  </dialog>
</template>
