<script setup lang="ts">
import type {Material,Presentation} from '../bridge'
import MaterialCard from '../materials/MaterialCard.vue'
import Changes from '../strategy/Changes.vue'
defineProps<{data:Presentation}>()
defineEmits<{trade:[id:string];open:[file:Material,event:MouseEvent,group:Material[]]}>()
</script>
<template>
  <div class="presentation">
    <button v-for="r in data.trades" :key="r.trade_id" @click="$emit('trade',r.trade_id)">
      <b>{{r.symbol}} {{r.side}}</b> · {{r.day}}
      <span>入场 {{r.entry??'未记'}}　出场 {{r.exit??'未记'}}</span>
      <span>盈亏 {{r.pnl??'未记'}} {{r.unit}}</span>{{r.note}}
    </button>
    <MaterialCard v-for="f in data.images" :key="f.id" :file="f" @open="$emit('open',f,$event,data.images!)"/>
    <section v-for="s in data.statistics" :key="s.unit">
      <b>{{s.known?s.pnl:'未记'}} {{s.unit}}</b> · 已记录盈亏 {{s.known}} / {{s.count}} 笔
      <div class="bar" v-if="s.known">
        <i :style="{width:s.wins/s.known*100+'%'}"/><i :style="{width:s.losses/s.known*100+'%'}"/>
      </div>
      盈利 {{s.wins}} · 亏损 {{s.losses}} · 持平 {{s.known-s.wins-s.losses}}
    </section>
    <section v-if="data.changes">策略 {{data.version}}<Changes :rows="data.changes"/></section>
  </div>
</template>
<style scoped>
.presentation{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(230px,100%),1fr));gap:12px;font-size:14px;line-height:1.75}
section,button{padding:14px;border:1px solid var(--border);border-radius:12px;text-align:left;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
button:hover{background:var(--hover)}
span{display:block;color:var(--muted)}
.bar{display:flex;height:6px;border-radius:4px;overflow:hidden;background:var(--border);margin:10px 0}
i{background:var(--success)}
i+i{background:var(--danger)}
.presentation :deep(.open-material){width:100%;max-width:none;height:180px}
.presentation :deep(img){object-fit:contain}
</style>
