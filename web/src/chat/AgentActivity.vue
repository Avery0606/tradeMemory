<script setup lang="ts">
import {computed} from 'vue'
import ChatMarkdown from '../ui/ChatMarkdown.vue'
import {BadgeCheck,Check,ChevronRight,CircleAlert,FilePenLine,FileText,FolderOpen,Image,Pause,Search,ShieldCheck,Sparkles,Brain,LibraryBig,History,Trash2,Wrench} from 'lucide-vue-next'
import type {Reply} from '../bridge'
const props=defineProps<{reply:Reply}>()
defineEmits<{version:[id:string];source:[ref:string,event:MouseEvent,line?:number]}>()
const status={running:'进行中',complete:'已完成',waiting:'等待审批',failed:'失败',stopped:'已停止'}
const tools:Record<string,[string,typeof Search]>={
  search_memory:['检索记忆',Search],load_skill:['加载技能',LibraryBig],discover_tools:['启用工具',Wrench],
  memory:['记忆',Brain],show:['展示资料',Image],restore_strategy:['恢复策略',History],
  trade_journal:['复盘库',LibraryBig],read:['读取文件',FileText],list:['浏览目录',FolderOpen],search:['搜索资料',Search],grep:['搜索文本',Search],
  edit:['编辑文件',FilePenLine],write:['写入文件',FilePenLine],delete:['删除文件',Trash2]
}
function tool(name:string):[string,typeof Search]{
  return tools[name]??[name,/图/.test(name)?Image:/核对/.test(name)?BadgeCheck:/读/.test(name)?FileText:Wrench]
}
// Python offsets count Unicode code points, including emoji as a single character.
const blocks=computed(()=>{
  const r=props.reply
  const chars=Array.from(r.assessment?'':r.text)
  let start=0
  return [...r.actions,undefined].map((action,i)=>{
    const end=action ? Math.min(chars.length,Math.max(start,action.text_offset??start)) : chars.length
    const text=chars.slice(start,end).join('')
    start=end
    const thought=r.thoughts?.[i]
    const pending=!action&&r.status==='running'&&!r.approval&&!text.trim()&&!r.assessment
      &&!r.actions.some(a=>a.status==='running'||a.status==='waiting')
    return {action,text,thought,pending}
  })
})
</script>
<template>
  <template v-for="({action,text,thought,pending},i) in blocks" :key="i">
    <details v-if="thought?.text" class="stages">
      <summary><Sparkles :class="{pulse:pending}"/><span :class="{shimmer:pending}">{{thought.summary?'模型摘要':pending?'思考中…':'思考过程'}}</span><ChevronRight class="chevron"/></summary>
      <div class="steps">{{thought.text}}</div>
    </details>
    <div v-else-if="pending" class="pending" role="status"><Sparkles class="pulse"/><span class="shimmer">生成中…</span></div>
    <ChatMarkdown v-if="text.trim()" :text="text"/>
    <ol v-if="action" class="actions">
      <li :data-state="action.status">
        <details>
          <summary>
            <component :is="tool(action.name)[1]" :class="{working:action.status==='running'&&reply.status==='running'&&!reply.approval,scan:/read|读|图/.test(action.name),writing:/write|edit/.test(action.name)}"/>
            <span :class="{shimmer:action.status==='running'&&reply.status==='running'&&!reply.approval}">{{action.name==='memory'&&action.path==='编辑记忆'&&action.status==='running'?'正在编辑记忆':tool(action.name)[0]}}</span>
            <span v-if="action.path" class="filename" :title="action.path">{{action.name==='trade_journal'?action.path:action.path.split('/').at(-1)}}</span>
            <Check v-if="action.status==='complete'" class="ok"/><CircleAlert v-if="action.status==='failed'"/>
            <ShieldCheck v-if="action.status==='waiting'"/><Pause v-if="action.status==='stopped'"/>
            <span :class="{sr:action.status==='complete'}">{{status[action.status]}}</span>
            <ChevronRight class="chevron"/>
          </summary>
          <div class="steps">
            <p v-if="action.path">{{action.path}} {{action.base}}</p>
            <p v-if="action.decision">{{action.decision}}{{action.reason?' · '+action.reason:''}}</p>
            <p>{{action.result||status[action.status]}}</p>
            <pre v-if="action.detail">{{action.detail}}</pre>
            <button v-if="action.version" @click="$emit('version',action.version)">查看版本</button>
            <button v-if="action.source" @click="$emit('source',action.source,$event,action.line)">打开原件</button>
          </div>
        </details>
      </li>
    </ol>
    <slot v-if="action?.status==='complete'" :action="action" :index="i"/>
  </template>
</template>
<style scoped>
.stages,.actions,.pending{font-size:13px;color:var(--muted)}
.actions{padding:0;list-style:none}
summary,.pending{width:fit-content;max-width:100%;display:flex;align-items:center;gap:6px;min-height:30px;list-style:none}
summary{cursor:pointer}
summary:hover{color:var(--ink)}
summary svg.lucide,.pending svg.lucide{width:15px;height:15px}
summary .chevron{width:13px;transition:transform .22s}
details[open]>summary .chevron{transform:rotate(90deg)}
.steps{margin:4px 0 8px 7px;padding:3px 14px;border-left:2px solid var(--border);line-height:1.75;white-space:pre-wrap;overflow-wrap:anywhere}
.steps button{color:var(--accent);margin-right:12px}
pre{max-height:28vh;overflow:auto;white-space:pre-wrap}
.filename{white-space:nowrap;flex:0 1 auto;overflow:hidden;text-overflow:ellipsis;min-width:0}
.ok{color:var(--success)}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
[data-state=failed] summary{color:var(--danger)}
[data-state=waiting] summary,.working,.pulse{color:var(--accent)}
.shimmer{background:linear-gradient(110deg,var(--muted) 32%,#b4a08b 46%,var(--ink) 57%,var(--muted) 68%);background-size:280% 100%;background-clip:text;color:transparent;animation:glow 1.65s linear 3}
.pulse{animation:breathe 1.6s ease-in-out 3}
.working{animation:sweep 1.4s ease-in-out 3}
.working.scan{animation:breathe 1s ease-in-out 5}
.working.writing{animation:stroke .9s ease-in-out 5}
@keyframes stroke{50%{transform:translate(2px,-2px) rotate(9deg)}}
@keyframes sweep{50%{transform:rotate(24deg) translateX(2px)}}
@keyframes breathe{50%{opacity:.42;transform:scale(.88)}}
@keyframes glow{from{background-position:100%}to{background-position:0}}
@media(forced-colors:active){.shimmer{color:CanvasText}}
</style>
