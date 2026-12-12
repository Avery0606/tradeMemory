<script setup lang="ts">
import { computed } from 'vue'
import { operations, parse } from './flow'

const props=defineProps<{value:unknown; depth?:number}>()
const labels:Record<string,string>={
  operation:'操作',symbol:'交易品种',unit:'币种',side:'方向',entry:'入场价',exit:'出场价',pnl:'盈亏',
  day:'日期',start:'开始日期',end:'结束日期',keyword:'关键词',offset:'偏移量',note:'备注',tags:'标签',
  path:'路径',trade_id:'记录 ID',revision:'版本',status:'状态',result:'结果',total:'合计',items:'记录',
}
const data=computed(()=>props.depth ? props.value : parse(props.value))
const fields=computed(()=>data.value && typeof data.value==='object' ? Object.entries(data.value) : null)
</script>
<template>
  <dl v-if="fields?.length && (depth??0)<4" class="ob-fields">
    <div v-for="[key,item] in fields" :key="key">
      <dt :title="key">{{Array.isArray(data) ? Number(key)+1 : labels[key] || key}}</dt>
      <dd>
        <details v-if="item && typeof item==='object'">
          <summary>{{Object.keys(item).length}} 项</summary>
          <TraceFields :value="item" :depth="(depth??0)+1"/>
        </details>
        <template v-else>{{ key==='operation' ? operations[String(item)] || item : item ?? '—' }}</template>
      </dd>
    </div>
  </dl>
  <pre v-else>{{fields ? JSON.stringify(data,null,2) : data ?? '—'}}</pre>
</template>
<style scoped>
.ob-fields {margin:0;display:grid;gap:6px;container-type:inline-size}
.ob-fields>div {display:grid;grid-template-columns:min(27%,104px) minmax(0,1fr);gap:10px}
dt {color:var(--muted)}
dd {margin:0;white-space:pre-wrap}
pre {white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}
summary {color:var(--accent)}
details[open] summary {margin-bottom:6px}
@container(max-width:250px){.ob-fields>div {grid-template-columns:1fr;gap:1px}}
</style>
