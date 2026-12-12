<script setup lang="ts">
import {computed,ref} from 'vue'
import {ArrowUpRight,ChevronDown,LibraryBig} from 'lucide-vue-next'
import type {Reply,TradeLink} from '../conversations'
import {money,tone} from '../journal/trades'

const props=defineProps<{actions:Reply['actions']}>()
defineEmits<{open:[id:string]}>()
const expanded=ref(false)
const rows=computed(()=>{
  const found=new Map<string,TradeLink>()
  for(const action of props.actions){
    if(action.status!=='complete'||action.name!=='trade_journal')continue
    for(const row of action.trades??[])found.set(row.trade_id,row)
    if(action.trade_id)found.delete(action.trade_id)
  }
  return [...found.values()]
})
</script>
<template>
  <section v-if="rows.length" class="trade-links" aria-label="相关复盘">
    <header><LibraryBig/>相关复盘 · {{rows.length}} 笔</header>
    <button v-for="row in expanded?rows:rows.slice(0,5)" :key="row.trade_id" @click="$emit('open',row.trade_id)">
      <span><strong>{{row.symbol}}</strong> {{row.side}} <time>{{row.day}}</time></span>
      <span :class="tone(row.pnl)">{{row.pnl==null?'盈亏未记':money(row.pnl)+' '+row.unit}}</span>
      <ArrowUpRight/>
    </button>
    <button v-if="rows.length>5" class="more" :aria-expanded="expanded" @click="expanded=!expanded">
      {{expanded?'收起':'展开其余 '+(rows.length-5)+' 笔'}}<ChevronDown/>
    </button>
  </section>
</template>
<style scoped>
.trade-links{max-width:560px;border:1px solid var(--border);border-radius:14px;background:var(--surface);font-size:13px;font-variant-numeric:tabular-nums}
header,button{display:flex;align-items:center;gap:8px;padding:10px 14px;color:var(--muted)}
button{border-top:1px solid var(--border);border-radius:0;text-align:left;width:100%;min-height:46px;transition:background .15s}
button:last-child{border-radius:0 0 14px 14px}
button:hover{background:var(--hover)}
button:hover svg{color:var(--accent);transform:translate(1px,-1px)}
svg.lucide{width:16px;height:16px;flex:none;transition:transform .15s}
button span:first-child{flex:1;min-width:0}
strong{color:var(--ink);font-size:14px}
time{display:inline-block;margin-inline:6px}
button span+span{max-width:47%;text-align:right}
.gain{color:var(--success)}.loss{color:var(--danger)}
.more{justify-content:center}
.more[aria-expanded=true] svg{transform:rotate(180deg)}
@media(max-width:600px){time{display:block;margin:2px 0 0}}
</style>
