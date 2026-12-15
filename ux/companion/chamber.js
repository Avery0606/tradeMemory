import { Mesh, PlaneGeometry, ShaderMaterial } from 'three'

// Light scattered through a distant chamber. Render the costly mist only on resize.
function haze(w,h,random){
  const c=document.createElement('canvas')
  c.width=w;c.height=h
  const ctx=c.getContext('2d')
  const field=Float32Array.from({length:65536},random)
  function noise(x,y){
    const u=Math.floor(x),v=Math.floor(y),a=x-u,b=y-v
    const l=a*a*(3-2*a),t=b*b*(3-2*b)
    const p=(u+v*256)&65535
    return (field[p]*(1-l)+field[(p+1)&65535]*l)*(1-t)
      +(field[(p+256)&65535]*(1-l)+field[(p+257)&65535]*l)*t
  }
  const pixels=ctx.createImageData(w,h)
  for(let j=0;j<h;j++)for(let i=0;i<w;i++){
    const x=(i-w/2)/h,y=j/h
    let density=0
    const curl=noise(x*6+31,y*5+5)*.24
    for(let k=4;k<=256;k*=2){
      density+=(noise((x+curl)*k+55,(y-curl*.5)*k+100)-.5)*Math.pow(4/k,.72)
    }
    const shaft=noise((x-.12)/(y+.38)*18+27,15)
    const remote=Math.exp(-x*x*7-7*(y-.36)**2)
    const pool=Math.exp(-x*x*6-125*(y-.79)**2)
    const vapor=Math.max(0,.71+density*1.14)*(.2+remote+.45*pool)
    const light=(.3+shaft*shaft)*remote*.52+vapor*.8+.28*pool
    const p=(j*w+i)*4
    pixels.data[p]=3+light*17
    pixels.data[p+1]=6+light*54
    pixels.data[p+2]=12+light*79
    pixels.data[p+3]=255
  }
  ctx.putImageData(pixels,0,0)
  return c
}

export function chamber(page){
  const root=document.createElement('div')
  root.className='chamber'
  page.prepend(root)
  const planes=[0,1,2].map(n=>{
    const canvas=document.createElement('canvas')
    canvas.className='plane plane'+n
    root.append(canvas)
    return canvas
  })
  let seed
  const random=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296)
  function draw(){
    seed=17683
    const w=page.clientWidth,h=page.clientHeight
    const ctxs=planes.map(c=>{
      c.width=w;c.height=h
      return c.getContext('2d')
    })
    const [far,middle,near]=ctxs
    far.drawImage(haze(Math.ceil(w*.52),Math.ceil(h*.52),random),0,0,w,h)
    function glow(ctx,x,y,r,s,col){
      ctx.save()
      ctx.translate(x,y)
      ctx.scale(r,s)
      const g=ctx.createRadialGradient(0,0,0,0,0,1)
      g.addColorStop(0,col);g.addColorStop(1,'transparent')
      ctx.fillStyle=g
      ctx.fillRect(-1,-1,2,2)
      ctx.restore()
    }
    function line(ctx,color,width,x,y,u,v){
      ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(u,v)
      ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke()
    }
    // Ribbed walls, interrupted vertical light wells and distant signal lamps.
    for(const s of [-1,1]){
      for(let i=0;i<34;i++){
        const d=.25+random()*.32
        const x=w*(.5+s*d),y=h*(.68+random()*.13),offset=s*h*(.03+random()*.22)
        const size=2+random()*h*.043
        line(far,'#03091277',size,x,y,x+offset,-h*.1)
        if(i%3===0)line(far,'#669bc136',2,x,y,x+offset,-h*.1)
        if(i%4===0){
          const t=.1+random()*.75
          const a=x+t*offset,b=y-t*(y+h*.1)
          line(far,'#69c8ff6b',3,a,b,a+offset*.12,b-(y+h*.1)*.12)
          glow(far,a,b,24,55,'#448edf55')
        }
        for(let j=0;j<4;j++){
          const t=random()*.89
          glow(middle,x+t*offset,y-t*(y+h*.1),3+random()*4,3+random()*3,i%4?'#5ea7d590':'#ffb169bd')
        }
      }
      for(let i=0;i<10;i++){
        const x=w*.5+s*h*(.47+random()*.51)
        near.beginPath()
        near.moveTo(x,-h*.12)
        near.bezierCurveTo(x-s*h*.22,h*.57,x+s*h*.2,h*.67,x-s*h*.19,h*1.1)
        near.strokeStyle=i%3?'#01040aa8':'#37617a66'
        near.lineWidth=i%3?16+random()*50:6
        near.stroke()
      }
    }
    const center=w/2, floor=h*.52+Math.min(h*.78,w*.57,950)*.414
    for(const r of [.49,.51,.72,.84,1.05,1.36]){
      middle.beginPath()
      middle.ellipse(center,floor,h*r,h*r*.116,0,0,Math.PI*2)
      middle.strokeStyle='#5eabdb48';middle.lineWidth=1.6;middle.stroke()
    }
    glow(middle,center,floor,w*.46,h*.057,'#2786bcaf')
    glow(middle,center,floor+5,h*.28,4,'#84cbffac')
    for(let i=0;i<500;i++){
      const y=random(),x=random()-.5
      const r=h*(.01+.12*y)*random()
      glow(middle,center+x*h*(.28+y),floor+h*y*.28,r,1+random()*2,'#5694c02c')
    }
    for(let i=0;i<300;i++){
      const r=1+random()**6*12
      glow(r>6?near:middle,random()*w,random()*h,r,r,i%6?'#97d8ff96':'#ffb5679e')
    }
  }
  new ResizeObserver(draw).observe(page)
  page.addEventListener('pointermove',e=>{
    if(matchMedia('(prefers-reduced-motion: reduce)').matches)return
    const x=e.clientX/page.clientWidth-.5,y=e.clientY/page.clientHeight-.5
    planes.forEach((plane,i)=>{
      const depth=[6,14,43][i]
      plane.style.translate=(-x*depth)+'px '+(-y*depth)+'px'
    })
  })
}

// Soft radial falloff around the current region, in camera space.
export function aperture(scene){
  const uniforms={strength:{value:0},at:{value:[0,0]},ratio:{value:1}}
  const shade=new Mesh(new PlaneGeometry(2,2),new ShaderMaterial({
    transparent:true,depthTest:false,depthWrite:false,uniforms,
    vertexShader:`varying vec2 v;
      void main(){v=position.xy;gl_Position=vec4(position.xy,0.,1.);}`,
    fragmentShader:`varying vec2 v;
      uniform float strength,ratio;
      uniform vec2 at;
      void main(){
        float d=length((v-at)*vec2(ratio,1.));
        gl_FragColor=vec4(.008,.028,.052,strength*smoothstep(.04,.77,d));
      }`
  }))
  shade.renderOrder=10
  shade.frustumCulled=false
  scene.add(shade)
  return (amount,point,camera)=>{
    shade.visible=amount>.001
    uniforms.strength.value=amount
    uniforms.ratio.value=camera.right/camera.top
    if(point)uniforms.at.value=[(point[0]-camera.position.x)*camera.zoom/camera.right,
      (point[1]-camera.position.y)*camera.zoom/camera.top]
  }
}
