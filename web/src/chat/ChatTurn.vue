<script setup lang="ts">
import {play, highlight} from '../ui/motion'
import {computed,ref,watch} from 'vue'
import {Activity,ArrowUpRight,BookOpen,Check,Clipboard,Image,LocateFixed,RefreshCcw,ShieldCheck} from 'lucide-vue-next'
import type {Material,TradeLink,Turn} from '../bridge'
import IconButton from '../ui/IconButton.vue'
import MaterialCard from '../materials/MaterialCard.vue'
import AgentActivity from './AgentActivity.vue'
import Presentation from './Presentation.vue'
import TradeLinks from './TradeLinks.vue'
const props=defineProps<{turn:Turn;latest:boolean;busy:boolean;logs:boolean}>()
defineEmits<{trade:[id:string];open:[file:Material,event:MouseEvent,group:Material[]];source:[ref:string,event:MouseEvent,line?:number];version:[id:string,rule?:string];review:[];decide:[approved:boolean];retry:[];trace:[];locate:[id:string]}>()
const user=computed(()=>props.turn.user)
const r=computed(()=>props.turn.reply)
const reply=ref<HTMLElement>()
watch(()=>!!r.value.text,visible=>{
  if(visible)play(reply.value?.querySelector('.reply-text'),[{opacity:.55},{}],160)
},{flush:'post'})
watch(()=>r.value.actions.some(a=>a.status==='complete'&&(a.trades?.length||a.display)),visible=>{
  if(visible)highlight(reply.value?.querySelector('.trade-links header,.presentation button'))
},{flush:'post'})
// Keep only the latest match per trade. Explicit cards and direct links take priority.
const related=computed(()=>{
  const matches=new Map<string,{index:number;row:TradeLink}>()
  const cards=new Set<string>()
  r.value.actions.forEach((action,index)=>{
    if(action.status!=='complete')return
    for(const row of action.trades??[])matches.set(row.trade_id,{index,row})
    if(action.trade_id)cards.add(action.trade_id)
    for(const row of action.display?.trades??[])cards.add(row.trade_id)
  })
  const groups:Record<number,TradeLink[]>={}
  for(const {index,row} of matches.values()){
    if(cards.has(row.trade_id))continue
    const rows=groups[index]??=[]
    rows.push(row)
  }
  return groups
})
const assessment=computed(()=>r.value.assessment)
const review=computed(()=>r.value.close_review)
const approval=computed(()=>r.value.approval)
const risks:Record<string,string>={low:'低风险',high:'高风险',unknown:'风险待判断',ask:'逐次询问'}
const verbs:Record<string,string>={memory:'访问记忆',show:'展示资料',restore_strategy:'恢复策略',trade_journal:'复盘库操作',read:'读取',write:'写入',edit:'编辑',delete:'删除'}
const copied=ref('')
async function copy(){
  const text=assessment.value?[assessment.value.outcome,...assessment.value.checks.map(c=>[c.rule,c.status,c.evidence].join(' ')),assessment.value.question].join('\n'):r.value.text
  try{await navigator.clipboard.writeText(text); copied.value='已复制'}
  catch{copied.value='复制失败，请手动选择文字'}
  setTimeout(()=>copied.value='',1800)
}
</script>
<template>
  <article :data-turn="user.turn">
    <div class="message-source" :id="'message-'+(user.id??user.turn)" tabindex="-1">
      <div v-if="user.attachments?.length" class="message-files">
        <MaterialCard v-for="file in user.attachments" :key="file.id" :file="file" @open="$emit('open',file,$event,user.attachments!)"/>
      </div>
      <button v-if="user.trade" class="trade-ref" @click="$emit('trade',user.trade.id)">复盘库 · {{user.trade.label}} <ArrowUpRight/></button>
      <p v-if="user.text" class="user-message">{{user.text}}</p>
    </div>
    <div ref="reply" class="reply" :data-status="r.status">
      <AgentActivity :key="r.attempt" :reply="r" @version="$emit('version',$event)" @source="(...args)=>$emit('source',...args)">
        <template #default="{action,index}">
          <Presentation v-if="action.display" :data="action.display"
            @trade="$emit('trade',$event)" @open="(...args)=>$emit('open',...args)"/>
          <TradeLinks v-if="related[index]" :rows="related[index]" @open="$emit('trade',$event)"/>
          <button v-if="action.trade_id && !action.display?.trades?.some(row=>row.trade_id===action.trade_id)"
            class="outline" @click="$emit('trade',action.trade_id)">{{action.path}} · 查看交易 <ArrowUpRight/></button>
        </template>
      </AgentActivity>
      <section v-if="assessment" class="assessment" aria-label="截图规则核对">
        <h2>{{assessment.outcome}}</h2>
        <div v-for="check in assessment.checks" :key="check.rule" class="rule">
          <button class="rule-ref" @click="$emit('version',assessment.version_id,check.rule)">{{check.rule}} · {{r.rules_version}}</button>
          <strong :class="{good:check.status==='命中',bad:check.status==='违反'}">{{check.status}}</strong>
          <span>{{check.evidence}}</span>
          <IconButton class="evidence-ref" label="查看核对截图" @click="$emit('source',check.image,$event)"><Image/></IconButton>
        </div>
        <p v-if="assessment.question">{{assessment.question}}</p>
        <button v-if="latest" class="outline" :disabled="busy" @click="$emit('review')">收盘复盘<ArrowUpRight/></button>
      </section>
      <div v-if="r.source_images?.length" class="reply-images">
        <MaterialCard v-for="file in r.source_images" :key="file.id" :file="file" @open="$emit('open',file,$event,r.source_images!)"/>
      </div>
      <section v-if="review" class="review" aria-label="收盘复盘记录">
        <h3>收盘复盘</h3>
        <div v-for="change in review.changes" :key="change.rule">
          <strong>{{change.rule}} · {{change.kind}}</strong>
          <p class="before">{{change.before||'（新增）'}}</p>
          <p class="after">{{change.after||'（停用）'}}</p>
          <p>{{change.reason}}</p><q v-if="change.quote">{{change.quote}}</q>
        </div>
        <div class="links">
          <button v-if="review.note_id" @click="$emit('version',review.note_id)">查看复盘</button>
          <button @click="$emit('version',review.judgment_version)">判断时规则</button>
          <button @click="$emit('version',review.base)">变更前版本</button>
          <button v-if="review.published" @click="$emit('version',review.published)">已发布版本</button>
          <button v-for="(ref,i) in review.refs" :key="ref" @click="$emit('source',ref,$event)">{{i===0?'原判断':i===1?'收盘说明':'证据 '+(i-1)}}</button>
        </div>
      </section>
      <button v-for="item in r.cases" :key="item.id" class="outline case-ref" @click="$emit('version',item.id)">{{item.path}} · {{item.version}}<ArrowUpRight/></button>
      <section v-if="approval" class="approval">
        <strong><ShieldCheck/> 确认{{verbs[approval.tool]??approval.tool}} · {{risks[approval.risk]}}</strong>
        <p>{{approval.path}} {{approval.base}} {{approval.line?'第 '+approval.line+' 行':''}}</p>
        <p>{{approval.reason}}</p>
        <p v-if="approval.tool==='read'">读取结果将发送至 {{approval.endpoint}}</p>
        <details><summary>查看完整提案</summary><pre>{{approval.preview}}</pre></details>
        <footer><button class="primary" :disabled="busy" @click="$emit('decide',true)">仅批准这次</button>
          <button class="outline" :disabled="busy" @click="$emit('decide',false)">拒绝</button></footer>
      </section>
      <div v-if="r.status==='failed'||r.status==='stopped'" class="notice" role="status">
        <span>{{r.error||(r.status==='stopped'?'已停止生成':'本轮生成失败')}}</span>
        <button v-if="r.status==='failed'" class="outline retry" :disabled="busy" @click="$emit('retry')"><RefreshCcw/>重试本轮</button>
      </div>
      <details v-if="r.memory_refs?.length" class="references">
        <summary>相关资料 · {{r.memory_refs.length}}</summary>
        <div class="links">
          <template v-for="(key,i) in r.memory_refs" :key="key">
            <button v-if="key.startsWith('trade:')" @click="$emit('trade',key.slice(6))">交易 {{i+1}}</button>
            <button v-else-if="key.startsWith('version:')||key.startsWith('reviews/')" @click="$emit('version',key.replace(/^version:/,''))">复盘 {{i+1}}</button>
            <button v-else-if="key.startsWith('material:')" @click="$emit('source',key,$event)">原图 {{i+1}}</button>
            <button v-else @click="$emit('source','message:'+key,$event)">对话 {{i+1}}</button>
          </template>
        </div>
      </details>
      <footer v-if="r.status!=='running'" class="message-actions">
        <IconButton v-if="r.text||assessment" label="复制回答" @click="copy"><Check v-if="copied==='已复制'"/><Clipboard v-else/></IconButton>
        <IconButton class="message-link" label="回到本轮提问" @click="$emit('locate',user.id??user.turn)"><LocateFixed/></IconButton>
        <IconButton v-if="logs" class="log-link" label="查看本轮调用链" @click="$emit('trace')"><Activity/></IconButton>
        <IconButton v-if="r.rules_id&&!assessment&&!review" class="rules-link" :label="'查看本轮交易系统 ' + (r.rules_version || '')" @click="$emit('version',r.rules_id)"><BookOpen/></IconButton>
        <small v-if="r.record_error" class="record-error">记录保存异常</small><small role="status">{{copied}}</small>
      </footer>
    </div>
  </article>
