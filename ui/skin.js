let ctx, undoStack=[], drawing=false, eraser=false
function avatar(data){
  const img=new Image()
  img.onload=()=>{
    const c=document.createElement('canvas')
    c.width=c.height=8;c.className='avatar'
    const g=c.getContext('2d')
    for(const x of [8,40])g.drawImage(img,x,8,8,8,0,0,8,8)
    $('#avatar').replaceChildren(c)
  }
  img.src='data:image/png;base64,'+data
}
function skins(){
  show('Редактор скина','<div class="skinGrid"><canvas id="paint" width="64" height="64"></canvas><div class="stack">'+
    '<label>Цвет кисти <input id="ink" type="color" value="#1f956b" oninput="brush(false)"></label>'+
    btn('Кисть','brush(false)')+btn('Ластик','brush(true)')+btn('Отменить штрих','undo()')+
    '<label class="file">Импорт PNG<input type="file" id="import" accept="image/png"></label>'+
    btn('Экспорт PNG','exportSkin()')+btn('Сохранить','saveSkin()','primary')+'</div></div>'+
    '<small>Развёртка 64 × 64 · Правая кнопка берёт цвет. Скин сохраняется в лаунчере и меняет аватар. В игру автоматически не загружается.</small>','skin')
  undoStack=[];drawing=false;brush(false)
  const c=$('#paint')
  ctx=c.getContext('2d',{willReadFrequently:true})
  const g=ctx
  function load(src){
    const im=new Image()
    im.onload=()=>{
      if(im.width!==64||im.height!==64)return fail('Нужен PNG размером 64 × 64')
      g.clearRect(0,0,64,64);g.drawImage(im,0,0)
    }
    im.onerror=()=>fail('Не удалось прочитать PNG')
    im.src=src
  }
  if(state.skin)load('data:image/png;base64,'+state.skin)
  else{
    g.fillStyle='#ffbb83';g.fillRect(8,0,16,8);g.fillRect(0,8,32,8)
    face.forEach((row,y)=>[...row].forEach((i,x)=>{g.fillStyle=palette[i];g.fillRect(8+x,8+y,1,1)}))
    for(const [x,y,w] of [[0,16,4],[16,16,8],[40,16,4],[16,48,4],[32,48,4]]){
      g.fillStyle=x===0||x===16&&y===48?'#14212c':'#17605c'
      g.fillRect(x+4,y,2*w,4);g.fillRect(x,y+4,2*w+8,12)
    }
  }
  $('#import').onchange=e=>{
    const f=e.target.files[0];if(!f)return
    if(f.size>100000||f.type!=='image/png')return fail('Нужен PNG до 100 КБ')
    remember()
    const reader=new FileReader()
    reader.onload=()=>load(reader.result);reader.readAsDataURL(f)
  }
  c.oncontextmenu=e=>e.preventDefault()
  c.onpointerdown=e=>{
    c.setPointerCapture(e.pointerId)
    if(e.button===2){dot(e,true);return}
    remember();drawing=true;dot(e)
  }
  c.onpointermove=e=>{if(drawing)dot(e)}
  c.onlostpointercapture=()=>drawing=false
}
function remember(){
  undoStack.push(ctx.getImageData(0,0,64,64))
  if(undoStack.length>60)undoStack.shift()
}
function undo(){if(undoStack.length)ctx.putImageData(undoStack.pop(),0,0)}
function brush(flag){
  eraser=flag
  document.querySelectorAll('.skinGrid button').forEach((b,i)=>b.classList.toggle('selected',i===Number(flag)))
}
function dot(e,pick=false){
  const r=ctx.canvas.getBoundingClientRect()
  const x=Math.floor(64*(e.clientX-r.left)/r.width),y=Math.floor(64*(e.clientY-r.top)/r.height)
  if(pick){
    $('#ink').value='#'+[...ctx.getImageData(x,y,1,1).data.slice(0,3)].map(n=>n.toString(16).padStart(2,'0')).join('')
    brush(false)
  }else if(eraser)ctx.clearRect(x,y,1,1)
  else{ctx.fillStyle=$('#ink').value;ctx.fillRect(x,y,1,1)}
}
function saveSkin(close=true){return update('skin',{png:ctx.canvas.toDataURL().split(',')[1]},close)}
async function exportSkin(){await saveSkin(false);await update('export',{},false)}
