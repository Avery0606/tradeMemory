<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { RotateCcw, Rotate3D } from 'lucide-vue-next'
import type { Scene } from './scene.js'

// World-space points on the frontal view. One set drives leaders, hover and touch.
const regions = [
  { id:'input', name:'感知输入', point:[-1.28,1.31] },
  { id:'model', name:'模型与思考', point:[.92,1.48] },
  { id:'output', name:'语言表达', point:[-1.55,.03] },
  { id:'memory', name:'长期记忆', point:[1.44,.06] },
  { id:'skills', name:'技能', point:[-.54,-1.02] },
  { id:'tools', name:'工具与 MCP', point:[.32,-1.54] },
] as const
type Region = typeof regions[number]
type Key = Region['id']
const props = defineProps<{selected:Key|null; summaries:Record<string,string>}>()
const emit = defineEmits<{select:[id:Key]}>()
const canvas = ref<HTMLCanvasElement>()
const hover = ref<Key>()
const active = computed(() => regions.find(region => region.id === (props.selected ?? hover.value)))
const views = Object.values(import.meta.glob('./views/*.webp',{ eager:true, import:'default' }) as Record<string,string>)
const live = ref(false)
const yaw = ref(0)
const pitch = ref(0)
const view = computed(() => (Math.round(yaw.value * views.length / (2*Math.PI)) % views.length + views.length) % views.length)
const turned = computed(() => Math.abs(Math.sin(yaw.value/2)) > .10 || Math.abs(pitch.value) > .14)
const origin = computed(() => {
  const [x,y] = active.value?.point ?? [0,0]
  return (50+x*100/6.5)+'% '+(50-y*100/6.5)+'%'
})
function leader(region:Region,index:number) {
  const [x,y] = region.point
  const row = 19 + 31*Math.floor(index/2)
  return 'M'+(index%2 ? 80 : 20)+' '+row+' H'+(index%2 ? 73 : 27)+' L'+(50+x*50/6.5)+' '+(50-y*100/6.5)
}
function focusRegion(e:FocusEvent,id:Key) {
  if(e.target instanceof HTMLElement && e.target.matches(':focus-visible'))hover.value=id
}
function select(region:Region) {
  hover.value=undefined
  front()
  emit('select',region.id)
}
watch(() => props.selected,()=>{
  hover.value=undefined
  front()
},{flush:'post'})

let scene:Scene|null=null
let observer:ResizeObserver
let frame=0, pulse=0, last=0, until=0
let resetFrame=0
let disposed=false
const reduce = matchMedia('(prefers-reduced-motion: reduce)')
const motion = () => !reduce.matches && document.documentElement.dataset.motion !== 'reduce'
function fallback() {
  cancelAnimationFrame(frame)
  frame=0
  live.value=false
  scene?.dispose()
  scene=null
}
function draw(ms:number) {
  frame=0
  const size=canvas.value?.clientWidth
  if(!scene || !size || disposed) return
  const animate=motion() && ms<until
  if(animate) pulse+=Math.min(.066,Math.max(0,ms-last)*.001)
  last=ms
  try {
    live.value=scene.draw(Math.min(1400,Math.round(size*Math.max(1.3,devicePixelRatio))),
      yaw.value,pitch.value,pulse,turned.value ? undefined : active.value?.point)
    if(!live.value) fallback()
    else if(animate) frame=requestAnimationFrame(draw)
  } catch { fallback() }
}
function invalidate(duration=0) {
  if(!scene || disposed)return
  until=Math.max(until,performance.now()+duration)
  if(!frame)frame=requestAnimationFrame(draw)
}
watch(active,()=>invalidate(520))
onMounted(async()=>{
  observer=new ResizeObserver(()=>invalidate())
  observer.observe(canvas.value!)
  try {
    const {createScene}=await import('./scene.js')
    if(!disposed && canvas.value) {
      scene=createScene(canvas.value)
      invalidate(800)
    }
  } catch { fallback() }
})
onBeforeUnmount(()=>{
  disposed=true
  cancelAnimationFrame(resetFrame)
  observer.disconnect()
  fallback()
})

