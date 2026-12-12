<script setup lang="ts">
defineProps<{label:string}>()
</script>
<template>
  <button type="button" class="icon" :aria-label="label" :title="label"><slot/></button>
</template>
