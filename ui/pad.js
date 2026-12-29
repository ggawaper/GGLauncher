let padActive=false,previousButtons=[],held='',repeatAt=0,changing=false
let webPadConnected=false,padConnected=false,fullPad=false
function updatePadStatus(){
  const label=$('#padStatus')
  if(label)label.textContent=padConnected?'Геймпад подключён':'Геймпад не обнаружен'
}
function syncPad(s){
  padConnected=s.connected
  updatePadStatus()
  if(fullPad===s.fullscreen)return
  fullPad=s.fullscreen
  padMode(fullPad)
  if(fullPad&&!dialog.open)initialFocus()
}
function backAction(){
  if($('#skinGallery'))return closeGallery()
  if($('#itemPanel'))return closeItems()
  if(picker)return picker.cancel()
  if(busy)return
  if(['project','installed'].includes(screen)&&dialog.open)return mods()
  if(['plan','remove'].includes(screen)&&dialog.open)return mods()
  if(dialog.open)return dialog.close()
  if(!fullPad)return initialFocus()
  if(running)return fail('Сначала закройте Minecraft.')
  show('Выйти из GGLauncher?', '<div class="row">'+
    btn('Остаться','dialog.close()','primary stay')+btn('Выйти','quitLauncher()')+'</div>','exit')
  $('.stay').focus()
}
async function quitLauncher(){
  if(dialog.open&&screen==='exit')await rpc('quit')
}
function padMode(enabled){
  if(enabled===padActive)return
  padActive=enabled
  document.body.classList.toggle('pad',enabled)
  const hint=$('footer .hint')
  if(!hint.dataset.original)hint.dataset.original=hint.innerHTML
  hint.innerHTML=enabled?icon('pad')+'<span><kbd>A</kbd> Выбрать</span><span><kbd>B / Esc</kbd> Назад или выход</span><span><kbd>LB / RB</kbd> Сборка</span><span><kbd>Y</kbd> Моды</span>':hint.dataset.original
}
document.addEventListener('pointerdown',()=>{if(!fullPad)padMode(false)})
document.addEventListener('keydown',()=>{if(!fullPad)padMode(false)})
let picker=null
function openPicker(select){
  const options=Array.from(select.options).filter(o=>!o.hidden&&!o.matches(':disabled'))
  if(!options.length||picker)return
  const box=document.createElement('dialog')
  box.className='pad-picker'
  box.setAttribute('aria-labelledby','pickerTitle')
  box.innerHTML='<h2 id="pickerTitle"></h2><div class="choices"></div><small>↑ ↓ Перемещение · ← → Страница · A Выбрать · B Назад</small>'
  box.firstChild.textContent=select.getAttribute('aria-label')||select.labels[0]?.firstChild.textContent||'Выбор'
  const list=box.querySelector('.choices')
  function finish(option){
    if(picker?.box!==box)return
    observer.disconnect()
    picker=null
    box.close()
    box.remove()
    if(!select.isConnected||!dialog.open)return
    focusPad(select)
    if(option&&select.options[option.index]===option&&!option.selected){
      select.selectedIndex=option.index
      select.dispatchEvent(new Event('change',{bubbles:true}))
    }
  }
  const rows=options.map(option=>{
    const row=document.createElement('button')
    row.textContent=option.label
    if(option.selected)row.setAttribute('aria-current','true')
    row.onclick=()=>finish(option)
    list.append(row)
    return row
  })
  const current=rows.find(row=>row.hasAttribute('aria-current'))||rows[0]
  function move(dir){
    const page=Math.max(1,Math.floor(list.clientHeight/rows[0].offsetHeight)-1)
    const step={up:-1,down:1,left:-page,right:page}[dir]
    const index=rows.indexOf(document.activeElement)
    focusPad(index<0?current:rows[Math.max(0,Math.min(rows.length-1,index+step))])
  }
  // Loader options can be replaced while their request is in flight.
  const observer=new MutationObserver(()=>finish())
  observer.observe(select,{childList:true})
  observer.observe(panel,{childList:true})
  picker={box,rows,current,move,cancel:()=>finish()}
  box.oncancel=e=>{e.preventDefault();finish()}
  box.onclick=e=>{if(e.target===box)finish()}
  box.onkeydown=e=>{
    if(e.key.startsWith('Arrow')){
      e.preventDefault()
      move(e.key.slice(5).toLowerCase())
    }
  }
  document.body.append(box)
  box.showModal()
  focusPad(current)
}
function padElements(){
  if(picker)return picker.rows
  return [...(dialog.open?panel:document).querySelectorAll('button,input,select,summary')].filter(e=>e.getClientRects().length&&!e.disabled&&e.offsetWidth)
}
function focusPad(el){
  if(!el)return
  el.focus({preventScroll:true})
  el.scrollIntoView({block:'nearest',inline:'nearest'})
}
function initialFocus(){
  if(!padActive)return
  if(picker){
    if(!picker.rows.includes(document.activeElement))focusPad(picker.current)
    return
  }
  const list=padElements()
  focusPad(dialog.open?(list.find(e=>e.matches('.current'))||list.find(e=>!e.matches('.icon'))||list[0]):list.find(e=>e.matches('.play'))||list[0])
}
function padMove(direction){
  if(picker)return picker.move(direction)
  const el=document.activeElement, list=padElements()
  if(!list.includes(el))return initialFocus()
  const horizontal=['left','right'].includes(direction), sign=['right','down'].includes(direction)?1:-1
  if(horizontal&&el.matches('input[type=range]')){
    el.value=Number(el.value)+sign
    el.dispatchEvent(new Event('input'))
    return
  }
  const a=el.getBoundingClientRect()
  let best=Infinity, target
  for(const candidate of list){
    const b=candidate.getBoundingClientRect()
    const dx=b.left+b.width/2-a.left-a.width/2, dy=b.top+b.height/2-a.top-a.height/2
    const forward=sign*(horizontal?dx:dy), side=Math.abs(horizontal?dy:dx)
    if(forward<3)continue
    const aligned=horizontal?b.top<a.bottom&&a.top<b.bottom:b.left<a.right&&a.left<b.right
    const score=forward+side*(aligned?.25:2)+(aligned?0:100)
    if(score<best){best=score;target=candidate}
  }
  focusPad(target)
}
function padInput(g,t){
  if(screen==='skin'&&dialog.open&&!$('#skinGallery'))skinView?.stick(g.axes[2]||0,g.axes[3]||0,t)
  const buttons=g.buttons.map(b=>b.pressed), pressed=i=>buttons[i]&&!previousButtons[i]
  const x=g.axes[0]||0,y=g.axes[1]||0
  const axis=Math.max(Math.abs(x),Math.abs(y))>(held?.38:.58)?
    (Math.abs(x)>Math.abs(y)?(x<0?'left':'right'):(y<0?'up':'down')):''
  const dir=['up','down','left','right'].find((s,i)=>buttons[i+12])||axis
  if(dir||buttons.some(Boolean))padMode(true)
  if(pressed(1)||pressed(8)){
    if(busy&&$('#phase'))cancelWork()
    else backAction()
  }else if($('#itemGrid')&&(pressed(4)||pressed(5))){
    drawItems(itemPage+(pressed(5)?1:-1),true)
  }else if(!busy&&!dialog.open&&(pressed(4)||pressed(5))){
    if(!changing){
      changing=true
      choose(state.packs.indexOf(pack())+(pressed(5)?1:-1)).finally(()=>changing=false)
    }
  }else if(!busy&&!dialog.open&&pressed(3))mods()
  else if(pressed(0)){
    const el=document.activeElement
    if(!padElements().includes(el))initialFocus()
    else if(el.matches('select'))openPicker(el)
    else if(el.id==='query')searchMods()
    else el.click()
  }else if(dir&&(dir!==held||t>=repeatAt)){
    padMove(dir)
    repeatAt=t+(dir===held?145:400)
  }
  held=dir
  previousButtons=buttons
}
function controller(t){
  requestAnimationFrame(controller)
  const pads=Array.from(navigator.getGamepads()).filter(g=>g?.mapping==='standard')
  webPadConnected=pads.length>0
  const g=pads.find(g=>g.buttons.some(b=>b.pressed)||g.axes.some(v=>Math.abs(v)>.58))||pads[0]
  if(!g||!document.hasFocus()||running){
    previousButtons=g?g.buttons.map(b=>b.pressed):[]
    held=''
    if(!g&&!fullPad)padMode(false)
    return
  }
  padInput(g,t)
}

