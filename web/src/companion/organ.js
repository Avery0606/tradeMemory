// Generate the folds on a closed triangular surface. Keeping the diffusion
// graph independent of UVs avoids seams as the organ rotates.
function tissue(T, random) {
  const vertices = [], faces = [], index = new Map()
  const seed = new T.IcosahedronGeometry(1, 0)
  const pos = seed.attributes.position
  for (let i = 0; i < pos.count; i++) {
    const p = new T.Vector3().fromBufferAttribute(pos, i)
    const key = p.toArray().join()
    if (!index.has(key)) index.set(key, vertices.push(p) - 1)
    faces.push(index.get(key))
  }
  seed.dispose()
  let triangles = faces
  const field = []
  function subdivide() {
    const next = [], edges = new Map()
    const size = vertices.length
    function midpoint(a, b) {
      const key = Math.min(a,b) * size + Math.max(a,b)
      if (edges.has(key)) return edges.get(key)
      const i = vertices.push(vertices[a].clone().add(vertices[b]).normalize()) - 1
      edges.set(key, i)
      if (field.length) field[i] = (field[a] + field[b]) / 2
      return i
    }
    for (let i = 0; i < triangles.length; i += 3) {
      const a = triangles[i], b = triangles[i+1], c = triangles[i+2]
      const ab = midpoint(a,b), bc = midpoint(b,c), ca = midpoint(c,a)
      next.push(a,ab,ca, b,bc,ab, c,ca,bc, ab,bc,ca)
    }
    triangles = next
  }
  for (let i = 0; i < 5; i++) subdivide()
  const count = vertices.length
  const neighbours = new Uint16Array(count * 6)
  const degree = new Uint8Array(count)
  for (let i = 0; i < triangles.length; i++) {
    const a = triangles[i], b = triangles[i%3 === 2 ? i-2 : i+1]
    neighbours[6*a + degree[a]++] = b
  }
  // Twelve original icosahedral vertices have five neighbours.
  for (let i = 0; i < 12; i++) neighbours[6*i+5] = i
  let src = new Float32Array(count), dst = new Float32Array(count)
  const local = new Float32Array(count)
  for (let i = 0; i < count; i++) src[i] = random() * 2 - 1
  for (let pass = 0; pass < 16; pass++) {
    for (let blur = 0; blur < 11; blur++) {
      for (let i = 0, j = 0; i < count; i++, j += 6) {
        dst[i] = (src[i]*2 + src[neighbours[j]] + src[neighbours[j+1]]
          + src[neighbours[j+2]] + src[neighbours[j+3]]
          + src[neighbours[j+4]] + src[neighbours[j+5]]) * .125
      }
      const tmp = src
      src = dst
      dst = tmp
      if (blur === 1) local.set(src)
    }
    for (let i = 0; i < count; i++) src[i] = Math.tanh(2.9 * (local[i] - 1.14*src[i]))
  }
  for (let i = 0; i < count; i++) field.push(src[i])
  subdivide()
  // A single relaxation pass after interpolation softens the tangent changes.
  const sums = new Float32Array(vertices.length)
  for (let i = 0; i < triangles.length; i++) {
    const a = triangles[i], b = triangles[i%3 === 2 ? i-2 : i+1]
    sums[a] += field[b] - field[a]
  }
  for (let i = 0; i < field.length; i++) field[i] += sums[i]/8
  return {vertices, triangles, field}
}

function hemisphere(T, side, random) {
  const {vertices, triangles, field} = tissue(T, random)
  const geometry = new T.BufferGeometry()
  const positions = [], details = []
  for (let i = 0; i < vertices.length; i++) {
    const p = vertices[i]
    const x = p.x * side, y = p.y, z = p.z
    const medial = Math.max(0, -x)
    const ridge = field[i]
    const height = .093 * ridge - .072 * Math.pow(Math.max(0, -ridge), 3)
    const e = height + .029 * Math.sin(9*y + 2*z) * Math.cos(7*z - 4*x)
    // Broaden the crown, flatten the longitudinal fissure, taper the base.
    const lateral = .71 * Math.pow(1+x, 1.53) + .015 + .046*y*(1+x)
    const temporal = .06 * Math.sin(6*y + 1.1*x - 3*z) * (1 - medial)
    positions.push(
      side * (lateral + x * e * (1 - .96*medial) + temporal),
      .53 + y * (1.43 - .1*x - .09*x*x + e) + .08*z - .16*x
        + .15*medial + .11*y*(1-y*y),
      z * (1.38 + .13*y + e) - .08*y + .05*Math.sin(6*x + 3*y)
    )
    details.push(ridge, medial, y)
  }
  geometry.setIndex(triangles)
  geometry.setAttribute('position', new T.Float32BufferAttribute(positions, 3))
  geometry.setAttribute('anatomy', new T.Float32BufferAttribute(details, 3))
  geometry.computeVertexNormals()
  return geometry
}

