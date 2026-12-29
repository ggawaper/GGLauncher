let state, busy=false, running=null, lastExit=0, versions=[], builds=[], screen='', ticket=0
const pack=()=>state.packs.find(p=>p.id===state.current)
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;")
const btn=(label,fn,cl='outline')=>'<button class="'+cl+'" onclick="'+fn+'">'+label+'</button>'
const input=(id,val='',max=32)=>'<input id="'+id+'" maxlength="'+max+'" value="'+esc(val)+'">'
const option=(val,label)=>'<option value="'+esc(val)+'">'+esc(label)+'</option>'
const api=()=>window.pywebview.api

$('nav').innerHTML=['Главная','Сборки','Моды','Скины','Загрузки'].map((s,i)=>btn(
  icon(['home','cube','mods','skin','download'][i])+s,
  ['window.scrollTo(0,0)','library()','mods()','skins()','downloads()'][i],i?'':'active')).join('')

function show(title,html,kind=''){
  ticket++
  screen=kind
  dialog.dataset.screen=kind
  panel.innerHTML='<div class="row between"><h2>'+esc(title)+'</h2><button class="icon" aria-label="Закрыть" onclick="dialog.close()">'+icon('close')+'</button></div>'+html
  dialog.classList.toggle('wide',kind==='skin')
  if(!dialog.open)dialog.showModal()
  dialog.scrollTop=0
  panel.querySelector('button').focus()
  if(padActive)requestAnimationFrame(initialFocus)
}
dialog.onclick=e=>{if(e.target===dialog&&!busy)$('#skinGallery')?closeGallery():$('#itemPanel')?closeItems():dialog.close()}
dialog.oncancel=e=>{
  if($('#skinGallery')){e.preventDefault();return closeGallery()}
  if(busy||$('#itemPanel'))e.preventDefault()
  if($('#itemPanel'))closeItems()
}
// The native close event may wait for a frame when the WebView is hidden.
new MutationObserver(()=>{
  if(dialog.open)return
  screen=''
  ticket++
  render()
  if(padActive)initialFocus()
}).observe(dialog,{attributes:true,attributeFilter:['open']})
function fail(error){
  if(dialog.open){
    let el=$('#error')
    if(!el){el=document.createElement('p');el.id='error';panel.append(el)}
    el.textContent=String(error)
    el.scrollIntoView({block:'nearest'})
  }else show('Не получилось','<p>'+esc(error)+'</p>'+btn('Понятно','dialog.close()'))
}
window.addEventListener('unhandledrejection',e=>fail(e.reason.message||e.reason))
async function rpc(action,args={}){
  const res=await api().call(action,args)
  if(res.error)throw new Error(res.error)
  return res.value
}
async function update(action,args={},close=true){
  state=await rpc(action,args)
  if(close)dialog.close()
  render()
  const message={settings:'Настройки сохранены',rename:'Изменения сохранены',archive:'Сборка в архиве',restore:'Сборка восстановлена',create:'Сборка создана',install:'Сборка готова к запуску',skin:'Скин сохранён'}[action]
  if(message&&close)notifySaved(message)
}
let noticeTimer
function notifySaved(text){
  clearTimeout(noticeTimer)
  const notice=$('#notice')
  notice.textContent=text
  notice.hidden=false
  noticeTimer=setTimeout(()=>notice.hidden=true,2300)
}
function render(){
  if(!state)return
  const p=pack()
  applyAppearance(state)
  renderUpdates()
  $('.account').title=state.account||state.nick+' · Офлайн'
  $('#nick').textContent=state.account?state.account:state.nick+' · Офлайн'
  if(state.skin)avatar(state.skin)
  const status=$('.packStatus')
  status.hidden=!running||running===p?.id
  status.textContent=status.hidden?'':'Запущена другая сборка'
  $('.packFolder').hidden=!p
  $('h1').textContent=p?p.name:'Первая сборка'
  if(p)$('h1').insertAdjacentHTML('afterbegin',packArt(p.icon,p.loader))
  $('.meta').innerHTML=p?'Minecraft '+esc(p.version)+'<i></i>'+esc(p.loader)+(p.build?' '+esc(p.build):'')+(p.mods.length?'<i></i>Моды · '+p.mods.length:''):'Выберите версию игры и загрузчик'
  const playBtn=$('.play')
  playBtn.innerHTML=icon(!p?'plus':'play')+(!p?'Создать':running?(running===p.id?'В игре':'Игра запущена'):p.installed?'Играть':'Установить')
  playBtn.disabled=!!running&&!!p
  $('.actions button[title="Параметры сборки"]').hidden=!p

  $('.label').hidden=!state.packs.length&&!state.archive?.length
  $('.cards').innerHTML=state.packs.map((v,i)=>btn(packArt(v.icon,v.loader)+'<span>'+esc(v.name)+'<small>'+esc(v.version)+' · '+esc(v.loader)+'</small></span>'+icon(p===v?'ok':'right'),'choose('+i+')','card '+(p===v?'current':''))).join('')
  if(state.archive?.length)$('.cards').insertAdjacentHTML('beforeend',btn('Вернуть из архива','update(&quot;restore&quot;)'))
  const rail=$('.cards'),active=rail.querySelector('.current')
  if(active){
    const left=active.getBoundingClientRect().left-rail.getBoundingClientRect().left
    if(left<0||left+active.offsetWidth>rail.clientWidth+1)rail.scrollLeft+=left
  }
  updatePager()
}
function updatePager(){
  const rail=$('.cards'),pager=$('.pager'),end=rail.scrollWidth-rail.clientWidth
  pager.hidden=end<2||document.body.dataset.library==='list'
  pager.firstElementChild.disabled=rail.scrollLeft<2
  pager.lastElementChild.disabled=rail.scrollLeft>=end-2
}
function pageCards(dir){
  const rail=$('.cards')
  rail.scrollBy({left:dir*rail.clientWidth,behavior:reducedMotion()?'instant':'smooth'})
}
window.addEventListener('resize',updatePager)
async function choose(i){
  if(!state.packs.length||busy)return
  const items=state.packs
  await update('select',{id:items[(i+items.length)%items.length].id})
  if(padActive)initialFocus()
}
function library(){ show('Мои сборки','<div class="libraryGrid">'+($('.cards').innerHTML||'<p>У вас пока нет сборок.</p>')+'</div>'+btn('Новая сборка','createPack()','primary'),'library') }
async function createPack(refresh=false,optVersion=null){
  show('Новая сборка','<p>Загружаем каталог Mojang…</p>','create')
  const id=ticket
  try{
    if(!versions.length||refresh)versions=await rpc('versions',{refresh})
  }catch(e){
    if(id===ticket)show('Каталог недоступен','<p>'+esc(e.message)+'</p>'+btn('Повторить','createPack(true)'))
    return
  }
  if(id!==ticket)return
  show('Новая сборка',iconField(null,'Vanilla')+'<label>Название'+input('name')+'</label><div class="row"><label>Каталог<select id="type" onchange="populate()">'+
    option('release','Релизы')+option('snapshot','Снапшоты')+option('old','Alpha и Beta')+'</select></label>'+
    '<label>Поиск версии<input id="filter" placeholder="Например, 1.21" oninput="populate()"></label></div>'+
    '<label>Версия Minecraft<select id="ver" onchange="loadBuilds()"></select></label>'+
    '<label>Загрузчик<select id="loader" onchange="loadBuilds()"><option>Vanilla</option><option>Fabric</option><option>Forge</option></select></label>'+
    '<label id="optWrap" hidden><input type="checkbox" id="opt" onchange="chooseOpt()"> Установить OptiFine и подобрать Forge</label>'+
    '<small id="optNote" hidden></small>'+
    '<label id="previewWrap" hidden><input type="checkbox" id="preview" onchange="document.getElementById(&quot;savePack&quot;).disabled=!this.checked"> Согласен установить предварительный выпуск OptiFine</label>'+
    '<label id="buildWrap" hidden>Версия загрузчика<select id="build" onchange="offerGGPad()"></select></label>'+
    '<label id="sodiumWrap" hidden><input type="checkbox" id="sodium" onchange="chooseGraphics()"> Установить Sodium для повышения FPS</label>'+
    '<label id="irisWrap" hidden><input type="checkbox" id="iris" checked> Добавить Iris для поддержки шейдеров</label>'+
    '<label id="ggpadWrap" hidden><input type="checkbox" id="ggpad"> Установить GGPad с GitHub для игры с геймпадом · настройки F8</label>'+
    '<div class="row">'+btn('Обновить список','createPack(true)')+'<button id="savePack" class="primary" onclick="savePack()">Создать сборку</button></div>','create')
  $('#name').placeholder='Например, Северная тайга'
  populate()
  if(optVersion && Array.from($('#ver').options).some(o=>o.value===optVersion)){
    $('#ver').value=optVersion
    $('#loader').value='Forge'
    await loadBuilds()
    if(id+1!==ticket||$('#opt').disabled)return
    $('#opt').checked=true
    await chooseOpt()
  }
  $('#name')?.focus()
}
function populate(){
  $('#ver').innerHTML=versions.filter(([v,t])=>t.startsWith($('#type').value)&&v.toLowerCase().includes($('#filter').value.toLowerCase())).map(([v])=>option(v,v)).join('')
  loadBuilds()
}
let buildSeq=0,ggpadBuilds=[]
async function chooseOpt(){
  const seq=buildSeq,id=ticket,box=$('#opt'),build=$('#build'),note=$('#optNote')
  $('#previewWrap').hidden=true
  $('#preview').checked=false
  $('#savePack').disabled=false
  note.hidden=!box.checked
  build.disabled=box.checked
  if(!box.checked)return
  box.disabled=true
  $('#savePack').disabled=true
  note.textContent='Подбираем совместимый Forge…'
  try{
    const matches=await rpc('optVersions',{version:$('#ver').value,details:true,preview:true})
    if(seq!==buildSeq||id!==ticket)return
    const available=new Set(Array.from(build.options,o=>o.value))
    const choices=Object.keys(matches).filter(v=>available.has(v))
    const shared=choices.filter(v=>ggpadBuilds.includes(v))
    const best=shared.find(v=>!matches[v].startsWith('preview_'))||shared[0]||choices[0]
    if(!best)throw new Error('В каталоге OptiFine нет выпуска с указанной совместимой версией Forge для этого Minecraft.')
    if(!shared.length&&$('#ggpad').checked)
      throw new Error('Для GGPad и OptiFine нет общей версии Forge. Чтобы установить только OptiFine, снимите отметку GGPad.')
    build.value=best
    offerGGPad()
    $('#previewWrap').hidden=!matches[best].startsWith('preview_')
    note.textContent=matches[best]+' · Forge '+best+
      (shared.length?' · Совместимо с GGPad':ggpadBuilds.length?'. Для GGPad нужен другой Forge.':'')
  }catch(e){
    box.checked=build.disabled=false
    note.textContent=e.message
  }finally{
    if(seq===buildSeq&&id===ticket){
      box.disabled=false
      $('#savePack').disabled=!$('#previewWrap').hidden
    }
  }
}
function offerGGPad(){
  const available=ggpadBuilds.includes($('#build').value)
  $('#ggpadWrap').hidden=!available
  if(!available)$('#ggpad').checked=false
}
function chooseGraphics(){
  const enabled=$('#sodium').checked
  $('#irisWrap').hidden=!enabled
  if(enabled)$('#build').selectedIndex=0
  $('#build').disabled=enabled
}
async function loadBuilds(){
  const seq=++buildSeq, id=ticket, version=$('#ver').value, loader=$('#loader').value
  updateDefaultIcon(loader)
  $('#optWrap').hidden=loader!=='Forge'
  $('#sodiumWrap').hidden=$('#irisWrap').hidden=true
  $('#sodium').checked=false
  $('#iris').checked=true
  $('#previewWrap').hidden=true
  $('#preview').checked=false
  $('#opt').checked=$('#build').disabled=false
  $('#opt').disabled=$('#optNote').hidden=true
  $('#buildWrap').hidden=loader==='Vanilla'
  $('#savePack').disabled=!version||loader!=='Vanilla'
  $('#build').innerHTML=''
  ggpadBuilds=[]
  offerGGPad()
  $('#error')?.remove()
  if(loader==='Vanilla'||!version)return
  $('#build').innerHTML=option('','Проверка совместимости…')
  try{
    const {builds:list,ggpad}=await rpc('loaders',{version,loader,withGGPad:true})
    if(seq!==buildSeq||id!==ticket)return
    $('#build').innerHTML=list.map(v=>option(v,v)).join('')||option('','Нет совместимых выпусков')
    $('#savePack').disabled=!list.length
    $('#opt').disabled=!list.length
    $('#sodiumWrap').hidden=loader!=='Fabric'||!list.length
    ggpadBuilds=ggpad
    offerGGPad()
  }catch(e){if(id===ticket&&seq===buildSeq){$('#build').innerHTML=option('','Недоступно');fail(e.message)}}
}
async function savePack(){
  $('#savePack').disabled=true
  const opt=$('#loader').value==='Forge'&&$('#opt').checked
  const preview=opt&&!$('#previewWrap').hidden&&$('#preview').checked
  const sodium=$('#loader').value==='Fabric'&&$('#sodium').checked,iris=$('#iris').checked
  try{await update('create',{version:$('#ver').value,loader:$('#loader').value,build:$('#build').value,
    name:$('#name').value,icon:$('#iconField').dataset.item,ggpad:$('#ggpad').checked},!opt&&!sodium)
    if(opt)await installOpt(preview)
    if(sodium)await graphics(iris)
  }
  finally{if($('#savePack'))$('#savePack').disabled=false}
}
function folder(){return rpc('folder')}
function instance(){return rpc('instance',{id:state.current})}
function details(){
  const p=pack()
  show('Параметры сборки',iconField(p.icon,p.loader)+'<p>Minecraft '+esc(p.version)+' · '+esc(p.loader)+' '+esc(p.build)+'</p><label>Название'+input('rename',p.name)+'</label>'+
    btn('Сохранить','rename()','primary')+'<div class="row">'+btn('Моды','mods()')+btn('Папка сборки','instance()')+'</div>'+
    (p.installed?'<div class="row">'+btn('Восстановить','install()')+btn('Журнал','openLog()')+'</div>':'')+
    btn('Убрать в архив','archivePack()')+'<small>Архив сохраняет папку и миры. Вернуть сборку можно из библиотеки.</small>','details')
}
function rename(){return update('rename',{id:state.current,name:$('#rename').value,icon:$('#iconField').dataset.item})}
function archivePack(){return update('archive',{id:state.current})}
function openLog(){return update('log',{id:state.current})}
async function work(title,action,args={}){
  if(busy)return
  busy=true
  const transfer=['add','install','installGraphics','installOptiFine','installGGPad'].includes(action)
  show(transfer?'Загрузки':title,(transfer?'<strong>'+esc(title)+'</strong>':'')+'<p id="phase">Подготовка…</p><progress></progress>'+
    (transfer?'<div id="destination"></div><details><summary>История загрузок</summary><div id="journal"></div></details>':'')+
    btn('Отменить','cancelWork()'),'work')
  if(transfer)loadJournal()
  panel.querySelector('.icon').hidden=true
  try{
    const adding=['add','installOptiFine','installGraphics','installGGPad'].includes(action)
    await update(action,args,!adding)
    if(adding)mods(action==='installOptiFine'?'OptiFine установлен':'Установка завершена')
  }catch(e){
    show(title,'<p>'+esc(e.message)+'</p>'+btn('Закрыть','dialog.close()'))
  }finally{busy=false}
}
function cancelWork(){api().cancel();$('#phase').textContent='Отменяем…';panel.lastChild.disabled=true}
function install(){return work('Установка · '+pack().name,'install',{id:state.current})}
async function play(){
  if(!state||busy)return
  if(!pack())return createPack()
  if(running)return
  if(!pack().installed)return install()
  running=state.current;render()
  try{await update('play',{id:state.current})}catch(e){running=null;render();throw e}
}
async function poll(){
  try{
    const s=await api().status(webPadConnected)
    syncPad(s)
    if(s.transfer&&$('#destination'))$('#destination').innerHTML=transferInfo(s.transfer)
    if(s.progress&&$('#phase')){
      const {label,n,total}=s.progress
      if(!panel.lastChild.disabled)$('#phase').textContent=label+(total?' · '+Math.min(100,Math.round(n/total*100))+'%':'')
      if(total){$('progress').max=total;$('progress').value=n}
      else $('progress').removeAttribute('value')
    }
    if(s.running!==running){running=s.running;render()}
    if(s.exit&&lastExit!==s.exit.time){
      lastExit=s.exit.time
      if(s.exit.code!==0){
        const pid=s.exit.pid
        show('Игра завершилась с ошибкой','<p>Код выхода '+s.exit.code+'. Проверьте журнал или восстановите сборку.</p>'+btn('Открыть журнал','errorLog()'))
        window.errorLog=()=>update('log',{id:pid})
      }
    }
  }finally{setTimeout(poll,500)}
}
function account(){
  show('Аккаунты','<label>Офлайн-профиль'+input('localNick',state.nick,16)+'</label>'+
    btn('Использовать локальный ник','local()','primary')+'<p>Игра без входа и подтверждений. Для Realms и защищённых серверов нужен Microsoft.</p>'+
    (state.account?btn('Выйти · '+esc(state.account),'local()'):
    '<details '+(state.client?'open':'')+'><summary>Вход в Microsoft</summary><div class="stack"><p>Для входа нужен Client ID приложения с доступом к Minecraft API. Сеанс действует до закрытия лаунчера.</p><label>Client ID'+input('client',state.client,36)+'</label>'+btn('Войти через браузер','login()')+'</div></details>'))
  $('#localNick').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();local()}}
}
async function local(){
  await update('settings',{...prefs(),nick:$('#localNick').value},false)
  await update('offline')
}
function login(){return work('Вход в Microsoft','login',{client:$('#client').value})}
let releaseInfo=null,checkingRelease=false,releaseError=''
function updateFields(){
  return '<section><h3>Обновления</h3><small id="updateStatus" role="status"></small>'+
    '<div class="row"><button id="checkUpdates" class="outline" onclick="checkUpdates()">Проверить обновления</button>'+
    '<button id="openRelease" class="primary" onclick="rpc(\'openRelease\')" hidden>Открыть выпуск на GitHub ↗</button></div></section>'
}
function renderUpdates(){
  const badge=$('#version'),latest=releaseInfo?.latest,available=releaseInfo?.available
  badge.textContent=available?'Доступна '+latest:state.version
  badge.classList.toggle('releaseAvailable',!!available)
  const status=$('#updateStatus')
  if(!status)return
  const result=available?'Доступна версия '+latest+'.':latest===state.version?'Установлена последняя версия.':
    latest?'Версия на GitHub — '+latest+'. Установленная версия новее.':'Стабильные выпуски на GitHub.'
  status.textContent='GGLauncher '+state.version+' · '+(checkingRelease?'Проверяем GitHub…':releaseError||result)
  $('#checkUpdates').disabled=checkingRelease
  $('#openRelease').hidden=!available
}
async function checkUpdates(){
  if(checkingRelease)return
  checkingRelease=true
  releaseError=''
  renderUpdates()
  try{releaseInfo=await rpc('checkUpdates')}
  catch(e){releaseError=e.message}
  finally{checkingRelease=false;renderUpdates()}
}
function prefs(){return {nick:state.nick,light:state.light,color:state.color,ram:state.ram,padMode:state.padMode,autoUpdates:state.autoUpdates,appearance:{...state.appearance}}}
let draft
function settings(){
  draft=prefs()
  const [design,cover]=appearanceFields()
  show('Настройки','<div class="preferences"><div>'+design+'</div><div>'+cover+'<section><h3>Управление</h3><label>Режим геймпада<select id="padMode" onchange="draft.padMode=this.value">'+
    option('auto','Автоматически при подключении')+option('on','Всегда включён')+option('off','Выключен')+
    '</select><small id="padStatus"></small></label>'+
    '</section><section><h3>Запуск игры</h3><label>Память Java · <output>'+state.ram+'</output> ГБ<input type="range" min="1" max="32" value="'+state.ram+'" oninput="draft.ram=+this.value;this.previousElementSibling.textContent=this.value"></label>'+
    '<div>Java<small id="javaPath">'+esc(state.java||'Автоматически от Mojang')+'</small></div><div class="row">'+btn('Выбрать Java','pickJava()')+btn('Автоматически','autoJava()')+'</div>'+
    '<h3>Данные лаунчера</h3><small>'+esc(state.root)+'</small>'+btn('Открыть папку','openRoot()')+'</section>'+updateFields()+
    '<label><input id="autoUpdates" type="checkbox" onchange="draft.autoUpdates=this.checked"> Проверять при запуске</label></div></div><div class="row saveBar">'+btn('Отмена','dialog.close()')+btn('Сохранить','saveSettings()','primary')+'</div>','settings')
  $('#autoUpdates').checked=draft.autoUpdates
  renderUpdates()
  $('#padMode').value=draft.padMode
  syncAppearanceFields()
  updatePadStatus()
}
async function pickJava(){
  const id=ticket,path=await rpc('java')
  if(!path||ticket!==id)return
  draft.resetJava=false
  draft.selectedJava=path
  $('#javaPath').textContent=path
}
function autoJava(){delete draft.selectedJava;draft.resetJava=true;$('#javaPath').textContent='Автоматически от Mojang'}
async function saveSettings(){
  if(!$('#accentHex').reportValidity())return
  await update('settings',draft)
  if(selectedCover?.id===state.appearance.background)savedCover=selectedCover
}
function openRoot(){return rpc('root')}
function about(){show('GGLauncher '+state.version,updateFields()+'<p>Неофициальный лаунчер Minecraft Java Edition. Проект не связан с Mojang или Microsoft и не одобрен ими.</p><p>Крестовина или левый стик — перемещение. A — выбор, B — назад, LB и RB — смена сборки, Y — моды. A открывает список и подтверждает выбор. Вверх и вниз — перемещение, влево и вправо — по страницам, B — отмена.</p>');renderUpdates()}

