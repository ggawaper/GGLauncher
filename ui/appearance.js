const colors=['#65f4b4','#81c9ff','#c6a8ff','#ffc475']
const colorNames=['Мятный','Голубой','Лиловый','Янтарный']
const systemLight=matchMedia('(prefers-color-scheme: light)')
const systemMotion=matchMedia('(prefers-reduced-motion: reduce)')
let savedCover, selectedCover

function luminance(hex){
  return [1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255)
    .map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4)
    .reduce((sum,x,i)=>sum+x*[.2126,.7152,.0722][i],0)
}
function readableAccent(accent,light){
  const surface=luminance(light?'#ffffff':'#191d24')
  const rgb=[1,3,5].map(i=>parseInt(accent.slice(i,i+2),16))
  for(let weight=0;weight<=1;weight+=.1){
    const color='#'+rgb.map(x=>Math.round(x+(light?0-x:255-x)*weight).toString(16).padStart(2,'0')).join('')
    const value=luminance(color)
    if((Math.max(surface,value)+.05)/(Math.min(surface,value)+.05)>=5)return color
  }
  return light?'#000000':'#ffffff'
}
function reducedMotion(){
  return systemMotion.matches||document.body.classList.contains('quiet')
}
function applyAppearance(settings){
  const a=settings.appearance
  const body=document.body, style=body.style
  const light=a.theme==='light'||(a.theme==='system'&&systemLight.matches)
  const accent=a.accent||colors[settings.color]
  const cover=[selectedCover,savedCover].find(c=>c?.id===a.background)
  body.classList.toggle('light',light)
  body.classList.toggle('quiet',!a.motion)
  body.classList.toggle('hide-hints',!a.hints)
  body.classList.toggle('hide-art',!a.art)
  Object.assign(body.dataset,{layout:a.layout,library:a.library,density:a.density,
    font:a.font,corners:a.corners,
    cover:a.cover==='custom'&&!cover?'taiga':a.cover})
  document.documentElement.style.fontSize=a.scale+'%'
  style.setProperty('--a',accent)
  style.setProperty('--mark',readableAccent(accent,light))
  style.setProperty('--on-accent',luminance(accent)>.179?'#000':'#fff')
  style.setProperty('--cover-position',a.position+' center')
  style.setProperty('--cover-dim',a.dim/100)
  style.setProperty('--custom-cover',cover?'url("data:image/jpeg;base64,'+cover.image+'")':'none')
}
systemLight.addEventListener('change',()=>{
  if(state)applyAppearance(screen==='settings'&&dialog.open?draft:state)
})

async function loadCover(id){
  try{
    const image=await rpc('cover')
    if(image)savedCover={id,image}
  }catch(e){ console.warn(e.message) }
}
async function chooseCover(){
  const id=ticket
  const cover=await rpc('pickCover')
  if(id!==ticket||!cover)return
  selectedCover=cover
  Object.assign(draft.appearance,{layout:'cover',cover:'custom',background:cover.id})
  syncAppearanceFields()
}

