<script setup lang="ts">
import { play } from '../ui/motion'
import { computed, ref, onMounted } from 'vue'
import { ArrowUpRight, ChartNoAxesColumn, Timer, Clock3, Layers } from 'lucide-vue-next'
import { buckets, fmt, group, known, matches, metricLabel, metricValue, ms, pct, percentile, success, valueLabel } from './data'
import type { Entry, Metric, Filter } from './data'

const props = defineProps<{ items:Entry[]; from:number; until:number }>()
const emit = defineEmits<{ inspect:[filter:Filter]; models:[]; metric:[id:Metric] }>()
const plots=ref<HTMLElement>()
onMounted(()=>{
  plots.value?.querySelectorAll('.ob-chart i:not(.missing,.baseline)').forEach(bar=>
    play(bar,[{transform:'scaleY(0)'},{}],360))
})
const chosen = ref<Metric>('count')
const hover = ref<number>()
const metrics = computed(()=>{
  const items=props.items
  const chartIcon = {count:ChartNoAxesColumn, total:Clock3, first:Timer, usage:Layers}
  return (Object.keys(metricLabel) as Metric[]).map(id=>{
    const contributors = items.filter(e=>matches(e,{metric:id}))
    const secondary = id==='count' ? '成功率 '+pct(success(items))
      : id==='first' ? 'P95 '+ms(percentile(items.map(e=>e.first_ms),.95))
      : id==='total' ? '已结束 '+fmt(contributors.length)+' 次'
      : '已记录 '+fmt(contributors.length)+' / '+fmt(items.length)+' 次'
    return {id,label:metricLabel[id],icon:chartIcon[id],value:valueLabel(metricValue(items,id),id),secondary}
  })
})
const chart = computed(()=>buckets(props.items,props.from,props.until,chosen.value))
const max = computed(()=>Math.max(...chart.value.map(b=>b.value??0)))
const models = computed(()=>group(props.items,e=>e.model).slice(0,5))
const inspected = computed(()=>hover.value===undefined ? undefined : chart.value[hover.value])
</script>

<template>
  <div class="ob-metrics">
    <button v-for="m in metrics" :key="m.id" :aria-pressed="chosen===m.id" @click="chosen=m.id; hover=undefined; emit('metric',m.id)">
      <span><component :is="m.icon" :size="15" />{{ m.label }}</span>
      <strong>{{ m.value }}</strong>
      <small>{{ m.secondary }}</small>
    </button>
  </div>
  <div ref="plots" class="ob-plots">
    <section>
      <div class="ob-row">
        <h3>{{ metricLabel[chosen] }}趋势</h3>
        <span v-if="inspected">{{ inspected.rangeLabel }} · <b>{{ inspected.display }}</b></span>
        <button v-else class="ob-link" @click="emit('inspect',{metric:chosen})">查看明细 <ArrowUpRight :size="14"/></button>
      </div>
      <div v-if="chart.some(b=>known(b.value))" class="ob-chart" :key="chosen" @mouseleave="hover=undefined">
        <button v-for="(b,i) in chart" :key="b.from" :aria-label="b.rangeLabel+' '+metricLabel[chosen]+' '+b.display"
          :aria-disabled="!b.count" @mouseenter="hover=i" @focus="hover=i" @blur="hover=undefined"
          @click="b.count && emit('inspect',{metric:chosen,from:b.from,until:b.until,rangeLabel:b.rangeLabel})">
          <i :style="{height:100*(b.value??0)/(max||1)+'%'}" :class="{baseline:!b.value,missing:!known(b.value)}"></i>
          <small v-if="!i || i===chart.length-1 || (chart.length>8 && i===Math.floor(chart.length/2))">{{ b.label }}</small>
        </button>
      </div>
      <p v-else class="ob-nodata">所选时段没有记录这项指标</p>
    </section>
    <section>
      <div class="ob-row">
        <h3>模型分布</h3>
        <button class="ob-link" @click="emit('models')">全部模型 <ArrowUpRight :size="14"/></button>
      </div>
      <button v-for="[name,runs] in models" :key="name" class="ob-model" @click="emit('inspect',{model:name})">
        <span :title="name">{{name}}</span><span>{{ fmt(runs.length) }} 次</span>
        <i><i :style="{width:pct(runs.length/items.length)}"></i></i>
      </button>
    </section>
  </div>
