import * as T from 'three'
import {createCortex} from './cortex.js'
import {aperture} from './chamber.js'

function apparatus(scene){
  const rig=new T.Group()
  scene.add(rig)
  const steel=new T.MeshStandardMaterial({color:0x70869b,roughness:.29,metalness:.78})
  const gold=new T.MeshStandardMaterial({color:0xf4b27a,roughness:.32,metalness:.63})
  const carbon=new T.MeshStandardMaterial({color:0x233349,roughness:.44,metalness:.54})
  const strip=new T.MeshBasicMaterial({color:0x8cdeff})
  const fine=new T.MeshBasicMaterial({color:0x436a83})
  const amber=new T.MeshBasicMaterial({color:0xffbd7b})
  function arc(parent,r,tube,mat,start=0,len=Math.PI*2,z=0){
    const o=new T.Mesh(new T.TorusGeometry(r,tube,10,Math.ceil(len*46),len),mat)
    o.rotation.z=start
    o.position.z=z
    parent.add(o)
  }
  function ticks(parent,count,r,width,height,mat,z=0){
    const mesh=new T.InstancedMesh(new T.BoxGeometry(width,height,width),mat,count)
    for(let i=0;i<count;i++){
      const a=i/count*2*Math.PI
      mesh.setMatrixAt(i,new T.Matrix4().makeRotationZ(a).setPosition(-r*Math.sin(a),r*Math.cos(a),z))
    }
    parent.add(mesh)
  }
  const halo=new T.Group()
  halo.position.set(0,.27,-2.22)
  rig.add(halo)
  arc(halo,2.52,.019,steel)
  arc(halo,2.48,.004,fine)
  arc(halo,2.31,.009,gold)
  ticks(halo,192,2.60,.009,.046,fine)
  ticks(halo,24,2.64,.013,.124,gold)
  for(let i=0;i<12;i++){
    const a=i*Math.PI/6
    arc(halo,2.397,.062,carbon,a+.022,.48)
    arc(halo,2.41,.006,i%3?fine:strip,a+.045,.43,.062)
    arc(halo,2.398,.055,steel,a-.016,.032)
    arc(halo,2.397,.01,amber,a-.009,.018,.058)
  }
  const base=new T.Group()
  base.position.y=-2.51
  base.rotation.x=-1.38
  rig.add(base)
  arc(base,1.58,.08,carbon)
  arc(base,1.57,.013,steel,0,Math.PI*2,.076)
  arc(base,1.39,.018,gold)
  arc(base,1.32,.014,strip)
  arc(base,.85,.009,fine)
  ticks(base,128,1.18,.018,.136,steel)
  ticks(base,32,1.59,.07,.224,steel,.067)
  for(let i=0;i<8;i++)arc(base,1.66,.008,strip,i*Math.PI/4,.43)
  const c=document.createElement('canvas')
  c.width=c.height=128
  const ctx=c.getContext('2d'),g=ctx.createRadialGradient(64,64,0,64,64,64)
  for(const [x,a] of [[0,1],[.08,.54],[.25,.18],[1,0]])g.addColorStop(x,'rgba(255,255,255,'+a+')')
  ctx.fillStyle=g
  ctx.fillRect(0,0,128,128)
  const map=new T.CanvasTexture(c)
  function glow(x,y,z,w,h,color,opacity){
    const m=new T.SpriteMaterial({map,color,opacity,transparent:true,blending:T.AdditiveBlending,depthWrite:false})
    const s=new T.Sprite(m)
    s.scale.set(w,h,1)
    s.position.set(x,y,z)
    rig.add(s)
    return s
  }
  glow(0,-2.51,.1,5.6,.68,0x4abaff,.95)
  glow(0,-2.81,1.9,6.8,.33,0x2368ae,.38)
  glow(0,-2.44,1.8,2.1,.07,0x55cbff,.68)
  glow(0,-2.46,.08,1.36,2.42,0x4ccaff,.54)
  glow(-1.6,1.96,-2,3,3,0x509cff,.62)
  glow(1.7,-1.37,-2,3,3,0x35c7ff,.36)
  const focus=glow(0,0,2.5,1.1,1.1,0xffb769,.6)
  const coords=[]
  for(let i=0;i<1250;i++){
    coords.push((Math.random()-.5)*9,(Math.random()-.5)*6.1,-3+Math.random()*4)
  }
  const geo=new T.BufferGeometry()
  geo.setAttribute('position',new T.Float32BufferAttribute(coords,3))
  const dust=new T.Points(geo,new T.PointsMaterial({color:0x97ceff,transparent:true,opacity:.63,size:.07,map,depthWrite:false,blending:T.AdditiveBlending}))
  rig.add(dust)
  return (time,point)=>{
    dust.rotation.z=time*.011
    halo.rotation.z=time*.019
    base.rotation.z=-time*.033
    focus.visible=!!point
    if(point)focus.position.set(point[0],point[1],2.5)
  }
}