let source='Modrinth'
function site(name){return rpc('website',{source:name})}
function graphics(iris){
  return work(iris?'Установка Sodium и Iris':'Установка Sodium','installGraphics',{id:state.current,iris})
}
function graphicsButtons(p){
  if(p.loader!=='Fabric'||source!=='Modrinth')return ''
  const sodium=p.mods.some(m=>m.id==='AANobbMI'),iris=p.mods.some(m=>m.id==='YL57xq9U')
  if(sodium&&iris)return ''
  return '<div class="row">'+(!iris?btn(sodium?'Добавить Iris':'Sodium + Iris','graphics(true)','outline graphics'):'')+
    (!sodium?btn('Только Sodium','graphics(false)'):'')+'</div>'
}
async function optifine(){
  const p=pack()
  show('OptiFine','<p>Проверяем совместимость с Forge '+esc(p.build)+'…</p>')
  const id=ticket
  try{
    const builds=await rpc('optVersions',{version:p.version,details:true,preview:true})
    if(ticket!==id)return
    const name=builds[p.build]
    if(name&&!name.startsWith('preview_'))return installOpt(false)
    const choices=Object.keys(builds)
    const message=name?'Для этой сборки доступен предварительный выпуск '+name+'.':
      choices.length?'OptiFine для Minecraft '+p.version+' указывает Forge '+choices.join(', ')+'. В текущей сборке останется Forge '+p.build+'.':
        'Для Minecraft '+p.version+' в каталоге OptiFine нет выпуска с указанной версией Forge.'
    show('OptiFine','<p>'+esc(message)+'</p>'+
      (name?btn('Установить предварительный выпуск','installOpt(true)','primary'):
        choices.length?btn('Создать отдельную сборку','createPack(false,pack().version)','primary'):'')+
      btn('Импорт JAR','importJar(true)')+btn('Назад','mods()'))
  }catch(e){if(id===ticket)show('OptiFine','<p>'+esc(e.message)+'</p>'+btn('Повторить','optifine()')+btn('Импорт JAR','importJar(true)')+btn('Назад','mods()'))}
}
function installOpt(preview){
  return work('Установка OptiFine · '+pack().version,'installOptiFine',{id:state.current,preview})
}
async function importJar(opt=false){
  const n=pack().mods.length
  await update('importJar',{id:state.current,optifine:opt},false)
  if(pack().mods.length>n)mods('Мод добавлен в сборку')
}
async function switchMods(i){
  await update('select',{id:state.packs[i].id},false)
  mods()
}
function sourceTab(s){source=s;mods()}
async function installGGPad(){
  await work('Установка GGPad','installGGPad',{id:state.current})
}
async function planMod(project){
  show('Установка мода','<p>Проверка обязательных зависимостей…</p>'+btn('К результатам','mods()'),'plan')
  const id=ticket
  let list
  try{list=await rpc('plan',{id:state.current,project})}
  catch(e){if(id===ticket)show('Установка мода','<p>'+esc(e.message)+'</p>'+btn('К результатам','mods()'),'plan');return}
  if(id===ticket)show('Установка мода',list.map(s=>'<small>'+esc(s)+'</small>').join('')+
    '<p>Моды выполняют сторонний код. Устанавливайте только те проекты, которым доверяете.</p>'+
    btn('Установить в сборку','addMods()','primary')+btn('Отмена','mods()'),'plan')
}
function addMods(){return work('Моды · '+source,'add',{id:state.current})}
function removeMod(project){
  show('Убрать мод?', '<p>Будет удалён файл '+esc(pack().mods.find(m=>m.id===project).name)+'. Перед открытием мира проверьте его совместимость.</p>'+
    btn('Удалить','confirmRemoval(&quot;'+project+'&quot;)')+btn('Отмена','mods()'),'remove')
}
async function confirmRemoval(project){await update('remove',{id:state.current,project},false);mods()}
function cycle(delta){if(state)choose(state.packs.indexOf(pack())+delta)}
window.onkeydown=e=>{
  if(e.key==='Escape'||e.key==='BrowserBack'){
    e.preventDefault()
    if(!e.repeat)backAction()
    return
  }
  if(dialog.open||busy||e.altKey||e.ctrlKey||e.metaKey)return
  if(e.key==='ArrowRight'||e.key==='ArrowLeft'){cycle(e.key==='ArrowRight'?1:-1);document.activeElement.blur()}
  if(e.key==='Enter'&&document.activeElement===document.body)play()
}
async function boot(){
  state=await rpc('state')
  if(state.appearance.background)await loadCover(state.appearance.background)
  render()
  poll()
  if(state.autoUpdates)checkUpdates()
  if(navigator.getGamepads)requestAnimationFrame(controller)
}
if(window.pywebview?.api)boot()
else window.addEventListener('pywebviewready',boot,{once:true})

