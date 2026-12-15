<script setup lang="ts">
import type { SessionView } from './useConversations'
import {computed, nextTick, ref, watch} from 'vue'
import { BookOpen, LibraryBig, Activity, Ellipsis, LoaderCircle, PanelLeftClose, Pencil, Pin, PinOff, Search, SquarePen, Trash2, X } from 'lucide-vue-next'
import type {Summary} from '../bridge'
import IconButton from '../ui/IconButton.vue'
import { play } from '../ui/motion'
import BrandMark from '../ui/BrandMark.vue'
import Popup from '../ui/Popup.vue'

const props=defineProps<{showBrand:boolean; sessions:Summary[]; current:string; views:Record<string,SessionView>; ready:boolean; platform:boolean; journal:boolean; strategy:boolean}>()
const marker=()=>document.querySelector('.thread-row.active .current-line')
watch(()=>props.current,async id=>{
  const previous=marker()?.getBoundingClientRect().top
  await nextTick()
  const line=marker()
  if(!line||previous==null||id!==props.current)return
  const delta=previous-line.getBoundingClientRect().top
  if(delta&&Math.abs(delta)<130)play(line,[{transform:'translateY('+delta+'px)'},{}],160)
})
const emit=defineEmits<{choose:[id:string];create:[];toggle:[];remove:[id:string];edit:[id:string,title:string|null,pinned:boolean|null];observe:[];library:[];strategy:[]}>()
const searchDialog=ref<HTMLDialogElement>()
const renameDialog=ref<HTMLDialogElement>()
const query=ref('')
const index=ref(0)
const name=ref('')
const editing=ref('')
const groups=computed(()=>{
  const today=new Date()
  const day=(date:Date)=>Date.UTC(date.getFullYear(),date.getMonth(),date.getDate())/86400000
  const map=new Map<string,Summary[]>(['置顶','今天','昨天','近 7 天','更早'].map(key=>[key,[]]))
  for(const s of props.sessions){
    const age=day(today)-day(new Date(s.updated))
    map.get(s.pinned?'置顶':age<=0?'今天':age===1?'昨天':age<7?'近 7 天':'更早')!.push(s)
  }
  return [...map].filter(([,items])=>items.length)
})
const results=computed(()=>props.sessions.filter(s=>s.title.toLowerCase().includes(query.value.trim().toLowerCase())))
function search(){
  query.value=''
  index.value=0
  searchDialog.value?.showModal()
}
async function move(step:number){
  if(!results.value.length)return
  index.value=(index.value+step+results.value.length)%results.value.length
  await nextTick()
  searchDialog.value?.querySelector('[aria-selected=true]')?.scrollIntoView({block:'nearest'})
}
function select(id?:string){
  if(!id)return
  searchDialog.value?.close()
  emit('choose',id)
}
function rename(s:Summary){
  name.value=s.title
  editing.value=s.id
  renameDialog.value?.showModal()
  nextTick(()=>renameDialog.value?.querySelector('input')?.select())
}
function save(){
  if(!name.value.trim())return
  emit('edit',editing.value,name.value.trim(),null)
  renameDialog.value?.close()
}
defineExpose({search})
</script>
<template>
  <aside id="navigation" aria-label="会话侧栏">
    <div class="brand"><BrandMark :ready="ready&&showBrand"/>TradeMemory
      <IconButton id="close-navigation" label="收起会话栏" @click="emit('toggle')"><PanelLeftClose/></IconButton>
    </div>
    <button class="nav-link new-chat" :disabled="!ready" @click="emit('create')"><SquarePen/>新对话</button>
    <button class="nav-link" @click="search"><Search/>搜索会话<kbd>Ctrl K</kbd></button>
    <button class="nav-link" :aria-current="journal?'page':undefined" :disabled="!ready" @click="emit('library')"><LibraryBig/>复盘库</button>
    <button class="nav-link" :aria-current="strategy?'page':undefined" :disabled="!ready" @click="emit('strategy')"><BookOpen/>交易策略</button>
    <nav aria-label="会话历史">
      <section v-for="[group,items] in groups" :key="group">
        <h3>{{group}}</h3>
        <div v-for="s in items" :key="s.id" class="thread-row" :class="{active:current===s.id && !platform && !journal && !strategy}">
          <span v-if="current===s.id&&!platform&&!journal&&!strategy" aria-hidden="true" class="current-line"/>
          <button class="thread" :data-session="s.id" :title="s.title" :aria-current="current===s.id && !platform && !journal && !strategy?'page':undefined" @click="select(s.id)">
            <span>{{s.title}}</span>
            <i v-if="views[s.id]?.turns.some(t=>t.reply.approval)" title="等待审批" aria-label="等待审批"/>
            <LoaderCircle v-else-if="views[s.id]?.turns.at(-1)?.reply.status==='running'" class="spinner" aria-label="进行中"/>
          </button>
          <Popup v-if="ready" label="会话操作">
            <template #trigger="{toggle,shown}">
              <IconButton class="more" :label="'会话操作 · '+s.title" :aria-expanded="shown" @click="toggle"><Ellipsis/></IconButton>
            </template>
            <template #default="{close}">
              <button @click="close();emit('edit',s.id,null,!s.pinned)"><PinOff v-if="s.pinned"/><Pin v-else/>{{s.pinned?'取消置顶':'置顶'}}</button>
              <button @click="close();rename(s)"><Pencil/>重命名</button>
              <button class="delete-thread" :disabled="views[s.id]?.busy" @click="close();emit('remove',s.id)"><Trash2/>删除对话</button>
            </template>
          </Popup>
        </div>
      </section>
    </nav>
    <footer>
      <slot name="agent"/>
      <button class="nav-link" :aria-current="platform?'page':undefined" @click="emit('observe')"><Activity/>可观测平台</button>
      <slot/>
    </footer>
  </aside>
  <Teleport to="body">
    <dialog ref="searchDialog" class="search" aria-label="搜索会话" @keydown.down.prevent="move(1)" @keydown.up.prevent="move(-1)">
      <header><Search/><input v-model="query" autofocus aria-label="搜索会话标题" placeholder="搜索会话标题" @input="index=0" @keydown.enter.prevent="select(results[index]?.id)">
        <IconButton label="关闭搜索" @click="searchDialog?.close()"><X/></IconButton></header>
      <div role="listbox" aria-label="会话">
        <button v-for="(s,i) in results" :key="s.id" class="nav-link" role="option" :aria-selected="index===i" @click="select(s.id)">
          <template v-if="query.trim()">{{s.title.slice(0,s.title.toLowerCase().indexOf(query.trim().toLowerCase()))}}<mark>{{s.title.slice(s.title.toLowerCase().indexOf(query.trim().toLowerCase()),s.title.toLowerCase().indexOf(query.trim().toLowerCase())+query.trim().length)}}</mark>{{s.title.slice(s.title.toLowerCase().indexOf(query.trim().toLowerCase())+query.trim().length)}}</template>
          <template v-else>{{s.title}}</template>
        </button>
        <p v-if="!results.length">没有找到会话</p>
      </div>
    </dialog>
    <dialog ref="renameDialog" aria-label="重命名会话">
      <form @submit.prevent="save">
        <h2>重命名会话</h2>
        <input v-model="name" aria-label="会话名称" maxlength="100" autofocus required>
        <footer><button type="button" class="outline" @click="renameDialog?.close()">取消</button><button class="primary" :disabled="!name.trim()">保存</button></footer>
      </form>
    </dialog>
  </Teleport>
