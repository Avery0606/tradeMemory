<script setup lang="ts">
import { computed } from 'vue'
import { Bot, ChevronRight, FileText, UserRound, Wrench } from 'lucide-vue-next'
import ChatMarkdown from '../ui/ChatMarkdown.vue'
import TraceFields from './TraceFields.vue'
import { calls, content } from './flow'
import { fmt, ms, stamp, statusLabel } from './data'
import type { Action, Request } from './data'

const props = defineProps<{ request?: Request; action?: Action; parent?:Request; toolResult?: Request['messages'][number] }>()
const names:Record<string,string>={system:'系统指令',developer:'开发者指令',user:'用户',assistant:'模型',tool:'工具结果'}
const call = computed(()=>calls(props.parent?.messages.at(-1)).find(c=>c.id===props.action?.id))
const lastUser = computed(()=>props.request?.messages.map(m=>m.role).lastIndexOf('user') ?? -1)
</script>

<template>
  <div class="ob-node" v-if="request">
    <strong>请求详情 · {{statusLabel[request.status] || request.status}}</strong>
    <div class="ob-facts">
      <span><small>发起时间</small>{{stamp(request.created)}}</span>
      <span><small>首字</small>{{ms(request.first_ms)}}</span>
      <span><small>耗时</small>{{ms(request.duration_ms)}}</span>
      <span><small>输入 / 输出</small>{{fmt(request.usage?.prompt_tokens)}} / {{fmt(request.usage?.completion_tokens)}}</span>
      <span v-if="request.budget?.limit"><small>预计输入 / 预留 / 上限</small>{{fmt(request.budget.estimated)}} / {{fmt(request.budget.reserve)}} / {{fmt(request.budget.limit)}}</span>
    </div>
    <details v-if="request.budget?.summary">
      <summary>已压缩 {{request.budget.sources?.length}} 轮对话</summary>
      <p>{{request.budget.summary}}</p>
    </details>
    <details v-for="(m,i) in request.messages" :key="i" :data-result-id="m.tool_call_id"
      :open="i===lastUser || (i===request.messages.length-1 && m.role==='assistant')">
      <summary>
        <component :is="m.role==='tool'?Wrench:m.role==='assistant'?Bot:m.role==='user'?UserRound:FileText"/>
        {{names[m.role] || m.role}}
        <small>{{stamp(m.created)}}</small><ChevronRight/>
      </summary>
      <TraceFields v-if="m.role==='tool'" :value="m.content"/>
      <ChatMarkdown v-else-if="m.role==='assistant' && m.content" :text="content(m.content)"/>
      <p v-else-if="m.content">{{content(m.content)}}</p>
      <div v-for="(c,j) in calls(m)" :key="j" class="ob-call">
        <strong><Wrench/> {{ c.function?.name }}</strong>
        <TraceFields :value="c.function?.arguments"/>
      </div>
    </details>
  </div>
  <div v-if="action" class="ob-node">
    <strong>{{action.name}} · {{statusLabel[action.status] || action.status}}</strong>
    <div class="ob-facts">
      <span><small>开始时间</small>{{stamp(action.created)}}</span>
      <span><small>耗时</small>{{ms(action.duration_ms)}}</span>
      <span v-if="action.decision"><small>审批</small>{{action.decision}}</span>
      <span v-if="action.path"><small>目标</small>{{action.path}}</span>
    </div>
    <template v-if="call?.function?.arguments">
      <strong>调用参数</strong><TraceFields :value="call.function.arguments"/>
    </template>
    <template v-if="action.result || action.detail">
      <h4>执行结果</h4><TraceFields :value="action.result"/><TraceFields v-if="action.detail" :value="action.detail"/>
    </template>
    <details v-if="toolResult" :data-result-id="toolResult.tool_call_id" open>
      <summary>已回传模型 <ChevronRight/></summary>
      <TraceFields :value="toolResult.content"/>
    </details>
    <small v-else>未记录回传内容</small>
  </div>
</template>
<style scoped>
.ob-node {--message-size:14px;overflow-wrap:anywhere;min-width:0}
.ob-node details {border-top:1px solid var(--border);margin-top:5px}
.ob-node summary {display:flex;align-items:center;gap:8px;list-style:none;padding:10px 0;color:var(--muted)}
.ob-node summary:hover,.ob-node details[open] summary {color:var(--ink)}
.ob-node summary small {margin-left:auto}
.ob-node summary svg:last-child {width:14px;transition:transform .18s}
.ob-node details[open] summary svg:last-child {transform:rotate(90deg)}
.ob-node details[open]>:not(summary){animation:appear .2s var(--ease)}
.ob-node h4 {margin:14px 0 6px}
.ob-node .ob-call {background:var(--canvas);padding:12px;border-radius:9px;font-size:13px}
.ob-call strong {display:block;margin-bottom:8px;color:var(--accent)}
.ob-node p {max-height:300px;overflow:auto;white-space:pre-wrap;line-height:1.75;padding:4px 0 12px}
.ob-node .ob-facts {margin:12px 0}
</style>
