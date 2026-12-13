<script setup lang="ts">
import { play, highlight } from '../ui/motion'
import { computed, nextTick, ref, onMounted } from 'vue'
import { ArrowUpRight, CircleAlert, Copy, Cpu, MessagesSquare, Wrench, ArrowLeft } from 'lucide-vue-next'
import MessageFlow from './MessageFlow.vue'
import { kinds, resultFor, tools } from './flow'
import NodeDetail from './NodeDetail.vue'
import { effortLabel, fmt, known, ms, stamp, statusLabel } from './data'
import type { Request, Action, Run } from './data'
const props = defineProps<{ run:Run; attempts:Run[] }>()
const emit = defineEmits<{ change:[attempt:string]; locate:[] }>()
type Span = {key:string; name:string; status:string; offset?:number; duration?:number; request?:Request; action?:Action}
const spans = computed(()=>{
  const {run} = props
  function offset(node: Request|Action) {
    if(known(node.offset_ms)) return node.offset_ms
    if(node.created) return Math.max(0,Date.parse(node.created)-Date.parse(run.created))
  }
  const spans:Span[] = run.requests.map((request,i)=>({
    key:'r'+i, name:(i+1)+' · '+(kinds[request.kind] || request.kind), status:request.status, offset:offset(request),
    duration:request.duration_ms,request
  }))
  run.actions.forEach((action,i)=>spans.push({
    key:'a'+i, name:tools[action.name] || action.name, status:action.status, offset:offset(action),
    duration:action.duration_ms, action
  }))
  return spans.sort((a,b)=>(a.offset??Infinity)-(b.offset??Infinity))
})
const extent = computed(()=>Math.max(props.run.total_ms??0,...spans.value.map(b=>(b.offset??0)+(b.duration??0)),1))
const selected = ref('')
const selection = computed(()=>spans.value.find(s=>s.key===selected.value))
const parent = computed(()=>props.run.requests.find(r=>r.id===selection.value?.action?.request_id))
const result = computed(()=>resultFor(props.run.requests,parent.value,selection.value?.action?.id))
const panel = ref<'trace'|'usage'|'raw'>('trace')
const node = ref<HTMLElement>()
const timeline=ref<HTMLElement>()
onMounted(()=>{
  timeline.value?.querySelectorAll('.ob-track i').forEach(bar=>play(bar,[{opacity:.15},{}],240))
})
const related=ref('')
async function select(span?:Span) {
  if(span)related.value=span.key
  panel.value='trace'
  selected.value=span?.key || ''
  await nextTick()
  if(selected.value!==(span?.key||''))return
  if(span)highlight(node.value?.querySelector('.ob-node>strong'))
  else {
    const row=node.value?.querySelector('.related')
    row?.scrollIntoView({block:'nearest'})
    highlight(row?.querySelector('.heading strong'))
    if(row)return
  }
  if(node.value && (node.value.getBoundingClientRect().top>window.innerHeight*.6 || node.value.getBoundingClientRect().top<0))
    node.value.scrollIntoView({block:'start'})
}
const raw = computed(()=>JSON.stringify(props.run,null,2))
const search = ref('')
const lines = computed(()=>raw.value.split('\n').filter(l=>l.toLowerCase().includes(search.value.trim().toLowerCase())).join('\n'))
const copied = ref('')
async function copy() {
  try {
    await navigator.clipboard.writeText(raw.value)
    copied.value='已复制'
  } catch {copied.value='复制失败，请选择文本手动复制'}
}
</script>