export function mount(stage,select,anchors,onFailure){
  const renderer=new T.WebGLRenderer({alpha:true,antialias:true})
  const canvas=renderer.domElement
  stage.prepend(canvas)
  const scene=new T.Scene(),camera=new T.OrthographicCamera(-4,4,3.25,-3.25,.1,50)
  camera.position.z=10
  scene.add(new T.HemisphereLight(0xc8ddff,0x433258,.64))
  function light(color,power,x,y,z){
    const l=new T.DirectionalLight(color,power)
    l.position.set(x,y,z)
    scene.add(l)
  }
  light(0xc2dfff,2.5,-4,6,4)
  light(0x55eeff,4.1,3,2,-3)
  light(0xffad73,1.2,-4,-1,1)
  const cortex=createCortex(T)
  // Fine, tapered cables bridge the cortex and the narrow spinal connector.
  const wire=new T.MeshStandardMaterial({color:0xb78356,metalness:.56,roughness:.36})
  const glass=new T.MeshStandardMaterial({color:0x273b4d,metalness:.52,roughness:.31,emissive:0x062333})
  for(let i=0;i<36;i++){
    const a=i*2.39996,reach=.6+.45*Math.sin(i*1.41)**2
    const points=[]
    for(let j=0;j<=16;j++){
      const t=j/16
      const phi=a+1.68*t+.12*Math.sin(9*t+i)
      const r=reach*(1-t)**2+.13+.13*Math.sin(7*t)**2
      points.push(new T.Vector3(r*Math.cos(phi),-.32-t*(1.72+.54*Math.sin(i)**2),r*Math.sin(phi)))
    }
    const tube=new T.TubeGeometry(new T.CatmullRomCurve3(points),48,i%5?.005:.012,5,false)
    cortex.add(new T.Mesh(tube,i%4?glass:wire))
  }
  scene.add(cortex)
  const animate=apparatus(scene)
  const iris=aperture(scene)
  let amount=0,aim
  let yaw=0,tilt=0,drag,active,hover,last=-100,angle=0,pitch=0
  function nearest(e){
    const r=canvas.getBoundingClientRect()
    const x=(e.clientX-r.left-r.width/2)*6.5/r.height/camera.zoom+camera.position.x
    const y=(r.top+r.height/2-e.clientY)*6.5/r.height/camera.zoom+camera.position.y
    let best=.99,id
    anchors.forEach(([u,v],i)=>{
      const d=Math.hypot(u-x,v-y)
      if(d<best){best=d;id=i}
    })
    return id
  }
  function indicate(id){
    hover=id
    stage.querySelectorAll('.label').forEach((el,i)=>el.classList.toggle('hot',i===id))
    stage.querySelectorAll('svg g').forEach((el,i)=>el.classList.toggle('lit',i===(id??active)))
  }
  canvas.onpointerdown=e=>{
    if(stage.closest('.edit'))return
    canvas.setPointerCapture(e.pointerId)
    drag={x:e.clientX,y:e.clientY,yaw,tilt}
  }
  canvas.onpointermove=e=>{
    if(stage.closest('.edit'))return
    if(drag){
      yaw=drag.yaw+(e.clientX-drag.x)*.011
      tilt=T.MathUtils.clamp(drag.tilt+(e.clientY-drag.y)*.006,-.95,.95)
      indicate(null)
    }else{
      indicate(nearest(e))
      canvas.style.cursor=hover==null?'grab':'pointer'
    }
  }
  canvas.onpointerleave=()=>indicate(null)
  canvas.onpointercancel=()=>drag=null
  canvas.onpointerup=e=>{
    if(drag && Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<6){
      const id=nearest(e)
      if(id!=null)select(id)
    }
    drag=null
  }
  function resize(){
    const w=stage.offsetWidth,h=stage.offsetHeight
    renderer.setPixelRatio(Math.min(2,Math.max(1.35,devicePixelRatio)))
    renderer.setSize(w,h,false)
    camera.left=-3.25*w/h
    camera.right=-camera.left
    camera.updateProjectionMatrix()
  }
  const observer=new ResizeObserver(resize)
  observer.observe(stage)
  resize()
  let stopped=false
  function fail(error){
    if(stopped)return
    stopped=true
    renderer.setAnimationLoop(null)
    observer.disconnect()
    canvas.remove()
    onFailure(error)
  }
  canvas.addEventListener('webglcontextlost',fail,{once:true})
  renderer.debug.onShaderError=()=>fail('Shader compilation failed')
  const reduce=matchMedia('(prefers-reduced-motion: reduce)')
  renderer.setAnimationLoop(ms=>{
    if(ms-last<32)return
    const step=reduce.matches?1:1-Math.exp(-Math.min(64,ms-last)*.008)
    last=ms
    const t=reduce.matches?0:ms*.001
    const editing=stage.closest('.edit')
    const smoothing=drag?1:step
    angle+=(yaw-angle)*smoothing
    pitch+=(tilt-pitch)*smoothing
    stage.classList.toggle('turned',Math.abs(Math.sin(angle*.5))>.1||Math.abs(pitch)>.13)
    const target=anchors[hover??active]
    if(target)aim=target
    amount+=((target?(editing?.62:.28):0)-amount)*step
    camera.zoom+=((editing?1.32:1)-camera.zoom)*step
    camera.position.x+=((editing&&aim?aim[0]*.39:0)-camera.position.x)*step
    camera.position.y+=((editing&&aim?aim[1]*.52:0)-camera.position.y)*step
    camera.updateProjectionMatrix()
    iris(amount,aim,camera)
    cortex.position.y=.045*Math.sin(t*1.35)
    cortex.rotation.set(pitch,angle+.057*Math.sin(t*.56),0,'YXZ')
    cortex.userData.update?.(t)
    animate(t,target)
    try{
      renderer.render(scene,camera)
      if(!stopped)stage.classList.add('live')
    }catch(error){fail(error)}
  })
  return {
    front(){angle=Math.atan2(Math.sin(angle),Math.cos(angle));yaw=tilt=0},
    focus(id){active=id;indicate(null)}
  }
}
