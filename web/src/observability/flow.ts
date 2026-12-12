import { known, type Request, type Run, type Action } from './data'

export type Message = Request['messages'][number]
export type Call = { id?:string; function?:{ name:string; arguments:unknown } }
export const calls = (m?:Message):Call[] => Array.isArray(m?.tool_calls) ? m.tool_calls : []
export const kinds:Record<string,string> = {Assessment:'截图核对',Comparison:'历史对照',CloseNote:'收盘复盘'}
export const tools:Record<string,string> = {trade_journal:'复盘库',read:'读取文件',write:'写入文件',edit:'编辑文件',delete:'删除文件'}
export const operations:Record<string,string> = {search:'搜索',get:'查询详情',calendar:'查看日历',statistics:'统计',create:'新增',update:'修改',delete:'删除'}

export function parse(value:unknown) {
  if(typeof value==='string' && /^\s*[\[{]/.test(value)) {
    try { return JSON.parse(value) } catch { /* Incomplete arguments stay readable. */ }
  }
  return value
}
export function content(value:unknown):string {
  if(Array.isArray(value)) return value.map(p=>p?.text ?? p?.image_url?.url ?? content(p)).join('\n')
  return value && typeof value==='object' ? JSON.stringify(value,null,2) : String(value??'')
}
function output(r:Request) {
  // Legacy logs append the reply after all inputs without storing their count.
  const last = r.messages.at(-1)
  if(last?.role!=='assistant' || r.status==='running') return
  if(known(r.input_count) && r.messages.length<=r.input_count) return
  return last
}
export function resultFor(requests:Request[], parent:Request|undefined, id?:string) {
  if(!id) return
  for(const r of requests.slice(parent ? requests.indexOf(parent)+1 : 0)) {
    const m = [...r.messages].reverse().find(m=>m.role==='tool' && m.tool_call_id===id)
    if(m) return m
    if(calls(output(r)).some(c=>c.id===id)) return
  }
}
export type Event = {
  key:string; request?:Request; action?:Action; call?:Call; message?:Message; result?:Message
}
export function events(run:Run) {
  const rows:Event[]=[]
  const seen=new Set<Action>()
  const started=new Set<string>()
  for(const [index,r] of run.requests.entries()) {
    if(r.kind==='风险审核') continue
    const key='r'+index
    // Subsequent requests replay the conversation. Show its original input only once.
    if(!started.has(r.kind)) {
      const user=[...r.messages].reverse().find(m=>m.role==='user')
      if(user) rows.push({key:key+'user',message:user,request:r})
      started.add(r.kind)
    }
    const answer=output(r)
    if(answer?.content || (!answer && ['running','failed','stopped'].includes(r.status)))
      rows.push({key,request:r,message:answer})
    calls(answer).forEach((call,i)=>{
      const action=run.actions.find(a=>!seen.has(a) && a.id===call.id && (!a.request_id || a.request_id===r.id))
      if(action) seen.add(action)
      rows.push({key:key+'call'+i,request:r,call,action,result:resultFor(run.requests,r,call.id)})
    })
  }
  // Also keep independently recorded or redacted actions visible.
  for(const [i,action] of run.actions.entries()) {
    if(seen.has(action)) continue
    const next=rows.findIndex(row=>row.request && known(row.request.offset_ms) && known(action.offset_ms) && row.request.offset_ms>action.offset_ms)
    rows.splice(next<0 ? rows.length : next,0,{key:'a'+i,action})
  }
  return rows
}
