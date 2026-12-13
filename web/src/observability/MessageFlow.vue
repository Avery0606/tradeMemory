<script setup lang="ts">
import { computed } from 'vue'
import { Bot, ChevronRight, CircleAlert, LoaderCircle, UserRound, Wrench } from 'lucide-vue-next'
import ChatMarkdown from '../ui/ChatMarkdown.vue'
import TraceFields from './TraceFields.vue'
import { ms, stamp, statusLabel, type Run } from './data'
import { content, events, kinds, operations, parse, tools, type Event } from './flow'

const props=defineProps<{run:Run;related?:string}>()
function describe(row:Event) {
  const name=row.call?.function?.name || row.action?.name || '工具'
  const args=parse(row.call?.function?.arguments)
  const operation=name==='trade_journal' ? operations[args?.operation] : ''
  const symbol=typeof args?.symbol==='string' ? args.symbol : ''
  return [tools[name] || name,operation,symbol].filter(Boolean).join(' · ')
}
const rows=computed(()=>events(props.run).map(row=>{
  const role=row.call || row.action ? 'tool' : row.message?.role || 'assistant'
  const status=role==='tool' ? row.action?.status : row.request?.status
  const created=row.action?.created || row.message?.created || row.request?.created
  const kind=row.request?.kind
  const heading=role==='tool' ? describe(row) : role==='user' ? '用户消息'
    : kind && kind!=='对话' ? kinds[kind] || kind : '模型回复'
  return {...row,role,status,created,heading}
}))
</script>
<template>
  <ol class="ob-flow" aria-label="本轮消息">
    <li v-for="row in rows" :key="row.key" :data-role="row.role" :data-state="row.status"
      :class="{related:row.role!=='user' && ((row.action && related==='a'+run.actions.indexOf(row.action)) ||
        (row.request && related==='r'+run.requests.indexOf(row.request)))}">
      <span class="marker">
        <component :is="row.role==='user' ? UserRound : row.status==='running' ? LoaderCircle :
          row.status==='failed' ? CircleAlert : row.role==='tool' ? Wrench : Bot"
          :class="{spinner:row.role!=='user' && row.status==='running'}"/>
      </span>
      <div class="ob-bubble">
        <div class="heading">
          <strong>{{row.heading}}</strong>
          <span v-if="row.status && row.role!=='user' && (row.status!=='complete'||row.role==='tool')"
            class="ob-status" :data-state="row.status">{{statusLabel[row.status] || row.status}}</span>
          <time :title="stamp(row.created)">{{stamp(row.created).slice(-8)}}</time>
        </div>
        <template v-if="row.role==='tool'">
          <details class="execution">
            <summary>
              <ChevronRight/><code>{{row.action?.name || row.call?.function?.name}}</code>
              <span>{{row.action?.result || (row.result ? '已回传模型' : '调用详情')}}</span>
              <span v-if="row.action?.duration_ms!=null">{{ms(row.action.duration_ms)}}</span>
            </summary>
            <div class="arguments">
              <strong>调用参数</strong>
              <TraceFields :value="row.call?.function?.arguments ?? '未记录'"/>
              <strong>回传模型</strong>
              <TraceFields :value="row.result?.content ?? row.action?.detail ?? '未记录回传内容'"/>
            </div>
          </details>
        </template>
        <p v-else-if="row.role==='user'" class="question">{{content(row.message?.content)}}</p>
        <ChatMarkdown v-else-if="row.message" :text="content(row.message.content)"/>
        <small v-else>{{row.status==='running'?'正在等待模型回复…':'该请求未记录回复'}}</small>
      </div>
    </li>
  </ol>
  <p v-if="!rows.length" class="ob-caption">未记录本轮消息，可选择步骤查看请求详情。</p>
</template>
<style scoped>
.ob-flow {margin:0;padding:0;list-style:none;--message-size:14px}
.ob-flow li {position:relative;display:grid;grid-template-columns:30px minmax(0,1fr);gap:12px;--tone:var(--success)}
li:not(:last-child) {padding-bottom:22px}
li:not(:last-child)::before {content:'';position:absolute;left:15px;top:34px;bottom:4px;width:1px;background:var(--border)}
.ob-flow .related .marker{box-shadow:0 0 0 2px var(--accent)}
.ob-flow [data-role=user]{--tone:var(--ink)}
.ob-flow [data-role=tool]{--tone:var(--accent)}
.ob-flow [data-state=failed]:not([data-role=user]){--tone:var(--danger)}
.marker {display:grid;place-items:center;width:30px;height:30px;border-radius:50%;color:var(--tone);background:color-mix(in srgb,var(--tone) 9%,var(--surface))}
.heading,.execution summary {display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.heading {min-height:30px;margin-bottom:5px}
.heading strong {font-weight:600}
time {margin-left:auto;font-size:12px;color:var(--muted)}
.question {white-space:pre-wrap;line-height:1.75}
.execution {border-radius:10px;border:1px solid var(--border);background:var(--canvas);font-size:13px}
.execution summary {list-style:none;min-height:40px;padding:8px 10px;color:var(--muted);transition:color .15s}
.execution summary:hover {color:var(--tone)}
.execution summary code {color:var(--ink)}
.execution summary svg {width:15px;height:15px;transition:transform .18s}
.execution[open] summary svg {transform:rotate(90deg)}
.execution summary span:nth-child(4) {margin-left:auto}
.arguments {border-top:1px solid var(--border);padding:12px;animation:appear .2s var(--ease);display:grid;gap:6px;max-height:50vh;overflow:auto}
.arguments strong:nth-of-type(2){margin-top:8px}
.ob-bubble :deep(.markdown > :first-child){margin-top:0}
@container observatory (max-width:480px){.ob-flow li{gap:8px}.execution summary{gap:6px}}
</style>