function membrane(T, clock) {
  return new T.ShaderMaterial({
    uniforms: { seconds: clock },
    vertexShader: `
      attribute vec3 anatomy;
      varying vec3 p, data, n, view;
      void main(){
        p = position;
        data = anatomy;
        n = normalMatrix * normal;
        vec4 v = modelViewMatrix * vec4(position,1.);
        view = -v.xyz;
        gl_Position = projectionMatrix * v;
      }`,
    fragmentShader: `
      uniform float seconds;
      varying vec3 p, data, n, view;
      float hash(vec3 q){
        q = fract(q * vec3(.1031,.1030,.0973));
        q += dot(q,q.yzx+33.33);
        return fract((q.x+q.y)*q.z);
      }
      float grain(vec3 v){
        vec3 q = floor(v), w = fract(v);
        w = w*w*(3.-2.*w);
        vec3 x = vec3(1.,0.,0.), y=x.zxy, z=x.yzx;
        return mix(
          mix(mix(hash(q), hash(q+x), w.x), mix(hash(q+y),hash(q+x+y),w.x), w.y),
          mix(mix(hash(q+z),hash(q+x+z),w.x), mix(hash(q+y+z),hash(q+x+y+z),w.x), w.y),
          w.z);
      }
      float shine(vec3 normal, vec3 eye, vec3 light, float power){
        return pow(max(0.,dot(normal,normalize(eye+light))),power);
      }
      void main(){
        vec3 eye = normalize(view);
        float cellular = grain(p*13.);
        float pore = grain(p*53.);
        vec3 normal = normalize(n+.14*vec3(pore-.5,cellular-.5,grain(p*78.)-.5));
        vec3 key = normalize(vec3(-.69,.86,.37));
        vec3 edge = normalize(vec3(.77,.43,-.52));
        float ridges = smoothstep(-1.,.72,data.x);
        float split = smoothstep(.015,.39,abs(p.x));
        float occlusion = (.035+.965*ridges)*(.18+.82*split);
        float flecks = grain(p*3.1);
        float lambert = max(0.,dot(normal,key)*.77+.23);
        float bounce = max(0.,dot(normal,edge));
        float fresnel = pow(1.-clamp(dot(normal,eye),0.,1.),3.);
        vec3 base = mix(vec3(.038,.022,.021),vec3(.203,.141,.117),flecks);
        vec3 color = base*(.12+1.25*lambert)*occlusion*(.39+.72*cellular+.48*pore);
        color += vec3(.47,.21,.09)*bounce*bounce*occlusion;
        color += vec3(.21,.17,.13)*shine(normal,eye,key,15.)*occlusion;
        color += vec3(.8,.71,.55)*shine(normal,eye,key,103.)*occlusion;
        color += vec3(.83,.46,.23)*fresnel*(.1+.9*bounce)*occlusion;
        color += vec3(.46,.22,.11)*shine(normal,eye,normalize(vec3(.66,-.49,.14)),48.)*occlusion;
        // Two vascular scales run beneath the glossy surface. Use derivatives
        // to retain a fine luminous core as the preview shrinks.
        vec3 q = p*vec3(2.4,1.8,2.4)+.52*(cellular-.5)+.78*flecks;
        float artery = abs(grain(q)-.48);
        float capillary = abs(grain(q*2.7+.3*pore)-.45);
        float aa = max(.008, fwidth(artery));
        float core = (1.-smoothstep(.0,aa+.012,artery))*.028/(.018+aa);
        float filament = (1.-smoothstep(.0,.015+fwidth(capillary),capillary));
        float wave = .5+.5*cos(seconds*1.6+p.y*4.2+flecks*2.5);
        float pulse = .22+1.2*pow(wave,6.);
        float charge = pulse*(.22+.78*smoothstep(.15,.55,flecks));
        vec3 pulseColor = vec3(1.,.22,.025);
        color += pulseColor*charge*(core*1.35+.17*exp(-19.*artery)+.115*filament*cellular);
        color += pulseColor*(.003+.09*charge)*(1.-ridges)*(.19+flecks);
        color += pulseColor*.026*exp(-9.*abs(p.x));
        color += vec3(1.,.39,.09)*smoothstep(.795,.87,pore)*smoothstep(.48,.71,flecks);
        gl_FragColor = vec4(color,1.);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`
  })
}

