import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'

export type Status = 'running' | 'complete' | 'failed' | 'stopped'
interface Summary { id: string; title: string; updated: string }
interface UserMessage { turn: string; text: string }
export interface Reply {
  turn: string; attempt: string; text: string; status: Status; error?: string
  actions: { name: string; status: Status; result: string }[]
}
export interface Turn { user: UserMessage; reply: Reply }
interface Api {
  echo(value: string): Promise<string>
  list_sessions(): Promise<Summary[]>
  create_session(): Promise<Summary>
  get_session(id: string): Promise<{ summary: Summary; turns: Turn[] }>
  send(id: string, text: string, fail: boolean): Promise<Turn & { summary: Summary }>
  reply_state(id: string, turn: string): Promise<Reply>
  stop(id: string, turn: string, attempt: string): Promise<Reply>
  retry(id: string, turn: string): Promise<Reply>
}
declare global {
  interface Window { pywebview?: { api?: Api } }
}

interface SessionView {
  turns: Turn[]; draft: string; selected: string; busy: boolean
}

export function useConversations() {
  const summaries = ref<Summary[]>([])
  const views = reactive<Record<string, SessionView>>({})
  const active = ref('')
  const ready = ref(false)
  const error = ref('')
  const failNext = ref(false)
  const view = computed(() => views[active.value])
  const running = computed(() => view.value?.turns.find(t => t.reply.status === 'running'))
  const selected = computed(() => view.value?.turns.find(t => t.user.turn === view.value.selected))
  const api = () => window.pywebview!.api!
  const polling = new Set<string>()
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

  async function poll(id: string, turn: Turn) {
    const attempt = turn.reply.attempt
    if (polling.has(attempt)) return
    polling.add(attempt)
    try {
      while (!closed && turn.reply.status === 'running' && turn.reply.attempt === attempt) {
        await new Promise(resolve => setTimeout(resolve, 120))
        if (closed || turn.reply.status !== 'running' || turn.reply.attempt !== attempt) break
        const reply = await api().reply_state(id, turn.user.turn)
        if (turn.reply.status === 'running' && turn.reply.attempt === attempt) turn.reply = reply
      }
    } catch (e) {
      report(e)
    } finally {
      polling.delete(attempt)
    }
  }

  function cache(id: string, turns: Turn[]) {
    views[id] = { turns, draft: '', selected: turns.at(-1)?.user.turn ?? '', busy: false }
    for (const turn of views[id].turns) {
      if (turn.reply.status === 'running') void poll(id, turn)
    }
  }

  async function choose(id: string) {
    const request = ++selection
    try {
      if (!views[id]) {
        const { turns } = await api().get_session(id)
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
      if (request === selection) active.value = summary.id
    } catch (e) { report(e) }
  }

  async function initialize() {
    if (!window.pywebview?.api?.list_sessions || initializing) return
    initializing = true
    try {
      summaries.value = await api().list_sessions()
      if (summaries.value.length) await choose(summaries.value[0].id)
      else await create()
      ready.value = true
    } catch (e) { report(e) }
    finally { initializing = false }
  }

  async function send() {
    const id = active.value
    const state = views[id]
    if (!state || state.busy || running.value || !state.draft.trim()) return
    const text = state.draft
    const fail = failNext.value
    state.busy = true
    state.draft = ''
    failNext.value = false
    try {
      const { summary, user, reply } = await api().send(id, text, fail)
      remember(summary)
      state.turns.push({ user, reply })
      state.selected = user.turn
      void poll(id, state.turns[state.turns.length - 1])
    } catch (e) {
      state.draft = text + state.draft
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
      state.selected = turn.user.turn
      if (turn.reply.status === 'running') void poll(id, turn)
    } catch (e) { report(e) }
    finally { state.busy = false }
  }

  onMounted(() => {
    window.addEventListener('pywebviewready', initialize)
    void initialize()
  })
  onUnmounted(() => {
    closed = true
    window.removeEventListener('pywebviewready', initialize)
  })
  return { summaries, active, view, ready, error, failNext, running, selected, choose, create, send, control }
}
