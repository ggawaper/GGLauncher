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
let skinView,templates,skinModel,templateName
const characters={
  steve:'Стив',alex:'Алекс',ari:'Ари',efe:'Эфе',kai:'Кай',
  makena:'Макена',noor:'Нур',sunny:'Санни',zuri:'Зури'
}
function reflectModel(){
  const slim=skinModel==='slim'
  $('#shapeLabel').textContent=slim?'Алекс · 3 пикселя':'Стив · 4 пикселя'
  panel.querySelectorAll('[data-shape]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.shape===skinModel)))
  panel.querySelectorAll('[data-character]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.character===templateName)))
  skinView.model(slim)
}
function changeModel(model){
  if(model===skinModel)return
  if(templateName&&templates?.[model][templateName])return useCharacter(templateName,model)
  remember()
  const a=skinModel==='classic'?4:3,b=7-a
  const source=document.createElement('canvas')
  source.width=source.height=64
  source.getContext('2d').drawImage(ctx.canvas,0,0)
  ctx.imageSmoothingEnabled=false
  for(const [x,y] of [[40,16],[40,32],[32,48],[48,48]]){
    ctx.clearRect(x,y,16,16)
    for(const [u,v,w,h,dest,width] of [[4,0,a,4,4,b],[4+a,0,a,4,4+b,b],[0,4,4,12,0,4],
      [4,4,a,12,4,b],[4+a,4,4,12,4+b,4],[8+a,4,a,12,8+b,b]]){
      ctx.drawImage(source,x+u,y+v,w,h,x+dest,y+v,width,h)
    }
  }
  skinModel=model
  reflectModel()
}
function closeGallery(){
  $('#skinGallery')?.remove()
  focusPad($('#openGallery'))
}
function openGallery(){
  if($('#skinGallery')||!templates)return
  const menu=document.createElement('section')
  menu.id='skinGallery'
  menu.innerHTML='<div class="row between"><h2>Стандартные скины</h2>'+btn('Назад','closeGallery()')+'</div><div id="characters"></div>'
  panel.append(menu)
  const gallery=$('#characters')
  for(const [name,title] of Object.entries(characters)){
    let model=name==='alex'?'slim':name==='steve'?'classic':skinModel
    if(!templates[model][name])model=model==='classic'?'slim':'classic'
    const data=templates[model][name]
    if(!data)continue
    const button=document.createElement('button'),view=document.createElement('canvas')
    view.width=view.height=256
    view.setAttribute('aria-hidden','true')
    const image=new Image()
    image.onload=()=>{
      if(!view.isConnected)return
      const texture=document.createElement('canvas')
      texture.width=texture.height=64
      const paint=texture.getContext('2d')
      paint.drawImage(image,0,0)
      skinRenderer(view,paint,model)
    }
    image.src='data:image/png;base64,'+data
    button.dataset.character=name
    button.setAttribute('aria-pressed',String(name===templateName))
    button.append(view,title)
    button.onclick=async()=>{
      closeGallery()
      await useCharacter(name,model)
      if(padActive&&dialog.open&&screen==='skin')focusPad($('#openGallery'))
    }
    gallery.append(button)
  }
  dialog.scrollTop=0
  focusPad(gallery.querySelector('[aria-pressed=true]')||gallery.firstElementChild||menu.querySelector('button'))
}
function updateGalleryButton(){
  const names=Object.keys(characters)
  $('#openGallery').disabled=!names.some(c=>templates.classic[c]||templates.slim[c])
  $('#fetchSkins').hidden=names.every(c=>templates.classic[c]&&templates.slim[c])
}
function skins(){
  show('Редактор скина','<button class="outline" id="fetchSkins" hidden onclick="fetchSkins()">Загрузить недостающие скины из клиента Minecraft</button><div class="skinGrid">'+
    '<section><h3>Развёртка <small>64 × 64</small></h3><canvas id="paint" width="64" height="64"></canvas></section>'+
    '<section><h3>3D-просмотр <small id="shapeLabel"></small></h3><div class="stage">'+
    '<canvas id="model" width="448" height="448" tabindex="0" aria-label="Вращение модели мышью или стрелками"></canvas>'+
    '<div class="modelTools">'+btn('−','skinView.magnify(-.15)')+btn('Сбросить вид','skinView.reset()')+btn('+','skinView.magnify(.15)')+'</div></div></section>'+
    '<div class="stack tools"><label>Цвет кисти <input id="ink" type="color" value="#1f956b" oninput="brush(false)"></label>'+
    btn('Кисть','brush(false)')+btn('Ластик','brush(true)')+btn('Отменить штрих','undo()')+
    '<div class="shapeSelect"><button data-shape="classic" onclick="changeModel(this.dataset.shape)">Стив</button><button data-shape="slim" onclick="changeModel(this.dataset.shape)">Алекс</button></div><input type="file" id="import" accept="image/png" hidden>'+
    btn('Импорт PNG','document.getElementById(&quot;import&quot;).click()')+
    '<button class="outline" id="exportSkin" onclick="exportSkin()">Экспорт PNG</button>'+
    '<button class="primary" id="saveSkin" onclick="saveSkin()">Сохранить</button></div></div>'+
    '<small>Вращение — перетаскивание или правый стик. Shift + перетаскивание — наклон. Колесо — масштаб. ПКМ на развёртке — пипетка.</small>'+
    (state.account?'<div class="row"><small>«Сохранить» меняет локальный скин. Публикация заменит скин профиля '+esc(state.account)+' для всех игроков.</small><button class="outline" id="publishSkin" onclick="publishSkin()">Опубликовать в Minecraft</button></div>':
    '<small>После сохранения скин появится при следующем запуске Minecraft. В офлайн-режиме его видите только вы.</small>'),'skin')
  undoStack=[];drawing=false;brush(false)
  panel.querySelector('.icon').insertAdjacentHTML('beforebegin','<button class="outline" id="openGallery" disabled onclick="openGallery()">'+icon('skin')+'Стандартные скины</button>')
  const c=$('#paint')
  ctx=c.getContext('2d',{willReadFrequently:true})
  const g=ctx
  skinView=skinRenderer($('#model'),g)
  skinModel=state.skinModel||'classic'
  templateName=''
  reflectModel()
  let pending=false,ready=false
  async function load(getData,initial=false,model=skinModel,name=''){
    if(pending)return
    pending=true
    if($('#publishSkin'))$('#publishSkin').disabled=true
    const buttons=[...panel.querySelectorAll('.tools button,#openGallery,#fetchSkins')]
    buttons.forEach(b=>b.disabled=true)
    c.style.pointerEvents='none'
    $('#error')?.remove()
    try{
      const data=await getData()
      if(!c.isConnected)return
      if(!data){
        fail('Нет локального скина. Импортируйте PNG или загрузите ресурсы Minecraft.')
        return
      }
      const im=new Image()
      im.src='data:image/png;base64,'+data
      await im.decode()
      if(!c.isConnected)return
      if(im.width!==64||im.height!==64)throw new Error('Нужен PNG размером 64 × 64')
      if(!initial&&ready)remember()
      g.clearRect(0,0,64,64);g.drawImage(im,0,0)
      if(model==='auto'){
        const opaque=(x,y,w)=>g.getImageData(x,y,w,12).data.some((v,i)=>i%4===3&&v>0)
        model=opaque(44,20,3)&&opaque(36,52,3)&&!opaque(54,20,2)&&!opaque(46,52,2)?'slim':'classic'
      }
      ready=true
      skinModel=model
      templateName=name
      reflectModel()
    }catch(e){if(c.isConnected)fail(e.message)}
    finally{
      pending=false
      if(c.isConnected){
        buttons.forEach(b=>b.disabled=false)
        if(templates)updateGalleryButton()
        panel.querySelectorAll('[data-shape]').forEach(b=>b.disabled=!ready)
        c.style.pointerEvents=ready?'auto':'none'
        $('#saveSkin').disabled=$('#exportSkin').disabled=!ready
        if($('#publishSkin'))$('#publishSkin').disabled=!ready
        if(padActive&&document.activeElement===document.body)initialFocus()
      }
    }
  }
  window.useCharacter=(name,model)=>{
    if(!templates[model][name])model=model==='classic'?'slim':'classic'
    return load(()=>templates[model][name],false,model,name)
  }
  window.fetchSkins=async()=>{
    const button=$('#fetchSkins')
    button.disabled=true
    try{
      templates=await rpc('standardSkins',{download:true})
      if(!c.isConnected)return
      updateGalleryButton()
      if(!ready)await useCharacter('steve','classic')
      else reflectModel()
    }finally{button.disabled=false}
  }
  load(async()=>{
    templates??=await rpc('standardSkins')
    return state.skin||templates.classic.steve
  },true,skinModel,state.skin?(state.skinCharacter||''):'steve')
  $('#import').onchange=e=>{
    const f=e.target.files[0];if(!f)return
    e.target.value=''
    if(f.size>100000||f.type!=='image/png')return fail('Нужен PNG до 100 КБ')
    load(()=>new Promise((resolve,reject)=>{
      const reader=new FileReader()
      reader.onload=()=>resolve(reader.result.split(',')[1])
      reader.onerror=()=>reject(new Error('Не удалось прочитать PNG'))
      reader.readAsDataURL(f)
    }),false,'auto')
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
  undoStack.push({image:ctx.getImageData(0,0,64,64),skinModel,templateName})
  if(undoStack.length>60)undoStack.shift()
}
function undo(){
  if(!undoStack.length)return
  const prev=undoStack.pop()
  ctx.putImageData(prev.image,0,0)
  skinModel=prev.skinModel;templateName=prev.templateName
  reflectModel()
}
function brush(flag){
  eraser=flag
  document.querySelectorAll('.tools button').forEach((b,i)=>b.classList.toggle('selected',i===Number(flag)))
}
function dot(e,pick=false){
  const r=ctx.canvas.getBoundingClientRect()
  const x=Math.floor(64*(e.clientX-r.left)/r.width),y=Math.floor(64*(e.clientY-r.top)/r.height)
  if(x<0||x>=64||y<0||y>=64)return
  if(pick){
    $('#ink').value='#'+[...ctx.getImageData(x,y,1,1).data.slice(0,3)].map(n=>n.toString(16).padStart(2,'0')).join('')
    brush(false)
  }else if(eraser)ctx.clearRect(x,y,1,1)
  else{ctx.fillStyle=$('#ink').value;ctx.fillRect(x,y,1,1)}
  if(!pick){
    if(templateName){templateName='';reflectModel()}
    else skinView.draw()
  }
}
function skinData(){return {png:ctx.canvas.toDataURL().split(',')[1],model:skinModel,character:templateName}}
function saveSkin(close=true){return update('skin',skinData(),close)}
async function publishSkin(){
  const button=$('#publishSkin')
  const controls=[...panel.querySelectorAll('button,input')]
  controls.forEach(el=>el.disabled=true)
  $('#paint').style.pointerEvents='none'
  button.textContent='Публикация…'
  busy=true
  try{
    await update('publishSkin',{...skinData(),profile:state.account})
    notifySaved('Скин профиля обновлён. Перезапустите Minecraft.')
  }finally{
    busy=false
    controls.forEach(el=>el.disabled=false)
    if($('#paint'))$('#paint').style.pointerEvents='auto'
    button.textContent='Опубликовать в Minecraft'
  }
}
async function exportSkin(){await saveSkin(false);await update('export',{},false)}

