<script setup lang="ts">
import {computed,nextTick,ref} from 'vue'
import {ArrowUp,BookOpen,ChevronRight,LoaderCircle,Pencil,X} from 'lucide-vue-next'
import {api,type MemoryDocument} from '../bridge'
import ChatMarkdown from '../ui/ChatMarkdown.vue'
import IconButton from '../ui/IconButton.vue'

const dialog=ref<HTMLDialogElement>()
const page=ref<HTMLElement>()
const editor=ref<HTMLTextAreaElement>()
const files=ref<MemoryDocument[]>([])
const current=ref<MemoryDocument>()
const text=ref('')
const instruction=ref('')
const editing=ref(false)
const beforeAI=ref<string>()
function undoRewrite(){
  if(beforeAI.value===undefined)return
  text.value=beforeAI.value
  beforeAI.value=undefined
  notice.value=''
}
const pending=ref<'load'|'save'|'rewrite'>()
const error=ref('')
const notice=ref('')
const dirty=computed(()=>!!current.value&&text.value!==current.value.body)
const confirm=ref<'close'|'discard'|'clear'>()
const hints:Record<string,string>={
  'MEMORY.md':'记录你希望助手记住的交易偏好。',
  'USER.md':'写下你希望助手如何称呼你，以及你习惯的交流方式。',
  'EXPERIENCE.md':'归档对话后，交易经历、观察和复盘心得会汇集在这里。'
}
function select(doc:MemoryDocument){
  current.value=doc
  text.value=doc.body
  beforeAI.value=undefined
  instruction.value=''
  editing.value=false
  notice.value=error.value=''
  confirm.value=undefined
  if(page.value)page.value.scrollTop=0
}
async function open(){
  if(!dialog.value?.open)dialog.value?.showModal()
  files.value=[]
  current.value=undefined
  pending.value='load'
  error.value=notice.value=''
  try{
    files.value=await api().memory_library()
    select(files.value[0])
  }catch{error.value='读取记忆失败，请重试。'}
  finally{pending.value=undefined}
}
function close(){
  if(pending.value==='save')return
  cancelRewrite()
  if(confirm.value){confirm.value=undefined;return}
  if(dirty.value){confirm.value='close';return}
  dialog.value?.close()
}
function discard(){
  if(!current.value)return
  const exit=confirm.value==='close'
  select(current.value)
  if(exit)dialog.value?.close()
}
async function toggleEdit(){
  editing.value=!editing.value
  notice.value=''
  await nextTick()
  if(editing.value)editor.value?.focus()
  else if(page.value)page.value.scrollTop=0
}
async function save(){
  const doc=current.value
  if(!doc||pending.value||!dirty.value)return
  if(!text.value.trim()&&confirm.value!=='clear'){confirm.value='clear';return}
  confirm.value=undefined
  pending.value='save'
  notice.value=error.value=''
  try{
    const result=await api().save_memory_document(doc.name,text.value,doc.version)
    if('error' in result){error.value=result.error;return}
    files.value=files.value.map(f=>f.name===doc.name?result.document:f)
    select(result.document)
    notice.value='已保存'
  }catch{error.value='保存失败，草稿已保留。'}
  finally{pending.value=undefined}
}
let request=0
function cancelRewrite(){
  request++
  if(pending.value==='rewrite')pending.value=undefined
}
async function rewrite(){
  const doc=current.value
  if(!doc||!instruction.value.trim()||pending.value)return
  const id=++request
  pending.value='rewrite'
  error.value=notice.value=''
  try{
    const result=await api().rewrite_memory_document(doc.name,text.value,instruction.value)
    if(id!==request)return
    if('error' in result){error.value=result.error;return}
    if(result.body!==text.value)beforeAI.value=text.value
    text.value=result.body
    editing.value=false
    instruction.value=''
    notice.value=dirty.value?'AI 草稿 · 请核对全文后保存':'内容未变'
    if(page.value)page.value.scrollTop=0
  }catch{if(id===request)error.value='改写失败，原文已保留。'}
  finally{if(id===request)pending.value=undefined}
}
</script>
<template>
  <button class="library-open" @click="open">
    <BookOpen/><span>记忆摘要<small>查看、编辑或让 AI 更新记忆文档</small></span><ChevronRight/>
  </button>
  <Teleport to="body">
    <dialog ref="dialog" class="library" aria-labelledby="memory-title" @cancel.prevent="close"
      @keydown.esc.stop.prevent="close" @keydown.ctrl.s.prevent="save">
      <header>
        <h2 id="memory-title">记忆摘要</h2>
        <small v-if="current?.updated&&!dirty">{{new Date(current.updated).toLocaleString()}} 更新</small>
        <div class="actions">
          <button v-if="current" :disabled="!!pending||!!confirm" @click="toggleEdit">
            <Pencil v-if="!editing"/>{{editing?'预览':'编辑'}}
          </button>
          <button v-if="dirty||editing" :disabled="!!pending||!!confirm" @click="dirty?confirm='discard':discard()">取消</button>
          <button v-if="dirty||editing" class="primary" :disabled="!!pending||!!confirm||!dirty" @click="save">保存</button>
          <IconButton label="关闭记忆摘要" :disabled="pending==='save'" @click="close"><X/></IconButton>
        </div>
      </header>
      <nav aria-label="记忆文档">
        <button v-for="doc in files" :key="doc.name" :aria-current="doc.name===current?.name?'page':undefined"
          :disabled="dirty||!!pending||!!confirm" @click="select(doc)">{{doc.name}}</button>
      </nav>
      <div v-if="confirm" class="question">
        {{confirm==='clear'?'确认清空这篇文档？':'放弃未保存的修改？'}}
        <button class="outline" @click="confirm=undefined">返回</button>
        <button class="primary" @click="confirm==='clear'?save():discard()">{{confirm==='clear'?'确认清空':'放弃修改'}}</button>
      </div>
      <div v-if="error" role="alert">{{error}} <button v-if="!current" @click="open">重试</button></div>
      <div v-else-if="notice||dirty||beforeAI!==undefined" role="status">
        {{notice||'未保存 · 保存或取消后可切换文档'}}
        <button v-if="beforeAI!==undefined" :disabled="!!pending||!!confirm" @click="undoRewrite">撤销改写</button>
      </div>
      <section ref="page" class="paper">
        <textarea v-if="editing" ref="editor" v-model="text" aria-label="Markdown 正文"
          :readonly="!!pending||!!confirm" placeholder="用 Markdown 写下你的记忆…" @input="notice='';beforeAI=undefined"/>
        <ChatMarkdown v-else-if="text" :text="text"/>
        <p v-else-if="current" class="empty-doc">{{hints[current.name]}}<br>点击「编辑」开始写，或在下方告诉 AI 要更新什么。</p>
        <p v-else-if="pending">正在读取文档…</p>
      </section>
      <footer v-if="current">
        <form @submit.prevent="rewrite">
          <input v-model="instruction" aria-label="让 AI 更新文档" placeholder="告诉 AI 要补充或修改什么…" maxlength="4000"
            :disabled="!!pending||!!confirm">
          <button type="submit" class="primary" aria-label="生成修改草稿" :disabled="!instruction.trim()||!!pending||!!confirm">
            <LoaderCircle v-if="pending==='rewrite'" class="spin"/><ArrowUp v-else/>
          </button>
        </form>
        <small>发送后将把当前文档全文和要求交给所选模型，可能产生费用。确认保存后生效。</small>
      </footer>
    </dialog>
  </Teleport>