function lookSelect(key,label,choices){
  return '<label>'+label+'<select data-look="'+key+'" onchange="setLook(this)">'+
    choices.map(([value,name])=>option(value,name)).join('')+'</select></label>'
}
function lookRange(key,label,min,max){
  return '<label>'+label+' <output></output>%<input type="range" min="'+min+'" max="'+max+
    '" data-look="'+key+'" oninput="setLook(this)"></label>'
}
function lookCheck(key,label){
  return '<label class="lookCheck"><input type="checkbox" data-look="'+key+'" onchange="setLook(this)">'+label+'</label>'
}
function appearanceFields(){
  return ['<section><h3>Оформление</h3><div class="row themes">'+btn('Системная','setTheme(\'system\')')+
    btn('Тёмная','paint(false)')+btn('Светлая','paint(true)')+'</div>'+
    '<div class="lookAccent"><span>Цвет акцента</span><div class="row swatches">'+colors.map((c,i)=>
      '<button class="swatch" title="'+colorNames[i]+'" aria-label="'+colorNames[i]+
      '" style="--swatch:'+c+'" onclick="pickAccent('+i+')"></button>').join('')+
      '<input id="accentPicker" type="color" aria-label="Выбрать цвет" oninput="setAccent(this.value)">'+
      '<input id="accentHex" aria-label="HEX-код цвета" pattern="#[0-9a-fA-F]{6}" maxlength="7" required oninput="setAccent(this.value,true)"></div></div>'+
    lookSelect('layout','Главная',[['cover','С обложкой'],['compact','Компактная']])+
    lookSelect('library','Библиотека',[['cards','Карточки'],['list','Список']])+
    lookSelect('density','Плотность',[['compact','Плотная'],['normal','Обычная'],['comfortable','Свободная']])+
    lookSelect('font','Шрифт',[['system','Системный'],['sans','Без засечек'],['mono','Моноширинный']])+
    lookSelect('corners','Скругление',[['subtle','Небольшое'],['square','Без скругления'],['round','Мягкое']])+
    lookRange('scale','Размер текста',90,125)+lookCheck('art','Иконки сборок')+
    lookCheck('hints','Подсказки управления')+lookCheck('motion','Анимации')+'</section>',
    '<section><h3>Обложка</h3>'+lookSelect('cover','Изображение',[
      ['taiga','Тайга'],['solid','Однотонная'],['custom','Своё изображение']])+
    btn('Выбрать изображение','chooseCover()')+
    lookSelect('position','Кадрирование',[['left','Слева'],['center','По центру'],['right','Справа']])+
    lookRange('dim','Затемнение',20,85)+btn('Сбросить оформление','resetAppearance()')+'</section>']
}
function syncAppearanceFields(keepHex=false){
  const a=draft.appearance
  applyAppearance(draft)
  panel.querySelectorAll('.themes button').forEach((el,i)=>
    el.setAttribute('aria-pressed',String(['system','dark','light'][i]===a.theme)))
  panel.querySelectorAll('.swatch').forEach((el,i)=>
    el.setAttribute('aria-pressed',String(!a.accent&&i===draft.color)))
  for(const field of panel.querySelectorAll('[data-look]')){
    const value=a[field.dataset.look]
    if(field.type==='checkbox')field.checked=value
    else field.value=value
    if(field.type==='range')field.previousElementSibling.textContent=value
  }
  const hasArt=a.layout==='cover'&&a.cover!=='solid'
  panel.querySelector('[data-look=cover]').disabled=a.layout==='compact'
  panel.querySelector('[data-look=position]').disabled=!hasArt
  panel.querySelector('[data-look=dim]').disabled=!hasArt
  panel.querySelector('[data-look=cover] option[value=custom]').disabled=!a.background
  $('#accentPicker').value=a.accent||colors[draft.color]
  if(!keepHex)$('#accentHex').value=$('#accentPicker').value
  updatePager()
}
function setLook(field){
  draft.appearance[field.dataset.look]=field.type==='checkbox'?field.checked:
    field.type==='range'?Number(field.value):field.value
  syncAppearanceFields()
}
function setAccent(value,typed=false){
  if(!/^#[\da-f]{6}$/i.test(value))return
  draft.appearance.accent=value.toLowerCase()
  syncAppearanceFields(typed)
}
function setTheme(theme){
  draft.appearance.theme=theme
  draft.light=theme==='light'
  syncAppearanceFields()
}
function paint(light,color){
  if(color!==undefined){
    draft.color=color
    draft.appearance.accent=''
  }
  setTheme(light?'light':'dark')
}
function pickAccent(color){
  draft.color=color
  draft.appearance.accent=''
  syncAppearanceFields()
}
function resetAppearance(){
  draft.color=0
  draft.light=false
  draft.appearance={theme:'dark',layout:'cover',library:'cards',density:'normal',cover:'taiga',
    position:'center',accent:'',background:'',scale:100,dim:55,hints:true,art:true,motion:true,
    font:'system',corners:'subtle'}
  syncAppearanceFields()
}
