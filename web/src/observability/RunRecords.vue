<script setup lang="ts">
import { api, desktop } from '../bridge'
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { Activity, ArrowLeft, ChartColumn, CircleAlert, Cpu, Expand, RefreshCw, Wrench, X } from 'lucide-vue-next'
import IconButton from '../ui/IconButton.vue'
import Overview from './Overview.vue'
import TraceList from './TraceList.vue'
import TraceDetail from './TraceDetail.vue'
import Breakdown from './Breakdown.vue'
import { day } from './data'
import type { Entry, Filter, Run, Section, Metric } from './data'
import './platform.css'

const props = defineProps<{sessions:{id:string;title:string}[]; active:boolean}>()
const emit = defineEmits<{navigate:[]; locate:[session:string,turn:string]}>()
const sections:Record<Section,string> = {overview:'总览',traces:'调用链',models:'模型',tools:'工具',errors:'异常'}
const sectionIcons = {overview:ChartColumn,traces:Activity,models:Cpu,tools:Wrench,errors:CircleAlert}
const section = ref<Section>('overview')
const metric = ref<Metric>()
const filter = ref<Filter>({})
watch(section,()=>metric.value=undefined)
const query = ref('')
const today = ref(day(Date.now()))
const period = ref('7')
const start = ref(today.value), end = ref(today.value)
const from = computed(()=>{
  if(period.value==='all') return NaN
  if(period.value==='custom') return Date.parse(start.value+'T00:00')
  const d=new Date(today.value+'T00:00')
  d.setDate(d.getDate()-Number(period.value)+1)
  return d.getTime()
})
const until = computed(()=>{
  const d=new Date((period.value==='custom'?end.value:today.value)+'T00:00')
  d.setDate(d.getDate()+1)
  return d.getTime()
})
const invalid = computed(()=>period.value==='custom' && !(from.value<until.value))
const entries = ref<Entry[]>([])
const items = computed(()=>entries.value.filter(e=>{
  const t=Date.parse(e.created)
  return (period.value==='all' || t>=from.value) && t<until.value
}))
const loading = ref(false)
const warning = ref('')
const dialog = ref<HTMLDialogElement>()
const page = ref<HTMLElement>()
const full = ref(false)
const runs = ref<Run[]>([])
const selected = ref('')
const session = ref('')
const turn = ref('')
const current = computed(()=>runs.value.find(r=>r.attempt===selected.value) ?? runs.value[0])
const title = computed(()=>props.sessions.find(s=>s.id===session.value)?.title || current.value?.model || '调用详情')
const notice = ref('')
const pending = ref(false)
let lastPosition=0, indexVersion=0, detailVersion=0
let liveTimer: ReturnType<typeof setTimeout> | undefined
let timer: ReturnType<typeof setTimeout> | undefined

function inspect(f:Filter={}) {
  filter.value=f
  query.value=''
  section.value='traces'
}
watch([period,start,end],()=>{filter.value={};query.value=''})
async function refresh() {
  const request = ++indexVersion
  const bridge = desktop()
  clearTimeout(timer)
  today.value=day(Date.now())
  warning.value=''
  loading.value=true
  try {
    if(!bridge?.run_index) {
      entries.value=[]
      warning.value='请连接 TradeMemory 桌面应用查看运行数据'
      return
    }
    const rows = await bridge.run_index()
    if(request!==indexVersion) return
    entries.value=rows
    if(rows.some(r=>r.status==='running') && props.active) timer=setTimeout(refresh,4000)
  } catch {
    if(request===indexVersion) warning.value='运行数据读取失败，请重试'
  } finally {
    if(request===indexVersion) loading.value=false
  }
}
watch(()=>props.active,active=>{
  if(active) void refresh()
  else {
    clearTimeout(timer)
    indexVersion++
    full.value=false
    resetDetail()
    entries.value=[]
  }
},{immediate:true})
onUnmounted(()=>{clearTimeout(liveTimer);clearTimeout(timer);indexVersion++;detailVersion++})

