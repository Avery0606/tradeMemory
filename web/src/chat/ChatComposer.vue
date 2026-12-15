<script setup lang="ts">
import { play } from '../ui/motion'
import { canSend, type SessionView } from './useConversations'
import {computed, nextTick, onMounted, onUnmounted, ref, watch} from 'vue'
import {ArrowUp,Mic,Paperclip,Square,X} from 'lucide-vue-next'
import {api} from '../bridge'
import {preferences,speechError} from '../settings/agentState'
import type {Material,Profiles} from '../bridge'
import IconButton from '../ui/IconButton.vue'
import MaterialCard from '../materials/MaterialCard.vue'
import ModelSelector from './ModelSelector.vue'
const props=defineProps<{view?:SessionView;active:string;profiles:Profiles;running:boolean;switching:boolean;models:boolean}>()
const emit=defineEmits<{send:[];stop:[];import:[files:File[],session:string];open:[file:Material,event:MouseEvent];select:[id:string,effort?:string,protocol?:string];manage:[]}>()
const picker=ref<HTMLInputElement>()
const draft=ref<HTMLTextAreaElement>()
const disabled=computed(()=>props.switching||!canSend(props.view))
const listening=ref(false)
async function dictate(){
  const state=props.view,id=props.active
  if(listening.value||!state)return
  listening.value=true
  try{
    const response=await api().dictate_once()
    if(id!==props.active||state!==props.view||!preferences.value?.dictate)return
    if('error' in response)state.importErrors.push(response.error)
    else {state.draft+=response.text;focus()}
  }catch{state.importErrors.push('听写失败，请检查桌面连接。')}
  finally{listening.value=false}
}
let session=''
let composing=false
function pick(){
  session=props.active
  picker.value?.click()
}
function picked(event:Event){
  const el=event.target as HTMLInputElement
  emit('import',Array.from(el.files??[]),session||props.active)
  el.value=''
}
function onKey(e:KeyboardEvent){
  if(e.key!=='Enter'||e.shiftKey||composing||e.isComposing||e.keyCode===229)return
  e.preventDefault()
  if(!e.repeat&&!disabled.value&&!props.running)submit()
}
const composer=ref<HTMLElement>()
function submit(){
  play(composer.value?.querySelector('.send .arrow'),[{}, {translate:'0 -2px'}],80)
  emit('send')
}
watch(()=>[props.active,props.view?.attachments.length??0,props.view?.importing??0] as const,
  ([id,count],[session,previous,importing])=>{
  if(id!==session||!importing||count<=previous)return
  composer.value?.querySelectorAll('.draft-files .open-material').forEach((el,i)=>{
    if(i>=previous)play(el,[{
      transform:'perspective(480px) translateZ(8px) translateY(-3px)',
      boxShadow:'1px 5px 10px #4d341924',borderColor:'var(--accent)'
    },{}],160)
  })
},{flush:'post'})
function resize(){
  const el=draft.value
  if(!el)return
  el.style.height='auto'
  el.style.height=el.scrollHeight+'px'
}
function focus(){
  resize()
  draft.value?.focus({preventScroll:true})
}
watch(()=>props.active,()=>{composing=false;nextTick(focus)})
watch(()=>props.view?.draft,resize,{flush:'post'})
onMounted(()=>window.addEventListener('resize',resize))
onUnmounted(()=>window.removeEventListener('resize',resize))
defineExpose({focus,resize})
</script>
<template>
  <div id="composer" ref="composer">
    <div v-if="view?.trade" class="trade-ref">复盘库 · {{view.trade.label}}
      <IconButton label="移除交易引用" @click="view.trade=undefined"><X/></IconButton>
    </div>
    <div v-if="view?.attachments.length" class="draft-files">
      <MaterialCard v-for="(file,i) in view.attachments" :key="file.id+i" :file="file" removable
        @remove="view.attachments.splice(i,1)" @open="emit('open',file,$event)"/>
    </div>
    <div v-if="view?.importErrors.length" class="import-errors" role="alert">
      <div><p v-for="(msg,i) in view.importErrors" :key="i">{{msg}}</p></div>
      <IconButton label="关闭提示" @click="view.importErrors=[]"><X/></IconButton>
    </div>
    <small v-if="view?.importing" role="status">正在导入附件…</small>
    <small v-if="listening" role="status">正在听写一句话…</small>
    <small v-if="preferences?.speak&&speechError" role="alert">{{speechError}}</small>
    <textarea v-if="view" :key="active" id="draft" ref="draft" v-model="view.draft" rows="1" aria-label="消息"
      :placeholder="running?'可先写下一条消息…':'粘贴截图，或描述交易…'" @keydown="onKey"
      @compositionstart="composing=true" @compositionend="composing=false"/>
    <textarea v-else id="draft" rows="1" aria-label="消息" readonly placeholder="在桌面窗口中开始对话"/>
    <div class="compose-tools">
      <input ref="picker" hidden type="file" multiple accept=".png,.jpg,.jpeg,.txt,.md" @change="picked">
      <IconButton label="添加附件" :disabled="!view" @click="pick"><Paperclip/></IconButton>
      <IconButton v-if="preferences?.dictate" label="语音输入" :disabled="!view||listening" @click="dictate"><Mic/></IconButton>
      <div v-if="models" class="model-controls" role="group" aria-label="对话模型与思考强度">
        <ModelSelector :profiles="profiles" :switching="switching" @select="(...args)=>emit('select',...args)" @manage="emit('manage')"/>
      </div>
      <IconButton :class="running?'stop':'send'" :label="running?'停止生成':'发送'" :disabled="running?view?.busy:disabled"
        @click="running?emit('stop'):submit()">
        <ArrowUp class="arrow"/><Square class="square" fill="currentColor"/>
      </IconButton>
    </div>
  </div>
