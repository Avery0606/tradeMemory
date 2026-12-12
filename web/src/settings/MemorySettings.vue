<script setup lang="ts">
import {ref,onMounted,onUnmounted} from 'vue'
import {api,type ArchiveState} from '../bridge'
import IconButton from '../ui/IconButton.vue'
import {Archive} from 'lucide-vue-next'
const props=defineProps<{session?:string;disabled?:boolean}>()
const state=ref<ArchiveState>()
const busy=ref(false)
const message=ref('')
const consent=ref<HTMLDialogElement>()
let timer:number|undefined
let alive=true
async function refresh(action:'load'|'run'|'toggle'='load'){
  if(busy.value)return
  busy.value=true
  clearTimeout(timer)
  try {
    const next=action==='run'?await api().archive_memory(props.session??''):
      action==='toggle'?await api().auto_memory(!state.value?.auto):await api().memory_status()
    state.value=next
    message.value=next.error || (next.running?'正在归档记忆…':next.total?'已归档 '+next.completed+' 项':next.pending||next.materials?'':'没有待归档内容')
    if(alive&&next.running)timer=window.setTimeout(refresh,800)
    else if(alive&&props.session)timer=window.setTimeout(()=>message.value='',5000)
  }catch{message.value='无法读取归档状态，请重试。'}
  finally{busy.value=false}
}
onMounted(()=>{if(!props.session)void refresh()})
onUnmounted(()=>{alive=false;clearTimeout(timer)})
</script>
<template>
  <template v-if="session">
    <IconButton label="归档本次会话的记忆" :disabled="disabled||busy||state?.running" @click="consent?.showModal()"><Archive/></IconButton>
    <span v-if="message" role="status" class="progress">{{message}}</span>
    <dialog ref="consent" class="memory-confirm" aria-label="归档记忆">
      <h2>归档本次会话的记忆？</h2>
      <p>将未整理的对话与截图交给当前模型，结合已有记忆整理经验和策略。原对话会保留。</p>
      <footer><button autofocus class="outline" @click="consent?.close()">取消</button>
        <button class="primary" @click="consent?.close();refresh('run')">归档记忆</button></footer>
    </dialog>
  </template>
  <section v-else class="memory-options">
    <label>空闲时自动整理记忆<input type="checkbox" :checked="state?.auto" :disabled="busy||!state" @change="refresh('toggle')"></label>
    <p>应用运行时每天检查一次。归档会将新增对话、截图和复盘交给当前模型，结合已有记忆整理，可能产生模型费用。</p>
    <p>选择「帮我审批」后，低风险策略变更可自动发布。其余建议可在交易策略中查看。</p>
    <dl v-if="state">
      <dt>上次全局归档</dt><dd>{{state.last?new Date(state.last).toLocaleString():'尚未归档'}}</dd>
      <dt>待整理会话</dt><dd>{{state.pending}}</dd>
      <dt>待整理交易与复盘</dt><dd>{{state.materials}}</dd>
    </dl>
    <button class="primary" :disabled="busy||state?.running" @click="refresh('run')">
      {{state?.running?'正在归档 '+state.completed+' / '+state.total:'归档最新记忆'}}
    </button>
    <p role="status">{{state?.error||(state?.dirty&&!state.running?'还有待整合的经验':message)}}</p>
  </section>
</template>
<style scoped>
.memory-options{font-size:14px;line-height:1.75}
label,footer{display:flex;align-items:center;justify-content:space-between;gap:12px}
input{accent-color:var(--accent);width:18px;height:18px}
p,.progress,dt{font-size:13px;color:var(--muted);overflow-wrap:anywhere}
p{margin:12px 0}
.progress{max-width:40%;max-height:48px;overflow:auto}
dl{display:grid;grid-template-columns:1fr auto;gap:10px;padding:18px 0;margin:20px 0;border-block:1px solid var(--border)}
dd{margin:0;text-align:right;font-variant-numeric:tabular-nums}
.memory-confirm{width:min(420px,92vw);padding:24px;border:1px solid var(--border);border-radius:16px;background:var(--surface);color:var(--ink)}
h2{font-size:18px}
footer{justify-content:flex-end}
</style>