const drag=ref<{id:number;x:number;y:number;yaw:number;pitch:number}>()
function front() {
  cancelAnimationFrame(resetFrame)
  const start=performance.now(), angle=Math.atan2(Math.sin(yaw.value),Math.cos(yaw.value)), tilt=pitch.value
  const reset=(now:number)=>{
    const remaining=Math.max(0,1-(now-start)/240)**3
    yaw.value=angle*remaining
    pitch.value=tilt*remaining
    invalidate()
    if(remaining>0)resetFrame=requestAnimationFrame(reset)
  }
  if(motion() && turned.value && !props.selected)resetFrame=requestAnimationFrame(reset)
  else yaw.value=pitch.value=0
  invalidate(360)
}
function nearest(e:PointerEvent) {
  const r=(e.currentTarget as HTMLElement).getBoundingClientRect()
  const x=(e.clientX-r.left-r.width/2)*6.5/r.width
  const y=(r.top+r.height/2-e.clientY)*6.5/r.height
  let best=.96, hit:Region|undefined
  for(const region of regions) {
    const d=Math.hypot(region.point[0]-x,region.point[1]-y)
    if(d<best){best=d;hit=region}
  }
  return hit
}
function begin(e:PointerEvent) {
  if(props.selected || !e.isPrimary || e.button!==0) return
  cancelAnimationFrame(resetFrame)
  const model=e.currentTarget as HTMLElement
  model.setPointerCapture(e.pointerId)
  drag.value={id:e.pointerId,x:e.clientX,y:e.clientY,yaw:yaw.value,pitch:pitch.value}
}
function move(e:PointerEvent) {
  if(props.selected)return
  const start=drag.value
  if(!start) {
    hover.value=turned.value ? undefined : nearest(e)?.id
    return
  }
  if(e.pointerId!==start.id)return
  hover.value=undefined
  yaw.value=start.yaw+(e.clientX-start.x)*.012
  if(live.value) pitch.value=Math.max(-.84,Math.min(.84,start.pitch+(e.clientY-start.y)*.007))
  invalidate(160)
}
function end(e:PointerEvent) {
  const start=drag.value
  if(!start || e.pointerId!==start.id)return
  drag.value=undefined
  if(Math.hypot(e.clientX-start.x,e.clientY-start.y)>6)return
  if(turned.value) return front()
  const hit=nearest(e)
  if(hit)select(hit)
}
</script>

<template>
  <div class="cortex" :class="{inspecting:selected,turned}">
    <div class="map">
      <div class="model" :class="{target:active,dragging:drag}" aria-hidden="true"
        @pointerdown="begin" @pointermove="move" @pointerup="end"
        @pointercancel="drag=undefined" @pointerleave="hover=undefined">
        <div class="lens" :style="{transformOrigin:origin}">
          <img v-if="!live" draggable="false" :src="views[view]" alt="">
          <canvas ref="canvas" :style="{visibility: live?'visible':'hidden'}" @webglcontextlost="fallback"/>
          <template v-if="!turned">
            <span v-for="r in regions" :key="r.id" class="pin" :class="{lit:active===r}"
              :style="{left:50+r.point[0]*100/6.5+'%',top:50-r.point[1]*100/6.5+'%'}"/>
          </template>
        </div>
      </div>
      <template v-if="!selected">
        <svg v-if="!turned" class="leaders" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <path v-for="(r,i) in regions" :key="r.id" :class="{lit:active===r}" :d="leader(r,i)"/>
        </svg>
        <div class="choices" aria-label="Agent 配置区域" role="group">
          <button v-for="(r,i) in regions" :key="r.id"
            :data-region="r.id" :class="{lit:active===r,right:i%2}" :style="{'--row':19+31*Math.floor(i/2)+'%'}"
            :title="summaries[r.id]" @pointerenter="hover=r.id" @pointerleave="hover=undefined"
            @focus="focusRegion($event,r.id)" @blur="hover=undefined" @click="select(r)">
            <strong>{{r.name}}</strong>
            <small v-if="summaries[r.id]">{{summaries[r.id]}}</small>
          </button>
        </div>
      </template>
    </div>
    <div v-if="!selected" class="controls">
      <span><Rotate3D/>拖动旋转，点击脑区配置</span>
      <button v-if="turned" @click="front"><RotateCcw/>回到正面</button>
    </div>
  </div>
