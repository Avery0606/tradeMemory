<script setup lang="ts">
import {nextTick,ref} from 'vue'
const confirmDialog = ref<HTMLDialogElement>()
const confirmation = ref<{ title: string; detail: string; action: string; accept: () => void }>()
async function confirm(title: string, detail: string, action: string, accept: () => void) {
  confirmation.value = { title, detail, action, accept }
  await nextTick()
  confirmDialog.value?.showModal()
}
function dismiss(accept=false){
  const action=confirmation.value?.accept
  confirmation.value=undefined
  confirmDialog.value?.close()
  if(accept)action?.()
}
defineExpose({confirm})
</script>
<template>
  <dialog class="confirm-settings" ref="confirmDialog" aria-labelledby="settings-confirm-title" @keydown.esc.stop.prevent="dismiss()" @cancel.prevent="dismiss()">
    <template v-if="confirmation">
      <h2 id="settings-confirm-title">{{ confirmation.title }}</h2>
      <p>{{ confirmation.detail }}</p>
      <div>
        <button class="outline" autofocus @click="dismiss()">取消</button>
        <button class="primary" @click="dismiss(true)">{{ confirmation.action }}</button>
      </div>
    </template>
  </dialog>
</template>
<style scoped>
.confirm-settings h2{font-size:19px}
.confirm-settings p{font-size:14px;color:var(--muted)}
.confirm-settings { width: min(390px, 94vw); padding: 24px; overflow-wrap: anywhere }
.confirm-settings > div { margin-top: 20px; display: flex; gap: 10px; justify-content: flex-end }
.confirm-settings .primary { background: var(--danger) }
</style>