</template>
<style scoped>
#composer{padding:14px 12px 10px;border:1px solid var(--border);border-radius:21px;background:var(--surface);
  box-shadow:0 4px 18px #241a0b08,0 1px 3px #241a0b05;transition:box-shadow .22s,border-color .22s}
#composer:focus-within{box-shadow:0 6px 26px #241a0b0d,0 1px 4px #241a0b08;border-color:#bcbbae}
#draft{width:100%;resize:none;display:block;padding:2px 6px;min-height:38px;max-height:min(28dvh,220px);border:0;outline:none;
  font:inherit;font-size:var(--message-size,16px);line-height:1.55;background:none;field-sizing:content}
#draft::placeholder{color:#817f75}
.compose-tools,.import-errors{display:flex;gap:8px;align-items:center;justify-content:space-between;margin-top:8px}
.model-controls{display:flex;align-items:center;min-width:0;background:var(--canvas);border-radius:10px;color:var(--muted)}
.compose-tools>.icon{border-radius:50%;flex:none}
.compose-tools>.icon:last-of-type{margin-left:auto}
.compose-tools{justify-content:flex-start;gap:6px}
.compose-tools>.icon:first-of-type svg{width:19px;height:19px}
.send,.stop{background:var(--accent);color:white;display:grid;place-items:center}
.send:disabled{background:var(--hover);color:var(--muted);opacity:.75}
.send:not(:disabled):hover,.stop:not(:disabled):hover{background:#982f08;color:white}
.compose-tools .icon:first-of-type:enabled:hover svg{rotate:12deg}
.send svg,.stop svg{grid-area:1/1;transition:opacity 120ms,scale 80ms}
.stop .arrow,.send .square{opacity:0}
.compose-tools .arrow{width:21px;height:21px;stroke-width:2.2}
.compose-tools .square{width:14px;height:14px}
.draft-files{display:flex;gap:8px;overflow:auto;max-height:22vh;padding:4px;margin-bottom:8px}
.import-errors{font-size:13px;overflow-wrap:anywhere;max-height:18vh;overflow:auto}
</style>
