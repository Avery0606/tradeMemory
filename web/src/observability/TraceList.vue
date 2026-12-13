<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ChevronRight, X } from 'lucide-vue-next'
import type { Entry, Filter, Metric } from './data'
import { effortLabel, fmt, matches, metricLabel, ms, stamp, statusLabel } from './data'

const props = defineProps<{ items:Entry[]; recent:boolean; metric?:Metric }>()
const filter = defineModel<Filter>('filter',{required:true})
const query = defineModel<string>('query',{required:true})
const emit = defineEmits<{ open:[item:Entry]; all:[] }>()
const limit = ref(40)
const models = computed(()=>Array.from(new Set(props.items.map(e=>e.model))))
const tools = computed(()=>Array.from(new Set(props.items.flatMap(e=>e.actions.map(a=>a.name)))))
const rows = computed(()=>{
  if(props.recent) return props.items.slice(0,5)
  const q = query.value.trim().toLowerCase()
  return props.items.filter(e=>matches(e,filter.value) &&
    (!q || [e.title,e.model,e.attempt,e.error,e.profile,...e.actions.map(a=>a.name)].join(' ').toLowerCase().includes(q)))
})
watch(rows,()=>limit.value=40)
function reset() {
  filter.value={}
  query.value=''
}
</script>

<template>
  <div v-if="recent" class="ob-row">
    <h3>最近运行</h3>
    <button class="ob-link" @click="emit('all')">全部调用链 <ChevronRight :size="14"/></button>
  </div>
  <div class="ob-filters" v-else>
    <input type="search" v-model="query" placeholder="搜索会话、模型、工具或错误" aria-label="搜索调用链"/>
    <select aria-label="运行状态" v-model="filter.status">
      <option :value="undefined">全部状态</option>
      <option v-for="(label,status) in statusLabel" :key="status" :value="status">{{label}}</option>
    </select>
    <select aria-label="筛选模型" v-model="filter.model" @change="filter.effort=undefined">
      <option :value="undefined">全部模型</option>
      <option v-for="name in models" :key="name" :value="name">{{name}}</option>
    </select>
    <select aria-label="筛选工具" v-model="filter.tool">
      <option :value="undefined">全部工具</option>
      <option v-for="name in tools" :key="name" :value="name">{{name}}</option>
    </select>
    <button class="ob-link" v-if="query || Object.values(filter).some(Boolean)" @click="reset">清除筛选</button>
    <div class="ob-row">
      <span>{{ fmt(rows.length) }} 次运行</span>
      <button v-if="filter.rangeLabel" class="ob-link" @click="filter.from=filter.until=filter.rangeLabel=undefined">{{filter.rangeLabel}} <X :size="12"/></button>
      <button v-if="filter.metric && filter.metric!=='count'" class="ob-link" @click="filter.metric=undefined">{{metricLabel[filter.metric]}} <X :size="12"/></button>
      <button v-if="filter.error" class="ob-link" @click="filter.error=undefined">{{filter.error}} <X :size="12"/></button>
      <button v-if="filter.effort" class="ob-link" @click="filter.effort=undefined">思考 · {{effortLabel[filter.effort] || filter.effort}} <X :size="12"/></button>
    </div>
  </div>
  <p v-if="!rows.length" class="ob-nodata">没有符合筛选条件的运行</p>
  <div v-else class="ob-list">
    <div class="ob-entry">
      <span>会话</span><span>状态</span><span>模型</span><span>耗时</span><span>Token</span><span>开始时间</span>
    </div>
    <button v-for="e in rows.slice(0,limit)" :key="e.attempt" :class="{contributor:recent&&metric&&matches(e,{metric})}" class="ob-entry" @click="emit('open',e)">
      <span class="ob-case"><strong :title="e.title">{{e.title}}</strong>
        <small>{{e.request_count ?? '—'}} 次请求 · {{e.actions.length}} 次工具调用</small>
      </span><span :data-state="e.status" class="ob-status">{{statusLabel[e.status] || e.status}}</span>
      <span :title="e.model">{{e.model}}</span><span>{{ms(e.total_ms)}}</span><span>{{fmt(e.usage?.total_tokens)}}</span>
      <span>{{stamp(e.created)}}</span>
    </button>
    <button v-if="limit<rows.length" class="outline" @click="limit+=40">加载更多</button>
  </div>
</template>

<style scoped>
.ob-filters {display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.ob-filters .ob-row {width:100%;justify-content:start;flex-wrap:wrap;color:var(--muted);gap:10px}
.ob-filters input {flex:1 1 235px}
.ob-filters select {max-width:min(100%,180px)}
.ob-list {margin:8px 0 16px;border:1px solid var(--border);border-radius:14px;overflow:hidden;background:var(--surface)}
.ob-case {display:grid;gap:2px}
.ob-case strong {font-weight:500;overflow:hidden;text-overflow:ellipsis}
.ob-case small {overflow:hidden;text-overflow:ellipsis}
.ob-entry:first-child {background:var(--sidebar)}
button.ob-entry.contributor{box-shadow:inset 3px 0 var(--accent);background:var(--tint)}
button.ob-entry:hover .ob-case strong {color:var(--accent)}
button.ob-entry:hover {box-shadow:inset 3px 0 var(--accent)}
.ob-entry {display:grid;grid-template-columns: minmax(0,2fr) 68px minmax(80px,1fr) 88px 78px 125px;width:100%;text-align:left;gap:10px;align-items:center;padding:12px 14px;border-top:1px solid var(--border);border-radius:0}
.ob-entry span {overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.ob-entry:first-child {color:var(--muted);font-size:12px;border:0}
.ob-entry span:nth-child(n+4) {text-align:right}
.ob-entry span:last-child {color:var(--muted)}
.ob-entry:active:not(:disabled) {transform:none}
.ob-list .outline {margin:14px auto;display:flex}
@container observatory (max-width:770px) {
  .ob-entry:first-child {display:none}
  .ob-entry {grid-template-columns:minmax(0,1fr) auto;gap:5px 10px}
  .ob-entry span:nth-child(3),.ob-entry span:nth-child(4),.ob-entry span:last-child {font-size:12px;color:var(--muted)}
  .ob-entry span:nth-child(5) {display:none}
  .ob-entry span:nth-child(6) {grid-column:1/-1;text-align:left}
  .ob-entry span:nth-child(2) {justify-self:end}
}
</style>
