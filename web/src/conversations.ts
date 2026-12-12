import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'

export type Status = 'running' | 'complete' | 'failed' | 'stopped'
interface Summary { id: string; title: string; updated: string }
export interface Material {
  id: string; name: string; path: string; kind: 'text' | 'image'; line?: number; excerpt?: string
}
interface UserMessage { created?: string; id?: string; turn: string; text: string; attachments?: Material[] }
export interface Version { id: string; path: string; version: string; hash: string | null }
export interface Snapshot extends Version { content: string; sources: string[] }
export interface Approval { id: string; tool: string; path: string; preview: string; reason: string; risk: string; base: string; endpoint: string; line?: number }
export interface Profile {
  id: string; label: string; model: string; base_url: string; has_key: boolean
  protocol: string; efforts: string[]; effort: string; limit: number | null
}
export interface Profiles { active: string; profiles: Profile[] }
export interface RequestLog {
  id: string; kind: string; created: string; duration_ms?: number; first_ms?: number; status: string
  usage?: Record<string, any>; messages: {role: string; created: string; content: unknown; tool_calls?: unknown; tool_call_id?: string}[]
}
export interface RunLog {
  attempt: string; model: string; profile: string; effort: string; created: string; status: string
  total_ms: number; generation_ms: number; wait_ms: number; first_ms?: number; requests: RequestLog[]
  error?: string; actions: {id:string; name:string; status:string; result:string}[]; usage?: Record<string,number>
}
export interface Reply {
  record_error?: boolean
  elapsed_ms?: number
  created?: string
  stages?: string[]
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
  actions: { detail?: string; id?: string; decision?: string; path?: string; reason?: string; base?: string; version?: string; source?: string; line?: number; risk?: string; name: string; status: Status | "waiting"; result: string }[]
}
export interface Turn { user: UserMessage; reply: Reply }
interface Api {
  model_profiles(): Promise<Profiles>
  update_profile(action: string, values: Partial<Profile> & {key?: string}): Promise<Profiles | {error: string}>
  run_records(session: string, turn: string): Promise<RunLog[]>
  versions(): Promise<Version[]>
  open_version(id: string): Promise<Snapshot>
  open_source(ref: string): Promise<{material?: Material; line?: number; session?: string; message?: string}>
  approval_mode(mode?: string): Promise<string>
  decide_file(id: string, turn: string, attempt: string, permit: string, approved: boolean): Promise<{error?: string}>
  model_settings(): Promise<ModelSettings>
  save_model_settings(url: string, model: string, key: string): Promise<ModelSettings | {error: string}>
  probe_model(kind: string): Promise<{ok: boolean; message: string}>
  echo(value: string): Promise<string>
  list_sessions(): Promise<Summary[]>
  create_session(): Promise<Summary>
  get_session(id: string): Promise<{ summary: Summary; turns: Turn[] }>
  import_material(name: string, encoded: string): Promise<Material>
  read_material(id: string, thumbnail: boolean): Promise<string>
  send(id: string, text: string, fail: boolean, attachments: string[], judgment: boolean): Promise<Turn & { summary: Summary }>
  reply_state(id: string, turn: string): Promise<Reply>
  stop(id: string, turn: string, attempt: string): Promise<Reply>
  retry(id: string, turn: string): Promise<Reply>
}
export interface ModelSettings { base_url: string; model: string; has_key: boolean }
declare global {
  interface Window { pywebview?: { api?: Api } }
}

interface SessionView {
  turns: Turn[]; draft: string; selected: string; busy: boolean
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
    const text = state.draft
    const fail = failNext.value
    const attachments = state.attachments
    state.attachments = []
    state.busy = true
    state.draft = ''
    failNext.value = false
    try {
      const { summary, user, reply } = await api().send(id, text, fail, attachments.map(m => m.id), false)
      remember(summary)
      state.turns.push({ user, reply })
      state.selected = user.turn
      void poll(id, state.turns[state.turns.length - 1])
    } catch (e) {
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
  return { views, summaries, active, view, ready, error, failNext, running, selected, choose, create, send, control, importFiles }
}
