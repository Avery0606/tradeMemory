<script setup lang="ts">
import {computed,ref,onMounted} from 'vue'
import {api,type StrategyState,type Change,type Version} from '../bridge'
import {History,ArrowLeft,RefreshCw,BookOpen} from 'lucide-vue-next'
import IconButton from '../ui/IconButton.vue'
import ChatMarkdown from '../ui/ChatMarkdown.vue'
import Changes from './Changes.vue'

const emit=defineEmits<{source:[ref:string,event:MouseEvent];trade:[id:string];version:[id:string];start:[];back:[]}>()

const state=ref<StrategyState>()
const selected=ref<Version>()
const body=ref('')
const diff=ref<Change[]>([])
const draft=ref(false)
const busy=ref(false)
const error=ref('')
const outcome=ref('')
const confirm=ref('')
const previous=ref('')
const base=computed(()=>state.value?.current.id)
const historic=computed(()=>selected.value&&selected.value.id!==base.value)
const reason=computed(()=>draft.value?state.value?.proposal?.reason:selected.value?.reason)
const refs=computed(()=>draft.value?state.value?.proposal?.evidence:selected.value?.evidence)
const at=(s?:string)=>s?new Date(s).toLocaleString():'未记录'
const label=(v:Version)=>v.version+' · '+at(v.updated)+' · '+(v.origin||'未记录')
const message=(s:string)=>/^[a-f0-9-]{36}\/[a-f0-9-]{36}$/.test(s)?'message:'+s:s

async function run(fn:()=>Promise<void>){
  if(busy.value)return
  busy.value=true
  outcome.value=''
  error.value=''
  confirm.value=''
  try{await fn()}catch{error.value='读取或更新策略失败，请刷新后重试。'}
  finally{busy.value=false}
}
async function load(id?:string){
  const s=state.value!
  diff.value=[]
  body.value=''
  draft.value=id==='draft'
  selected.value=s.versions.find(v=>v.id===(id??base.value))
  const row=selected.value
  body.value=draft.value?s.proposal!.content:row?(await api().open_version(row.id)).content:''
  previous.value=draft.value||historic.value?base.value??'':s.versions[1]?.id??''
  diff.value=previous.value||draft.value?await api().strategy_diff(previous.value,row?.id??''):[]
}
async function refresh(){
  state.value=await api().strategy_state()
  await load()
}
onMounted(()=>run(refresh))
function decide(op:string){
  if(confirm.value!==op){confirm.value=op;return}
  void run(async()=>{
    const result=await api().decide_strategy(op,base.value??null,draft.value?state.value!.proposal!.content:selected.value!.id)
    if(result.error){error.value=result.error;return}
    await refresh()
    if(result.ok)outcome.value=op==='restore'?'已恢复此版本':op==='accept'?'已采纳建议':'已放弃建议'
  })
}
function evidence(key:string,event:MouseEvent){
  if(key.startsWith('trade:'))emit('trade',key.slice(6))
  else emit('source',message(key),event)
}
</script>
<template>
  <main class="strategy" aria-label="交易策略">
    <header class="page-title">
      <slot/>
      <IconButton label="返回对话" @click="emit('back')"><ArrowLeft/></IconButton>
      <h2>交易策略</h2>
      <b v-if="state?.current.path" class="strategy-name">{{state.current.path.split('/').at(-2)}}</b>
      <span v-if="base">生效中 · {{state?.current.version}}</span>
      <IconButton label="刷新交易策略" :disabled="busy" @click="run(refresh)"><RefreshCw/></IconButton>
    </header>
    <div v-if="error" role="alert">{{error}} <button @click="run(refresh)">刷新</button></div>
    <p v-if="outcome" role="status">{{outcome}}</p>
    <div v-if="state" class="sheet">
      <nav v-if="state.versions.length||state.proposal" aria-label="策略版本">
        <h3><History/>版本历史</h3>
        <button v-if="state.proposal" :disabled="busy" :aria-current="draft" @click="run(()=>load('draft'))">待确认建议</button>
        <button v-for="v in state.versions" :key="v.id" :disabled="busy" :title="label(v)"
          :aria-current="selected?.id===v.id" @click="run(()=>load(v.id))">
          <b>{{v.version}}</b><small v-if="v.id===base">生效中</small> {{v.origin||'来源未记录'}}<time>{{at(v.updated)}}</time>
        </button>
      </nav>
      <section class="strategy-body" :key="selected?.id??String(draft)" :aria-busy="busy">
        <template v-if="selected||draft">
          <h2>{{draft?'待确认建议':selected!.origin||'交易策略'}}</h2>
          <p v-if="selected">{{selected.version}} · {{at(selected.updated)}} · {{historic?'历史版本':'当前生效'}}</p>
          <p v-if="selected?.restored">恢复自 {{state.versions.find(v=>v.id===selected?.restored)?.version}}</p>
          <p v-if="reason">{{reason}}</p>
          <p v-if="selected?.review" role="status">依据已更正或删除，请复核本版策略。</p>
          <template v-for="(key,i) in refs" :key="key">
            <span v-if="selected?.missing?.includes(key)">依据 {{i+1}} 已删除</span>
            <span v-else-if="key.startsWith('editor:')">依据 {{i+1}} · 手动确认的记忆</span>
            <button v-else-if="key.startsWith('reviews/')" class="reference" @click="$emit('version',key)">{{key}}</button>
            <button v-else class="reference" @click="evidence(key,$event)">查看依据 {{i+1}}</button>
          </template>
          <details v-if="previous||draft" open>
            <summary>{{historic||draft?'与当前生效版本对比':'与上一版对比'}}</summary>
            <Changes :rows="diff" :emphasize="historic||draft"/>
          </details>
          <p v-else>初始版本</p>
          <footer v-if="historic||draft">
            <template v-if="confirm">
              <span>{{confirm==='reject'?'放弃这份建议？':'确认将所选内容发布为新版本？历史版本会保留。'}}</span>
              <button class="outline" @click="confirm=''">取消</button>
              <button class="primary" @click="decide(confirm)">{{confirm==='reject'?'确认放弃':confirm==='restore'?'确认恢复':'确认采纳'}}</button>
            </template>
            <template v-else>
              <button v-if="draft" class="outline" :disabled="busy" @click="decide('reject')">放弃建议</button>
              <button class="primary" :disabled="busy" @click="decide(draft?'accept':'restore')">{{draft?'采纳建议':'恢复此版本'}}</button>
            </template>
          </footer>
          <h3 class="reading"><BookOpen/>策略正文</h3>
          <ChatMarkdown :text="body"/>
        </template>
        <template v-else-if="!busy">
          <div class="blank">
          <BookOpen/>
          <h2>暂无生效策略</h2>
          <p>上传 Markdown 文件，或在对话里描述你的交易方法。</p>
          <button class="primary" @click="$emit('start')">在对话中整理策略</button></div>
        </template>
      </section>
    </div>
  </main>
