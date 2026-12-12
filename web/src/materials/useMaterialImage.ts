import { ref, watch } from 'vue'
import { api } from '../bridge'

export function useMaterialImage(id: () => string | undefined, thumbnail = () => true) {
  const src = ref('')
  const loading = ref(false)
  watch(id, async (value, _, cleanup) => {
    src.value = ''
    loading.value = !!value
    if (!value) return
    let current = true
    cleanup(() => { current = false })
    try {
      const url = await api().read_material(value, thumbnail())
      if (current) src.value = url
    } catch { /* Leave the fallback visible when a file is missing. */ }
    finally { if (current) loading.value = false }
  }, { immediate: true })
  return { src, loading }
}
