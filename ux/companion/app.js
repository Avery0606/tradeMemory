import {mount} from './pet.js'
const $=s=>document.querySelector(s)
const stage=$('#stage'), page=$('main'), panel=$('aside')
const anchors=[[-1.28,1.31],[.92,1.48],[-1.55,.03],[1.44,.06],[-.54,-1.02],[.32,-1.54]]
import {chamber} from './chamber.js'
const poster=$('#poster')
const views=[poster.src,...JSON.parse($('#views').textContent)]
let rotation=0, start
function showView(n){
  rotation=((n%views.length)+views.length)%views.length
  poster.src=views[rotation]
  stage.classList.toggle('turned',rotation!==0)
}
const reduced={
  front(){showView(0)},
  focus(id){
    stage.querySelectorAll('svg g').forEach((el,i)=>el.classList.toggle('lit',i===id))
    stage.querySelectorAll('.label').forEach((el,i)=>el.classList.toggle('hot',i===id))
  }
}
let pet=reduced
function region(e){
  const r=poster.getBoundingClientRect()
  const x=(e.clientX-r.left-r.width/2)*6.5/r.height
  const y=(r.top+r.height/2-e.clientY)*6.5/r.height
  let best=.99,id
  anchors.forEach(([u,v],i)=>{
    const d=Math.hypot(u-x,v-y)
    if(d<best){best=d;id=i}
  })
  return id
}
poster.onpointerdown=e=>{
  if(page.classList.contains('edit'))return
  poster.setPointerCapture(e.pointerId)
  start={x:e.clientX,y:e.clientY,rotation}
}
poster.onpointermove=e=>{
  if(start){
    const n=start.rotation+Math.round((e.clientX-start.x)/24)
    if(n!==rotation)showView(n)
  }else if(!page.classList.contains('edit'))reduced.focus(region(e))
}
poster.onpointerleave=()=>reduced.focus(null)
poster.onpointercancel=()=>start=null
poster.onpointerup=e=>{
  if(start&&Math.hypot(e.clientX-start.x,e.clientY-start.y)<6){
    const id=region(e)
    if(id!=null)openPart(id)
  }
  start=null
}
const groups=[
  ['感知输入','感知区','截图识别','语音输入'],
  ['模型与思考','推理区',['默认模型','DeepSeek Flash','DeepSeek Pro'],['思考强度','标准','高','关闭'],['上下文预算','64K','128K','32K']],
  ['语言表达','语言区',['回复风格','简洁','详细','先问再答'],'朗读回复'],
  ['长期记忆','记忆区'],
  ['技能','技能区','收盘复盘','相似交易分析','策略访谈'],
  ['工具与 MCP','神经接口','读取交易记录','搜索记忆','行情服务 · MCP']
]
const docs=['交易偏好','个人信息','复盘经验']
const notes=['先确认收盘，再讨论入场条件。','称呼我为阿舟。复盘时一次问一个问题。','上次复盘发现，临时修改计划的原因没有记全。']
const values=groups.map(g=>g.slice(2).map(v=>Array.isArray(v)?v[1]:!['语音输入','朗读回复','行情服务 · MCP'].includes(v)))
const labels=[]
const points=anchors.map(([x,y])=>[465+x*600/6.5,300-y*600/6.5])
groups.forEach(([name],i)=>{
  const left=i%2===0, y=[130,130,300,300,478,478][i]
  const [x,end]=points[i],start=left?145:785
  $('svg').innerHTML+='<g><path d="M'+start+' '+y+' H'+(left?217:713)+' L'+x+' '+end+'"/><circle cx="'+x+'" cy="'+end+'" r="4"/></g>'
  const b=document.createElement('button')
  b.className='label '+(left?'left':'right')
  b.style.setProperty('--y',y/6+'%')
  b.style.setProperty('--mobile',i<3?'-3%':'103%')
  b.style.setProperty('--col',(i%3)*33.33+'%')
  b.innerHTML='<em>'+['INPUT','COGNITION','OUTPUT','MEMORY','SKILLS','TOOLS'][i]+'</em>'+name+'<small></small>'
  b.onclick=()=>openPart(i)
  b.onmouseenter=()=>pet.focus(i)
  b.onmouseleave=()=>pet.focus(null)
  b.onfocus=()=>{if(b.matches(':focus-visible'))pet.focus(i)}
  b.onblur=()=>{if(current===null)pet.focus(null)}
  labels.push(b)
  stage.append(b)
})
function refresh(){
  labels.forEach((b,i)=>{
    const count=values[i].filter(Boolean).length
    b.lastChild.textContent=[count+' 项开启',values[1][0],values[2][0],notes.length+' 份文档',count+' 项启用',count+' 项启用'][i]
  })
}
refresh()
let current=null,doc=0
const drafts=notes.slice()
function openPart(id){
  current=id
  pet.front()
  pet.focus(id)
  page.className='edit'
  $('#back').textContent='返回中枢'
  panel.hidden=false
  const [name,part,...items]=groups[id]
  panel.innerHTML='<div class="row"><h2>'+name+'</h2><button aria-label="关闭">✕</button></div><p>'+part+' · 示例数据，刷新后重置</p>'
  $('aside button').onclick=closePart
  if(id===3){
    panel.innerHTML+='<label class="row">记忆文档<select>'+docs.map(d=>'<option>'+d+'</option>').join('')+'</select></label><textarea aria-label="记忆内容"></textarea><div class="row"><small role="status"></small><button class="primary">保存预览</button></div>'
    $('aside button').onclick=closePart
    const select=$('select'),editor=$('textarea'),status=$('[role=status]')
    select.selectedIndex=doc
    function update(){
      doc=select.selectedIndex
      editor.value=drafts[doc]
      status.textContent=drafts[doc]===notes[doc]?'仅保留在当前页面':'草稿未保存'
    }
    select.onchange=update
    editor.oninput=()=>{drafts[doc]=editor.value;status.textContent='草稿未保存'}
    $('.primary').onclick=()=>{notes[doc]=editor.value;status.textContent='已保存到本次预览'}
    update()
  }
  items.forEach((item,k)=>{
    const row=document.createElement('label')
    row.className='row'
    const list=Array.isArray(item)
    row.textContent=list?item[0]:item
    const input=document.createElement(list?'select':'input')
    if(list){
      item.slice(1).forEach(o=>input.add(new Option(o,o)))
      input.value=values[id][k]
    }else{
      input.type='checkbox'
      input.checked=values[id][k]
    }
    input.onchange=()=>{values[id][k]=list?input.value:input.checked;refresh()}
    row.append(input)
    panel.append(row)
  })
  $('aside button').focus()
}
function closePart(){
  panel.hidden=true
  page.className=''
  pet.focus(null)
  $('#back').textContent='收起中枢'
  labels[current]?.focus({preventScroll:true})
  current=null
}
$('#front').onclick=()=>pet.front()
$('#back').onclick=()=>{
  if(current!==null)return closePart()
  pet.front()
  page.className='mini'
  $('#entry').hidden=false
  $('#entry button').focus()
}
$('#entry button').onclick=()=>{
  page.className=''
  $('#entry').hidden=true
  $('#back').focus()
}
document.onkeydown=e=>{
  if(e.key==='Escape'&&current!==null)closePart()
}

function useViews(error){
  console.warn('3D 渲染不可用，改用多角度预览',error)
  stage.classList.remove('live')
  pet=reduced
  pet.front()
  pet.focus(current)
  $('header small').textContent='兼容预览'
}
try{chamber(page)}catch(error){console.warn(error)}
try{
  if(location.hash==='#compat')useViews('compat')
  else pet=mount(stage,openPart,anchors,useViews)
}catch(error){useViews(error)}