</template>
<style scoped>
.references{font-size:13px;color:var(--muted)}
.references summary{cursor:pointer}
article{overflow-wrap:anywhere;padding-block:12px 20px}
.message-source{display:grid;justify-items:end;gap:8px;outline:none}
.user-message{background:var(--hover);border-radius:18px 18px 4px 18px;padding:10px 16px;max-width:85%;font-size:var(--message-size,16px);line-height:1.65;white-space:pre-wrap}
.message-source:focus .user-message{box-shadow:0 0 0 2px var(--accent)}
.message-files,.reply-images,.links,footer,.notice{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.message-files{justify-content:end}
.reply{margin-top:22px}
.reply>*+*{margin-top:12px}
.reply :deep(:is(.stages,.actions) + :is(.stages,.actions,.pending)){margin-top:0}
.reply :deep(.actions + .presentation){margin-top:6px}
.reply .message-actions{margin-top:6px}
article:last-child .message-actions,.message-actions:has(.record-error){opacity:1}
.message-actions{gap:2px;opacity:0;transition:opacity .15s}
.message-actions .icon{width:30px;height:30px;min-height:30px}
.message-actions svg.lucide{width:16px;height:16px}
.reply:hover .message-actions,.reply:focus-within .message-actions,.message-actions:has([role=status]:not(:empty)){opacity:1}
@media (hover:none){.message-actions{opacity:1}}
.notice,.links{font-size:13px;color:var(--muted)}
.notice{justify-content:space-between}
[data-status=failed] .notice,.bad{color:var(--danger)}
.good{color:var(--success)}
.rule{display:flex;align-items:center;gap:10px;border-bottom:1px solid var(--border);padding:10px 0;flex-wrap:wrap}
.rule span{flex:1;min-width:100px}
.rule-ref,.links button{font-size:13px;padding:4px 7px;background:var(--hover)}
.rule-ref:hover,.links button:hover{color:var(--accent)}
.case-ref{margin-right:6px;max-width:100%}
.approval,.review{padding:18px;background:var(--surface);border:1px solid var(--border);border-radius:14px}
.approval{border-color:color-mix(in srgb,var(--accent) 38%,var(--surface))}
.approval strong{color:var(--accent)}
.approval pre{white-space:pre-wrap;max-height:36vh;overflow:auto}
.approval>*+*,.review>*+*,.assessment>*+*{margin-top:10px}
.review q{color:var(--muted)}
.before,.after{padding:5px 8px;margin:6px 0;border-radius:6px}
.before{background:#ac423610;text-decoration:line-through}
.after{background:#24724c12}
</style>
