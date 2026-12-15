import * as T from 'three'
import {createCortex} from './organ.js'

function apparatus(scene){
  const rig=new T.Group()
  scene.add(rig)
  const steel=new T.MeshStandardMaterial({color:0xd8b892,roughness:.29,metalness:.78})
  const gold=new T.MeshStandardMaterial({color:0xf4b27a,roughness:.32,metalness:.63})
  const carbon=new T.MeshStandardMaterial({color:0x967555,roughness:.44,metalness:.54})
  const strip=new T.MeshBasicMaterial({color:0xffefd7})
  const fine=new T.MeshBasicMaterial({color:0xb9a382})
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
  glow(0,-2.51,.1,5.6,.68,0xff9643,.95)
  glow(0,-2.81,1.9,6.8,.33,0xc2692d,.38)
  glow(0,-2.44,1.8,2.1,.07,0xffd697,.68)
  glow(0,-2.46,.08,1.36,2.42,0xff892f,.54)
  glow(-1.6,1.96,-2,3,3,0xffcc94,.62)
  glow(1.7,-1.37,-2,3,3,0xffb364,.36)
  const focus=glow(0,0,2.5,1.1,1.1,0xffb769,.6)
  const coords=[]
  for(let i=0;i<1250;i++){
    coords.push((Math.random()-.5)*9,(Math.random()-.5)*6.1,-3+Math.random()*4)
  }
  const geo=new T.BufferGeometry()
  geo.setAttribute('position',new T.Float32BufferAttribute(coords,3))
  const dust=new T.Points(geo,new T.PointsMaterial({color:0xffc7a6,transparent:true,opacity:.63,size:.07,map,depthWrite:false,blending:T.AdditiveBlending}))
  rig.add(dust)
  return (time,point)=>{
    dust.rotation.z=time*.011
    halo.rotation.z=time*.019
    base.rotation.z=-time*.033
    focus.visible=!!point
    if(point)focus.position.set(point[0],point[1],2.5)
  }
}

export function createScene(canvas){
  const context=canvas.getContext('webgl2',{alpha:true,antialias:true})
  if(!context)return null
  const renderer=new T.WebGLRenderer({canvas,context,alpha:true,antialias:true})
  const scene=new T.Scene(),camera=new T.OrthographicCamera(-3.25,3.25,3.25,-3.25,.1,50)
  camera.position.z=10
  scene.add(new T.HemisphereLight(0xffefda,0xc58b67,1.12))
  function light(color,power,x,y,z){
    const l=new T.DirectionalLight(color,power)
    l.position.set(x,y,z)
    scene.add(l)
  }
  light(0xfef5e8,3,-4,6,4)
  light(0xffddaa,3.8,3,2,-3)
  light(0xffad73,1.2,-4,-1,1)
  const cortex=createCortex(T)
  // Fine, tapered cables bridge the cortex and the narrow spinal connector.
  const wire=new T.MeshStandardMaterial({color:0xb78356,metalness:.56,roughness:.36})
  const glass=new T.MeshStandardMaterial({color:0x52443a,metalness:.52,roughness:.31,emissive:0x3e2017})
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
  let invalid=false
  renderer.debug.onShaderError=()=>{invalid=true}
  return {
    draw(size, yaw, pitch, pulse, point) {
      if (canvas.width!==size || canvas.height!==size) renderer.setSize(size,size,false)
      cortex.rotation.set(pitch,yaw,0,'YXZ')
      cortex.userData.update(pulse)
      animate(pulse,point)
      renderer.render(scene,camera)
      return !invalid && !context.isContextLost()
    },
    dispose() {
      const resources=new Set()
      scene.traverse(object=>{
        if(object.isInstancedMesh) resources.add(object)
        if(object.geometry) resources.add(object.geometry)
        if(object.material) resources.add(object.material)
        if(object.material?.map) resources.add(object.material.map)
      })
      for(const resource of resources) resource.dispose()
      renderer.dispose()
    }
  }
}
