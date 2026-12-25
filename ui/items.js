let itemCatalog=null,itemPage=0,itemLoading=false
const itemPageSize=32
function packArt(item,loader){
  if(item)return '<img class="art itemArt" alt="'+esc(item.title)+'" src="data:image/png;base64,'+esc(item.png)+'">'
  return defaultPackIcons[loader] || defaultPackIcons.Vanilla
}
function iconLabel(item,loader){
  const title=item?.title||'По умолчанию · '+loader
  return packArt(item,loader)+'<span>Иконка сборки<small>'+esc(title)+'</small></span>'+icon('right')
}
function iconField(item,loader){
  return '<button id="iconField" class="outline" data-item="'+esc(item?.id||'')+'" data-loader="'+esc(loader)+'" onclick="openItems()">'+iconLabel(item,loader)+'</button>'
}
function updateDefaultIcon(loader){
  const field=$('#iconField')
  field.dataset.loader=loader
  if(!field.dataset.item)field.innerHTML=iconLabel(null,loader)
}
function closeItems(item){
  if(itemLoading)api().cancel()
  const field=$('#iconField')
  if(item!==undefined){
    field.dataset.item=item?.id||''
    field.innerHTML=iconLabel(item,field.dataset.loader)
  }
  $('#itemPanel')?.remove()
  focusPad(field)
}
async function openItems(download=false){
  if(itemLoading)return
  let view=$('#itemPanel')
  if(!view){
    view=document.createElement('section')
    view.id='itemPanel'
    view.className='stack'
    panel.append(view)
  }
  const header='<div class="row between"><h2>Иконка сборки</h2>'+btn('Назад','closeItems()')+'</div>'
  view.innerHTML=header+'<p>'+(download?'Загружаем ресурсы Minecraft…':'Собираем каталог предметов…')+'</p>'
  dialog.scrollTop=0
  view.querySelector('button').focus()
  try{
    itemLoading=true
    itemCatalog??=await rpc('itemIcons',{download})
    if(!view.isConnected)return
    if(!itemCatalog){
      view.innerHTML=header+'<p>Для иконок нужны ресурсы Minecraft Java. Загрузить клиент последнего релиза и русский перевод с серверов Mojang? Игра не запустится.</p>'+btn('Загрузить ресурсы','openItems(true)','primary')+btn('По умолчанию','closeItems(null)')
      focusPad(view.querySelector('.primary'))
      return
    }
    view.innerHTML=header+'<input id="itemSearch" placeholder="Название или ID предмета" aria-label="Поиск предметов" oninput="drawItems(0)">'+
      '<div class="row between">'+btn('По умолчанию','closeItems(null)')+'<small id="itemCount"></small></div>'+
      '<div id="itemGrid"></div><div class="row between">'+btn('‹ Назад','drawItems(itemPage-1,true)','prevItems')+
      '<small id="itemPages"></small>'+btn('Далее ›','drawItems(itemPage+1,true)','nextItems')+'</div>'
    const index=itemCatalog.findIndex(x=>x.id===$('#iconField').dataset.item)
    drawItems(Math.floor(Math.max(index,0)/itemPageSize),padActive)
    if(!padActive)$('#itemSearch').focus()
  }catch(e){
    if(view.isConnected){
      view.innerHTML=header+'<p>'+esc(e.message)+'</p>'+btn('Повторить','openItems('+download+')','primary')
      focusPad(view.querySelector('.primary'))
    }
  }finally{itemLoading=false}
}
function drawItems(page,focus=false){
  const normalize=s=>s.toLowerCase().replaceAll('ё','е').replaceAll('_',' ')
  const words=normalize($('#itemSearch').value.trim()).split(/\s+/)
  const list=itemCatalog.filter(x=>{
    const names=normalize(x.title+' '+x.en+' minecraft:'+x.id)
    return words.every(w=>names.includes(w))
  })
  const pages=Math.max(1,Math.ceil(list.length/itemPageSize))
  itemPage=Math.max(0,Math.min(pages-1,page))
  const start=itemPage*itemPageSize
  $('#itemCount').textContent='Найдено · '+list.length
  $('#itemPages').textContent=(padActive?'LB / RB · ':'')+(itemPage+1)+' / '+pages
  $('.prevItems').disabled=!itemPage
  $('.nextItems').disabled=itemPage===pages-1
  const grid=$('#itemGrid')
  grid.replaceChildren()
  for(const item of list.slice(start,start+itemPageSize)){
    const b=document.createElement('button')
    b.title=item.title+' · '+item.id
    b.setAttribute('aria-label',item.title)
    b.setAttribute('aria-pressed',String(item.id===$('#iconField').dataset.item))
    b.innerHTML=packArt(item)
    b.onclick=()=>closeItems(item)
    b.onfocus=b.onmouseenter=()=>$('#itemCount').textContent=item.title
    grid.append(b)
  }
  if(!list.length)grid.textContent='Предметы не найдены'
  if(focus)focusPad(grid.querySelector('[aria-pressed=true]')||grid.firstElementChild||$('#itemSearch'))
}
