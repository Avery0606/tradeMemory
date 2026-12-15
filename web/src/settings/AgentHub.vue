<script setup lang="ts">
import {computed,nextTick,ref} from 'vue'
import {ArrowLeft,X} from 'lucide-vue-next'
import {api,onBridgeReady,type AgentPreferences,type Profiles} from '../bridge'
import {effortLabel} from '../format'
import IconButton from '../ui/IconButton.vue'
import ThinkingSelector from '../chat/ThinkingSelector.vue'
import Cortex from '../companion/Cortex.vue'
import entry from '../companion/entry.webp'
import MemoryLibrary from './MemoryLibrary.vue'
import MemorySettings from './MemorySettings.vue'
import ModelEditor from './ModelEditor.vue'
import BridgeProbe from './BridgeProbe.vue'
import ApprovalMode from './ApprovalMode.vue'
import ConfirmChange from './ConfirmChange.vue'
import {catalog,preferences as prefs,saving,failure,syncAgent,speakReply,speechError} from './agentState'

const props=defineProps<{profiles:Profiles;switching:boolean;selectProfile:(id:string,effort:string,protocol?:string)=>Promise<string>}>()
const emit=defineEmits<{changed:[profiles:Profiles]}>()
const thoughtError=ref('')
const names={input:'感知输入',model:'模型与思考',output:'语言表达',memory:'长期记忆',skills:'技能',tools:'工具与 MCP'}
type Region=keyof typeof names
const dialog=ref<HTMLDialogElement>()
const selected=ref<Region|null>(null)
const visible=ref(false)
const editor=ref<InstanceType<typeof ModelEditor>>()
const confirmBox=ref<InstanceType<typeof ConfirmChange>>()
const diagnostics=ref(false)
const pending=computed(()=>saving.value||editor.value?.pending||props.switching)
const active=computed(()=>props.profiles.profiles.find(p=>p.id===props.profiles.active))
const styles={default:'跟随模型',brief:'简明扼要',detail:'详细分析',ask:'逐项追问'}
const summaries=computed(()=>{
  const p=prefs.value,c=catalog.value,m=active.value
  return {
    input:p?[p.visual?'截图':'',p.dictate?'语音':'','文本'].filter(Boolean).join(' · '):'输入方式',
    model:m?m.label+' · '+effortLabel[m.effort]:'接入模型',
    output:p?styles[p.style]+(p.speak?' · 朗读':''):'回复风格',
    memory:'记忆摘要 · 归档',
    skills:p&&c?(Object.keys(c.skills).length-p.disabled_skills.length)+' 项启用':'管理技能',
    tools:p&&c?(Object.keys(c.tools).length-p.disabled_tools.length)+' 项启用'+(p.mcp?' · MCP':''):'工具与审批',
  }
})
const address=ref('')
const checking=ref(false)
const result=ref('')
const mcpDirty=computed(()=>selected.value==='tools'&&address.value!==(prefs.value?.mcp??''))
async function inspect(){
  checking.value=true
  result.value=''
  const url=address.value
  try{
    const response=await api().inspect_mcp(url)
    if(address.value===url) result.value='error' in response?response.error:'可用工具 · '+(response.tools.join('、')||'暂无')
  }catch{result.value='读取工具失败，请检查连接。'}
  finally{checking.value=false}
}
function toggle(key:'disabled_tools'|'disabled_skills',name:string){
  const disabled=prefs.value![key]
  void syncAgent({[key]:disabled.includes(name)?disabled.filter(v=>v!==name):[...disabled,name]})
}
async function load(){
  if(await syncAgent())address.value=prefs.value!.mcp
}
onBridgeReady(()=>{void load();window.speechSynthesis?.getVoices()})
async function choose(key:Region){
  thoughtError.value=''
  selected.value=key
  diagnostics.value=false
  if(key==='tools'){address.value=prefs.value?.mcp??'';result.value=''}
  await nextTick()
  editor.value?.reset(props.profiles.active)
  dialog.value?.querySelector<HTMLElement>('.hub-back')?.focus()
}
async function open(key?:Region){
  visible.value=true
  void load()
  selected.value=null
  dialog.value?.showModal()
  if(key)await choose(key)
  else {
    await nextTick()
    dialog.value?.querySelector<HTMLElement>('[data-region]')?.focus({preventScroll:true})
  }
}
function confirm(title:string,detail:string,action:string,accept:()=>void){
  void confirmBox.value?.confirm(title,detail,action,accept)
}
function leave(exit=false){
  if(pending.value)return
  const previous=selected.value
  function done(){
    if(exit||!previous){
      dialog.value?.close()
      visible.value=false
    }
    selected.value=null
    if(!exit&&previous)void nextTick(()=>dialog.value?.querySelector<HTMLElement>('[data-region="'+previous+'"]')?.focus({preventScroll:true}))
  }
  if(editor.value?.dirty||mcpDirty.value)confirm('放弃尚未保存的更改？','离开后将恢复已保存的配置。','放弃更改',done)
  else done()
}
async function changeStyle(event:Event){
  const select=event.target as HTMLSelectElement
  if(!await syncAgent({style:select.value as AgentPreferences['style']}))select.value=prefs.value!.style
}
async function changeThinking(id:string,effort:string,protocol?:string){
  if(pending.value||editor.value?.dirty)return
  thoughtError.value=await props.selectProfile(id,effort,protocol)
}
async function saveAddress(value:string){
  if(await syncAgent({mcp:value})){
    address.value=value
    result.value=value?'地址已保存，下轮对话生效。':'已移除 MCP 服务。'
  }
}
defineExpose({open})
</script>

