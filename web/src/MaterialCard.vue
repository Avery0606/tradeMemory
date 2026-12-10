<script setup lang="ts">
import { ref, watch } from 'vue'
import type { Material } from './conversations'

const props = defineProps<{ file: Material; removable?: boolean }>()
defineEmits<{ open: [event: MouseEvent]; remove: [] }>()
const thumbnail = ref('')
watch(() => props.file, async (file, _, onCleanup) => {
  let visible = true
  onCleanup(() => { visible = false })
  thumbnail.value = ''
  if (file.kind === 'image') {
    try {
      const src = await window.pywebview!.api!.read_material(file.id, true)
      if (visible) thumbnail.value = src
    } catch { /* The original can still be opened from its filename. */ }
  }
}, { immediate: true })
</script>

<template>
  <div class="material-card" :data-material="file.id">
    <button class="open-material" :title="file.name" @click="$emit('open', $event)">
      <img v-if="thumbnail" :src="thumbnail" alt="">
      <span>{{ file.name }}</span>
      <small v-if="file.kind === 'text' && file.excerpt">{{ file.excerpt }}</small>
    </button>
    <button v-if="removable" class="remove-material" :aria-label="'移除 ' + file.name" @click="$emit('remove')">×</button>
  </div>
</template>
