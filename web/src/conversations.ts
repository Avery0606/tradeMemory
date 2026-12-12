import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'

export type Status = 'running' | 'complete' | 'failed' | 'stopped'
export interface Summary { pinned?:boolean; id: string; title: string; updated: string }
export interface Deletion {
  id:string; title:string; turns:number; documents:string[]; references:number; materials:number
  cited:number; running:boolean; waiting:boolean; revision:string
}
export interface Material {
  estimated?: number
  id: string; name: string; path: string; kind: 'text' | 'image'; line?: number; excerpt?: string
}
export type TradeRef = {id:string; label:string}
export type TradeLink = Pick<import('./journal/trades').Trade, 'trade_id'|'symbol'|'day'|'side'|'pnl'|'unit'>
interface UserMessage { trade?:TradeRef; created?: string; id?: string; turn: string; text: string; attachments?: Material[] }
export interface Version { id: string; path: string; version: string; hash: string | null }
export interface Snapshot extends Version { content: string; sources: string[] }
export interface Approval { id: string; tool: string; path: string; preview: string; reason: string; risk: string; base: string; endpoint: string; line?: number }
export interface Profile {
  id: string; label: string; model: string; base_url: string; has_key: boolean
  protocol: string; efforts: string[]; effort: string; limit: number | null
}
export interface Profiles { active: string; profiles: Profile[] }
export interface RequestLog {
  budget?: {estimated:number; reserve:number; limit?:number; summary?:string; sources?:{message:string; attempt:string}[]}
  id: string; kind: string; created: string; duration_ms?: number; first_ms?: number; status: string
  usage?: Record<string, any>; messages: {role: string; created: string; content: unknown; tool_calls?: unknown; tool_call_id?: string}[]
}
export interface RunLog {
  attempt: string; model: string; profile: string; effort: string; created: string; status: string
  total_ms: number; generation_ms: number; wait_ms: number; first_ms?: number; requests: RequestLog[]
  error?: string; actions: {id:string; name:string; status:string; result:string}[]; usage?: Record<string,number>
}
export interface Reply {
  context?: { profile:string; model:string; created:string; prompt:number|null; tools:number; compressed:number }
  recovery?: 'context' | 'balance'
  record_error?: boolean
  elapsed_ms?: number
  created?: string
  stages?: string[]
  thoughts?: Record<string,{text:string;summary:boolean}>
  source_images?: Material[]
  close_review?: { base: string; note_id?: string; published?: string; judgment_version: string; refs: string[]
    changes: { kind: string; rule: string; before: string; after: string; reason: string; quote: string }[] }
  assessment?: { version_id: string; outcome: string; checks: { rule: string; status: string; evidence: string; image: string }[]; question: string }
  cases?: Pick<Version, "id" | "path" | "version">[]
  approval?: Approval
  rules_path?: string
  rules_id?: string
  rules_version?: string
  model?: string
  turn: string; attempt: string; text: string; status: Status; error?: string
  actions: { trades?:TradeLink[]; text_offset?:number; trade_id?:string; detail?: string; id?: string; decision?: string; path?: string; reason?: string; base?: string; version?: string; source?: string; line?: number; risk?: string; name: string; status: Status | "waiting"; result: string }[]
}
export interface Turn { user: UserMessage; reply: Reply }
interface Api {
  list_trades():Promise<import("./journal/trades").Trade[]>
  deletion_preview(session:string): Promise<Deletion | null>
  delete_session(session:string, revision:string): Promise<{deleted?:boolean; cleanup_pending?:boolean; error?:string}>
  model_profiles(): Promise<Profiles>
  update_profile(action: string, values: Partial<Profile> & {key?: string}): Promise<Profiles | {error: string}>
  run_records(session: string, turn: string): Promise<RunLog[]>
  versions(): Promise<Version[]>
  open_version(id: string): Promise<Snapshot>
  open_source(ref: string): Promise<{evidence?:string; attachments?:Material[]; material?: Material; line?: number; session?: string; message?: string}>
  approval_mode(mode?: string): Promise<string>
  decide_file(id: string, turn: string, attempt: string, permit: string, approved: boolean): Promise<{error?: string}>
  model_settings(): Promise<ModelSettings>
  save_model_settings(url: string, model: string, key: string): Promise<ModelSettings | {error: string}>
  probe_model(kind: string): Promise<{ok: boolean; message: string}>
  echo(value: string): Promise<string>
  update_session(id:string, title:string|null, pinned:boolean|null): Promise<Summary>
  generate_title(id:string): Promise<Summary | {error:string}>
  list_sessions(): Promise<Summary[]>
  create_session(): Promise<Summary>
  get_session(id: string): Promise<{ summary: Summary; turns: Turn[] }>
  import_material(name: string, encoded: string): Promise<Material>
  read_material(id: string, thumbnail: boolean): Promise<string>
  send(id: string, text: string, fail: boolean, attachments: string[], judgment: boolean, tradeId?:string): Promise<Turn & { summary: Summary }>
  reply_state(id: string, turn: string): Promise<Reply>
  stop(id: string, turn: string, attempt: string): Promise<Reply>
  retry(id: string, turn: string): Promise<Reply>
}
export interface ModelSettings { base_url: string; model: string; has_key: boolean }
declare global {
  interface Window { pywebview?: { api?: Api } }
}

