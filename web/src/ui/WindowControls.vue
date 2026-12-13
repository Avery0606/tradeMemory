<script setup lang="ts">
import {ref,onUnmounted} from 'vue'
import {Minus,Square,Copy,X} from 'lucide-vue-next'
import {api,desktop,onBridgeReady,type CloseChoice} from '../bridge'

const enabled=ref(false)
const maximized=ref(false)
const dialog=ref<HTMLDialogElement>()
const remember=ref(false)
const busy=ref(false)
const error=ref('')
const header='.brand,.topbar,.journal>.bar,.ob-page .ob-head,.page-title'
function action(value:string){void api().window_action(value)}
let pressed:{x:number;y:number}|undefined
function drag(event:MouseEvent){
  pressed=undefined
  const el=event.target as Element
  if(event.button!==0||!el.closest(header)||el.closest('button,input,select,a,dialog,summary'))return
  if(event.detail===2)action('maximize')
  else if(!maximized.value)pressed={x:event.clientX,y:event.clientY}
}
function move(event:MouseEvent){
  if(!pressed)return
  if(event.buttons!==1){pressed=undefined;return}
  if(Math.abs(event.clientX-pressed.x)+Math.abs(event.clientY-pressed.y)>3){
    pressed=undefined
    action('drag')
  }
}
async function requestClose(){
  if(busy.value||dialog.value?.open)return
  busy.value=true
  remember.value=false
  error.value=''
  try{
    const choice=await api().close_preference()
    if(choice==='ask')dialog.value?.showModal()
    else action(choice)
  }catch{dialog.value?.showModal()}
  finally{busy.value=false}
}
async function choose(choice:CloseChoice){
  busy.value=true
  try{
    if(remember.value)await api().close_preference(choice)
    dialog.value?.close()
    action(choice)
  }catch{error.value='偏好保存失败，请取消勾选后重试。'}
  finally{busy.value=false}
}
let pending=0
function resize(){
  clearTimeout(pending)
  pending=window.setTimeout(async()=>{maximized.value=await api().is_maximized?.()??false},80)
}
onBridgeReady(()=>{
  if(!desktop()?.window_action||enabled.value)return
  enabled.value=true
  document.documentElement.classList.add('native')
  window.addEventListener('mousedown',drag)
  window.addEventListener('mousemove',move)
  window.addEventListener('request-close',requestClose)
  window.addEventListener('resize',resize)
  resize()
})
onUnmounted(()=>{
  clearTimeout(pending)
  window.removeEventListener('mousedown',drag)
  window.removeEventListener('mousemove',move)
  window.removeEventListener('request-close',requestClose)
  window.removeEventListener('resize',resize)
  document.documentElement.classList.remove('native')
})
</script>
<template>
  <template v-if="enabled">
    <div class="window-buttons">
      <button title="最小化" aria-label="最小化" @click="action('minimize')"><Minus/></button>
      <button :title="maximized?'还原':'最大化'" :aria-label="maximized?'还原':'最大化'" @click="action('maximize')"><Copy v-if="maximized"/><Square v-else/></button>
      <button title="关闭窗口" aria-label="关闭窗口" @click="requestClose"><X/></button>
    </div>
    <template v-if="!maximized">
      <i v-for="dir in ['n','s','e','w','ne','nw','se','sw']" :key="dir" class="edge" :class="dir"
         :style="{cursor:dir+'-resize'}" @mousedown.left.prevent="action(dir)"/>
    </template>
    <dialog ref="dialog" class="close-window" aria-labelledby="close-title">
      <h2 id="close-title">关闭 TradeMemory</h2>
      <p>最小化到系统托盘后，后台任务会继续运行。双击任务栏通知区域的红色图标即可返回。</p>
      <label><input v-model="remember" type="checkbox">记住我的选择</label>
      <small>可在「设置 → 通用」中更改。</small>
      <p v-if="error" role="alert">{{error}}</p>
      <footer>
        <button class="outline" autofocus @click="dialog?.close()">取消</button>
        <button class="outline" :disabled="busy" @click="choose('exit')">直接退出</button>
        <button class="primary" :disabled="busy" @click="choose('tray')">最小化到托盘</button>
      </footer>
    </dialog>
  </template>
</template>
<style scoped>
:global(.native :is(.brand,.topbar,.journal>.bar,.ob-page .ob-head,.page-title)){user-select:none}
:global(.native :is(.topbar,.journal>.bar,.page-title)){padding-right:150px}
:global(.native .ob-page .ob-body){padding-top:46px}
.window-buttons{position:fixed;right:0;top:0;display:flex;z-index:40;background:var(--canvas)}
.window-buttons button{width:44px;height:36px;border-radius:0}
.window-buttons svg.lucide{width:15px;height:15px}
.window-buttons button:hover{background:var(--hover)}
.window-buttons button:last-child:hover{background:#c42b1c;color:white}
.edge{position:fixed;z-index:50}
.n,.s{left:0;right:0;height:5px}
.e,.w{top:0;bottom:0;width:5px}
.ne,.nw,.se,.sw{width:9px;height:9px}
.n,.ne,.nw{top:0}.s,.se,.sw{bottom:0}.e,.ne,.se{right:0}.w,.nw,.sw{left:0}
.close-window{width:min(420px,95vw);padding:24px;border:1px solid var(--border);border-radius:16px;background:var(--surface);color:var(--ink)}
.close-window p{margin:14px 0;color:var(--muted);line-height:1.75}
.close-window label,.close-window footer{display:flex;align-items:center;gap:8px}
.close-window footer{justify-content:flex-end;margin-top:24px;flex-wrap:wrap}
.close-window small{display:block;margin:4px 0 0 24px}
</style>
