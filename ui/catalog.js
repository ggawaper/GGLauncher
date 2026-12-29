let lastSearch=null,requestNo=0
const number=n=>Number(n).toLocaleString('ru-RU')
const modImage=m=>m.image?'<img referrerpolicy="no-referrer" loading="lazy" src="'+esc(m.image)+'" alt="">':icon('mods')
function mods(note=''){
  const p=pack()
  const choices=state.packs.map((v,i)=>v.loader==='Vanilla'?'':option(i,v.name+' · '+v.loader+' '+v.version)).join('')
  if(!p||p.loader==='Vanilla'){
    show('Моды','<p>Для модов выберите сборку Fabric или Forge.</p>'+
      state.packs.map((v,i)=>v.loader==='Vanilla'?'':btn(esc(v.name)+' · '+v.loader+' '+esc(v.version),'switchMods('+i+')')).join('')+
      btn('Создать сборку','createPack()','primary'),'mods')
    return
  }
  const cf=source==='CurseForge', available=!cf||state.curseEnabled
  show('Моды',(note?'<strong class="accent">'+esc(note)+'</strong>':'')+
    '<div class="catalogTop"><select aria-label="Сборка" id="target" onchange="switchMods(+this.value)">'+choices+'</select>'+
    btn('Установлено · '+p.mods.length,'installedMods()')+'</div>'+
    '<div class="catalogBody"><aside><b>Источник</b>'+
    ['Modrinth','CurseForge'].map(s=>btn(s,'sourceTab(&quot;'+s+'&quot;)','outline '+(source===s?'selected':''))).join('')+
    '<b>Быстрый доступ</b>'+btn('Импорт JAR','importJar()')+
    (p.loader==='Forge'&&!p.mods.some(m=>m.id==='optifine')?btn('OptiFine','optifine()'):'')+
    graphicsButtons(p)+(state.ggpadAvailable.includes(p.id)?btn('GGPad с GitHub','installGGPad()'):'')+
    '</aside><section class="catalogMain">'+(available?
    '<div class="row"><input id="query" placeholder="Поиск по каталогу" aria-label="Поиск модов" maxlength="100">'+btn('Найти','searchMods()')+'</div>'+
    '<div class="row filters"><select id="category" aria-label="Категория" onchange="searchMods()">'+option('','Все категории')+'</select>'+
    '<select id="sortMods" aria-label="Сортировка" onchange="searchMods()">'+option('relevance','По релевантности')+option('downloads','Больше загрузок')+option('updated','Недавно обновлены')+option('newest','Сначала новые')+'</select></div>'+
    '<div id="results" aria-live="polite"></div><div class="row between" id="pages"></div>':
    '<p>Для поиска в CurseForge нужен CURSEFORGE_API_KEY. Можно открыть сайт и импортировать скачанный JAR.</p>'+btn('Сайт CurseForge','site(&quot;CurseForge&quot;)'))+
    '</section></div>','mods')
  $('#target').value=state.packs.indexOf(p)
  if(!available)return
  $('#query').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();searchMods()}}
  if(lastSearch?.pack===p.id&&lastSearch.source===source){
    $('#query').value=lastSearch.query
    $('#sortMods').value=lastSearch.order
    renderResults(lastSearch)
    $('#results').scrollTop=lastSearch.scroll
  }else searchMods(0,true)
  if(!padActive&&!note)$('#query').focus()
}
function installedMods(){
  const p=pack()
  show('Установленные моды',btn('‹ Каталог','mods()')+'<p>'+esc(p.name)+' · '+p.mods.length+'</p>'+
    (p.mods.map(m=>'<div class="row between"><small>'+esc(m.name)+'</small>'+btn('Убрать','removeMod(&quot;'+m.id+'&quot;)')+'</div>').join('')||'<p>Пока нет установленных модов.</p>')+
    btn('Импорт JAR','importJar()'),'installed')
}
function renderResults(data){
  const {items,total,page,size,categories,category}=data
  $('#category').innerHTML=option('','Все категории')+Object.entries(categories).map(([k,v])=>option(k,v)).join('')
  $('#category').value=category
  const grid=$('#results')
  grid.innerHTML=items.map((m,i)=>btn(modImage(m)+'<span><b>'+esc(m.title)+'</b><small>'+esc(m.summary)+'</small><em>'+
    (pack().mods.some(v=>v.id===m.id)?'Установлен':'↓ '+number(m.downloads))+' · '+esc(m.author)+'</em></span>','modPage('+i+')','projectCard')).join('')||'<p>Ничего не найдено. Измените запрос или категорию.</p>'
  grid.onscroll=()=>data.scroll=grid.scrollTop
  const count=Math.max(1,Math.ceil(total/size))
  $('#pages').innerHTML=btn('‹ Назад','searchMods('+(page-1)+')')+'<small>'+number(total)+' · Стр. '+(page+1)+' из '+number(count)+'</small>'+btn('Далее ›','searchMods('+(page+1)+')')
  $('#pages').firstElementChild.disabled=!page
  $('#pages').lastElementChild.disabled=page+1>=count
}
async function searchMods(page=0,auto=false){
  const id=ticket,seq=++requestNo,query=$('#query').value.trim(),category=$('#category').value,order=$('#sortMods').value
  $('#results').textContent='Ищем совместимые моды…'
  $('#pages').replaceChildren()
  try{
    const data=await rpc('browse',{id:state.current,source,query,category,order,page})
    if(id!==ticket||seq!==requestNo)return
    lastSearch={...data,pack:state.current,source,query,category,order,page,scroll:0}
    renderResults(lastSearch)
    $('#results').scrollTop=0
    if(!auto&&padActive)focusPad($('#results button')||$('#query'))
  }catch(e){
    if(id===ticket&&seq===requestNo)$('#results').innerHTML='<p>'+esc(e.message)+'</p>'+btn('Повторить','searchMods('+page+')')
  }
}
async function modPage(index){
  const m=lastSearch.items[index],p=pack(),installed=p.mods.some(x=>x.id===m.id)
  show(m.title,'<div class="projectHead">'+modImage(m)+'<div><b>'+esc(m.author)+'</b><small>'+source+' · ↓ '+number(m.downloads)+' · '+esc(m.updated)+'</small></div></div>'+
    '<p>'+esc(m.summary)+'</p><div class="row wrap">'+m.tags.map(t=>'<span class="tag">'+esc(t)+'</span>').join('')+'</div>'+
    '<b>'+esc(p.name)+' · '+esc(p.loader)+' '+esc(p.version)+'</b>'+
    '<div class="row">'+btn('‹ Каталог','mods()')+(installed?btn('Уже установлен','installedMods()'):btn('Установить','planMod(&quot;'+m.id+'&quot;)','primary'))+'</div>'+
    '<b>Совместимые версии</b><div id="releases">Загрузка…</div>'+
    btn('Открыть на '+source,'rpc(&quot;projectSite&quot;,{project:&quot;'+m.id+'&quot;})'),'project')
  const id=ticket
  try{
    const rows=await rpc('releases',{id:p.id,project:m.id})
    if(ticket===id)$('#releases').innerHTML=rows.map(r=>'<div class="row between"><span>'+esc(r.name)+'</span><small>'+esc(r.channel)+' · '+esc(r.date)+'</small></div>').join('')||'Подходящих файлов нет'
  }catch(e){if(ticket===id)$('#releases').textContent=e.message}
}

