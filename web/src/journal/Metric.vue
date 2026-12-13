<script setup lang="ts">
import {money,number} from './trades'
defineProps<{value:number|null;format?:'money'|'percent'|'count'}>()
</script>
<template>
  <strong>{{format==='money'?money(value):number(value,format==='count'?0:2)}}{{format==='percent'&&value!=null?'%':''}}</strong>
</template>
