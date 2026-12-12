<script setup lang="ts">
import {computed,ref} from 'vue'
import {grouped,money,tone,type Trade} from './trades'
const props=defineProps<{rows:Trade[];unit:string}>()
defineEmits<{filter:[symbol:string]}>()
const cursor=ref<number>()
const symbols=computed(()=>grouped(props.rows,'symbol').sort((a,b)=>(b.net??-Infinity)-(a.net??-Infinity)))
const points=computed(()=>{
  let sum=0
  const days=grouped(props.rows,'day').reverse().filter(d=>d.net!=null).map(d=>({day:d.key,value:sum+=d.net!}))
  const values=days.map(d=>d.value)
  const min=Math.min(0,...values),max=Math.max(0,...values)
  return [{day:'期初',value:0},...days].map((d,i)=>({...d,x:1000*i/(days.length||1),y:190-178*(d.value-min)/(max-min||1)}))
})
const line=computed(()=>points.value.map(p=>p.x+','+p.y).join(' '))
const point=computed(()=>points.value[cursor.value??-1]??points.value.at(-1)!)
function move(e:PointerEvent){
  const box=(e.currentTarget as HTMLElement).getBoundingClientRect()
  cursor.value=Math.round((e.clientX-box.left)/box.width*(points.value.length-1))
}
</script>
<template>
  <section class="performance">
    <div class="row"><h3>累计净盈亏</h3><span v-if="points.length>1">{{point.day}}　<b :class="tone(point.value)">{{money(point.value)}} {{unit}}</b></span></div>
    <div v-if="points.length>1" class="plot" :class="tone(points.at(-1)?.value)" @pointermove="move" @pointerleave="cursor=undefined">
      <svg viewBox="0 0 1000 200" preserveAspectRatio="none" role="img" aria-label="按交易日期累计的已知盈亏">
        <defs><linearGradient id="trade-fill" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".18"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
        <polygon :points="'0,200 '+line+' 1000,200'" fill="url(#trade-fill)"/>
        <path :d="'M0 '+points[0].y+'h1000'" stroke="var(--muted)" stroke-dasharray="4 5"/>
        <polyline :key="line" :points="line" stroke="currentColor" stroke-width="2.5" vector-effect="non-scaling-stroke" fill="none" pathLength="1"/>
      </svg>
      <i :style="{left:point.x/10+'%',top:point.y/2+'%'}"/>
    </div>
    <p v-else>尚无已记录的盈亏</p>
    <div v-if="points.length>1" class="row"><small>{{points[1].day}}</small><small>{{points.at(-1)?.day}}</small></div>
    <h3>按交易品种</h3>
    <button class="row" v-for="s in symbols" :key="s.key" @click="$emit('filter',s.key)">
      <b>{{s.key}}</b><small>{{s.total}} 笔</small><strong :class="tone(s.net)">{{money(s.net)}}</strong>
    </button>
  </section>
</template>
<style scoped>
.gain{color:var(--success)}
.loss{color:var(--danger)}
.performance{padding:20px;background:var(--surface);border:1px solid var(--border);border-radius:16px}
.plot{height:200px;position:relative;margin:16px 6px;cursor:crosshair}
svg{width:100%;height:100%}
polyline{stroke-dasharray:1;animation:draw .65s var(--ease)}
@keyframes draw{from{stroke-dashoffset:1}}
i{position:absolute;background:currentColor;border-radius:50%;width:10px;height:10px;translate:-50% -50%;box-shadow:0 0 0 5px color-mix(in srgb,currentColor 12%,transparent)}
.row{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
h3:not(:first-child){margin:26px 0 12px}
button{width:100%;border-top:1px solid var(--border);padding:12px;text-align:left;overflow-wrap:anywhere}
button small{margin-right:auto}
</style>