let journal=[]
function transferInfo(t){
  return '<small>'+esc(t.source)+' · '+esc(t.pack)+'</small><small class="destination">'+esc(t.path)+'</small>'+
    (t.cache?'<small>Клиент · '+esc(t.cache)+'</small>':'')
}
function downloads(){
  show('Загрузки','<div class="row"><select id="kind" aria-label="Тип загрузки" onchange="drawJournal()">'+
    option('','Все загрузки')+option('pack','Сборки')+option('mod','Моды')+'</select>'+
    '<select id="provider" aria-label="Источник" onchange="drawJournal()"></select>'+
    '<select id="outcome" aria-label="Состояние" onchange="drawJournal()">'+option('','Все состояния')+option('done','Завершены')+option('cancel','Отменены')+option('error','Ошибки')+'</select></div>'+
    (state.historyWarning?'<small>'+esc(state.historyWarning)+'</small>':'')+'<div id="journal"></div>','downloads')
  loadJournal()
}
async function loadJournal(){
  const id=ticket
  try{
    const data=await rpc('history')
    if(ticket===id){
      journal=data
      if($('#provider'))$('#provider').innerHTML=option('','Все источники')+[...new Set(data.map(t=>t.source))].map(s=>option(s,s)).join('')
      drawJournal()
    }
  }catch(e){if(ticket===id)$('#journal').textContent=e.message}
}
function drawJournal(){
  const kind=$('#kind')?.value,status=$('#outcome')?.value
  const provider=$('#provider')?.value
  const rows=journal.filter(t=>(!kind||t.kind===kind)&&(!status||t.status===status)&&(!provider||t.source===provider))
  $('#journal').innerHTML=rows.map(t=>'<article><div class="row between"><b>'+esc(t.title)+'</b><span class="tag '+t.status+'">'+
    ({done:'Готово',cancel:'Отменено',error:'Ошибка'})[t.status]+'</span></div>'+transferInfo(t)+
    '<div class="row between"><small>'+(t.kind==='pack'?'Сборка':'Мод')+' · '+new Date(t.time).toLocaleString('ru-RU')+'</small>'+
    (!busy&&state.packs.some(p=>p.id===t.instance)?btn(icon('folder')+' Папка','openDestination('+journal.indexOf(t)+')','journalFolder'):'')+'</div></article>').join('')||
    '<p>'+(journal.length?'Нет записей по этим фильтрам.':'Здесь появятся загрузки сборок и модов.')+'</p>'
}
function openDestination(i){
  const t=journal[i]
  return rpc(t.kind==='mod'?'modsFolder':'instance',{id:t.instance})
}