</template>

<style scoped>
.ob-metrics {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.ob-metrics button {display:grid;align-content:space-between;text-align:left;background:var(--surface);border:1px solid var(--border);border-radius:14px;padding:15px 18px;gap:6px;position:relative}
.ob-metrics button:is(:hover,[aria-pressed=true]) {border-color:color-mix(in srgb,var(--accent) 45%,var(--border));background:color-mix(in srgb,var(--accent) 4%,var(--surface))}
.ob-metrics button[aria-pressed=true] span {color:var(--accent)}
.ob-metrics button[aria-pressed=true]::after {content:"";position:absolute;top:-1px;left:16px;right:16px;height:2px;background:var(--accent);animation:ob-select .2s var(--ease)}
.ob-metrics button:hover {transform:translateY(-2px)}
.ob-metrics button:active {transform:translateY(0)}
.ob-metrics span {display:flex;align-items:center;color:var(--muted);gap:7px}
.ob-metrics strong {font-size:clamp(20px,2vw,29px);letter-spacing:-.03em;font-weight:600;overflow-wrap:anywhere}
.ob-plots {display:grid;grid-template-columns:minmax(0,1.8fr) minmax(0,1fr);margin:18px 0 28px;background:var(--surface);padding:16px 20px 24px;border:1px solid var(--border);border-radius:14px}
.ob-plots section:first-child {padding-right:26px;border-right:1px solid var(--border)}
.ob-plots section:last-child {padding-left:26px}
.ob-plots .ob-row {min-height:32px;margin-bottom:12px}
.ob-plots .ob-row span {color:var(--muted);font-size:12px}
.ob-chart {height:166px;display:flex;margin-bottom:22px;border-bottom:1px solid var(--border);background:repeating-linear-gradient(to top,transparent 0 calc(25% - 1px),color-mix(in srgb,var(--border) 60%,transparent) calc(25% - 1px) 25%)}
.ob-chart button {flex:1;min-width:0;padding:0;display:grid;align-items:end;justify-items:center;position:relative}
.ob-chart button[aria-disabled=true] {cursor:default}
.ob-chart button:hover {background:var(--sidebar)}
.ob-chart i {width:75%;max-width:36px;border-radius:4px 4px 0 0;background:#548079;transform-origin:bottom;transition:background .12s}
.ob-chart button:is(:hover,:focus-visible) i {background:var(--accent)}
.ob-chart i.baseline {height:2px!important}
.ob-chart i.missing {background:var(--border)!important}
.ob-chart small {position:absolute;top:calc(100% + 5px);white-space:nowrap;pointer-events:none}
.ob-chart button:first-child small {left:0}
.ob-chart button:last-child small {right:0}
.ob-model {display:grid;grid-template-columns:1fr auto;width:100%;gap:5px 8px;padding:4px 0;text-align:left;align-items:center}
.ob-model:hover {color:var(--accent)}
.ob-model span:first-child {overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.ob-model span:nth-child(2) {color:var(--muted);font-size:12px}
.ob-model i {grid-column:1/-1;background:var(--sidebar);height:6px;border-radius:6px;display:block}
.ob-model i i {background:#548079;transform-origin:left}
.ob-model:hover i i {background:var(--success)}

@container observatory (max-width:750px) {
  .ob-metrics {grid-template-columns:repeat(2,minmax(0,1fr))}
  .ob-metrics button {padding:12px}
  .ob-plots {grid-template-columns:minmax(0,1fr);gap:20px;padding:12px}
  .ob-plots section:first-child,.ob-plots section:last-child {padding:0;border:0}
}
</style>