</template>
<style scoped>
aside{display:flex;flex-direction:column;padding:12px;background:var(--sidebar);height:100dvh;width:var(--rail);border-right:1px solid var(--border)}
.brand{display:flex;align-items:center;gap:9px;padding:4px 0 20px 10px;font-size:17px;font-weight:650;letter-spacing:-.55px}
.brandmark{width:26px;height:26px;color:var(--accent)}
.brand button,kbd{margin-left:auto}
.new-chat{background:var(--surface);box-shadow:0 1px 3px #201d1412,inset 0 0 0 1px #201d1410;font-weight:500;margin-bottom:4px}
.new-chat:hover{background:#fff;box-shadow:0 2px 6px #201d141a}
.new-chat svg,.delete-thread{color:var(--accent)}
kbd{font:12px 'Segoe UI';color:var(--muted)}
nav{flex:1;overflow-y:auto;margin:8px -6px 12px;padding:0 6px}
nav h3{font-size:12px;color:var(--muted);font-weight:500;margin:20px 10px 6px}
.current-line{position:absolute;left:1px;width:2px;height:16px;border-radius:2px;background:var(--accent)}
.thread-row{position:relative;display:flex;align-items:center;border-radius:8px;margin:1px 0;transition:background .12s}
.thread-row:hover,.thread-row:focus-within,.active{background:var(--hover)}
.thread{display:flex;align-items:center;gap:6px;min-width:0;flex:1;text-align:left;padding:8px 0 8px 10px;font-size:13.5px}
.thread:hover{background:none}
.thread span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.thread i{width:6px;height:6px;background:var(--accent);border-radius:100%}
.thread-row:not(.active) .spinner{animation:turn 1.4s linear 3}
.spinner{width:14px;height:14px}
.more{opacity:0;width:28px;height:28px;margin-right:3px}
.thread-row:is(:hover,:focus-within) .more,.more[aria-expanded=true]{opacity:1}
@media (hover:none){.more{opacity:1}}
aside footer{padding-top:8px;border-top:1px solid var(--border)}
.search{width:520px;padding:10px;margin-top:16vh}
.search header,form footer{display:flex;gap:8px;align-items:center;padding:0 6px}
.search header input{border:none;outline:0;flex:1;font-size:16px}
.search [role=listbox]{max-height:52vh;overflow:auto;border-top:1px solid var(--border);padding-top:6px;margin-top:8px}
.search button[role=option]{display:block}
.search [aria-selected=true]{background:var(--hover)}
.search p{padding:24px;text-align:center;color:var(--muted)}
form{display:grid;gap:18px;width:min(320px,74vw)}
form footer{justify-content:end;padding:0}
</style>