<template>
  <button class="nav-link" id="agent-hub" @click="open()"><img :src="entry" alt="">Agent 中枢</button>
  <Teleport to="body">
    <dialog ref="dialog" class="agent-hub" aria-labelledby="hub-title" @cancel.prevent="leave()" @keydown.esc.stop.prevent="leave()" @click.self="leave(true)">
      <div v-if="visible" class="hub-frame">
        <header>
          <button v-if="selected" class="hub-back" :disabled="pending" @click="leave()"><ArrowLeft :size="17"/>中枢</button>
          <h2 id="hub-title">{{selected?names[selected]:'Agent 中枢'}}</h2>
          <IconButton label="关闭中枢" class="hub-close" :disabled="pending" @click="leave(true)"><X/></IconButton>
        </header>
        <div class="hub-body" :class="{detail:selected}">
          <div class="map"><Cortex :selected="selected" :summaries="summaries" @select="choose"/></div>
          <section v-if="selected" :key="selected" class="inspector">
            <template v-if="selected==='model'">
              <nav>
                <button data-tab="models" :aria-pressed="!diagnostics" @click="diagnostics=false">模型与服务商</button>
                <button data-tab="diagnostics" :aria-pressed="diagnostics" @click="diagnostics=true">连接诊断</button>
              </nav>
              <div v-show="!diagnostics">
                <div v-if="active" class="row"><span>当前模型 · {{active.label}}</span>
                  <ThinkingSelector :profile="active" :switching="!!pending||!!editor?.dirty" @select="changeThinking"/>
                </div>
                <p v-if="thoughtError" role="alert">{{thoughtError}}</p>
                <ModelEditor ref="editor" :inert="switching" :profiles="profiles" @confirm="confirm" @changed="emit('changed',$event)" @diagnose="diagnostics=true"/>
              </div>
              <BridgeProbe v-if="diagnostics" :profile="active" :editing="!!editor?.pending" @configure="diagnostics=false"/>
            </template>
            <template v-else-if="selected==='memory'">
              <MemoryLibrary/>
              <MemorySettings/>
            </template>
            <template v-else>
              <p v-if="failure" role="alert">{{failure}} <button class="outline" @click="load">重新读取</button></p>
              <p v-else-if="!prefs">正在读取配置…</p>
              <fieldset v-if="prefs&&catalog" :key="failure" :disabled="saving">
                <template v-if="selected==='input'">
                  <label class="row">对话截图识别<input type="checkbox" :checked="prefs.visual" @change="syncAgent({visual:!prefs.visual})"></label>
                  <p>关闭后，对话不能发送图片给模型。记忆归档和连接诊断单独运行。</p>
                  <label class="row">语音输入<input type="checkbox" :checked="prefs.dictate" @change="syncAgent({dictate:!prefs.dictate})"></label>
                  <p>点击输入框旁的麦克风，使用 Windows 本机识别一句话。文字写入草稿，确认后再发送。</p>
                </template>
                <template v-if="selected==='output'">
                  <label class="row">回复风格<select :value="prefs.style" @change="changeStyle">
                    <option v-for="(label,id) in styles" :key="id" :value="id">{{label}}</option>
                  </select></label>
                  <p>下轮普通对话生效。结构化判断和复盘继续使用专用格式。</p>
                  <label class="row">朗读新回复<input type="checkbox" :checked="prefs.speak" @change="syncAgent({speak:!prefs.speak})"></label>
                  <p>只朗读当前对话的新回复，使用本机中文语音。</p>
                  <button v-if="prefs.speak" class="outline" @click="speakReply('已开启朗读。')">试听</button>
                  <p v-if="speechError&&prefs.speak" role="alert">{{speechError}}</p>
                </template>
                <template v-if="selected==='skills'">
                  <p>技能提供处理任务的方法。关闭后下轮不再加载该技能，具体工具权限单独管理。</p>
                  <label v-for="(title,name) in catalog.skills" :key="name" class="row">{{title}}
                    <input type="checkbox" :checked="!prefs.disabled_skills.includes(name)" @change="toggle('disabled_skills',name)">
                  </label>
                </template>
                <template v-if="selected==='tools'">
                  <ApprovalMode/>
                  <h3>内置工具</h3>
                  <p>下轮对话生效。关闭工具可能使依赖它的技能无法完成任务。</p>
                  <label v-for="(title,name) in catalog.tools" :key="name" class="row">{{title}}
                    <input type="checkbox" :checked="!prefs.disabled_tools.includes(name)" @change="toggle('disabled_tools',name)">
                  </label>
                  <h3>本机 MCP 服务</h3>
                  <p>支持一个本机 Streamable HTTP 地址。读取清单不会发送会话。对话中的每次请求都需本人确认，结果会发给当前模型。</p>
                  <input aria-label="MCP 地址" class="endpoint" v-model.trim="address" placeholder="http://127.0.0.1:8000/mcp" @input="result=''">
                  <div class="commands">
                    <button class="outline" :disabled="!address||checking" @click="inspect">{{checking?'读取中…':'查看工具'}}</button>
                    <button class="primary" :disabled="!address||!mcpDirty||checking" @click="saveAddress(address)">保存地址</button>
                    <button class="outline" v-if="prefs.mcp" :disabled="checking" @click="saveAddress('')">移除服务</button>
                  </div>
                  <p role="status">{{result}}</p>
                </template>
              </fieldset>
            </template>
          </section>
        </div>
      </div>
    </dialog>
    <ConfirmChange ref="confirmBox"/>
  </Teleport>
