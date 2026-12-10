<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import BridgeProbe from './BridgeProbe.vue'

const wide = window.matchMedia('(min-width: 1200px)')
const narrow = window.matchMedia('(max-width: 799px)')
const actionsOpen = ref(wide.matches)
const navigationOpen = ref(false)
const draft = ref<HTMLTextAreaElement>()
const navToggle = ref<HTMLButtonElement>()
const actionToggle = ref<HTMLButtonElement>()
const navClose = ref<HTMLButtonElement>()
const actionClose = ref<HTMLButtonElement>()

function updateWidths() {
  actionsOpen.value = wide.matches
  navigationOpen.value = false
}

async function toggleNavigation() {
  navigationOpen.value = !navigationOpen.value
  actionsOpen.value = false
  await nextTick()
  ;(navigationOpen.value ? navClose : navToggle).value?.focus()
}

async function toggleActions() {
  actionsOpen.value = !actionsOpen.value
  navigationOpen.value = false
  await nextTick()
  ;(actionsOpen.value ? actionClose : actionToggle).value?.focus()
}

function dismissOverlay(event: KeyboardEvent) {
  if (event.key !== 'Escape') return
  if (navigationOpen.value) void toggleNavigation()
  else if (actionsOpen.value && !wide.matches) void toggleActions()
}

onMounted(() => {
  wide.addEventListener('change', updateWidths)
  narrow.addEventListener('change', updateWidths)
  window.addEventListener('keydown', dismissOverlay)
  draft.value?.focus()
})
onUnmounted(() => {
  wide.removeEventListener('change', updateWidths)
  narrow.removeEventListener('change', updateWidths)
  window.removeEventListener('keydown', dismissOverlay)
})
</script>

<template>
  <div class="workspace" :class="{ 'actions-open': actionsOpen, 'nav-open': navigationOpen }">
    <aside id="navigation" aria-label="会话侧栏">
      <header class="brand">
        <i class="brandmark" aria-hidden="true"><b/><b/><b/></i>
        <strong>TradeMemory</strong>
        <button id="close-navigation" ref="navClose" class="icon" aria-label="收起会话栏" @click="toggleNavigation">×</button>
      </header>
      <button class="new-chat outline" disabled>＋ 新对话</button>
      <div class="nav-label">最近会话</div>
      <nav aria-label="会话历史"><span class="current">新对话</span></nav>
      <footer>
        <span class="workspace-label">个人工作区</span>
        <BridgeProbe/>
      </footer>
    </aside>
    <main>
      <header class="topbar">
        <div class="heading">
          <button id="nav-toggle" ref="navToggle" class="icon" aria-controls="navigation" :aria-expanded="navigationOpen" aria-label="打开会话栏" @click="toggleNavigation">☰</button>
          <div><p class="breadcrumb">个人工作区　/　对话</p><h1>新对话</h1></div>
        </div>
        <button id="inspector-toggle" ref="actionToggle" class="outline" aria-controls="inspector" :aria-expanded="actionsOpen" @click="toggleActions">
          {{ actionsOpen ? '收起动作栏' : '本轮动作' }}
        </button>
      </header>
      <section id="stream" aria-label="对话消息">
        <div class="empty">
          <i class="brandmark" aria-hidden="true"><b/><b/><b/></i>
          <h2>聊聊这笔交易</h2>
          <p>贴一张行情截图，或写下刚才的交易观察。</p>
        </div>
      </section>
      <div class="compose-wrap">
        <div id="composer">
          <textarea id="draft" ref="draft" rows="1" aria-label="消息" placeholder="发一张行情截图，或说说这笔交易"></textarea>
          <div class="compose-tools">
            <button disabled>＋ 附件</button>
            <button class="send" disabled>发送 ↑</button>
          </div>
        </div>
      </div>
    </main>
    <aside v-show="actionsOpen" id="inspector" aria-label="本轮动作">
      <header><h2>本轮动作</h2><button id="close-inspector" ref="actionClose" class="icon" aria-label="收起本轮动作" @click="toggleActions">›</button></header>
      <p>发出消息后，可以在这里查看 Agent 读取的资料、核对的规则和引用的来源。</p>
    </aside>
  </div>
</template>
