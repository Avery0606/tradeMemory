import { ref, watch } from 'vue'

interface Preferences {
  palette: 'warm' | 'neutral'
  size: 15 | 16 | 18
  reduced: boolean
}

const storageKey = 'tradememory:appearance'
function read(): Preferences {
  const defaults: Preferences = { palette: 'warm', size: 16, reduced: false }
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) ?? '{}')
    return {
      palette: saved.palette === 'neutral' ? 'neutral' : 'warm',
      size: [15, 16, 18].includes(saved.size) ? saved.size : defaults.size,
      reduced: saved.reduced === true,
    }
  } catch { return defaults }
}

export function usePreferences() {
  const preferences = ref(read())
  const volatile = ref(false)
  watch(preferences, (value, previous) => {
    const root = document.documentElement
    root.dataset.palette = value.palette
    root.dataset.motion = value.reduced ? 'reduce' : 'system'
    root.style.setProperty('--message-size', value.size + 'px')
    if (!previous) return
    try {
      localStorage.setItem(storageKey, JSON.stringify(value))
      volatile.value = false
    } catch { volatile.value = true }
  }, { deep: true, immediate: true })
  return { preferences, volatile }
}
