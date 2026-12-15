<script setup lang="ts">
import { highlight, play } from './ui/motion'
import { api, desktop, type Profiles, type Deletion, type Material, type Turn, type Snapshot, type Version } from './bridge'
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import WindowControls from './ui/WindowControls.vue'
import Strategy from './strategy/Strategy.vue'
import MemorySettings from './settings/MemorySettings.vue'
import ChatComposer from './chat/ChatComposer.vue'
import ChatTurn from './chat/ChatTurn.vue'
import Journal from './journal/Journal.vue'
import type {Trade} from './journal/trades'
import Sidebar from './chat/Sidebar.vue'
import BrandMark from './ui/BrandMark.vue'
import IconButton from './ui/IconButton.vue'
import {ArrowDown,PanelLeftOpen,X,ArrowLeft,TextCursorInput} from 'lucide-vue-next'
import RunRecords from './observability/RunRecords.vue'
import ModelSettings from './settings/ModelSettings.vue'
import AgentHub from './settings/AgentHub.vue'
import MaterialCard from './materials/MaterialCard.vue'
import MaterialViewer from './materials/MaterialViewer.vue'
import { useConversations } from './chat/useConversations'

const { journalRevision, editSession, removeSession, views, summaries, active, view, ready, error, failNext, running, choose, create, send, control, importFiles } = useConversations()
const hasModelSettings = computed(() => ready.value && typeof desktop()?.model_settings === 'function')
const profiles = ref<Profiles>({ active:'', profiles:[] })
const records = ref<InstanceType<typeof RunRecords>>()
const settings=ref<InstanceType<typeof ModelSettings>>()
const hub=ref<InstanceType<typeof AgentHub>>()
const composer=ref<InstanceType<typeof ChatComposer>>()
const sidebar=ref<InstanceType<typeof Sidebar>>()
const strategy=ref(false)
function openStrategy(){
  platform.value=false
  journal.value=false
  strategy.value=true
  if(narrow.matches)visible.value=false
}
const guideFiles=ref<HTMLInputElement>()
async function guide(text:string){
  const id=view.value?.turns.length||view.value?.draft||view.value?.attachments.length?await create():active.value
  if(!id)return
  strategy.value=false
  journal.value=false
  platform.value=false
  views[id].draft=text
  if(narrow.matches)visible.value=false
  await nextTick()
  composer.value?.focus()
}
async function guidedImport(event:Event){
  const input=event.currentTarget as HTMLInputElement
  const files=Array.from(input.files??[])
  input.value=''
  if(!files.length)return
  await guide(files.length===1&&/\.md$/i.test(files[0].name)?
    '请读取这份 Markdown 策略，保留原文结构，作为我的交易系统。':
    '请梳理这些历史交易，区分真实成交和观察案例，逐笔向我核对后记录到复盘库。')
  await importFiles(files)
}
const platform=ref(false)
const journal=ref(false)
const library=ref<InstanceType<typeof Journal>>()
async function openLibrary(id?:string){
  platform.value=false
  strategy.value=false
  journal.value=true
  if(narrow.matches)visible.value=false
  await nextTick()
  await library.value?.load(id)
}
async function startChat(mode:'chat'|'trade', row?:Trade){
  const id=await create()
  if(!id)return
  if(row)views[id].trade={id:row.trade_id,label:row.symbol+' · '+row.day}
  else if(mode==='trade')views[id].draft='帮我在复盘库记一单，'
  strategy.value=false
  platform.value=false
  journal.value=false
  if(narrow.matches)visible.value=false
  await nextTick()
  composer.value?.focus()
}
watch(journalRevision,()=>{
  if(journal.value)void library.value?.load()
})
const dragging=ref(false)
const approving=ref(false)
const deletion = ref<Deletion>()
const deleteDialog = ref<HTMLDialogElement>()
const deleting = ref(false)
const deleteError = ref('')
const archive = ref<{ evidence?:string; attachments?:Material[] }>()
const archiveDialog = ref<HTMLDialogElement>()
async function previewDelete(id:string) {
  try {
    const info = await api().deletion_preview(id)
    if (!info) throw new Error()
    deletion.value = info
    deleteError.value = ''
    deleteDialog.value?.showModal()
  } catch { error.value = '无法核对会话及引用，未删除对话。' }
}
async function confirmDelete() {
  const info = deletion.value
  if (!info || deleting.value) return
  deleting.value = true
  try {
    await removeSession(info)
    positions.delete(info.id)
    deleteDialog.value?.close()
    deletion.value = undefined
  } catch (e) { deleteError.value = e instanceof Error ? e.message : '删除失败，请检查工作区后重试。' }
  finally { deleting.value = false }
}
const switching = ref(false)
watch(hasModelSettings, async enabled => {
  if (!enabled) return
  try { profiles.value = await api().model_profiles() }
  catch { error.value = '读取模型配置失败' }
}, {immediate:true})
async function selectProfile(id:string, effort?:string, protocol?:string){
  if(switching.value)return '正在切换模型，请稍后重试。'
  switching.value=true
  try{
    const result=await api().update_profile('select',{id,...effort && {effort},...protocol && {protocol}})
    if('error' in result)return result.error
    profiles.value=result
    return ''
  }catch{return '切换模型配置失败'}
  finally{switching.value=false}
}
async function chooseProfile(id:string, effort?:string, protocol?:string){
  const message=await selectProfile(id,effort,protocol)
  if(message)error.value=message
}
const viewer = ref<InstanceType<typeof MaterialViewer>>()
const historyDialog = ref<HTMLDialogElement>()
const versions = ref<Version[]>([])
const snapshot = ref<Snapshot>()
const focusRule = ref('')
const ruleMark = ref<HTMLElement>()
const snapshotParts = computed(() => {
  const body = snapshot.value?.content ?? ''
  if(/^L\d+$/.test(focusRule.value)){
    const lines=body.split('\n')
    const index=Number(focusRule.value.slice(1))-1
    if(lines[index])return {before:lines.slice(0,index).join('\n')+(index?'\n':''),rule:lines[index],after:'\n'+lines.slice(index+1).join('\n')}
  }
  const match = Array.from(body.matchAll(/(?<![A-Za-z0-9_-])R-\d+(?![A-Za-z0-9_-])/gi))
    .find(item => item[0].toUpperCase() === focusRule.value)
  if (!match) return { before: body, rule: '', after: '' }
  const start = match.index!
  return { before: body.slice(0, start), rule: match[0], after: body.slice(start + match[0].length) }
})
async function showVersions(id?: string, rule = '') {
  try {
    const bridge = api()
    versions.value = await bridge.versions()
    snapshot.value = id ? await bridge.open_version(versions.value.find(v=>v.path===id&&v.hash)?.id??id) : undefined
    focusRule.value = rule
    historyDialog.value?.showModal()
    await nextTick()
    ruleMark.value?.scrollIntoView({ block: 'center' })
  } catch { error.value = '读取历史版本失败' }
}
async function source(ref: string, event: MouseEvent, line?: number) {
  const origin = event.currentTarget as HTMLElement
  try {
    const item = await api().open_source(ref)
    if (item.material) await viewer.value?.open(item.material, origin, line ?? item.line)
    else if (item.evidence !== undefined) {
      archive.value = item
      archiveDialog.value?.showModal()
    } else if (item.session && item.message) {
      historyDialog.value?.close()
      strategy.value=false
      await choose(item.session)
      await locateMessage(item.message)
    }
  } catch { error.value = '无法打开原始来源' }
}
async function decide(t: Turn, approved: boolean) {
  const card = t.reply.approval
  if (!card || approving.value) return
  approving.value=true
  try {
    const result = await api().decide_file(active.value, t.user.turn, t.reply.attempt, card.id, approved)
    if (result.error) error.value = result.error
  } catch { error.value = '审批提交失败' } finally {approving.value=false}
}
function restoreDraft() {
  if (!snapshot.value || !view.value) return
  view.value.draft += ' 请将 ' + snapshot.value.path + ' 恢复到 version:' + snapshot.value.id + ' 的完整正文。'
  historyDialog.value?.close()
}
const latestJudgment = computed(() => view.value?.turns.filter(t => t.reply.status === 'complete' && t.reply.assessment).at(-1)?.user.turn)
function beginCloseReview() {
  if (!view.value) return
  if (!view.value.draft.startsWith('收盘复盘：')) view.value.draft = '收盘复盘：' + view.value.draft
  composer.value?.focus()
}
function leave(event:DragEvent){
  if (!(event.relatedTarget instanceof Node) || !(event.currentTarget as HTMLElement).contains(event.relatedTarget)) dragging.value=false
}
function drop(event: DragEvent) {
  if (!event.dataTransfer?.types.includes('Files')) return
  void importFiles(Array.from(event.dataTransfer.files))
}
function paste(event: ClipboardEvent) {
  const images = Array.from(event.clipboardData?.files ?? []).filter(file => file.type.startsWith('image/'))
  if (!images.length) return
  event.preventDefault()
  void importFiles(images)
}
async function locateMessage(id: string) {
  await nextTick()
  const message = document.getElementById('message-' + id)
  message?.focus({ preventScroll: true })
  message?.scrollIntoView({ block: 'center' })
  highlight(message?.querySelector('.user-message') ?? message)
}
const title = computed(() => summaries.value.find(s => s.id === active.value)?.title ?? '新对话')
const titling = ref(new Set<string>())
async function refreshTitle(){
  const id = active.value
  if (!id || titling.value.has(id) || running.value) return
  titling.value.add(id)
  error.value=''
  try {
    const result = await api().generate_title(id)
    if ('error' in result) { if(active.value===id) error.value=result.error; return }
    const row = summaries.value.find(s=>s.id===id)
    if (row) row.title=result.title
  } catch { if(active.value===id) error.value='生成标题失败，请重试。' }
  finally { titling.value.delete(id) }
}
const stream = ref<HTMLElement>()
const positions = new Map<string, { top: number; bottom: boolean }>()
let reading = ''
const narrow=window.matchMedia('(max-width:799px)')
const visible=ref(!narrow.matches)
const away=ref(false)
function widths(){visible.value=!narrow.matches}
function trackPosition(){
 const el=stream.value
 if(!el||!el.clientHeight||!reading)return
 away.value=el.scrollHeight-el.scrollTop-el.clientHeight>18
 positions.set(reading,{top:el.scrollTop,bottom:!away.value})
}
function bottom(){
 if(stream.value)stream.value.scrollTop=stream.value.scrollHeight
 trackPosition()
}
watch([active,platform,journal,strategy],async([id,page,inLibrary,inStrategy])=>{
 trackPosition()
 reading=''
 if(narrow.matches)visible.value=false
 if(page||inLibrary||inStrategy)return
 await nextTick()
 if(!stream.value||id!==active.value||platform.value||journal.value||strategy.value)return
 reading=id
 composer.value?.focus()
 const saved=positions.get(id)
 stream.value.scrollTop=!saved||saved.bottom?stream.value.scrollHeight:saved.top
 trackPosition()
})
const messages=ref<HTMLElement>()
watch(() => view.value?.turns.length, (length, previous) => {
  if (!length || previous == null || length !== previous + 1 || reading !== active.value) return
  play(messages.value?.querySelector('article:last-child .message-source'),
    [{opacity:.3,transform:'translateY(4px)'},{}],180)
}, {flush:'post'})
const observer=new ResizeObserver(()=>{if(reading&&!away.value)bottom()})
watch(messages,(el,prev)=>{if(prev)observer.unobserve(prev);if(el)observer.observe(el)})
async function locate(id:string,turn?:string){
 await choose(id)
 strategy.value=false
 journal.value=false
 platform.value=false
 if(narrow.matches)visible.value=false
 await nextTick()
 if(turn)await locateMessage(view.value?.turns.find(t=>t.user.turn===turn)?.user.id??turn)
}
function trayAction(event:Event){
  if(!ready.value || document.querySelector('dialog[open]'))return
  const action=(event as CustomEvent<string>).detail
  switch(action){
    case 'chat':
    case 'trade': return startChat(action)
    case 'journal': return openLibrary()
    case 'strategy': return openStrategy()
    case 'settings': return settings.value?.open()
  }
}
function keys(e:KeyboardEvent){
 if(document.querySelector('dialog[open],:popover-open'))return
 if(e.key==='Escape'){
   if(narrow.matches&&visible.value)visible.value=false
   else strategy.value=false
 }
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();sidebar.value?.search()}
}
onMounted(()=>{
 narrow.addEventListener('change',widths)
 window.addEventListener('keydown',keys)
 window.addEventListener('tray-action',trayAction)
 observer.observe(stream.value!)
})
onUnmounted(()=>{
 observer.disconnect()
 narrow.removeEventListener('change',widths)
 window.removeEventListener('keydown',keys)
 window.removeEventListener('tray-action',trayAction)
})
</script>
<template>
  <div class="workspace" :class="{collapsed:!visible}">
    <WindowControls/>
    <Sidebar ref="sidebar" :sessions="summaries" :current="active" :views="views" :ready="ready" :show-brand="visible&&(!!view?.turns.length||platform||journal||strategy)" :platform="platform"
      :journal="journal" :strategy="strategy" @strategy="openStrategy" @library="openLibrary()" @create="startChat('chat')" @choose="locate" @edit="editSession" @remove="previewDelete" @toggle="visible=false" @observe="strategy=false;journal=false;platform=true;if(narrow.matches)visible=false">
      <template #agent>
        <AgentHub ref="hub" :select-profile="selectProfile" :profiles="profiles" :switching="switching" @changed="profiles=$event"/>
      </template>
      <ModelSettings ref="settings" @documents="showVersions()"/>
    </Sidebar>
    <Strategy v-if="strategy" @back="strategy=false" @source="source" @trade="openLibrary" @version="showVersions"
      @start="guide('请一次问我一个问题，帮我整理现有交易方法，建立我的交易策略。')">
      <IconButton v-if="!visible" label="打开会话栏" @click="visible=true"><PanelLeftOpen/></IconButton>
    </Strategy>
    <button :inert="!visible" tabindex="-1" class="scrim" aria-label="关闭导航" @click="visible=false"/>
    <Journal :sessions="summaries.map(s=>s.id)" ref="library" v-show="journal" @chat="startChat('trade',$event)" @locate="locate" @open="(f,e,group)=>viewer?.open(f,e,1,group)">
      <IconButton v-if="journal&&!visible" label="打开会话栏" @click="visible=true"><PanelLeftOpen/></IconButton>
      <IconButton v-if="journal" label="返回对话" @click="journal=false"><ArrowLeft/></IconButton>
    </Journal>
    <main v-show="!platform&&!journal&&!strategy" class="chat" :class="{fresh:!view?.turns.length,dragging}" @paste="paste"
      @dragover.prevent="dragging=!!$event.dataTransfer?.types.includes('Files')" @dragleave="leave" @dragend="dragging=false" @drop.prevent="dragging=false;drop($event)">
      <header class="topbar">
        <IconButton v-if="!visible" id="nav-toggle" label="打开会话栏" @click="visible=true"><PanelLeftOpen/></IconButton>
        <h1 v-if="view?.turns.length" :title="title">{{title}}</h1>
        <IconButton v-if="view?.turns.length && hasModelSettings" class="refresh-title"
          :label="titling.has(active)?'正在生成标题':'用 AI 重新生成对话标题'" :aria-busy="titling.has(active)"
          :disabled="titling.has(active)||!!running||switching||view.busy" @click="refreshTitle"><TextCursorInput/></IconButton>
        <MemorySettings v-if="view?.turns.length&&hasModelSettings" :key="active" :session="active" :disabled="!!running||view.busy"/>
      </header>
      <section id="stream" ref="stream" aria-label="对话消息" @scroll="trackPosition">
        <div v-if="!view?.turns.length" class="empty"><BrandMark hero :ready="ready&&!platform&&!journal&&!strategy"/><h2>想复盘哪笔交易？</h2>
          <div v-if="hasModelSettings" class="first-steps">
            <button @click="guide('请一次问我一个问题，了解我的交易习惯和分析方法。')">了解我的交易习惯</button>
            <button @click="guideFiles?.click()">导入策略或历史交易</button>
          </div>
        </div>
        <div v-else ref="messages" class="messages">
          <ChatTurn v-for="t in view.turns" :key="t.user.turn" :turn="t" :latest="latestJudgment===t.user.turn" :logs="hasModelSettings"
            :busy="switching||view.busy||approving||!!running&&running.user.turn!==t.user.turn"
            @open="(f,e,group)=>viewer?.open(f,e,f.line,group)" @version="showVersions" @source="source" @decide="decide(t,$event)"
            @trade="openLibrary" @locate="locateMessage" @review="beginCloseReview" @retry="control(t,'retry')" @trace="records?.open(active,t.user.turn,t.reply.attempt)"/>
        </div>
      </section>
      <div class="compose-wrap">
        <div v-if="dragging" class="drop">松开以添加附件</div>
        <IconButton v-if="away&&!dragging" class="jump" label="回到最新消息" @click="bottom"><ArrowDown/></IconButton>
        <ChatComposer ref="composer" :view="view" :active="active" :profiles="profiles" :running="!!running" :switching="switching" :models="hasModelSettings"
          @send="send" @stop="running&&control(running,'stop')" @import="importFiles" @open="(f,e)=>viewer?.open(f,e,f.line,view.attachments)"
          @select="chooseProfile" @manage="hub?.open('model')"/>
        <input ref="guideFiles" hidden type="file" multiple accept=".md,.txt,.png,.jpg,.jpeg" @change="guidedImport">
        <label v-if="ready&&!hasModelSettings" class="simulate"><input v-model="failNext" type="checkbox">模拟下一次请求失败</label>
      </div>
    </main>
    <RunRecords ref="records" :active="platform" :sessions="summaries" @navigate="strategy=false;journal=false;platform=true" @locate="locate">
      <template #navigation>
        <IconButton v-if="!visible" label="打开会话栏" @click="visible=true"><PanelLeftOpen/></IconButton>
        <IconButton label="返回对话" @click="platform=false"><ArrowLeft/></IconButton>
      </template>
    </RunRecords>
    <div v-if="error" role="alert" class="toast">{{error}}<IconButton label="关闭" @click="error=''"><X/></IconButton></div>
    <dialog ref="deleteDialog" @close="deletion = undefined" class="material-viewer delete-confirm" aria-labelledby="delete-title" @cancel="deleting && $event.preventDefault()">
      <template v-if="deletion">
        <h2 id="delete-title">删除对话「{{ deletion.title }}」？</h2>
        <small>共 {{ deletion.turns }} 轮</small>
        <p>将移除会话、草稿和运行记录，删除后无法恢复。</p>
        <p v-if="deletion.running">当前生成将停止。{{ deletion.waiting ? '待审批操作也会失效。' : '' }}</p>
        <p v-if="deletion.documents.length">保留文档引用的 {{ deletion.references }} 条原始消息和 {{ deletion.cited }} 份附件。</p>
        <ul><li v-for="name in deletion.documents" :key="name">{{ name }}</li></ul>
        <p v-if="deletion.materials">工作区中的 {{ deletion.materials }} 份附件原件将继续保留。</p>
        <p v-if="deleteError" role="alert">{{ deleteError }}</p>
        <footer><button autofocus class="outline" :disabled="deleting" @click="deleteDialog?.close()">取消</button>
          <button class="confirm-delete" :disabled="deleting" @click="confirmDelete">删除对话</button></footer>
      </template>
    </dialog>
    <dialog ref="archiveDialog" @close="archive = undefined" class="material-viewer archive" aria-label="保留的原始消息">
      <header><h2>原始消息 · 会话已删除</h2><button @click="archiveDialog?.close()">关闭</button></header>
      <pre>{{ archive?.evidence }}</pre>
      <MaterialCard v-for="file in archive?.attachments" :key="file.id" :file="file" @open="viewer?.open(file, $event)" />
    </dialog>

    <dialog v-if="hasModelSettings" ref="historyDialog" class="material-viewer" aria-label="文档版本">
      <header><h2>交易系统与复盘的版本历史</h2><button @click="historyDialog?.close()">关闭</button></header>
      <p v-if="!versions.length">工作区还没有已提交的文件。</p>
      <div v-for="v in versions.filter(v=>!snapshot||v.path===snapshot.path)" :key="v.id"><button :disabled="!v.hash" @click="showVersions(v.id)">{{ v.path }} · {{ v.version }} {{ v.hash ? '' : '已删除' }}</button></div>
      <section v-if="snapshot"><h3>{{ snapshot.path }} · {{ snapshot.version }}</h3><pre>{{ snapshotParts.before }}<mark v-if="snapshotParts.rule" ref="ruleMark">{{ snapshotParts.rule }}</mark>{{ snapshotParts.after }}</pre>
        <button v-for="ref in snapshot.sources" :key="ref" @click="source(ref, $event)">{{ ref }}</button>
        <button @click="restoreDraft">在对话中申请恢复</button></section>
    </dialog>
    <MaterialViewer ref="viewer" />
  </div>
</template>

<style scoped>
.approval { border: 1px solid currentColor; padding: 1rem; border-radius: .5rem }
pre { white-space: pre-wrap; overflow-wrap: anywhere; max-height: 48vh; overflow: auto }
</style>
