<script setup lang="ts">
import { api, type Profile, type Profiles } from '../bridge'
import { computed, nextTick, ref, watch } from 'vue'
import { Check, KeyRound, LoaderCircle, Plus, Server, Trash2 } from 'lucide-vue-next'

const props = defineProps<{ profiles: Profiles }>()
const emit = defineEmits<{
  changed: [profiles: Profiles]
  confirm: [title: string, detail: string, action: string, accept: () => void]
  diagnose: []
}>()
const blank = (): Profile => ({
  id: '', label: '', model: '', base_url: '', has_key: false, limit: null,
  protocol: 'default', efforts: [], effort: 'default',
})
const form = ref(blank())
const key = ref('')
const saved = computed(() => props.profiles.profiles.find(p => p.id === form.value.id))
const sameEndpoint = computed(() => !!saved.value?.has_key && form.value.base_url.trim() === saved.value.base_url)
const original = ref('')
const dirty = computed(() => original.value !== JSON.stringify(form.value) || !!key.value)
const notice = ref('')
const failed = ref(false)
const pending = ref(false)
const labelInput = ref<HTMLInputElement>()
const list = ref<HTMLElement>()

function reset(id: string) {
  const item = props.profiles.profiles.find(p => p.id === id) ?? blank()
  form.value = { ...item, efforts: [...item.efforts] }
  original.value = JSON.stringify(form.value)
  key.value = notice.value = ''
  failed.value = false
}
function select(id: string) {
  if (pending.value || (id && id === form.value.id)) return
  const activate = () => {
    reset(id)
    void nextTick(() => labelInput.value?.focus())
  }
  if (dirty.value) emit('confirm', '放弃尚未保存的更改？', '切换后，当前表单将恢复为上次保存的配置。', '放弃更改', activate)
  else activate()
}
function remove() {
  const label = saved.value?.label
  if (label) emit('confirm', '删除「' + label + '」？', '将移除模型配置和对应的系统凭据。已有对话保留。', '删除模型', () => void save('delete'))
}
async function save(action: 'save' | 'delete') {
  if (pending.value) return
  pending.value = true
  notice.value = ''
  failed.value = false
  try {
    const payload = action === 'save' ? { ...form.value, key: key.value } : { id: form.value.id }
    const response = await api().update_profile(action, payload)
    if ('error' in response) {
      failed.value = true
      notice.value = response.error
      return
    }
    emit('changed', response)
    await nextTick()
    reset(response.active)
    notice.value = action === 'save' ? '已保存' : '已删除'
    await nextTick()
    list.value?.querySelector('[aria-pressed=true]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  } catch {
    failed.value = true
    notice.value = '更新失败，请检查桌面连接后重试。'
  } finally { pending.value = false }
}
watch(saved,item=>{
  if(item&&!dirty.value&&!pending.value)reset(item.id)
})
defineExpose({ dirty, pending, reset })
</script>

<template>
  <div class="model-editor">
    <div v-if="profiles.profiles.length" ref="list" class="model-list" aria-label="已配置模型">
      <button v-for="item in profiles.profiles" :key="item.id" type="button" class="model-item"
        :disabled="pending" :aria-pressed="item.id === form.id" :title="item.label + ' · ' + item.model"
        @click="select(item.id)">
        <Server :size="16" />
        <span>{{ item.label }}</span>
        <Check v-if="item.id === profiles.active" :size="15" aria-label="使用中" />
      </button>
      <button class="outline" type="button" :disabled="pending || !form.id" @click="select('')"><Plus :size="16" /> 添加模型</button>
    </div>
    <p v-else class="intro">接入兼容 Chat Completions 的模型服务。对话会发送个人档案和策略索引，按需发送交易记录、截图或策略全文。</p>
    <form @submit.prevent="save('save')" @input="notice = ''">
      <fieldset :disabled="pending">
        <div class="pair">
          <label>显示名（可选）<input ref="labelInput" v-model="form.label" placeholder="默认使用模型名"></label>
          <label>模型 ID<input id="model-name" v-model="form.model" required spellcheck="false" placeholder="服务商提供的模型 ID"></label>
        </div>
        <label>服务地址 · Base URL
          <input id="model-url" v-model="form.base_url" required spellcheck="false" placeholder="https://…/v1">
        </label>
        <label>API Key
          <span class="secret"><KeyRound :size="15" /><input id="model-key" v-model="key" type="password"
            spellcheck="false" autocomplete="new-password" :placeholder="sameEndpoint ? '留空沿用已保存的密钥' : '输入此端点的密钥'"></span>
          <small v-if="saved?.has_key && !sameEndpoint" class="warning">服务地址已更改。请为新地址配置密钥，旧凭据可能被移除。</small>
          <small v-else>密钥保存在 Windows 凭据管理器中。</small>
        </label>
        <label>上下文上限<input type="number" min="1" v-model.number="form.limit" placeholder="可选，单位为 token"></label>
      </fieldset>
      <p v-if="profiles.profiles.length" class="disclosure">对话会发送个人档案和策略索引，按需发送交易记录、截图或策略全文。</p>
      <span role="status" :class="{ warning: failed }">{{ notice }}</span>
      <div class="commands">
        <button type="submit" class="primary" :disabled="pending">
          <LoaderCircle v-if="pending" class="spin" :size="15" />
          {{ form.id && form.id === profiles.active ? '保存配置' : '保存并启用' }}
        </button>
        <button v-if="sameEndpoint && form.id === profiles.active" type="button" class="outline" :title="dirty?'保存更改后再诊断':undefined" :disabled="dirty || pending" @click="emit('diagnose')">前往连接诊断</button>
        <button v-if="form.id" type="button" class="icon discard" title="删除模型" aria-label="删除模型" :disabled="pending" @click="remove"><Trash2 :size="16" /></button>
      </div>
    </form>
  </div>
</template>

<style scoped>
#model-key::-ms-reveal{display:none}
.model-list, .model-item, .commands { display: flex; align-items: center; gap: 8px }
.model-list { overflow: auto; padding: 3px 3px 10px; margin: -3px -3px 9px }
.model-list > button { flex: none; white-space: nowrap; padding: 8px 11px; font-size: 13px }
.model-item { border-radius: 9px; color: var(--muted); background: var(--canvas); border: 1px solid transparent }
.model-item span { max-width: 13ch; white-space: nowrap; overflow: hidden; text-overflow: ellipsis }
.model-item:hover { background: var(--sidebar) }
.model-item[aria-pressed=true] { border-color: color-mix(in srgb,var(--accent) 42%,transparent); background: color-mix(in srgb,var(--accent) 7%,var(--surface)); color: var(--accent) }
.intro, .disclosure, small { font-size: 13px; color: var(--muted); line-height: 1.65 }
.intro { margin: 0 0 20px }
fieldset, .pair, label { display: grid; min-width: 0; gap: 15px; border: 0; padding: 0; margin: 0; font-size: 14px }
label { gap: 7px }
.pair { grid-template-columns: repeat(2, minmax(0, 1fr)) }
.secret { position: relative; display: flex; align-items: center }
.secret svg { position: absolute; left: 11px; color: var(--muted); pointer-events: none }
input { width: 100%; min-width: 0; height: 38px }
.secret input { padding-left: 34px }
.commands { margin-top: 16px; flex-wrap: wrap }
.discard { margin-left: auto }
[role=status] { display: block; color: var(--success); font-size: 13px }
.warning, [role=status].warning, .discard:hover { color: var(--danger) }
.spin { animation: rotation .9s linear 5 }
@keyframes rotation { to { transform: rotate(360deg) } }
@media (max-width: 510px) { .pair { grid-template-columns: 1fr } }
</style>
