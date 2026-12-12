<script setup lang="ts">
import { ref, watch } from 'vue'
import { FileText, Image, X } from 'lucide-vue-next'
import type { Material } from './conversations'
import IconButton from './ui/IconButton.vue'

const props = defineProps<{ file: Material; removable?: boolean }>()
defineEmits<{ open: [event: MouseEvent]; remove: [] }>()
const thumbnail = ref('')
const loading = ref(false)
watch(() => props.file.id, async (id, _, onCleanup) => {
  let visible = true
  onCleanup(() => { visible = false })
  thumbnail.value = ''
  loading.value = props.file.kind === 'image'
  if (loading.value) {
    try {
      const src = await window.pywebview!.api!.read_material(id, true)
      if (visible) thumbnail.value = src
    } catch { /* The full image can still be opened via the file icon. */ }
    finally { if (visible) loading.value = false }
  }
}, { immediate: true })
</script>

<template>
  <div class="material-card" :class="{ removable, picture: file.kind === 'image' }" :data-material="file.id">
    <button class="open-material" type="button" :title="file.name" :aria-label="'预览 ' + file.name" @click="$emit('open', $event)">
      <img v-if="thumbnail" :src="thumbnail" alt="" @error="thumbnail = ''">
      <template v-else-if="file.kind === 'image'">
        <Image :size="22" :class="{ loading }"/>
        <span v-if="!loading && !removable">{{ file.name }}</span>
      </template>
      <template v-else>
        <FileText :size="20" />
        <span>{{ file.name }}<small v-if="file.excerpt">{{ file.excerpt }}</small></span>
      </template>
    </button>
    <IconButton v-if="removable" class="remove-material" :label="'移除 ' + file.name" @click="$emit('remove')"><X :size="14" /></IconButton>
  </div>
</template>

<style scoped>
.material-card { display: flex; position: relative; flex: none; max-width: 100%; min-width: 0 }
.open-material { display: flex; align-items: center; gap: 10px; text-align: left; background: var(--surface); border-radius: 12px; border: 1px solid var(--border); min-width: 0; max-width: 236px; overflow: hidden; color: var(--ink); padding: 10px 14px; font-size: 13px; transition: background .16s, border-color .16s }
.open-material:hover { border-color: var(--muted) }
.open-material svg { color: var(--muted); flex: none }
.open-material span, .open-material small { display: block; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis }
.open-material small { font-size: 12px; color: var(--muted); margin-top: 3px }
.removable .open-material { height: 64px; padding-right: 26px }
.picture .open-material { justify-content: center; width: min(174px, 42vw); height: 116px; padding: 0; background: var(--sidebar); color: var(--muted) }
.removable.picture .open-material { width: 72px; height: 64px }
.open-material img { width: 100%; height: 100%; object-fit: cover; transition: transform 230ms }
.open-material:hover img { transform: scale(1.035) }
.remove-material.icon { position: absolute; top: 3px; right: 3px; width: 22px; min-width: 22px; height: 22px; padding: 0; border-radius: 50%; color: white; background: #171815c9; transition: opacity .16s, background .16s }
.remove-material.icon:hover { background: var(--danger) }
.loading { animation: pulse 1.2s ease-in-out infinite alternate }
@keyframes pulse { from { opacity: .35 } }
@media (hover: hover) {
  .material-card:not(:hover):not(:focus-within) .remove-material { opacity: 0 }
}
</style>