<template>
  <div class="ob-detail">
    <div class="ob-row ob-attempt">
      <select v-if="attempts.length>1" :value="run.attempt" aria-label="切换重试记录" @change="emit('change',($event.target as HTMLSelectElement).value)">
        <option v-for="(r,i) in attempts" :key="r.attempt" :value="r.attempt">第 {{ attempts.length-i }} 次 · {{stamp(r.created)}} · {{statusLabel[r.status]}}</option>
      </select>
      <span v-else>{{stamp(run.created)}}</span>
      <button class="ob-link" @click="emit('locate')">原对话 <ArrowUpRight :size="14"/></button>
    </div>
    <div class="ob-identity">
      <span class="ob-status" :data-state="run.status">{{statusLabel[run.status] || run.status}}</span>
      <strong>{{run.model}}</strong><span>{{run.profile}} · 思考{{effortLabel[run.effort] || run.effort || '默认'}}</span>
    </div>
    <div class="ob-facts">
      <span><small>总耗时</small>{{ms(run.total_ms)}}</span>
      <span><small>首字</small>{{ms(run.first_ms)}}</span>
      <span><small>生成</small>{{ms(run.generation_ms)}}</span>
      <span><small>等待审批</small>{{ms(run.wait_ms)}}</span>
      <span><small>Token</small>{{fmt(run.usage?.total_tokens)}}</span>
    </div>
    <p v-if="run.error" class="trace-alert"><CircleAlert :size="16"/>{{run.error}}</p>
    <button v-for="s in spans.filter(x=>x.action?.status==='failed')" :key="s.key" class="trace-alert" @click="select(s)">
      <CircleAlert :size="16"/>{{s.name}} · {{s.action?.result}} <ArrowUpRight :size="14"/>
    </button>
    <div class="ob-tabs">
      <button :aria-pressed="panel==='trace'" @click="panel='trace'">执行时间线</button>
      <button :aria-pressed="panel==='usage'" @click="panel='usage'">用量分析</button>
      <button :aria-pressed="panel==='raw'" @click="panel='raw'">原始数据</button>
    </div>
    <section v-if="panel==='trace'">
      <div v-if="!spans.length" class="ob-nodata">没有记录请求或工具调用</div>
      <div v-else class="ob-split">
        <div ref="timeline" class="ob-waterfall">
          <button class="ob-all" :aria-pressed="!selection" @click="select()">
            <MessagesSquare/> 整轮对话 <small>{{run.requests.length}} 次请求 · {{run.actions.length}} 次工具调用</small>
          </button>
          <div class="ob-track"><span>步骤</span><span class="ob-row"><small>0</small><small>{{ms(extent/2)}}</small><small>{{ms(extent)}}</small></span><span>耗时</span></div>
          <button v-for="s in spans" :key="s.key" class="ob-track" :aria-pressed="s.key===selection?.key" :data-state="s.status"
            :title="[s.name,statusLabel[s.status],ms(s.duration)].join(' · ')" @click="select(s)">
            <span><component :is="s.action ? Wrench : Cpu" :size="14" /><span>{{s.name}}</span></span>
            <span>
              <i v-if="known(s.offset) && known(s.duration)" :class="{tool:s.action}" :style="{left:100*s.offset/extent+'%',width:100*s.duration/extent+'%'}"></i>
              <small v-else>{{s.status==='running' ? '运行中' : '未计时'}}</small>
            </span>
            <span>{{ms(s.duration)}}</span>
          </button>
        </div>
        <div ref="node" class="ob-inspector">
          <button v-if="selection" class="ob-link" @click="select()"><ArrowLeft/> 返回整轮对话</button>
          <MessageFlow :related="related" v-if="!selection" :run="run"/>
          <NodeDetail v-else :key="selection.key" :action="selection.action" :request="selection.request" :parent="parent" :tool-result="result" />
        </div>
      </div>
    </section>
    <section v-if="panel==='usage'">
      <div class="ob-facts">
        <span><small>输入</small>{{fmt(run.usage?.prompt_tokens)}}</span>
        <span><small>输出</small>{{fmt(run.usage?.completion_tokens)}}</span>
        <span><small>其中缓存</small>{{fmt(run.usage?.['prompt_tokens_details.cached_tokens'])}}</span>
        <span><small>其中推理</small>{{fmt(run.usage?.['completion_tokens_details.reasoning_tokens'])}}</span>
      </div>
      <div v-for="(r,i) in run.requests" :key="r.id" class="ob-row ob-request">
        <strong>{{i+1}} · {{kinds[r.kind] || r.kind}}</strong><span>输入 {{fmt(r.usage?.prompt_tokens)}}　输出 {{fmt(r.usage?.completion_tokens)}}</span>
      </div>
      <p class="ob-caption">— 表示没有记录，部分请求缺少用量时不计算本次运行总量。</p>
    </section>
    <section v-if="panel==='raw'">
      <p class="ob-caption">记录可能包含交易和对话内容，复制分享前请检查。</p>
      <div class="ob-row">
        <input type="search" v-model="search" placeholder="筛选 JSON 行" aria-label="筛选 JSON 行"/>
        <button class="outline" @click="copy"><Copy :size="14"/> 复制 JSON</button>
      </div>
      <span role="status">{{copied}}</span>
      <pre class="ob-raw">{{lines || '无匹配行'}}</pre>
    </section>
  </div>
