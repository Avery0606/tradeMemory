import type { RequestLog, RunLog } from '../conversations'

interface Timing { created?: string; ended?: string; duration_ms?: number; offset_ms?: number }
export type Action = Timing & { id?: string; request_id?: string; name: string; status: string; result?: string; detail?: string; path?: string; reason?: string; decision?: string }
export type Request = Timing & RequestLog & { input_count?: number }
export type Run = Omit<RunLog, 'requests'|'actions'> & {
  session: string; turn: string; requests: Request[]; actions: Action[]
}
export type Entry = Omit<Run, 'requests'> & { title:string; request_count:number }
export type Section = 'overview'|'traces'|'models'|'tools'|'errors'
export type Filter = {
  status?:string; model?:string; effort?:string; tool?:string; error?:string
  from?:number; until?:number; rangeLabel?:string; metric?:Metric
}
export type Metric = 'count'|'total'|'first'|'usage'
export const statusLabel:Record<string,string> = {
  running:'运行中', failed:'失败', complete:'成功', stopped:'已停止', waiting:'等待审批'
}
export const effortLabel:Record<string,string> = {
  default:'默认', off:'关闭', on:'开启', medium:'中', high:'高', xhigh:'极高', max:'最高'
}
export const metricLabel:Record<Metric,string> = {count:'运行次数', total:'平均耗时', first:'首字延迟 P50', usage:'已知 Token'}
export const known = (n: unknown): n is number => typeof n === 'number' && Number.isFinite(n)
export const fmt = (n?:number) => known(n) ? n.toLocaleString('zh-CN') : '—'
export const ms = (n?:number) => !known(n) ? '—' : n >= 1000 ? (n/1000).toFixed(2)+' s' : Number(n.toFixed(n<10 ? 1 : 0))+' ms'
export const pct = (n?:number) => known(n) ? Number((100*n).toFixed(1))+'%' : '—'
export const stamp = (s?:string) => s ? new Date(s).toLocaleString('zh-CN', {month:'2-digit', day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}) : '—'
export const pad = (n:number) => String(n).padStart(2,'0')
export const day = (t:number) => {
  const d = new Date(t)
  return [d.getFullYear(),pad(d.getMonth()+1),pad(d.getDate())].join('-')
}
export const sum = (ns:(number|undefined)[]) => ns.some(known) ? ns.filter(known).reduce((a,b)=>a+b,0) : undefined
export function average(ns:(number|undefined)[]) {
  const values = ns.filter(known)
  return values.length ? values.reduce((a,b)=>a+b,0)/values.length : undefined
}
export function percentile(ns:(number|undefined)[], q:number) {
  const values = ns.filter(known).sort((a,b)=>a-b)
  return values[Math.ceil(values.length*q)-1]
}
export function success(items:{status:string}[]) {
  const finished = items.filter(x=>['complete','failed'].includes(x.status))
  return finished.length ? finished.filter(x=>x.status==='complete').length / finished.length : undefined
}
export function group<T>(items:T[], key:(x:T)=>string) {
  const groups = new Map<string,T[]>()
  for (const x of items) {
    const k=key(x)
    if (!groups.has(k)) groups.set(k,[])
    groups.get(k)!.push(x)
  }
  return [...groups.entries()].sort((a,b)=>b[1].length-a[1].length)
}
export function issues(e:Entry) {
  const result:string[] = []
  if(e.status==='failed') {
    const reason = e.error || ''
    const kind = /超时|timed? ?out/i.test(reason) ? '请求超时'
      : /余额|额度|quota|balance/i.test(reason) ? '余额或额度不足'
      : /上下文|context length/i.test(reason) ? '上下文超限'
      : /密钥|认证|401|403/.test(reason) ? '认证失败'
      : /限流|429/.test(reason) ? '请求限流'
      : /网络|连接/.test(reason) ? '连接失败'
      : /中断/.test(reason) ? '运行中断' : '其他运行失败'
    result.push(kind)
  }
  for(const a of e.actions) if(a.status==='failed') result.push('工具失败 · '+a.name)
  return [...new Set(result)]
}
export function matches(e:Entry,f:Filter) {
  const time = Date.parse(e.created)
  return (!f.status || f.status===e.status) && (!f.model || f.model===e.model)
    && (!f.effort || f.effort===e.effort) && (!f.tool || e.actions.some(a=>a.name===f.tool))
    && (!f.error || issues(e).includes(f.error))
    && (!known(f.from) || time>=f.from) && (!known(f.until) || time<f.until)
    && (f.metric!=='first' || known(e.first_ms))
    && (f.metric!=='usage' || known(e.usage?.total_tokens))
    && (f.metric!=='total' || (known(e.total_ms) && e.status!=='running'))
}
export const metricValue = (items:Entry[], kind:Metric) => {
  if(kind==='first') return percentile(items.map(e=>e.first_ms),.5)
  if(kind==='total') return average(items.filter(e=>e.status!=='running').map(e=>e.total_ms))
  if(kind==='usage') return sum(items.map(e=>e.usage?.total_tokens))
  return items.length
}
export const valueLabel = (n:number|undefined, m:Metric) => m==='total'||m==='first' ? ms(n) : fmt(n)

export function buckets(items:Entry[], from:number, until:number, kind:Metric) {
  const start = known(from) ? from : new Date(day(Date.parse(items.at(-1)!.created))+'T00:00').getTime()
  const hours=(until-start)/3600000
  // Bound the number of bars even with several years of imported history.
  const span = (hours<=25 ? 1 : Math.ceil(hours/24/31)*24)*3600000
  const bins = Array.from({length:Math.max(1,Math.ceil((until-start)/span))},(_,i)=>{
    const from = start + i*span
    const end = Math.min(until,from+span)
    const label = span<86400000 ? pad(new Date(from).getHours())+':00' : day(from).slice(5).replace('-','/')
    const rangeLabel = span<86400000 ? day(from)+' '+label :
      day(from)+(day(end-1)===day(from) ? '' : ' 至 '+day(end-1))
    return {from,until:end,label,rangeLabel,items:[] as Entry[]}
  })
  for(const e of items) bins[Math.floor((Date.parse(e.created)-start)/span)]?.items.push(e)
  return bins.map(({items,...bin})=>{
    const contributors = items.filter(e=>matches(e,{metric:kind}))
    const value = metricValue(contributors,kind)
    return {...bin,value,count:contributors.length,display:valueLabel(value,kind)}
  })
}
