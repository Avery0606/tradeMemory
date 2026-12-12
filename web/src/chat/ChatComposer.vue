<script setup lang="ts">
import {computed, nextTick, onMounted, onUnmounted, ref, watch} from 'vue'
import {ArrowUp,Plus,Square,X} from 'lucide-vue-next'
import type {Material,Profiles,SessionView} from '../conversations'
import IconButton from '../ui/IconButton.vue'
import MaterialCard from '../MaterialCard.vue'
import ModelSelector from './ModelSelector.vue'
const props=defineProps<{view?:SessionView;active:string;profiles:Profiles;running:boolean;switching:boolean;models:boolean}>()
const emit=defineEmits<{send:[];stop:[];import:[files:File[],session:string];open:[file:Material,event:MouseEvent];select:[id:string,effort?:string,protocol?:string];manage:[]}>()
const picker=ref<HTMLInputElement>()
const draft=ref<HTMLTextAreaElement>()
const disabled=computed(()=>props.switching||!props.view||props.view.busy||!!props.view.importing||(!props.view.draft.trim()&&!props.view.attachments.length))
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
  if(!e.repeat&&!disabled.value&&!props.running)emit('send')
}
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
  <div id="composer">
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
    <textarea v-if="view" :key="active" id="draft" ref="draft" v-model="view.draft" rows="1" aria-label="消息"
      :placeholder="running?'继续补充你的想法…':'发一张行情截图，或说说这笔交易…'" @keydown="onKey"
      @compositionstart="composing=true" @compositionend="composing=false"/>
    <textarea v-else id="draft" rows="1" aria-label="消息" readonly placeholder="在桌面窗口中开始对话"/>
    <div class="compose-tools">
      <input ref="picker" hidden type="file" multiple accept=".png,.jpg,.jpeg,.txt,.md" @change="picked">
      <IconButton label="添加附件" :disabled="!view" @click="pick"><Plus/></IconButton>
      <ModelSelector v-if="models" :profiles="profiles" :switching="switching" @select="(...args)=>emit('select',...args)" @manage="emit('manage')"/>
      <IconButton v-if="running" class="stop" label="停止生成" :disabled="view?.busy" @click="emit('stop')"><Square fill="currentColor"/></IconButton>
      <IconButton v-else class="send" label="发送" :disabled="disabled" @click="emit('send')"><ArrowUp/></IconButton>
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
.compose-tools>.icon{border-radius:50%}
.compose-tools>.icon:first-of-type{margin-right:auto;border:1px solid var(--border)}
.compose-tools>.icon:first-of-type svg{width:21px;height:21px}
.send,.stop{background:var(--accent);color:white;animation:appear .18s var(--ease)}
.send:disabled{background:var(--hover);color:var(--muted);opacity:.75}
.send:not(:disabled):hover,.stop:not(:disabled):hover{background:#982f08;color:white;transform:translateY(-1px)}
.send svg{width:21px;height:21px;stroke-width:2.2}
.stop svg{width:14px;height:14px}
.draft-files{display:flex;gap:8px;overflow:auto;max-height:22vh;padding:4px;margin-bottom:8px}
.import-errors{font-size:13px;overflow-wrap:anywhere;max-height:18vh;overflow:auto}
</style>
