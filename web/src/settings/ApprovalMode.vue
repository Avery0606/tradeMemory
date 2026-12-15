<script setup lang="ts">
import {onMounted,ref} from 'vue'
import {api} from '../bridge'
const mode = ref('')
const modeError = ref('')
const updatingMode = ref(false)
async function approvalMode(event?: Event) {
  const selector = event?.target as HTMLSelectElement | undefined
  updatingMode.value = true
  modeError.value = ''
  try { mode.value = await api().approval_mode(selector?.value) }
  catch {
    modeError.value = selector ? '更改失败，审批方式未更新。' : '未能读取审批方式。'
    if (selector) selector.value = mode.value
  } finally { updatingMode.value = false }
}
onMounted(()=>approvalMode())
</script>
<template>
  <label class="row">操作审批
    <select id="approval-mode" :value="mode" :disabled="updatingMode || !mode" @change="approvalMode">
      <option value="" disabled>未读取</option>
      <option value="ask">始终询问</option><option value="review">帮我审批</option>
    </select>
  </label>
  <p v-if="modeError" role="alert">{{ modeError }} <button class="outline" @click="approvalMode()">重试</button></p>
  <p>“帮我审批”允许 AI 放行低风险操作。高风险或无法判断时仍会询问你。</p>
  <p>读取 .env、删除生效策略仍需你批准。</p>
</template>
