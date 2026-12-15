import { onMounted, onUnmounted } from 'vue'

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
export interface Trade {
  trade_id:string; session:string; turn:string; day:string; symbol:string; unit:string
  side?:'多'|'空'; entry?:number|null; exit?:number|null; pnl?:number|null
  tags:string[]; note?:string; cover?:string; files:Material[]; images:string[]
}
export type TradeRef = {id:string; label:string}
export type TradeLink = Pick<Trade, 'trade_id'|'symbol'|'day'|'side'|'pnl'|'unit'>
interface UserMessage { trade?:TradeRef; created?: string; id?: string; turn: string; text: string; attachments?: Material[] }
export interface ArchiveState {
  running:boolean; completed:number; total:number; error:string; session:string
  auto:boolean; last:string; pending:number; materials:number; dirty:boolean
}
export type Change = {kind:string; before:string; after:string}
export type StrategyState = {
  current:{id?:string; content:string; path:string; version:string}
  versions:Version[]
  proposal?:{content:string; reason:string; evidence:string[]; base:string|null}
}
export interface Presentation {
  view:'trades'|'images'|'statistics'|'strategy'
  trades?:Trade[]; images?:Material[]; changes?:Change[]; version?:string
  statistics?:{unit:string; known:number; count:number; wins:number; losses:number; pnl:string}[]
}
export interface Version {
  id:string; path:string; version:string; hash:string|null
  updated?:string; origin?:string; restored?:string; reason?:string; evidence?:string[]
  missing?:string[]; review?:boolean
}
export interface Snapshot extends Version { content: string; sources: string[] }
export interface Approval { id: string; tool: string; path: string; preview: string; reason: string; risk: string; base: string; endpoint: string; line?: number }
export interface Profile extends ModelSettings {
  id: string; label: string
  protocol: string; efforts: string[]; effort: string; limit: number | null
}
export interface Profiles { active: string; profiles: Profile[] }
interface Timing { created?: string; ended?: string; duration_ms?: number; offset_ms?: number }
export type Action = Timing & { display?:Presentation; id?: string; request_id?: string; name: string; status: string; result?: string; detail?: string; path?: string; reason?: string; decision?: string }
export interface Request extends Timing {
  input_count?: number
  budget?: {estimated:number; reserve:number; limit?:number; summary?:string; sources?:{message:string; attempt:string}[]}
  id: string; kind: string; created: string; first_ms?: number; status: string
  usage?: Record<string, any>; messages: {role: string; created: string; content: unknown; tool_calls?: unknown; tool_call_id?: string}[]
}
export interface Run {
  session: string; turn: string
  attempt: string; model: string; profile: string; effort: string; created: string; status: string
  total_ms: number; generation_ms: number; wait_ms: number; first_ms?: number; requests: Request[]
  error?: string; actions: Action[]; usage?: Record<string,number>
}
export type Entry = Omit<Run, 'requests'> & { title:string; request_count:number }
export interface Reply {
  memory_refs?:string[]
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
  actions: (Action & { trades?:TradeLink[]; text_offset?:number; trade_id?:string; base?: string; version?: string; source?: string; line?: number; risk?: string; status: Status | "waiting"; result: string })[]
}
export interface Turn { user: UserMessage; reply: Reply }
export interface StorageLocation { root:string; enabled:boolean; pending:string; notice:string }
export type CloseChoice = 'ask'|'exit'|'tray'
export interface MemoryDocument {
  name:string; body:string; updated:string; version:string
}
export interface AgentPreferences {
  visual:boolean
  dictate:boolean
  speak:boolean
  style:'default'|'brief'|'detail'|'ask'
  mcp:string
  disabled_skills:string[]
  disabled_tools:string[]
}
export interface AgentCatalog {
  values:AgentPreferences
  skills:Record<string,string>
  tools:Record<string,string>
}
interface Api {
  agent_preferences(patch?:Partial<AgentPreferences>):Promise<AgentCatalog|{error:string}>
  inspect_mcp(endpoint:string):Promise<{tools:string[]}|{error:string}>
  dictate_once():Promise<{text:string}|{error:string}>
  is_maximized():Promise<boolean>
  window_action(action:string):Promise<void>
  close_preference(choice?:CloseChoice):Promise<CloseChoice>
  memory_library():Promise<MemoryDocument[]>
  save_memory_document(name:string,body:string,version:string):Promise<{document:MemoryDocument}|{error:string}>
  rewrite_memory_document(name:string,body:string,instruction:string):Promise<{body:string}|{error:string}>
  storage_location():Promise<StorageLocation>
  change_location(cancel:boolean):Promise<StorageLocation>
  memory_status():Promise<ArchiveState>
  archive_memory(session:string):Promise<ArchiveState>
  auto_memory(enabled:boolean):Promise<ArchiveState>
  strategy_state():Promise<StrategyState>
  strategy_diff(before:string,after:string):Promise<Change[]>
  decide_strategy(operation:string,base:string|null,target:string):Promise<{ok?:boolean;error?:string}>
  list_trades():Promise<Trade[]>
  deletion_preview(session:string): Promise<Deletion | null>
  delete_session(session:string, revision:string): Promise<{deleted?:boolean; cleanup_pending?:boolean; error?:string}>
  model_profiles(): Promise<Profiles>
  update_profile(action: string, values: Partial<Profile> & {key?: string}): Promise<Profiles | {error: string}>
  run_index(): Promise<Entry[]>
  run_records(session: string, turn: string): Promise<Run[]>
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

// Resolve lazily because pywebview injects the API after the page loads.
export const desktop = () => window.pywebview?.api
export const api = () => desktop()!

export function onBridgeReady(callback: () => void) {
  onMounted(() => {
    window.addEventListener('pywebviewready', callback)
    callback()
  })
  onUnmounted(() => window.removeEventListener('pywebviewready', callback))
}
