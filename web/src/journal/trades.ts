import {groupBy} from '../groupBy'
import type {Trade} from '../bridge'
export type {Trade} from '../bridge'

export function number(n?:number|null, digits=2, sign=false){
  if(n==null)return '—'
  return n.toLocaleString('en-US',{minimumFractionDigits:digits===2?2:0,maximumFractionDigits:digits,
    signDisplay:sign?'exceptZero':'auto'})
}
export const money=(n?:number|null)=>number(n,n && Math.abs(n)<0.01?8:2,true)
export const tone=(n?:number|null)=>n==null||!n?'':n>0?'gain':'loss'
export function stats(rows:Trade[]){
  const values=rows.flatMap(r=>r.pnl==null?[]:[r.pnl])
  const profits=values.filter(v=>v>0),losses=values.filter(v=>v<0)
  const sum=(arr:number[])=>arr.reduce((a,b)=>a+b,0)
  return {
    net:values.length?Number(sum(values).toPrecision(14)):null,
    rate:values.length?profits.length*100/values.length:null,
    ratio:profits.length&&losses.length?-sum(profits)*losses.length/sum(losses)/profits.length:null,
    wins:profits.length,losses:losses.length,known:values.length,total:rows.length
  }
}
export function grouped(rows:Trade[],field:'day'|'symbol'){
  const groups = groupBy(rows, row => row[field])
  return Array.from(groups,([key,items])=>({key,...stats(items)}))
}