</template>

<style scoped>
.cortex{container-type:size;width:100%;height:100%;position:relative;overflow:hidden;isolation:isolate}
.map{position:absolute;width:min(96cqw,180cqh,1180px);aspect-ratio:2;left:50%;top:47%;translate:-50% -50%}
.model{position:absolute;left:25%;width:50%;aspect-ratio:1;cursor:grab;user-select:none;touch-action:none}
.target{cursor:pointer}.dragging{cursor:grabbing}
.model::before,.model::after{content:'';position:absolute;pointer-events:none}
.model::before{inset:-14%;background:radial-gradient(ellipse,#f6e5cd 5%,#f1e7d9a1 36%,transparent 67%)}
.model::after{height:13%;width:116%;left:-8%;bottom:4%;z-index:-1;background:radial-gradient(ellipse,#5d38174f,transparent 58%)}
.lens{width:100%;height:100%;transition:transform .26s var(--ease);pointer-events:none}
.lens img,.lens canvas{position:absolute;inset:0;width:100%;height:100%;mask-image:radial-gradient(ellipse,#000 65%,transparent 74%)}
.leaders{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
.leaders path{fill:none;stroke:#99765e;opacity:.72;stroke-width:1;vector-effect:non-scaling-stroke}
.leaders path.lit{stroke:var(--accent);opacity:1;stroke-width:1.5}
.pin{position:absolute;translate:-50% -50%;width:11px;height:11px;border-radius:50%;background:#fffcf5;
  border:2px solid #c24b1c;box-shadow:0 0 0 4px #f491524d,0 1px 5px #36140977;z-index:1;transition:scale .16s}
.pin.lit{scale:1.3;box-shadow:0 0 0 4px #ff9a54a8,0 0 15px 4px #ffb05788}
.choices button{position:absolute;top:var(--row);left:0;translate:0 -50%;width:20%;text-align:right;padding:8px 12px}
.choices button.right{left:auto;right:0;text-align:left}
.choices button:hover,.choices button.lit{background:none;color:var(--accent)}
.choices strong{font-size:clamp(15px,1.53cqw,19px);font-weight:600}
.choices small{display:block;font-size:13px;margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.controls,.controls button,.controls span{display:flex;align-items:center;justify-content:center;gap:7px}
.controls{position:absolute;inset:auto 0 3%;height:34px;color:var(--muted);gap:10px;font-size:13px}
.controls button{padding:6px 9px;color:var(--accent)}
.controls svg.lucide{width:16px}
.inspecting .map{width:min(97cqw,92cqh);aspect-ratio:1;top:50%}
.inspecting .model{inset:0;width:100%;cursor:default}
.inspecting .lens{transform:scale(1.16)}
.inspecting .pin:not(.lit){display:none}
@container (max-width:680px) or (max-height:370px) {
  .map{width:100%;aspect-ratio:auto;top:0;left:0;translate:none;inset:0;overflow:auto;display:flex;flex-direction:column;align-items:center;padding:0 10px 12px}
  .model{position:relative;flex:none;left:auto;width:clamp(140px,min(90cqw,calc(100cqh - 248px)),390px)}
  .cortex:not(.inspecting) .model{margin:auto 0}
  .leaders{display:none}
  .choices{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px 10px;width:min(100%,520px)}
  .choices button,.choices button.right{position:static;translate:none;width:100%;text-align:left;padding:7px 10px}
  .choices button:hover,.choices button.lit{background:var(--tint)}
  .choices small{margin-top:0}
  .controls{bottom:4px;gap:4px;font-size:12px}
  .turned .controls span{display:none}
  .cortex:not(.inspecting) .map{inset:0 0 42px}
  .inspecting .map{translate:-50% -50%;left:50%;top:50%;padding:0;overflow:visible}
}
</style>