</template>

<style scoped>
.ob-detail {overflow-wrap:anywhere}
.ob-attempt {color:var(--muted);gap:8px;flex-wrap:wrap}
.ob-attempt .ob-link {margin:0}
.ob-attempt select {max-width:100%}
.ob-identity {display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:8px 0}
.ob-identity strong {font-size:16px}
.ob-identity span:last-child {color:var(--muted)}
.trace-alert {display:flex;align-items:center;gap:8px;color:var(--danger);padding:10px 12px;border-radius:10px;margin-top:8px;text-align:left;background:color-mix(in srgb,var(--danger) 6%,transparent);width:100%}
.trace-alert svg,.ob-track svg {flex:none}
button.trace-alert:hover {background:color-mix(in srgb,var(--danger) 12%,transparent)}
.ob-detail .ob-tabs {margin:10px 0 14px}
.ob-split {display:grid;grid-template-columns:minmax(0,1fr);gap:16px;align-items:start}
.ob-waterfall {max-height:36vh;overflow:auto}
.ob-inspector {background:var(--surface);padding:20px;border:1px solid var(--border);border-radius:14px;scroll-margin-top:16px}
.ob-inspector .ob-link {margin:0 0 12px;display:flex;align-items:center;gap:5px}
.ob-all {display:flex;gap:8px;align-items:center;flex-wrap:wrap;width:100%;padding:10px;font-weight:600}
.ob-all small {font-weight:400;margin-left:auto}
.ob-all[aria-pressed=true] {background:var(--sidebar)}
@container observatory (min-width:920px) {
  .ob-split {grid-template-columns:minmax(325px,34%) minmax(0,1fr);gap:24px}
  .ob-waterfall {position:sticky;top:16px;max-height:calc(100vh - 32px)}
}
@container observatory (max-width:919px) {
  .ob-track {min-height:30px}
  .ob-all {padding:8px 10px}
  .ob-inspector {padding:14px}
}
@container observatory (max-width:480px) {
  .ob-track .ob-row small:nth-child(2){display:none}
}
.ob-track[aria-pressed=true]{box-shadow:inset 3px 0 var(--accent)}
.ob-track[aria-pressed=true] i{outline:1px solid var(--ink);outline-offset:1px}

.ob-track {display:grid;grid-template-columns:30% auto 20%;width:100%;text-align:left;padding:0 6px;align-items:center;border-radius:7px;min-height:36px;font-size:12px}
.ob-track>span:first-child {display:flex;align-items:center;gap:7px;padding-right:6px;min-width:0}
.ob-track>span:first-child span {overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.ob-track>span:last-child {text-align:right}
button.ob-track>span:nth-child(2) {position:relative;display:grid;align-items:center;height:100%;background:repeating-linear-gradient(90deg,var(--border) 0 1px,transparent 1px 50%);border-right:1px solid var(--border)}
.ob-track>span:nth-child(2)>small:only-child {text-align:center}
.ob-track:hover:is(button),.ob-track[aria-pressed=true] {background:var(--sidebar)}
.ob-track[data-state=failed] {color:var(--danger)}
.ob-track i {position:absolute;height:10px;border-radius:4px;background:#57847e;min-width:2px}
.ob-track i.tool {background:#bb724a}
.ob-track[data-state=failed] i {background:var(--danger)}
.ob-track[data-state=stopped] i {background:var(--muted)}
.ob-request {flex-wrap:wrap;padding:9px 0;border-bottom:1px solid var(--border)}
.ob-raw {font:12px/1.65 Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;background:var(--surface);padding:14px;border:1px solid var(--border);border-radius:8px;max-height:56vh;overflow:auto;user-select:text}
.ob-detail input {min-width:0;flex:1}
.ob-detail .outline {white-space:nowrap}
</style>
