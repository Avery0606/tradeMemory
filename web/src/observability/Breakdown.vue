<script setup lang="ts">
import { computed } from 'vue'
import { ChevronRight, CircleAlert, CircleCheck, Cpu, Wrench } from 'lucide-vue-next'
import { group, issues, effortLabel, average, fmt, ms, pct, percentile, success, sum } from './data'
import type { Entry, Filter } from './data'

const props = defineProps<{items:Entry[]; kind:'models'|'tools'|'errors'}>()
const emit = defineEmits<{ inspect:[filter:Filter] }>()
const models = computed(()=>group(props.items,e=>JSON.stringify([e.model,e.effort])).map(([,entries])=>{
  const {model,effort} = entries[0]
  const usage = (key:string)=>sum(entries.map(e=>e.usage?.[key]))
  return {model,effort, count:entries.length, success:success(entries),
    first:percentile(entries.map(e=>e.first_ms),.5), p95:percentile(entries.map(e=>e.first_ms),.95),
    total:average(entries.filter(e=>e.status!=='running').map(e=>e.total_ms)),
    input:usage('prompt_tokens'),output:usage('completion_tokens'),
    cached:usage('prompt_tokens_details.cached_tokens'),reasoning:usage('completion_tokens_details.reasoning_tokens')}
}))
const tools = computed(()=>group(props.items.flatMap(e=>e.actions),a=>a.name).map(([name,actions])=>({
  name,count:actions.length, success:success(actions), average:average(actions.map(a=>a.duration_ms)),
  p95:percentile(actions.map(a=>a.duration_ms),.95),failed:actions.filter(a=>a.status==='failed').length
})))
const advice:Record<string,string> = {
  '请求超时':'检查连接和服务商可用性，稍后再试', '余额或额度不足':'检查服务商账户的余额与配额',
  '上下文超限':'缩短输入或减少附件后重试', '认证失败':'在模型设置中核对凭证与访问权限',
  '请求限流':'稍后重试，并检查账户速率限制', '连接失败':'检查服务地址和网络连接',
  '运行中断':'检查是否意外关闭应用，再决定是否重试'
}
const problems = computed(()=>group(props.items.flatMap(e=>issues(e).map(error=>({error,e}))),x=>x.error))
</script>

<template>
  <div v-if="kind==='models'">
    <h3>模型表现</h3>
    <p class="ob-caption">按模型和思考档位分组。首字延迟为中位数与 P95，总耗时取已结束运行的平均值。Token 仅汇总已记录项。</p>
    <button class="ob-breakdown" v-for="m in models" :key="JSON.stringify([m.model,m.effort])" @click="emit('inspect',{model:m.model,effort:m.effort})">
      <span class="ob-row"><strong><Cpu/> {{ m.model }} · {{ effortLabel[m.effort] || m.effort }}</strong><ChevronRight :size="16"/></span>
      <span class="ob-meter"><i :style="{width:pct(m.count/items.length)}"></i></span>
      <span class="ob-facts">
        <span><small>运行</small>{{fmt(m.count)}} 次</span>
        <span><small>成功率</small>{{pct(m.success)}}</span>
        <span><small>首字 P50 / P95</small>{{ms(m.first)}} / {{ms(m.p95)}}</span>
        <span><small>平均耗时</small>{{ms(m.total)}}</span>
        <span><small>输入 / 输出</small>{{fmt(m.input)}} / {{fmt(m.output)}}</span>
        <span><small>缓存 / 推理</small>{{fmt(m.cached)}} / {{fmt(m.reasoning)}}</span>
      </span>
    </button>
  </div>
  <div v-if="kind==='tools'">
    <h3>工具表现</h3>
    <p class="ob-caption">按调用次数排序。每次调用单独计数，点击工具查看相关运行。</p>
    <p v-if="!tools.length" class="ob-nodata">所选时段没有工具调用</p>
    <button v-for="t in tools" :key="t.name" class="ob-breakdown" @click="emit('inspect',{tool:t.name})">
      <span class="ob-row"><strong><Wrench/> {{ t.name }}</strong><ChevronRight :size="16"/></span>
      <span class="ob-meter"><i :style="{width:pct(t.count/tools[0].count)}"></i></span>
      <span class="ob-facts">
        <span><small>调用</small>{{fmt(t.count)}} 次</span>
        <span><small>成功率</small>{{pct(t.success)}}</span>
        <span><small>失败</small>{{fmt(t.failed)}} 次</span>
        <span><small>平均耗时</small>{{ms(t.average)}}</span>
        <span><small>P95 耗时</small>{{ms(t.p95)}}</span>
      </span>
    </button>
  </div>
  <div v-if="kind==='errors'">
    <h3>异常分布</h3>
    <p class="ob-caption">根据运行错误和失败工具归类。同一次运行可能涉及多个类型。</p>
    <p v-if="!problems.length" class="ob-nodata"><CircleCheck :size="18"/>所选时段没有记录到异常</p>
    <button v-for="[error,entries] in problems" :key="error" class="ob-breakdown" @click="emit('inspect',{error})">
      <span class="ob-row"><strong><CircleAlert class="ob-error"/> {{error}}</strong><span>{{fmt(entries.length)}} 次运行 <ChevronRight :size="16"/></span></span>
      <span class="ob-meter"><i :style="{width:pct(entries.length/problems[0][1].length),background:'var(--danger)'}"></i></span>
      <span>{{ advice[error] || '展开相关调用链，检查错误节点及返回内容' }}</span>
    </button>
  </div>
</template>

<style scoped>
.ob-breakdown {display:grid;gap:12px;width:100%;text-align:left;padding:18px;border:1px solid var(--border);border-radius:12px;background:var(--surface);margin-top:12px}
.ob-breakdown:hover {border-color:var(--muted);transform:translateY(-2px)}
.ob-breakdown .ob-error {color:var(--danger)}
.ob-breakdown .ob-meter i {transform-origin:left;animation:ob-select .32s var(--ease)}
.ob-breakdown .ob-facts {margin:0}
.ob-breakdown strong {font-size:15px;overflow-wrap:anywhere}
.ob-breakdown .ob-row span {display:flex;align-items:center;gap:6px;white-space:nowrap}
.ob-meter {height:4px;background:var(--sidebar);border-radius:6px}
.ob-meter i {display:block;border-radius:6px;height:100%;background:#548079;transition:width .3s}
.ob-breakdown .ob-facts {display:flex;flex-wrap:wrap;gap:12px 30px}
.ob-facts small {display:block}
</style>