export function createCortex(T) {
  const group = new T.Group()
  let state = 17317
  function random() {
    state = Math.imul(1664525, state) + 1013904223 | 0
    return (state >>> 0) / 4294967296
  }
  const clock = {value:0}
  const skin = membrane(T, clock)
  function add(geometry, material) {
    const mesh = new T.Mesh(geometry, material)
    group.add(mesh)
    return mesh
  }
  const metal = new T.MeshStandardMaterial({color:0xa7896c, metalness:.61, roughness:.28})
  const gold = new T.MeshStandardMaterial({color:0xd9a667, metalness:.59, roughness:.32, emissive:0x472108})
  const nerve = new T.MeshStandardMaterial({color:0x944020, metalness:.4, roughness:.26, emissive:0x491907})
  const fire = new T.MeshBasicMaterial({color:0xffcc79})
  const bead = new T.SphereGeometry(1,12,8)
  function contact(x,y,z,r,material) {
    const node = add(bead,material)
    node.position.set(x,y,z)
    node.scale.setScalar(r)
    return node
  }
  for (const side of [-1,1]) {
    add(hemisphere(T, side, random),skin)
  }
  // The spinal conduit descends through a stack of engraved metal vertebrae.
  for (let i=0; i<12; i++) {
    const r = .34*Math.exp(-i*.143)
    const y = -.65-i*.115
    const collar = add(new T.CylinderGeometry(r*1.12,r,.103,24),i%4 === 1 ? gold : metal)
    collar.position.set(0,y,-.04)
    const ring = add(new T.TorusGeometry(r,.012,6,40),i%3 ? nerve : fire)
    ring.position.set(0,y-.056,-.04)
    ring.rotation.x = Math.PI/2
  }
  function filament(path,r,material) {
    const curve = new T.CatmullRomCurve3(path)
    const tube = new T.TubeGeometry(curve,48,r,7,false)
    const {position, normal} = tube.attributes
    for (let j=0;j<position.count;j++) {
      const shift = r * .93 * Math.pow(Math.floor(j/8)/48,1.58)
      position.setXYZ(j,position.getX(j)-shift*normal.getX(j),
        position.getY(j)-shift*normal.getY(j),position.getZ(j)-shift*normal.getZ(j))
    }
    add(tube,material)
    return curve
  }
  for (let i=0; i<45; i++) {
    const a = i*2.39996
    const span = .47+random()*.72
    const length = 2.45-span*.7+random()*.28
    const path = []
    for (let j=0; j<=9; j++) {
      const t = j/9
      const angle = a+.5*Math.sin(5*t+a*.12)
      const radius = span*(.72*Math.exp(-4.3*t)+.18+.13*Math.cos(6*t)) + .07*t
      path.push(new T.Vector3(radius*Math.cos(angle),-.22-(length-.22)*t,radius*Math.sin(angle)))
    }
    const curve = filament(path,.013+random()*.031,[nerve,metal,nerve,gold,metal][i%5])
    if (i%2 === 0) {
      const mark = curve.getPoint(.55+.35*random())
      contact(mark.x,mark.y,mark.z,.017,i%4 ? fire : gold)
    }
  }
  for (let i=0; i<7; i++) {
    const a = i*2.4
    filament([new T.Vector3(0,-1.7,0),new T.Vector3(.08*Math.cos(a),-2,.08*Math.sin(a)),
      new T.Vector3(.14*Math.cos(a+.6),-2.2,.14*Math.sin(a+.6)),
      new T.Vector3(.22*Math.cos(a),-2.32-.16*random(),.22*Math.sin(a))],.012,i%2 ? nerve : metal)
  }
  group.userData.update = seconds => {clock.value = seconds}
  return group
}
