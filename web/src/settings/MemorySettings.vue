<script setup lang="ts">
import {play} from '../ui/motion'
import {ref,onMounted,onUnmounted,computed} from 'vue'
import {api,type ArchiveState} from '../bridge'
import IconButton from '../ui/IconButton.vue'
import {Archive} from 'lucide-vue-next'
const props=defineProps<{session?:string;disabled?:boolean}>()
const state=ref<ArchiveState>()
const busy=ref(false)
const message=ref('')
const consent=ref<HTMLDialogElement>()
const paper=ref<HTMLElement>()
const phase=ref<'still'|'open'|'done'>('still')
const initialized=ref(false)
const progress=computed(()=>{
  const s=state.value
  if(!s)return ''
  if(s.running)return '正在归档记忆…'+(s.total>0?' '+s.completed+' / '+s.total:'')
  if(s.total>s.completed)return '归档未完成 '+s.completed+' / '+s.total
  if(s.total)return '已归档 '+s.completed+' 项'
  return s.pending||s.materials?'':'没有待归档内容'
})
const result=computed(()=>{
  const s=state.value
  if(message.value)return message.value
  if(!s)return ''
  if(!ownRun.value)return s.running?'其他归档任务已在运行，请稍后重试。':'其他归档任务已结束，可重新归档本次会话。'
  return [s.error&&!s.running?'':progress.value,s.error,!s.running&&s.dirty?'还有待整合的经验':''].filter(Boolean).join(' · ')
})
const showResult=ref(false)
const ownRun=computed(()=>!props.session||state.value?.session==null||state.value.session===props.session)
const lid=ref<HTMLElement>()
let timer:number|undefined
let alive=true
async function refresh(action:'load'|'run'|'toggle'='load'){
  if(busy.value)return
  busy.value=true
  clearTimeout(timer)
  try {
    const next=action==='run'?await api().archive_memory(props.session??''):
      action==='toggle'?await api().auto_memory(!state.value?.auto):await api().memory_status()
    if(!alive)return
    const old=state.value
    initialized.value=!!old||action==='run'
    state.value=next
    message.value=''
    showResult.value=true
    const active=next.running&&!next.error&&ownRun.value
    const complete=!next.running&&!next.error&&!next.dirty&&next.total>0&&next.completed===next.total
    phase.value=active?'open':complete&&ownRun.value?'done':'still'
    if(old?.running && active && old.session===next.session && next.completed>old.completed){
      play(props.session?lid.value:paper.value,[{translate:props.session?'0 -2px':'0 -4px'},{}],160)
    }
    if(next.running)timer=window.setTimeout(refresh,800)
    else if(props.session&&!next.error&&!next.dirty)timer=window.setTimeout(()=>showResult.value=false,5000)
  }catch{
    state.value=undefined
    phase.value='still'
    showResult.value=true
    message.value='无法读取归档状态，请重试。'
  }
  finally{busy.value=false}
}
onMounted(()=>{if(!props.session)void refresh()})
onUnmounted(()=>{alive=false;clearTimeout(timer)})
</script>
<template>
  <template v-if="session">
    <IconButton label="归档本次会话的记忆" :disabled="disabled||busy||state?.running" @click="consent?.showModal()">
      <span ref="lid" class="archive-icon" :class="phase"><Archive/></span>
    </IconButton>
    <span v-if="showResult" role="status" class="progress" :class="{success:phase==='done',failure:state?.error||message}">{{result}}</span>
    <dialog ref="consent" class="memory-confirm" aria-label="归档记忆">
      <h2>归档本次会话的记忆？</h2>
      <p>将未整理的对话与截图交给当前模型，结合已有记忆整理经验和策略。原对话会保留，可能产生模型费用。</p>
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
    <div class="archive-action">
      <span class="papers" :class="[phase,{initialized}]" aria-hidden="true"><i/><i/><i ref="paper"/></span>
      <button class="primary" :disabled="busy||state?.running" @click="refresh('run')">
        {{state?.running?'正在归档':state?.error||message?'重试归档':'归档最新记忆'}}
      </button>
    </div>
    <p role="status" :class="{failure:state?.error||message}">{{result}}</p>
  </section>
</template>
<style scoped>
.archive-action{display:flex;align-items:center;gap:12px}
.archive-action .primary{min-width:108px}
.archive-icon{display:inline-flex;transition:color 180ms}
.archive-icon.open{color:var(--accent)}
.archive-icon.done{color:var(--success)}
.papers{display:grid;place-items:center;width:40px;height:34px;perspective:480px}
.papers i{grid-area:1/1;width:28px;height:20px;border-radius:4px;border:1px solid #cebdaa;
  background:linear-gradient(145deg,#fffefa,#f6eee1);box-shadow:1px 2px 3px #54270614;
  transform-origin:50% 80%}
.papers.initialized i{transition:transform 180ms var(--ease)}
.papers i:first-child{transform:translate3d(-2px,-2px,-5px)}
.papers i:last-child{transform:translate3d(2px,2px,5px);border-color:var(--accent)}
.papers i:last-child::before{content:'';display:block;margin:5px;width:15px;height:1px;background:var(--accent);box-shadow:0 4px #d1b097}
.open i:first-child{transform:translate3d(-3px,-3px,-5px) rotateZ(-6deg)}
.open i:last-child{transform:translate3d(3px,3px,5px) rotateZ(5deg)}
.papers.initialized.done i{transition-duration:240ms}
.progress.failure,.memory-options .failure{color:var(--danger)}
@supports not (perspective:480px){.papers i:not(:last-child){display:none}}
.memory-options{font-size:14px;line-height:1.75}
label,footer{display:flex;align-items:center;justify-content:space-between;gap:12px}
input{accent-color:var(--accent);width:18px;height:18px}
p,.progress,dt{font-size:13px;color:var(--muted);overflow-wrap:anywhere}
p{margin:12px 0}
.progress.success{color:var(--success)}
.progress{max-width:40%;max-height:48px;overflow:auto}
dl{display:grid;grid-template-columns:1fr auto;gap:10px;padding:18px 0;margin:20px 0;border-block:1px solid var(--border)}
dd{margin:0;text-align:right;font-variant-numeric:tabular-nums}
.memory-confirm{width:min(420px,92vw);padding:24px;border:1px solid var(--border);border-radius:16px;background:var(--surface);color:var(--ink)}
h2{font-size:18px}
footer{justify-content:flex-end}
</style>
