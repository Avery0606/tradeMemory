<script setup lang="ts">
import { highlight } from '../ui/motion'
import { api, type Material } from '../bridge'
import {computed,ref,nextTick,watch} from 'vue'
import {ChevronLeft,ChevronRight,Images,MessageSquareText,X,LibraryBig,RefreshCw} from 'lucide-vue-next'
import IconButton from '../ui/IconButton.vue'
import {dateKey, pad} from '../format'
import {grouped,money,number,stats,tone,type Trade} from './trades'
import Metric from './Metric.vue'
import TradeImage from './TradeImage.vue'
import Performance from './Performance.vue'

const emit=defineEmits<{chat:[trade?:Trade];locate:[session:string,turn:string];open:[file:Material,event:MouseEvent,group:Material[]]}>()
const rows=ref<Trade[]>([]),busy=ref(false),error=ref('')
const tab=ref(0),period=ref(3),unit=ref(''),filter=ref(0),order=ref(0),query=ref(''),day=ref(''),symbol=ref('')
const month=ref(dateKey(new Date()).slice(0,7))
const units=computed(()=>Array.from(new Set(rows.value.map(r=>r.unit))))
const current=ref<Trade>(),dialog=ref<HTMLDialogElement>(),image=ref(0)
const file=computed(()=>current.value?.files[image.value])
const limit=ref(24)
let generation=0
defineProps<{sessions:string[]}>()
async function load(id?:string){
  const key=++generation
  busy.value=true
  error.value=''
  try{
    const list=await api().list_trades()
    if(key!==generation)return
    rows.value=list
    if(current.value){
      const updated=list.find(r=>r.trade_id===current.value?.trade_id)
      if(!updated)dialog.value?.close()
      else current.value=updated
    }
    if(!units.value.includes(unit.value))unit.value=units.value.includes('USDT')?'USDT':units.value[0]??''
    if(id){
      const target=list.find(r=>r.trade_id===id)
      if(!target){error.value='这笔交易已删除或不存在。';return}
      unit.value=target.unit
      tab.value=0
      period.value=3
      clear()
      await nextTick()
      limit.value=Math.max(24,filtered.value.findIndex(r=>r.trade_id===id)+1)
      busy.value=false
      await nextTick()
      document.getElementById('trade-'+id)?.focus()
      show(target)
    }
  }catch{if(key===generation)error.value='复盘库读取失败，请重试。'}
  finally{if(key===generation)busy.value=false}
}
defineExpose({load})
function returned(){
  if(dialog.value?.open)return
  const tile=document.getElementById('trade-'+current.value?.trade_id)
  current.value=undefined
  if(tile && tile.getClientRects().length)highlight(tile.querySelector('.body'))
}
function show(row:Trade){
  current.value=row
  image.value=Math.max(0,row.files.findIndex(f=>f.id===row.cover))
  dialog.value?.showModal()
  dialog.value!.scrollTop=0
  nextTick(()=>{if(current.value?.trade_id===row.trade_id&&row.note)highlight(dialog.value?.querySelector('.trade-note'))})
}
function shift(n:number){
  const d=new Date(month.value+'-01T12:00:00')
  d.setMonth(d.getMonth()+n)
  month.value=dateKey(d).slice(0,7)
}
const selected=computed(()=>{
  const today=new Date()
  const week=new Date(today)
  week.setDate(today.getDate()-(today.getDay()+6)%7)
  const now=dateKey(today)
  const start=[dateKey(week),now.slice(0,7)+'-01',now.slice(0,4)+'-01',''][period.value]
  return rows.value.filter(r=>r.unit===unit.value&&(tab.value===1?r.day.startsWith(month.value):
    r.day>=start&&(!start||r.day<=now)))
})
const summary=computed(()=>stats(tab.value===0?filtered.value:selected.value))
const calendar=computed(()=>{
  const date=new Date(month.value+'-01T12:00:00')
  const offset=(date.getDay()+6)%7
  date.setMonth(date.getMonth()+1,0)
  const groups=grouped(selected.value,'day')
  const max=Math.max(...groups.map(d=>Math.abs(d.net??0)),0.00000001)
  return Array.from({length:date.getDate()},(_,i)=>{
    const key=month.value+'-'+pad(i+1)
    const data=groups.find(d=>d.key===key)
    return {key,data,style:{gridColumn:i===0?String(offset+1):undefined,
      '--heat':(data?.net?7+Math.abs(data.net)/max*19:0)+'%'}}
  })
})
function clear(){
  day.value=symbol.value=query.value=''
  order.value=filter.value=0
}
function drill(date:string,ticker=''){
  tab.value=0
  if(date)period.value=3
  clear()
  day.value=date
  symbol.value=ticker
}
function switchTab(index:number){
  tab.value=index
  clear()
}
const filtered=computed(()=>{
  const term=query.value.trim().toLowerCase()
  const list=selected.value.filter(r=>(!day.value||day.value===r.day)&&(!symbol.value||symbol.value===r.symbol)
    &&[true,(r.pnl??0)>0,(r.pnl??0)<0,!r.files.length,r.pnl==null][filter.value]
    &&[r.symbol,r.note,...r.tags].join(' ').toLowerCase().includes(term))
  if(order.value)list.sort((a,b)=>a.pnl==null?Number(b.pnl!=null):b.pnl==null?-1:(a.pnl-b.pnl)*(order.value===1?-1:1))
  return list
})
watch(filtered,()=>limit.value=24)
</script>
<template>
  <main class="journal">
    <header class="bar"><slot/><h1>复盘库</h1>
      <IconButton label="刷新复盘库" :disabled="busy" @click="load()"><RefreshCw/></IconButton>
      <button class="primary" @click="emit('chat')"><MessageSquareText/>对话记单</button>
    </header>
    <div class="content">
      <p v-if="error" role="alert">{{error}}</p>
      <div v-if="!rows.length" class="zero">
        <LibraryBig/><h2>{{busy?'正在读取交易':error?'暂无可展示的交易':'记下第一笔交易'}}</h2>
        <p v-if="!busy&&!error">在对话中发来行情截图，告诉我入场价、出场价和盈亏。</p>
        <button v-if="!busy" class="outline" @click="error?load():emit('chat')">{{error?'重新读取':'去对话记单'}}</button>
      </div>
      <template v-else>
        <div class="bar controls">
          <div class="tabs"><button v-for="(label,i) in ['交易收藏','盈亏日历','数据分析']" :key="label" :aria-pressed="tab===i" @click="switchTab(i)">{{label}}</button></div>
          <div class="bar range">
            <select v-if="units.length>1" v-model="unit" aria-label="盈亏单位" @change="clear"><option v-for="u in units" :key="u">{{u}}</option></select>
            <template v-if="tab===1">
              <IconButton label="上个月" @click="shift(-1)"><ChevronLeft/></IconButton>{{month}}
              <IconButton label="下个月" @click="shift(1)"><ChevronRight/></IconButton>
            </template>
            <select v-else v-model="period" aria-label="统计范围" @change="clear"><option v-for="(p,i) in ['本周','本月','今年','全部时间']" :key="p" :value="i">{{p}}</option></select>
          </div>
        </div>
        <section class="metrics" aria-label="所选期间交易统计">
          <div><small>累计净盈亏 · {{unit}}</small><Metric :value="summary.net" format="money" :class="tone(summary.net)"/></div>
          <div><small>胜率</small><Metric :value="summary.rate" format="percent"/></div>
          <div title="平均盈利 ÷ 平均亏损绝对值"><small>盈亏比</small><Metric :value="summary.ratio"/></div>
          <div><small>交易笔数</small><Metric :value="summary.total" format="count"/></div>
        </section>
        <small class="caption"><template v-if="!tab&&(day||symbol||filter||query)">当前筛选 · </template>{{summary.wins}} 胜 · {{summary.losses}} 负 · {{summary.known-summary.wins-summary.losses}} 平<template v-if="summary.total>summary.known"> · {{summary.total-summary.known}} 笔盈亏未知，未计入收益与胜率</template></small>
        <section v-if="tab===1" class="calendar">
          <small v-for="w in '一二三四五六日'" :key="w">周{{w}}</small>
          <button v-for="(cell,i) in calendar" :key="cell.key" :style="cell.style" :disabled="!cell.data" :class="tone(cell.data?.net)"
            :aria-label="cell.key+' '+(cell.data?money(cell.data.net)+' '+unit+' '+cell.data.total+'笔':'无交易')" @click="drill(cell.key)">
            <span>{{i+1}}</span><template v-if="cell.data"><b :title="money(cell.data.net)">{{money(cell.data.net)}}</b><small>{{cell.data.total}} 笔</small></template>
          </button>
        </section>
        <Performance v-else-if="tab===2" :rows="selected" :unit="unit" @filter="drill('',$event)"/>
        <section v-else>
          <div class="bar filters">
            <button v-if="day||symbol" class="outline date-selection" title="清除筛选" @click="clear">{{day||symbol}} <X/></button>
            <input v-model="query" type="search" aria-label="搜索交易" placeholder="搜索品种、标签、笔记"/>
            <select v-model="filter" aria-label="交易筛选"><option v-for="(f,i) in ['全部交易','盈利','亏损','无截图','盈亏未知']" :key="f" :value="i">{{f}}</option></select>
            <select v-model="order" aria-label="交易排序"><option v-for="(o,i) in ['最近交易','盈利最高','亏损最多']" :key="o" :value="i">{{o}}</option></select>
          </div>
          <div v-if="!filtered.length" class="zero">没有匹配的交易<button class="outline" @click="clear();period=3">清除筛选</button></div>
          <TransitionGroup tag="div" name="cards" class="gallery">
            <button v-for="r in filtered.slice(0,limit)" :id="'trade-'+r.trade_id" :key="r.trade_id" :class="{source:current?.trade_id===r.trade_id}" class="tile" @click="show(r)">
              <TradeImage :row="r" :file="r.cover||r.files[0]?.id"/>
              <span v-if="r.files.length>1" class="count"><Images/> {{r.files.length}}</span>
              <div class="body">
                <div class="bar"><h3>{{r.symbol}}</h3><small v-if="r.side">做{{r.side}}</small><b :class="tone(r.pnl)">{{money(r.pnl)}}</b></div>
                <div class="prices"><span><small>入场价</small>{{number(r.entry,8)}}</span><span><small>出场价</small>{{number(r.exit,8)}}</span></div>
                <div class="bar tail"><small>{{r.tags.join(' · ')||r.note||'未添加笔记'}}</small><small>{{r.day}}</small></div>
              </div>
            </button>
          </TransitionGroup>
          <button class="outline more" v-if="filtered.length>limit" @click="limit+=24">查看更多交易</button>
        </section>
      </template>
    </div>
    <dialog ref="dialog" aria-label="交易详情" @close="returned">
      <template v-if="current">
        <header class="bar"><h2>{{current.symbol}} {{current.side?'· 做'+current.side:''}}</h2><IconButton label="关闭交易详情" @click="dialog?.close()"><X/></IconButton></header>
        <button v-if="file" class="large" aria-label="查看原图" @click="emit('open',file,$event,current.files)"><TradeImage :row="current" :file="file.id" full/></button>
        <TradeImage v-else :row="current" full/>
        <div v-if="current.files.length>1" class="strip">
          <button v-for="(f,i) in current.files" :key="f.id" :aria-pressed="i===image" :aria-label="'第'+(i+1)+'张截图'" @click="image=i"><TradeImage :row="current" :file="f.id"/></button>
        </div>
        <div class="bar result"><span>{{current.day}}</span><b :class="tone(current.pnl)">{{money(current.pnl)}} {{current.unit}}</b></div>
        <div class="prices"><span><small>入场价</small>{{number(current.entry,8)}}</span><span><small>出场价</small>{{number(current.exit,8)}}</span></div>
        <small v-if="current.tags.length">{{current.tags.join(' · ')}}</small><p class="trade-note">{{current.note||'未添加复盘笔记'}}</p>
        <small v-if="current.images.length>current.files.length">部分原图暂不可用。</small>
        <footer class="bar"><button v-if="sessions.includes(current.session)" class="outline" @click="dialog?.close();emit('locate',current.session,current.turn)">查看原对话</button>
          <small v-else>原对话已删除</small>
          <button class="primary" @click="dialog?.close();emit('chat',current)"><MessageSquareText/>让 AI 编辑</button></footer>
      </template>
    </dialog>
  </main>
</template>
<style scoped src="./journal.css"></style>