</template>
<style scoped>
.library-open{display:flex;width:100%;align-items:center;text-align:left;gap:14px;padding:14px 12px;margin-bottom:20px;background:var(--canvas);font-weight:600}
.library-open svg:first-child{color:var(--accent)}
.library-open svg:last-child{margin-left:auto}
.library-open small{display:block;margin-top:3px;font-weight:400}
.library{--pad:clamp(16px,4vw,36px);width:min(850px,94vw);height:min(820px,91dvh);padding:0;overflow:hidden}
.library[open]{display:flex;flex-direction:column}
header,nav,.actions,.actions button,.question,form{display:flex;align-items:center;gap:8px}
header{padding:16px var(--pad) 8px;flex-wrap:wrap}
h2{font-size:20px}
.actions{margin-left:auto;gap:4px}
.actions button{padding:7px 10px}
.actions svg.lucide{width:15px;height:15px}
nav{padding:0 var(--pad);border-bottom:1px solid var(--border);overflow:auto;flex:none}
nav button{font-size:13px;color:var(--muted);padding:10px 6px;border-radius:0;border-bottom:2px solid transparent;white-space:nowrap}
nav [aria-current]{color:var(--accent);border-color:currentColor;opacity:1;font-weight:600}
.paper{min-height:0;flex:1;overflow:auto;padding:22px var(--pad);overscroll-behavior:contain}
.paper :deep(.markdown){font-size:16px;line-height:1.9}
.paper :deep(.markdown :is(h1,h2,h3)){font-size:20px;font-weight:650}
.paper :deep(.markdown :is(h1,h2,h3):not(:first-child)){margin-top:1.6em}
textarea{display:block;width:100%;height:100%;resize:none;outline-offset:6px;border:none;background:transparent;color:inherit;font-family:inherit;font-size:16px;line-height:1.85}
.empty-doc{color:var(--muted);line-height:1.9;margin-top:12vh;text-align:center}
.question,[role=alert],[role=status]{padding:10px var(--pad);background:var(--tint);font-size:13px;flex-wrap:wrap}
[role=status] button{color:var(--accent);margin-left:12px}
footer{padding:12px var(--pad) 16px}
form{padding:8px 10px 8px 18px;border:1px solid var(--border);border-radius:26px;box-shadow:0 3px 14px #27201409}
form:focus-within{border-color:var(--accent)}
form input{border:none;background:none;min-width:0;flex:1;outline:none;color:inherit;font:inherit;font-size:15px}
form button{border-radius:50%;width:36px;height:36px}
form button:disabled{background:var(--muted)}
footer small{display:block;text-align:center;margin-top:8px}
.spin{animation:turn 1s linear infinite}
@media(max-width:600px),(max-height:540px){
  header small,footer small{display:none}
  header{padding-block:8px 0}
  .actions button{padding:6px}
  nav{gap:2px}
  nav button{font-size:12px;padding:8px 4px}
  footer{padding-block:6px}
  footer:focus-within small{display:block}
}
</style>
