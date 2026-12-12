<script setup lang="ts">
import { nextTick, onUnmounted, ref } from 'vue'
const props = defineProps<{ label:string; above?:boolean; alignLeft?:boolean }>()
const panel = ref<HTMLElement>()
const shown = ref(false)
let trigger: HTMLElement | null = null
function place(){
  const el=panel.value
  if(!el || !trigger) return
  const box=trigger.getBoundingClientRect()
  const x = props.alignLeft ? box.left : box.right - el.offsetWidth
  const y = props.above || box.bottom + el.offsetHeight + 10 > innerHeight ? box.top - el.offsetHeight - 6 : box.bottom + 6
  el.style.left=Math.max(8,Math.min(innerWidth-el.offsetWidth-8,x))+'px'
  el.style.top=Math.max(8,Math.min(innerHeight-el.offsetHeight-8,y))+'px'
}
function stop(){
  shown.value=false
  window.removeEventListener('resize',place)
  document.removeEventListener('scroll',place,true)
}
function close(){
  panel.value?.hidePopover()
  stop()
  trigger?.focus({preventScroll:true})
}
function toggle(event:MouseEvent){
  if(shown.value) return close()
  trigger=event.currentTarget as HTMLElement
  const el=panel.value!
  el.showPopover()
  shown.value=true
  window.addEventListener('resize',place)
  document.addEventListener('scroll',place,true)
  nextTick(()=>{
    place()
    el.querySelector<HTMLElement>('input,button:not(:disabled)')?.focus({preventScroll:true})
  })
}
function keys(e:KeyboardEvent){
  if(e.key==='Escape'){ e.stopPropagation(); e.preventDefault(); close(); return }
  if(!['ArrowDown','ArrowUp','Tab'].includes(e.key)) return
  const list=Array.from(panel.value!.querySelectorAll<HTMLElement>('input,button:not(:disabled)'))
  if(!list.length) return
  e.preventDefault()
  const step = e.key==='ArrowUp'||e.shiftKey ? -1 : 1
  list[(list.indexOf(document.activeElement as HTMLElement)+step+list.length)%list.length].focus()
}
onUnmounted(stop)
</script>
<template>
  <slot name="trigger" :toggle="toggle" :shown="shown"/>
  <div ref="panel" class="popup" popover="auto" role="group" :aria-label="label" @keydown="keys"
    @toggle="!panel?.matches(':popover-open') && stop()">
    <slot :close="close" :place="place"/>
  </div>
</template>