</template>
<style scoped>
.strategy{display:flex;flex-direction:column;min-width:0;height:100dvh;container-type:inline-size}
header,h3,footer{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header{min-height:64px;padding:12px 24px;border-bottom:1px solid var(--border)}
header button:last-child{margin-left:auto}
h2{font-size:20px}
.strategy-name{max-width:30%;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
h3{font-size:15px;margin-bottom:12px}
h3 svg{width:17px}
p,header span,footer span,time{font-size:13px;color:var(--muted);line-height:1.7}
time{display:block;font-variant-numeric:tabular-nums}
.sheet{display:grid;grid-template-columns:230px minmax(0,1fr);flex:1;min-height:0}
nav,.strategy-body{overflow:auto;padding:24px;overflow-wrap:anywhere}
nav{padding:26px 14px;border-right:1px solid var(--border)}
nav small{float:right;color:var(--success)}
.strategy-body{background:var(--surface);padding:36px max(28px,calc((100% - 780px)/2)) 64px}
.strategy-body:only-child{grid-column:1/-1}
.strategy-body>p{margin-top:8px}
.reading{margin-top:28px;color:var(--muted)}
.blank{margin:clamp(20px,18vh,180px) auto;text-align:center}
.blank>svg{color:var(--accent);width:38px;height:38px;margin-bottom:18px}
.blank p{margin:12px auto 24px}
header span{color:var(--success)}
nav button[aria-current=true]{box-shadow:inset 3px 0 var(--accent)}

nav h3{margin-left:10px}
nav button{display:block;padding:10px;text-align:left;width:100%;border-radius:8px;font-size:14px}
nav button:hover,nav button[aria-current=true]{background:var(--hover)}
nav b,.reference{color:var(--accent);margin-right:8px}
.reference{font-size:13px;padding:8px 0}
details,footer{margin:18px 0;border-block:1px solid var(--border);padding:12px 0}
summary{cursor:pointer;font-size:14px}
details[open] summary{margin-bottom:10px}
.strategy>[role=status]{padding:8px 24px;color:var(--success)}
[role=alert]{padding:10px 24px;color:var(--danger)}
@container(max-width:700px){
  .sheet{display:flex;flex-direction:column}
  nav{display:flex;overflow:auto;flex:none;padding:8px}
  nav button{width:auto;white-space:nowrap}
  nav small{float:none;margin-right:6px}
  nav h3{display:none}
  .strategy-body{padding:16px}
}
</style>
