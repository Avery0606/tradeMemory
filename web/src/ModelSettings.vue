<script setup lang="ts">
import { computed, ref, nextTick } from 'vue'
import type { Profile, Profiles } from './conversations'
const props = defineProps<{ profiles: Profiles }>()
const emit = defineEmits<{ changed: [profiles: Profiles]; logs: [] }>()
const dialog = ref<HTMLDialogElement>()
const blank = (): Profile => ({ id:'', label:'', model:'', base_url:'', has_key:false, limit:null, protocol:'default', efforts:[], effort:'default' })
const form = ref(blank())
const key = ref(''), notice = ref('')
const saved = computed(() => props.profiles.profiles.find(p => p.id === form.value.id))
const choices: Record<string, string[]> = { default:[], effort:['off','medium','high','xhigh'], thinking:['off','on'], deepseek:['off','high','max'] }
const captions: Record<string,string> = {off:'关闭',on:'开启',medium:'中', high:'高',xhigh:'Extra',max:'Max'}
const results = ref<Record<string, string>>({})
const mode = ref('ask')
async function changeMode(event: Event) {
  try { mode.value = await api().approval_mode((event.target as HTMLSelectElement).value) }
  catch { notice.value = '审批偏好保存失败' }
}
const pending = ref(false)
const dirty = computed(() => JSON.stringify(saved.value) !== JSON.stringify(form.value) || !!key.value)
const checks = [{id:'text', label:'文本连接'}, {id:'image', label:'图片输入'}, {id:'tools', label:'工具调用'}]
const api = () => window.pywebview!.api!
function fill(id: string) {
  const item = props.profiles.profiles.find(p => p.id === id) ?? blank()
  form.value = { ...item, efforts: [...item.efforts] }
  key.value = notice.value = ''
  results.value = {}
}
async function open() {
  fill(props.profiles.active)
  try { mode.value = await api().approval_mode() }
  catch { notice.value = '读取配置失败' }
  dialog.value?.showModal()
}
async function save(action = 'save') {
  if (action === 'delete' && !confirm('删除此模型配置和对应的凭据？')) return
  pending.value = true
  try {
    const response = await api().update_profile(action, { ...form.value, key:key.value })
    if ('error' in response) { notice.value = response.error; return }
    emit('changed', response)
    await nextTick()
    fill(response.active)
    notice.value = action === 'save' ? '已保存' : '已删除'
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
    <div class="profile-bar">
      <select aria-label="编辑配置" :value="form.id" @change="fill(($event.target as HTMLSelectElement).value)">
        <option value="">新增模型</option>
        <option v-for="p in profiles.profiles" :key="p.id" :value="p.id">{{ p.label }}</option>
      </select>
      <button @click="fill('')">＋ 新增</button>
      <button v-if="form.id" @click="save('delete')" :disabled="pending">删除</button>
      <button @click="dialog?.close(); emit('logs')">运行记录</button>
    </div>
    <form @submit.prevent="save()">
      <label>显示名<input v-model="form.label" placeholder="默认使用模型名"></label>
      <label>Base URL<input id="model-url" v-model="form.base_url" required></label>
      <label>模型名<input id="model-name" v-model="form.model" required></label>
      <label>API Key<input id="model-key" v-model="key" type="password" autocomplete="new-password" :placeholder="saved?.has_key && form.base_url === saved.base_url ? '已配置，留空沿用' : '输入此端点的 Key'"></label>
      <label>上下文上限（可选）<input type="number" min="1" v-model.number="form.limit"></label>
      <label>思考参数<select v-model="form.protocol" @change="form.efforts = []">
        <option value="default">端点默认</option><option value="effort">reasoning_effort</option>
        <option value="thinking">thinking 开关</option><option value="deepseek">DeepSeek thinking + effort</option>
      </select></label>
      <div v-if="form.protocol !== 'default'" class="profile-bar">支持档位
        <label v-for="level in choices[form.protocol]" :key="level"><input type="checkbox" v-model="form.efforts" :value="level">{{ captions[level] }}</label>
      </div>
      <button class="outline" :disabled="pending">保存配置</button><span role="status">{{ notice }}</span>
    </form>
    <label>文件工具审批 <select id="approval-mode" :value="mode" @change="changeMode">
      <option value="ask">始终询问</option><option value="review">帮我审批</option></select></label>
    <p>始终询问会逐次暂停。帮我审批时，AI 可放行普通笔记的新建，高风险或无法判断时由你决定。读取 .env、删除生效系统都要本人批准。</p>
    <p>每轮对话会将生效交易系统的完整正文发送到配置的模型端点。</p>
    <div v-for="check in checks" :key="check.id" class="model-check">
      <button class="outline" :data-probe="check.id" :disabled="pending || dirty || !saved?.has_key || form.id !== profiles.active" @click="probe(check.id)">测试{{ check.label }}</button>
      <output :data-result="check.id">{{ results[check.id] }}</output>
    </div>
  </dialog>
</template>
