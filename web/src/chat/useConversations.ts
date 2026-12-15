import { computed, onUnmounted, reactive, ref, watch } from 'vue'
import {preferences,speakReply} from '../settings/agentState'
import { api, desktop, onBridgeReady, type Summary, type Turn, type Material, type TradeRef, type Deletion } from '../bridge'

export interface SessionView {
  trade?:TradeRef
  restored?: string; turns: Turn[]; draft: string; busy: boolean
  attachments: Material[]; importing: number; importErrors: string[]
}

function readFile(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',', 2)[1] ?? '')
    reader.onerror = () => reject(new Error('文件已移动或无法读取'))
    reader.readAsDataURL(file)
  })
}

export function canSend(view?: SessionView) {
  return !!view && !view.busy && !view.importing && !!(view.draft.trim() || view.attachments.length)
}

export function useConversations() {
  const journalRevision=ref(0)
  const summaries = ref<Summary[]>([])
  const views = reactive<Record<string, SessionView>>({})
  const active = ref('')
  const ready = ref(false)
  const error = ref('')
  const failNext = ref(false)
  const view = computed(() => views[active.value])
  const running = computed(() => view.value?.turns.find(t => t.reply.status === 'running'))
  const polling = new Set<string>()
  const removing = new Set<string>()
  let closed = false
  let initializing = false
  let selection = 0

  function report(e: unknown) {
    error.value = String(e instanceof Error ? e.message : e)
  }

  function remember(summary: Summary) {
    summaries.value = [summary, ...summaries.value.filter(s => s.id !== summary.id)]
      .sort((a, b) => b.updated.localeCompare(a.updated))
  }

  async function editSession(id:string, title:string|null, pinned:boolean|null) {
    try {
      const updated = await api().update_session(id, title, pinned)
      if (summaries.value.some(s => s.id === id)) remember(updated)
    } catch (e) { report(e) }
  }

  function recoverDraft(id:string, turn:Turn) {
    const state = views[id]
    if (!state || !turn.reply.recovery || state.draft || state.importing || state.attachments.length) return
    state.trade = turn.user.trade
    state.draft = turn.user.text
    state.attachments = [...(turn.user.attachments ?? [])]
    state.restored = turn.user.turn
  }

  async function poll(id: string, turn: Turn) {
    const attempt = turn.reply.attempt
    if (polling.has(attempt)) return
    const isCurrent = () => turn.reply.status === 'running' && turn.reply.attempt === attempt
    polling.add(attempt)
    try {
      while (!closed && isCurrent()) {
        await new Promise(resolve => setTimeout(resolve, 120))
        if (closed || !views[id] || !isCurrent()) break
        const reply = await api().reply_state(id, turn.user.turn)
        if (isCurrent()) {
          const changed=reply.actions.some(a=>a.name==='trade_journal'&&a.status==='complete'
            && !turn.reply.actions.some(old=>old.id===a.id&&old.status==='complete'))
          turn.reply = reply
          if(reply.status==='complete'&&active.value===id&&!closed&&document.querySelector('.chat')?.getClientRects().length){
            speakReply(reply.text)
          }
          if(changed)journalRevision.value++
        }
      }
      recoverDraft(id, turn)
    } catch (e) {
      if (views[id] && !removing.has(id)) report(e)
    } finally {
      polling.delete(attempt)
    }
  }

  function cache(id: string, turns: Turn[]) {
    views[id] = { turns, draft: '', busy: false,
      attachments: [], importing: 0, importErrors: [] }
    for (const turn of views[id].turns) {
      if (turn.reply.status === 'running') void poll(id, turn)
    }
  }

  async function choose(id: string) {
    const request = ++selection
    try {
      if (!views[id]) {
        const { turns } = await api().get_session(id)
        if (!summaries.value.some(s => s.id === id)) return
        if (!views[id]) cache(id, turns)
      }
      if (request === selection) active.value = id
    } catch (e) { report(e) }
  }

  async function create() {
    const request = ++selection
    try {
      const summary = await api().create_session()
      remember(summary)
      cache(summary.id, [])
      if (request === selection) {active.value = summary.id;return summary.id}
    } catch (e) { report(e) }
  }

  async function removeSession(info: Deletion) {
    const id = info.id
    removing.add(id)
    const response = await api().delete_session(id, info.revision).finally(() => removing.delete(id))
    if (!response.deleted) throw new Error(response.error || '删除对话失败')
    const index = summaries.value.findIndex(s => s.id === id)
    summaries.value = summaries.value.filter(s => s.id !== id)
    if (active.value === id) {
      const next = summaries.value[index] ?? summaries.value.at(-1)
      active.value = ''
      if (next) await choose(next.id)
      else await create()
    }
    delete views[id]
    if (response.cleanup_pending) error.value = '会话已删除，部分运行记录未能清理。'
  }

  async function initialize() {
    if (!desktop()?.list_sessions || initializing) return
    initializing = true
    try {
      summaries.value = await api().list_sessions()
      if (summaries.value.length) await choose(summaries.value[0].id)
      else await create()
      ready.value = true
    } catch (e) { report(e) }
    finally { initializing = false }
  }

  async function importFiles(files: File[], session = active.value) {
    const state = views[session]
    if (!state || !files.length) return
    const imported: Material[] = []
    state.importing++
    try {
      for (const file of files) {
        try {
          const encoded = await readFile(file)
          imported.push(await api().import_material(file.name, encoded))
        } catch (e) {
          state.importErrors.push(file.name + '：' + (e instanceof Error ? e.message : String(e)))
        }
      }
    } finally {
      state.attachments.push(...imported)
      state.importing--
    }
  }

  function clearDraft(state: SessionView) {
    state.draft = ''
    state.attachments = []
    state.restored = undefined
  }

  async function send() {
    const id = active.value
    const state = views[id]
    if (running.value || !canSend(state)) return
    const { trade, draft: text, attachments } = state
    if(preferences.value?.visual===false&&attachments.some(f=>f.kind==='image')){
      state.importErrors=['请先在 Agent 中枢的感知输入中开启对话截图识别，或移除图片。']
      return
    }
    state.trade = undefined
    const fail = failNext.value
    clearDraft(state)
    state.busy = true
    failNext.value = false
    try {
      const { summary, user, reply } = await api().send(id, text, fail, attachments.map(m => m.id), false, trade?.id)
      remember(summary)
      state.turns.push({ user, reply })
      void poll(id, state.turns[state.turns.length - 1])
    } catch (e) {
      state.trade = trade
      state.draft = text + state.draft
      state.attachments.unshift(...attachments)
      report(e)
    } finally { state.busy = false }
  }

  async function control(turn: Turn, action: 'stop' | 'retry') {
    const id = active.value
    const state = views[id]
    if (state.busy) return
    state.busy = true
    try {
      turn.reply = action === 'stop'
        ? await api().stop(id, turn.user.turn, turn.reply.attempt)
        : await api().retry(id, turn.user.turn)
      if (action === 'retry' && state.restored === turn.user.turn && state.draft === turn.user.text &&
          state.attachments.map(f => f.id).join() === (turn.user.attachments ?? []).map(f => f.id).join()) {
        clearDraft(state)
      }
      if (turn.reply.status === 'running') void poll(id, turn)
      else recoverDraft(id, turn)
    } catch (e) { report(e) }
    finally { state.busy = false }
  }

  onBridgeReady(initialize)
  watch(active,()=>window.speechSynthesis?.cancel())
  onUnmounted(() => { closed = true;window.speechSynthesis?.cancel() })
  return { journalRevision, editSession, removeSession, views, summaries, active, view, ready, error, failNext, running, choose, create, send, control, importFiles }
}
