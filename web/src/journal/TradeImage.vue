<script setup lang="ts">
import { useMaterialImage } from '../materials/useMaterialImage'
import type {Trade} from './trades'
const props=defineProps<{row:Trade;file?:string;full?:boolean}>()
const { src } = useMaterialImage(() => props.file, () => !props.full)
</script>
<template>
  <div class="art" :class="{photo:src,full}">
    <img v-if="src" :alt="row.symbol+' 行情截图'" :src="src"/>
    <template v-else><b>{{row.symbol}}</b><span>{{row.day}} {{row.side?' · 做'+row.side:''}}</span></template>
  </div>
</template>
<style scoped>
.art{aspect-ratio:1.6;overflow:hidden;position:relative;display:grid;place-content:center;text-align:center;background:linear-gradient(135deg,#d9e4dc,#f1f0df);color:#345247}
.art b{font:600 clamp(21px,4cqw,52px)/1.2 Georgia;overflow-wrap:anywhere;letter-spacing:-.04em}
.art span{margin-top:10px;font-size:12px;letter-spacing:1px}
.photo{background:#242823}
img{position:absolute;width:100%;height:100%;object-fit:contain;inset:0;transition:transform .32s var(--ease)}
.tile:hover img{transform:scale(1.025)}
.full{max-height:44vh;border-radius:12px;width:100%}
</style>
