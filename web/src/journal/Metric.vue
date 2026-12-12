<script setup lang="ts">
import {ref,watch,onUnmounted} from 'vue'
import {money,number} from './trades'
const props=defineProps<{value:number|null;format?:'money'|'percent'|'count'}>()
const shown=ref<number|null>(null)
let frame=0
watch(()=>props.value,to=>{
  cancelAnimationFrame(frame)
  if(to==null||document.documentElement.dataset.motion==='reduce'||matchMedia('(prefers-reduced-motion: reduce)').matches){shown.value=to;return}
  const from=shown.value??0,start=performance.now()
  function tick(now:number){
    const t=Math.max(0,Math.min(1,(now-start)/480))
    shown.value=t===1?to:from+(to!-from)*(1-(1-t)**3)
    if(t<1)frame=requestAnimationFrame(tick)
  }
  frame=requestAnimationFrame(tick)
},{immediate:true})
onUnmounted(()=>cancelAnimationFrame(frame))
</script>
<template><strong>{{format==='money'?money(shown):number(shown,format==='count'?0:2)}}{{format==='percent'&&shown!=null?'%':''}}</strong></template>
