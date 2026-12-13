<script lang="ts">
import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js/lib/core'
import python from 'highlight.js/lib/languages/python'
import javascript from 'highlight.js/lib/languages/javascript'
import json from 'highlight.js/lib/languages/json'
import sql from 'highlight.js/lib/languages/sql'
import 'highlight.js/styles/github.css'
for(const [id,syntax] of Object.entries({python,javascript,json,sql})) hljs.registerLanguage(id,syntax)
// Never let model output navigate the desktop bridge or load remote resources.
const markdown:ReturnType<typeof MarkdownIt> = new MarkdownIt({ html:false, breaks:true, highlight(code,lang){
  const html=hljs.getLanguage(lang)?hljs.highlight(code,{language:lang}).value:markdown.utils.escapeHtml(code)
  return '<pre><button type="button" class="copy-code">复制代码</button><code>'+html+'</code></pre>'
}}).disable(['link','image','autolink'])
</script>
<script setup lang="ts">
import {computed} from 'vue'
const props=defineProps<{text:string}>()
const html=computed(()=>markdown.render(props.text))
async function copy(event:MouseEvent){
  const button=event.target as HTMLElement
  if(!button.matches('.copy-code'))return
  try{
    await navigator.clipboard.writeText(button.nextElementSibling?.textContent??'')
    button.textContent='已复制'
  }catch{button.textContent='请手动复制'}
  setTimeout(()=>button.textContent='复制代码',1800)
}
</script>
<template><div class="reply-text markdown" @click="copy" v-html="html"/></template>
<style scoped>
.markdown{line-height:1.75;font-size:var(--message-size,16px);overflow-wrap:anywhere}
.markdown :deep(> *+*){margin-top:.65em}
.markdown :deep(:is(ul,ol)){padding-left:1.5em}
.markdown :deep(li+li){margin-top:.3em}
.markdown :deep(:is(h1,h2,h3)){font-size:1.13em;line-height:1.5;margin-top:1.15em}
.markdown :deep(> :first-child){margin-top:0}
.markdown :deep(h3){font-size:1.04em}
.markdown :deep(:is(h1,h2,h3)+*){margin-top:.4em}
.markdown :deep(li>p+p){margin-top:.4em}
.markdown :deep(blockquote){margin-inline:0;color:var(--muted);border-left:3px solid var(--border);padding-left:16px}
.markdown :deep(table){display:block;max-width:100%;overflow:auto;border-collapse:collapse;font-size:.9em}
.markdown :deep(:is(th,td)){text-align:left;padding:8px 12px;border-bottom:1px solid var(--border);min-width:80px}
.markdown :deep(th){background:var(--sidebar)}
.markdown :deep(pre){background:var(--surface);padding:12px 16px;border:1px solid var(--border);border-radius:12px;overflow:auto}
.markdown :deep(:not(pre)>code){background:var(--hover);padding:1px 5px;border-radius:4px}
.markdown :deep(code){font-size:.91em}
.markdown :deep(.copy-code){display:block;margin-left:auto;color:var(--muted);font-size:12px;padding:3px 6px}
</style>
