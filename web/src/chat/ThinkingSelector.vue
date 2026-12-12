<script setup lang="ts">
import {computed, nextTick, ref} from 'vue'
import {Brain, Check, ChevronDown, CircleDashed, Power, SlidersHorizontal} from 'lucide-vue-next'
import type {Profile} from '../conversations'
import Popup from '../ui/Popup.vue'

const props=defineProps<{profile:Profile; switching:boolean}>()
const emit=defineEmits<{select:[id:string,effort:string,protocol?:string]}>()
const captions:Record<string,string>={default:'默认',off:'关闭',on:'开启',medium:'中',high:'高',xhigh:'极高',max:'最高'}
const protocols:Record<string,{label:string;levels:string[]}>={
  effort:{label:'通用',levels:['off','medium','high','xhigh']},
  thinking:{label:'Thinking',levels:['off','on']},
  deepseek:{label:'DeepSeek',levels:['off','high','max']},
}
const active=computed(()=>props.profile.effort || 'default')
const enabled=computed(()=>active.value!=='default' && active.value!=='off')
const configured=computed(()=>protocols[props.profile.protocol] ? props.profile.protocol : 'effort')
const protocol=ref(configured.value)
const advanced=ref(false)
const custom=computed(()=>configured.value!==protocol.value)
const levels=computed(()=>protocols[protocol.value].levels.filter(level=>level!=='off'))
const strength:Record<string,number>={medium:1,high:2,xhigh:3,max:3}

function open(event:MouseEvent,toggle:(e:MouseEvent)=>void){
  protocol.value=configured.value
  advanced.value=!props.profile.protocol || props.profile.protocol==='default'
  toggle(event)
}
function choose(level:string,close:()=>void){
  close()
  // Older profiles can contain a hand-picked subset of the protocol's levels.
  const replace=level!=='default' && (props.profile.protocol!==protocol.value || !props.profile.efforts?.includes(level))
  if(active.value!==level || replace) emit('select',props.profile.id,level,replace?protocol.value:undefined)
}
</script>
<template>
  <Popup label="思考模式" above>
    <template #trigger="{toggle,shown}">
      <button class="thinking-trigger" :class="{enabled}" :aria-expanded="shown" :disabled="switching"
        :aria-label="'思考模式 · '+captions[active]" :title="'思考模式 · '+captions[active]" @click="open($event,toggle)">
        <Brain/><span>思考 · </span>{{captions[active]}}<ChevronDown class="caret"/>
      </button>
    </template>
    <template #default="{close,place}">
      <div class="thinking-menu">
        <small>思考模式</small>
        <button data-effort="default" :aria-pressed="active==='default'" @click="choose('default',close)">
          <CircleDashed/>跟随模型默认值<Check v-if="active==='default'"/>
        </button>
        <button data-effort="off" :aria-pressed="active==='off' && !custom" @click="choose('off',close)">
          <Power/>关闭思考<Check v-if="active==='off' && !custom"/>
        </button>
        <div class="levels">
          <small v-if="!levels.includes('on')">开启思考并选择强度</small>
          <div>
            <button v-for="level in levels" :key="level" :data-effort="level"
              :aria-pressed="level===active && !custom" @click="choose(level,close)">
              <Brain v-if="level==='on'"/>
              <i v-else aria-hidden="true"><b v-for="n in 3" :key="n" :class="{lit:n<=strength[level]}"/></i>
              {{level==='on'?'开启思考':captions[level] || level}}
            </button>
          </div>
        </div>
        <div class="protocol">
          <button :aria-expanded="advanced" @click="advanced=!advanced;nextTick(place)">
            <SlidersHorizontal/>接口格式 · {{protocols[protocol].label}}<ChevronDown class="caret"/>
          </button>
          <div v-if="advanced">
            <div class="formats" role="group" aria-label="接口格式">
              <button v-for="(item,id) in protocols" :key="id" :data-protocol="id" :aria-pressed="protocol===id"
                @click="protocol=String(id);nextTick(place)">{{item.label}}</button>
            </div>
            <small>按服务商支持的格式选择，点击上方模式后生效。{{protocol==='effort'?'通用格式使用 reasoning_effort。':''}}</small>
          </div>
        </div>
      </div>
    </template>
  </Popup>
</template>
<style scoped>
.thinking-trigger{flex:none;display:flex;align-items:center;gap:4px;padding:6px 9px;min-height:34px;
  font-size:13px;border-radius:20px;background:var(--canvas);color:var(--muted)}
.thinking-trigger.enabled,.thinking-menu [aria-pressed=true]{color:var(--accent);background:var(--tint);font-weight:500}
.thinking-trigger svg{width:16px;margin-right:2px}
.caret.lucide{width:13px;margin:0 0 0 1px;transition:transform .18s}
[aria-expanded=true] .caret{transform:rotate(180deg)}
.thinking-menu{width:min(268px,calc(100vw - 32px))}
.thinking-menu small{display:block;padding:7px 10px}
.thinking-menu button{padding-inline:10px}
.thinking-menu button svg+svg{margin-left:auto}
.levels{margin:4px 0 8px}
.levels>div,.formats{display:flex;gap:4px;padding-inline:5px}
.levels button,.formats button{justify-content:center;gap:6px;padding:4px;border:1px solid var(--border)}
.levels [aria-pressed=true],.formats [aria-pressed=true]{border-color:color-mix(in srgb,var(--accent) 45%,transparent)}
i{display:flex;gap:2px;align-items:end}
b{background:currentColor;width:3px;height:5px;border-radius:1px;opacity:.22}
b:nth-child(2){height:9px}
b:last-child{height:13px}
b.lit{opacity:1}
.protocol{border-top:1px solid var(--border);padding-top:4px;color:var(--muted);font-size:12px}
.formats{margin-top:5px}
@media(max-width:420px){.thinking-trigger span{display:none}}
</style>
