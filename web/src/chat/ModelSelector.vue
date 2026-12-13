<script setup lang="ts">
import {computed,ref} from 'vue'
import {Check,ChevronDown,Settings2,Server,LoaderCircle} from 'lucide-vue-next'
import ThinkingSelector from './ThinkingSelector.vue'
import type {Profiles} from '../bridge'
import Popup from '../ui/Popup.vue'
const props=defineProps<{profiles:Profiles; switching:boolean}>()
const emit=defineEmits<{select:[id:string,effort?:string,protocol?:string];manage:[]}>()
const current=computed(()=>props.profiles.profiles.find(p=>p.id===props.profiles.active))
const query=ref('')
const list=computed(()=>props.profiles.profiles.filter(p=>(p.label+' '+p.model).toLowerCase().includes(query.value.trim().toLowerCase())))
</script>
<template>
  <Popup label="选择模型" above>
    <template #trigger="{toggle,shown}">
      <button class="selector" :aria-label="'切换模型 · '+(current?.label || '未选择')" :title="current?'切换模型 · '+current.model:'选择模型'" :aria-expanded="shown" :disabled="switching" @click="query='';toggle($event)">
        <span>{{switching?'切换中…':current?.label || '选择模型'}}</span>
        <LoaderCircle v-if="switching" class="loading"/><ChevronDown v-else/>
      </button>
    </template>
    <template #default="{close,place}">
      <div class="model-menu">
        <small v-if="profiles.profiles.length>1">切换模型</small>
        <input v-if="profiles.profiles.length>6" v-model="query" placeholder="查找模型" aria-label="查找模型" @input="$nextTick(place)">
        <button v-for="p in list" :key="p.id" :data-model="p.id" :aria-pressed="current?.id===p.id" @click="close();current?.id!==p.id && emit('select',p.id)">
          <Server/><span>{{p.label}}<sub v-if="p.model!==p.label">{{p.model}}</sub></span><Check v-if="current?.id===p.id"/>
        </button>
        <small v-if="!list.length">{{query?'没有匹配项':'还没有配置模型'}}</small>
        <div class="manage"><button @click="close();emit('manage')"><Settings2/>管理模型</button></div>
      </div>
    </template>
  </Popup>
  <ThinkingSelector v-if="current" :key="current.id" :profile="current" :switching="switching"
    @select="(...args)=>emit('select',...args)"/>
</template>
<style scoped>
.selector:has(~ .thinking-trigger)::after{content:"";height:14px;width:1px;background:var(--border);margin-right:-10px;margin-left:3px}
.selector[aria-expanded=true]{background:var(--hover)}
.selector{display:flex;color:var(--ink);align-items:center;gap:6px;min-width:0;max-width:240px;padding:6px 10px;min-height:34px;font-size:13px;font-weight:500}
.selector span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.selector svg{width:15px;transition:transform .18s}
.selector[aria-expanded=true] svg{transform:rotate(180deg)}
.loading{animation:turn 1s linear 5}
.model-menu{width:min(288px,calc(100vw - 32px))}
.model-menu small{display:flex;align-items:center;gap:8px;padding:7px 12px}
.model-menu input{width:100%;margin-bottom:5px}
.model-menu span{flex:1;overflow-wrap:anywhere}
.model-menu sub{display:block;color:var(--muted);font-size:12px}
.model-menu [aria-pressed=true]{color:var(--accent);background:var(--tint)}
.manage{border-top:1px solid var(--border);padding-top:5px;margin-top:5px;color:var(--muted)}
</style>
