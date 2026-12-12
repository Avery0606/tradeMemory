export function groupBy<T>(items:T[], key:(x:T)=>string) {
  const groups = new Map<string,T[]>()
  for (const x of items) {
    const k=key(x)
    if (!groups.has(k)) groups.set(k,[])
    groups.get(k)!.push(x)
  }
  return groups
}