</template>

<style scoped>
#agent-hub img{width:30px;height:30px;object-fit:contain;margin:-5px -5px -5px -6px}
.agent-hub{padding:0;width:min(1180px,96vw);height:min(820px,92dvh);max-width:98vw;max-height:96dvh;overflow:hidden;background:var(--canvas)}
.hub-frame{height:100%;display:flex;flex-direction:column}
header,nav,.hub-back,.row,.commands{display:flex;align-items:center;gap:12px}
header{padding:14px 22px;min-height:60px;border-bottom:1px solid var(--border);background:var(--surface)}
h2{font-size:17px;margin:0;font-weight:600}
.hub-back{color:var(--muted);gap:5px;border-right:1px solid var(--border);padding-right:14px}
.hub-back:hover{color:var(--accent)}
.hub-close{margin-left:auto}
.hub-body{flex:1;display:grid;min-height:0;grid-template-columns:minmax(0,1fr);grid-template-rows:minmax(0,1fr)}
.detail{grid-template-columns:minmax(0,36fr) minmax(0,64fr)}
.map{min-width:0;min-height:0}
.inspector{overflow:auto;overscroll-behavior:contain;padding:22px clamp(18px,3vw,44px) 36px;background:var(--surface);border-left:1px solid var(--border);overflow-wrap:anywhere}
nav{margin-bottom:20px;gap:18px;border-bottom:1px solid var(--border)}
nav button{padding:9px 0;color:var(--muted);border-bottom:2px solid transparent}
nav [aria-pressed=true]{color:var(--accent);border-color:currentColor}
fieldset{min-width:0;border:0;padding:0;margin:0}
.row,.inspector :deep(.row){display:flex;align-items:center;justify-content:space-between;gap:10px;padding:14px 0;border-bottom:1px solid var(--border)}
.row span{min-width:0;overflow-wrap:anywhere}
.inspector :deep(p){font-size:13px;color:var(--muted);line-height:1.75}
.inspector :deep([role=alert]){color:var(--danger)}
input[type=checkbox]{width:18px;height:18px;flex-shrink:0;accent-color:var(--accent)}
h3{margin:28px 0 0;font-size:16px}
.endpoint{width:100%}
.commands{flex-wrap:wrap;margin-top:12px}
@media(max-width:850px){
  .detail{grid-template-columns:minmax(0,1fr)}
  .detail .map{display:none}
  header{padding:10px 14px}
}
</style>
