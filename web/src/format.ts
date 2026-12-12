export const effortLabel:Record<string,string> = {
  default:'默认', off:'关闭', on:'开启', medium:'中', high:'高', xhigh:'极高', max:'最高'
}
export const pad = (n:number) => String(n).padStart(2,'0')
export const dateKey = (d:Date) => [d.getFullYear(),pad(d.getMonth()+1),pad(d.getDate())].join('-')