function resetDetail() {
  clearTimeout(liveTimer)
  detailVersion++
  runs.value=[]
  selected.value=''
  notice.value=''
  pending.value=false
}
async function load(id:string,target:string,attempt='',live=false) {
  if(!live) resetDetail()
  const request=detailVersion
  session.value=id
  turn.value=target
  pending.value=!live
  try {
    const data=await api().run_records(id,target)
    if(request!==detailVersion) return
    runs.value=data
    if(!live) selected.value=attempt
    if(data.some(r=>r.status==='running')) liveTimer=setTimeout(()=>void load(id,target,'',true),2000)
    if(!data.length) notice.value='此轮尚未记录请求详情'
  } catch {
    if(request===detailVersion) notice.value='读取调用链失败，请刷新重试'
  } finally {
    if(request===detailVersion) pending.value=false
  }
}
function open(id:string,target:string,attempt='') {
  dialog.value?.showModal()
  if(dialog.value) dialog.value.scrollTop=0
  void load(id,target,attempt)
}
function expand() {
  if(!props.active) {
    section.value='traces'
    filter.value={}
    query.value=''
    emit('navigate')
  }
  dialog.value?.close()
  full.value=true
}
function showEntry(e:Entry) {
  lastPosition=page.value?.scrollTop||0
  full.value=true
  if(page.value) page.value.scrollTop=0
  void load(e.session,e.turn,e.attempt)
}
async function back() {
  full.value=false
  resetDetail()
  await nextTick()
  if(page.value) page.value.scrollTop=lastPosition
}
function locate() {
  dialog.value?.close()
  full.value=false
  emit('locate',session.value,turn.value)
}
function reloadDetail() {
  void load(session.value,turn.value,current.value?.attempt)
}
defineExpose({open,refresh})
</script>
<template>
  <main v-show="active" class="ob ob-page" ref="page" aria-label="可观测平台">
    <div class="ob-body">
      <header class="ob-row ob-head">
        <div class="ob-row">
          <slot name="navigation"/>
          <IconButton v-if="full" label="返回列表" @click="back"><ArrowLeft/></IconButton>
          <h1 :title="full ? title : ''">{{full ? title : '可观测平台'}}</h1>
        </div>
        <div class="ob-row">
          <select v-if="!full" aria-label="时间范围" v-model="period">
            <option value="1">今天</option><option value="7">最近 7 天</option><option value="30">最近 30 天</option>
            <option value="all">全部时间</option><option value="custom">自定义</option>
          </select>
          <IconButton :label="full?'刷新调用详情':'刷新运行记录'" :disabled="full?pending:loading" @click="full?reloadDetail():refresh()"><RefreshCw :class="{spinner:full?pending:loading}"/></IconButton>
        </div>
      </header>
      <template v-if="full">
        <p v-if="pending || notice" class="ob-nodata" role="status">{{notice || '正在读取调用链…'}}</p>
        <TraceDetail v-else-if="current" :key="current.attempt" :run="current" :attempts="runs" @change="selected=$event" @locate="locate"/>
      </template>
      <template v-else>
        <div v-if="period==='custom'" class="ob-dates">
          <label>从 <input type="date" v-model="start" :max="end"/></label>
          <label>至 <input type="date" v-model="end" :min="start" :max="today"/></label>
        </div>
        <div class="ob-tabs">
          <button v-for="(label,id) in sections" :key="id" :aria-pressed="section===id" @click="section=id"><component :is="sectionIcons[id]"/>{{label}}</button>
        </div>
        <div class="ob-empty" v-if="warning || invalid || !items.length">
          <Activity :size="30"/>
          <h3 role="status">{{warning || (invalid?'请选择有效的日期范围':loading?'正在读取运行数据…':entries.length?'这段时间没有运行':'还没有运行记录')}}</h3>
          <button v-if="warning" class="outline" @click="refresh">重新连接</button>
          <button v-else-if="entries.length" class="outline" @click="period='all'">查看全部时间</button>
          <p v-else-if="!loading">完成一次对话后，模型请求和工具调用会出现在这里。</p>
        </div>
        <div v-else :key="section" class="ob-section">
          <Overview @metric="metric=$event" v-if="section==='overview'" :items="items" :from="from" :until="until" @inspect="inspect" @models="section='models'"/>
          <TraceList :metric="metric" v-if="section==='overview'||section==='traces'" :items="items" :recent="section==='overview'" v-model:filter="filter" v-model:query="query" @open="showEntry" @all="inspect()"/>
          <Breakdown v-else :items="items" :kind="section" @inspect="inspect"/>
          <p class="ob-caption">每次重试单独计数。成功率仅统计成功和失败，— 表示暂无数据。</p>
        </div>
      </template>
    </div>
  </main>

  <dialog ref="dialog" class="ob logs" aria-label="调用详情" @close="!full && resetDetail()" @keydown.esc.stop>
    <header class="ob-row ob-head">
      <h2>调用详情</h2>
      <div class="ob-row">
        <IconButton label="刷新详情" :disabled="pending" @click="reloadDetail"><RefreshCw/></IconButton>
        <IconButton label="在可观测平台打开" @click="expand"><Expand/></IconButton>
        <IconButton label="关闭调用详情" @click="dialog?.close()"><X/></IconButton>
      </div>
    </header>
    <p v-if="pending || notice" role="status" class="ob-nodata">{{notice || '正在读取调用链…'}}</p>
    <TraceDetail v-else-if="current && !full" :key="current.attempt" :run="current" :attempts="runs" @change="selected=$event" @locate="locate"/>
  </dialog>
</template>
