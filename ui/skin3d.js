// Orthographic software renderer. XYZ point right, down and towards the viewer.
// Each part has its own UV origin on the base and outer layers of a 64x64 skin.
function skinRenderer(canvas,paint,previewModel=null){
  const n=canvas.width,g=canvas.getContext('2d'),image=g.createImageData(n,n)
  const pixels=image.data,depth=new Float32Array(n*n)
  const parts=[
    [0,-12,8,8,8,0,0,32,0],
    [0,-2,8,12,4,16,16,16,32],
    [-6,-2,4,12,4,40,16,40,32],[6,-2,4,12,4,32,48,48,48],
    [-2,10,4,12,4,0,16,0,32],[2,10,4,12,4,16,48,0,48]
  ]
  let axes,zoom,texture,last=0
  function rotate(i,j,a){
    const c=Math.cos(a),s=Math.sin(a)
    for(const v of axes)[v[i],v[j]]=[v[i]*c-v[j]*s,v[i]*s+v[j]*c]
  }
  function face(p,u,v,x,y,w,h){
    const det=u[0]*v[1]-u[1]*v[0]
    if(det<.001)return
    const light=.76+.24*det/(Math.hypot(...u)*Math.hypot(...v))
      -.19*(u[2]*v[0]-u[0]*v[2])/(Math.hypot(...u)*Math.hypot(...v))
    const left=Math.max(0,Math.floor(p[0]+Math.min(0,u[0])+Math.min(0,v[0])))
    const right=Math.min(n,Math.ceil(p[0]+Math.max(0,u[0])+Math.max(0,v[0])))
    const top=Math.max(0,Math.floor(p[1]+Math.min(0,u[1])+Math.min(0,v[1])))
    const bottom=Math.min(n,Math.ceil(p[1]+Math.max(0,u[1])+Math.max(0,v[1])))
    for(let j=top;j<bottom;j++)for(let i=left;i<right;i++){
      const dx=i+.5-p[0],dy=j+.5-p[1]
      const a=(dx*v[1]-dy*v[0])/det,b=(dy*u[0]-dx*u[1])/det
      if(a<0||b<0||a>=1||b>=1)continue
      const k=j*n+i,z=p[2]+a*u[2]+b*v[2]
      if(z<=depth[k])continue
      const t=4*((y+Math.floor(b*h))*64+x+Math.floor(a*w)),alpha=texture[t+3]/255
      if(!alpha)continue
      depth[k]=z
      const o=k*4,behind=pixels[o+3]/255*(1-alpha)
      for(let m=0;m<3;m++)pixels[o+m]=(texture[t+m]*light*alpha+pixels[o+m]*behind)/(alpha+behind)
      pixels[o+3]=255*(alpha+behind)
    }
  }
  function draw(){
    texture=paint.getImageData(0,0,64,64).data
    depth.fill(-Infinity);pixels.fill(0)
    const scale=n/36*zoom
    for(const layer of [0,1])for(const [cx,cy,w,h,d,bx,by,ox,oy] of parts){
      const extra=layer*(w===8&&h===8?1:.5)
      const [x,y]=layer?[ox,oy]:[bx,by]
      const vector=(a,b,c)=>axes[0].map((s,i)=>scale*(a*s+b*axes[1][i]+c*axes[2][i]))
      const corner=(a,b,c)=>{
        const p=vector(cx+a*(w+extra)/2,cy+b*(h+extra)/2,c*(d+extra)/2)
        p[0]+=n/2;p[1]+=n/2
        return p
      }
      const U=vector(w+extra,0,0),V=vector(0,h+extra,0),D=vector(0,0,d+extra)
      const neg=v=>v.map(t=>-t)
      face(corner(-1,-1,1),U,V,x+d,y+d,w,h)
      face(corner(1,-1,-1),neg(U),V,x+2*d+w,y+d,w,h)
      face(corner(-1,-1,-1),D,V,x,y+d,d,h)
      face(corner(1,-1,1),neg(D),V,x+d+w,y+d,d,h)
      face(corner(-1,-1,-1),U,D,x+d,y,w,d)
      face(corner(-1,1,1),U,neg(D),x+d+w,y,w,d)
    }
    g.putImageData(image,0,0)
  }
  function turn(x,y,z=0){rotate(2,0,x);rotate(2,1,y);rotate(0,1,z);draw()}
  function defaultPose(){
    axes=[[1,0,0],[0,1,0],[0,0,1]]
    zoom=1
    rotate(2,0,-.38);rotate(2,1,.16)
  }
  function reset(){defaultPose();draw()}
  function magnify(step){zoom=Math.min(2.4,Math.max(.6,zoom+step));draw()}
  if(previewModel){
    defaultPose()
    model(previewModel==='slim')
    return
  }
  let drag
  canvas.onpointerdown=e=>{
    canvas.focus({preventScroll:true})
    canvas.setPointerCapture(e.pointerId)
    drag=[e.clientX,e.clientY]
  }
  canvas.onlostpointercapture=()=>drag=null
  canvas.onpointermove=e=>{
    if(!drag||!canvas.hasPointerCapture(e.pointerId))return
    const dx=e.clientX-drag[0],dy=e.clientY-drag[1]
    drag=[e.clientX,e.clientY]
    if(e.shiftKey)turn(0,0,dx*.015)
    else turn(dx*.015,dy*.015)
  }
  canvas.onwheel=e=>{e.preventDefault();magnify(-Math.sign(e.deltaY)*.1)}
  canvas.onkeydown=e=>{
    const v={ArrowRight:[.16,0],ArrowLeft:[-.16,0],ArrowUp:[0,-.16],ArrowDown:[0,.16]}
    if(v[e.key]){e.preventDefault();e.stopPropagation();turn(...v[e.key])}
  }
  function stick(x,y,t){
    const step=Math.min(50,t-last)*.003
    last=t
    if(Math.hypot(x,y)>.23)turn(x*step,y*step)
  }
  reset()
  function model(slim){
    const width=slim?3:4
    for(const i of [2,3]){
      parts[i][0]=(i===2?-1:1)*(4+width/2)
      parts[i][1]=slim?-1.5:-2
      parts[i][2]=width
    }
    draw()
  }
  return {draw,reset,magnify,stick,model}
}
