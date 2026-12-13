<script setup lang="ts">
import type {Change} from '../bridge'
defineProps<{rows:Change[];emphasize?:boolean}>()
</script>
<template>
  <div class="change-list" :class="{emphasize}">
    <strong v-for="kind in ['新增','修改','移除']" :key="kind">{{kind}} {{rows.filter(r=>r.kind===kind).length}}</strong>
    <div v-for="(row,i) in rows" :key="i">
      <del v-if="row.before">− {{row.before}}</del>
      <ins v-if="row.after">＋ {{row.after}}</ins>
    </div>
    <p v-if="!rows.length">没有正文差异</p>
  </div>
</template>
<style scoped>
.change-list{font-size:14px;line-height:1.75;overflow-wrap:anywhere}
strong{font-variant-numeric:tabular-nums;margin-right:16px;font-weight:500;color:var(--muted)}
.change-list>div{margin-top:8px}
del,ins{display:block;text-decoration:none;padding:6px 12px;white-space:pre-wrap;background:color-mix(in srgb,currentColor 6%,transparent)}
.emphasize>div{animation:changed .48s var(--ease)}
@keyframes changed{from{box-shadow:inset 3px 0 var(--accent);background:var(--tint)}}
del{color:var(--danger)}
ins{color:var(--success)}
</style>