export interface SessionView {
  trade?:TradeRef
  restored?: string; turns: Turn[]; draft: string; selected: string; busy: boolean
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
  const selected = computed(() => view.value?.turns.find(t => t.user.turn === view.value.selected))
  const api = () => window.pywebview!.api!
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
    polling.add(attempt)
    try {
      while (!closed && turn.reply.status === 'running' && turn.reply.attempt === attempt) {
        await new Promise(resolve => setTimeout(resolve, 120))
        if (closed || !views[id] || turn.reply.status !== 'running' || turn.reply.attempt !== attempt) break
        const reply = await api().reply_state(id, turn.user.turn)
        if (turn.reply.status === 'running' && turn.reply.attempt === attempt) {
          const changed=reply.actions.some(a=>a.name==='trade_journal'&&a.status==='complete'
            && !turn.reply.actions.some(old=>old.id===a.id&&old.status==='complete'))
          turn.reply = reply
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
    views[id] = { turns, draft: '', selected: turns.at(-1)?.user.turn ?? '', busy: false,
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

  async function importFiles(files: File[], session = active.value) {
    const state = views[session]
    if (!state || !files.length) return
    state.importing++
    try {
      for (const file of files) {
        try {
          const encoded = await readFile(file)
          state.attachments.push(await api().import_material(file.name, encoded))
        } catch (e) {
          state.importErrors.push(file.name + '：' + (e instanceof Error ? e.message : String(e)))
        }
      }
    } finally { state.importing-- }
  }

  async function send() {
    const id = active.value
    const state = views[id]
    if (!state || state.busy || state.importing || running.value || (!state.draft.trim() && !state.attachments.length)) return
    const trade = state.trade
    state.trade = undefined
    const text = state.draft
    const fail = failNext.value
    const attachments = state.attachments
    state.attachments = []
    state.busy = true
    state.draft = ''
    state.restored = undefined
    failNext.value = false
    try {
      const { summary, user, reply } = await api().send(id, text, fail, attachments.map(m => m.id), false, trade?.id)
      remember(summary)
      state.turns.push({ user, reply })
      state.selected = user.turn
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
        state.draft = ''
        state.attachments = []
        state.restored = undefined
      }
      state.selected = turn.user.turn
      if (turn.reply.status === 'running') void poll(id, turn)
      else recoverDraft(id, turn)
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
  return { journalRevision, editSession, removeSession, views, summaries, active, view, ready, error, failNext, running, selected, choose, create, send, control, importFiles }
}
