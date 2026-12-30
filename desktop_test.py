"""Run a native WebView round trip without contacting providers or touching player data."""
from engine import save, read
import time
import traceback


def prepare(root):
    from zipfile import ZipFile
    from PIL import Image
    import io, json
    fixture=root/"versions/1.21.11/1.21.11.jar"
    save(fixture.with_suffix(".json"),{})
    names={}
    with ZipFile(fixture,"w") as jar:
        texture=Image.new("RGBA",(64,64))
        texture.paste("blue",(0,8,32,16))
        texture.paste("red",(8,8,16,16))
        buf=io.BytesIO()
        texture.save(buf,"PNG")
        from game_skin import NAMES
        for shape in ("wide","slim"):
            for name in NAMES:
                jar.writestr(f"assets/minecraft/textures/entity/player/{shape}/{name}.png",buf.getvalue())
        for key,color in [("diamond","cyan"),("apple","red")]:
            buf=io.BytesIO()
            Image.new("RGBA",(16,16),color).save(buf,"PNG")
            jar.writestr("assets/minecraft/items/"+key+".json","{}")
            jar.writestr("assets/minecraft/textures/item/"+key+".png",buf.getvalue())
            names["item.minecraft."+key]=key.title()
        jar.writestr("assets/minecraft/lang/en_us.json",json.dumps(names))
    import mods
    for mc, build in [("26.4.1","68.0.1"), ("1.21.11","61.0.8")]:
        assert mods.ggpad_jar(mc, "Forge", build).name in mods.GGPAD_HASHES
    # Exercise bundled TLS dependencies even in the offline test.
    import ssl
    import requests
    ssl.create_default_context(cafile=requests.certs.where())
    save(root/"catalog.json", {"1.21.1": {"id":"1.21.1", "type":"release"}})


def exercise(window, root):
    def wait(condition):
        end = time.monotonic()+12
        while not window.evaluate_js("Boolean("+condition+")"):
            if time.monotonic()>end:
                details = window.evaluate_js("[innerWidth,innerHeight,document.activeElement.outerHTML.slice(0,160),document.body.innerText]")
                raise RuntimeError(condition+" "+str(details))
            time.sleep(.1)
    try:
        wait("document.querySelector('h1')?.textContent==='Первая сборка'")
        wait("document.querySelector('.brand img').naturalWidth>0")
        # Keep real hardware polling from clearing simulated button presses between frames.
        window.run_js("controller=()=>{}")
        window.run_js("document.querySelector('.play').click()")
        wait("document.querySelector('#ver')?.value==='1.21.1'")
        wait("$('#iconField svg.art') && $('#iconField small').textContent.includes('Vanilla')")
        window.run_js("updateDefaultIcon('Fabric')")
        wait("$('#iconField small').textContent.includes('Fabric') && $('#iconField svg.art rect').getAttribute('fill')==='#172c40'")
        window.run_js("updateDefaultIcon('Forge')")
        wait("$('#iconField small').textContent.includes('Forge') && $('#iconField svg.art rect').getAttribute('fill')==='#33212a'")
        window.run_js("updateDefaultIcon('Vanilla')")
        wait("$('#ggpadWrap').hidden && !$('#ggpad').checked")
        window.run_js("""
          window.originalRpc=rpc
          rpc=async()=>({'61.0.8':'OptiFine_1.21.11_HD_U_J9.jar'})
          $('#build').innerHTML=option('61.0.9','61.0.9')+option('61.0.8','61.0.8')
          $('#opt').disabled=false;$('#opt').click()
        """)
        wait("$('#build').value==='61.0.8' && $('#build').disabled && !$('#savePack').disabled")
        window.run_js("""$('#opt').click()
          rpc=async()=>({'61.0.9':'preview_OptiFine_1.21.11_HD_U_J9_pre1.jar'})
          $('#opt').click()""")
        wait("!$('#previewWrap').hidden && $('#savePack').disabled")
        window.run_js("$('#preview').click()")
        wait("!$('#savePack').disabled")
        window.run_js("rpc=window.originalRpc;$('#opt').click()")
        wait("!$('#build').disabled && !$('#opt').checked")
        window.run_js("""
          $('#build').innerHTML=option('61.0.8','61.0.8')+option('61.0.7','61.0.7')
          ggpadBuilds=['61.0.8'];$('#build').onchange()
        """)
        wait("!$('#ggpadWrap').hidden && !$('#ggpad').checked")
        window.run_js("""
          rpc=async()=>({'61.0.7':'stable.jar','61.0.8':'preview_shared.jar'})
          $('#ggpad').click();$('#opt').click()
        """)
        wait("$('#build').value==='61.0.8' && $('#ggpad').checked && !$('#previewWrap').hidden && $('#savePack').disabled")
        window.run_js("""
          $('#opt').click()
          rpc=async()=>({'61.0.7':'stable.jar'})
          $('#opt').click()
        """)
        wait("!$('#opt').checked && $('#ggpad').checked && $('#optNote').textContent.includes('нет общей версии')")
        window.run_js("rpc=window.originalRpc;$('#ggpad').click()")
        window.run_js("$('#ggpad').click();$('#build').selectedIndex=1;$('#build').onchange()")
        wait("$('#ggpadWrap').hidden && !$('#ggpad').checked")
        window.run_js("loadBuilds()")
        window.run_js("$('#iconField').click()")
        wait("$('#itemSearch')")
        window.run_js("$('#itemSearch').value='minecraft:diamond';drawItems(0);$('#itemGrid button').click()")
        wait("$('#iconField').dataset.item==='diamond' && !$('#itemPanel')")
        window.run_js("updateDefaultIcon('Forge');updateDefaultIcon('Vanilla')")
        wait("$('#iconField img') && $('#iconField').dataset.item==='diamond'")
        window.run_js("$('#name').value='Мой мир';$('#savePack').click()")
        wait("$('h1').textContent==='Мой мир'")
        wait("pack().icon.id==='diamond' && $('.cards img').naturalWidth>0")
        window.run_js("details();$('#iconField').click()")
        wait("$('#itemSearch')")
        window.run_js("$('#itemSearch').value='apple';drawItems(0);$('#itemGrid button').click();rename()")
        wait("!dialog.open && pack().icon.id==='apple'")
        window.run_js("padInput({buttons:[],axes:[0,0.9]},100);initialFocus();padMove('right')")
        wait("document.activeElement.title==='Открыть .minecraft'")
        window.run_js("padMove('right')")
        wait("document.activeElement.matches('.packFolder')")
        window.run_js("padMove('left')")
        window.run_js("padInput({buttons:[],axes:[0,0]},200); padInput({buttons:[],axes:[-0.8,0]},300)")
        wait("document.activeElement.matches('.play')")
        window.run_js("padMode(false)")
        window.run_js("account(); $('#localNick').value='GG_Test';local()")
        wait("$('#nick').textContent.includes('GG_Test')&&!dialog.open")
        window.run_js("""
          settings()
          rpc=async()=>({latest:'1.0.0',available:true})
          $('#checkUpdates').click()
        """)
        wait("!$('#autoUpdates').checked && !$('#openRelease').hidden && $('#version').textContent.includes('1.0.0')")
        window.run_js("about()")
        wait("!$('#openRelease').hidden && $('#updateStatus').textContent.includes('1.0.0')")
        window.run_js("rpc=async()=>{throw new Error('offline')};$('#checkUpdates').click()")
        wait("$('#updateStatus').textContent.includes('offline') && !$('#checkUpdates').disabled")
        window.run_js("rpc=window.originalRpc;releaseInfo=null;releaseError='';settings();paint(true,2)")
        wait("$('.themes button:last-child').getAttribute('aria-pressed')==='true' && $('.preferences .swatch[aria-pressed=true]')")
        window.run_js("const layoutPreview=$('[data-look=layout]');layoutPreview.value='compact';setLook(layoutPreview);setAccent('#3054a0')")
        wait("document.body.dataset.layout==='compact' && document.body.style.getPropertyValue('--a')==='#3054a0'")
        window.run_js("dialog.close()")
        wait("!document.body.classList.contains('light') && document.body.dataset.layout==='cover'")
        window.run_js("settings();paint(true,2);saveSettings()")
        wait("state.light && !dialog.open")
        window.run_js("""
          settings()
          Object.assign(draft.appearance,{library:'list',density:'compact',scale:115,hints:false,motion:false})
          syncAppearanceFields()
          saveSettings()
        """)
        wait("state.appearance.library==='list' && !dialog.open")
        window.run_js("skins()")
        wait("$('#saveSkin') && !$('#saveSkin').disabled && ctx.getImageData(8,8,1,1).data[0]===255")
        window.run_js("""
          window.originalModel=$('#model').toDataURL()
          skinView.stick(1,0,500)
        """)
        wait("$('#model').toDataURL()!==originalModel")
        window.run_js("""
          skinView.reset()
          window.testPixel=()=>{
            const r=$('#paint').getBoundingClientRect()
            remember();dot({clientX:r.left+12.5*r.width/64,clientY:r.top+11.5*r.height/64})
          }
          testPixel()
        """)
        wait("$('#model').toDataURL()!==originalModel")
        window.run_js("undo()")
        wait("$('#model').toDataURL()===originalModel")
        window.run_js("brush(true);testPixel()")
        wait("$('#model').toDataURL()!==originalModel")
        wait("!$('#characters') && !$('#openGallery').disabled")
        window.run_js("window.editedView=$('#model').toDataURL();$('#openGallery').click()")
        wait("document.querySelectorAll('#characters canvas').length===9 && Array.from(document.querySelectorAll('#characters canvas')).every(c=>c.getContext('2d').getImageData(0,0,256,256).data.some(Boolean))")
        window.run_js("window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}))")
        wait("dialog.open && !$('#characters') && $('#model').toDataURL()===editedView")
        window.run_js("$('#openGallery').click();$('#characters [data-character=steve]').click()")
        wait("!$('#saveSkin').disabled && $('#model').toDataURL()===originalModel")
        window.run_js("""
          window.skinTap=i=>{
            padInput({buttons:Array.from({length:16},(_,n)=>({pressed:n===i})),axes:[]},600)
            padInput({buttons:[],axes:[]},610)
          }
          $('#openGallery').focus();skinTap(0)
        """)
        wait("Array.from(document.querySelectorAll('#characters button'),b=>b.textContent).join(',')==='Стив,Алекс,Ари,Эфе,Кай,Макена,Нур,Санни,Зури'")
        window.run_js("skinTap(1)")
        wait("!$('#characters') && document.activeElement===$('#openGallery')")
        window.run_js("skinTap(0);skinTap(15);skinTap(0)")
        wait("skinModel==='slim' && !$('#saveSkin').disabled")
        window.run_js("changeModel('classic')")
        wait("skinModel==='classic' && !$('#saveSkin').disabled")
        window.run_js("undo()")
        wait("skinModel==='slim' && templateName==='alex'")
        window.run_js("saveSkin()")
        wait("state.skin && state.skinModel==='slim' && !dialog.open")
        window.run_js("skins()")
        wait("$('#saveSkin') && !$('#saveSkin').disabled && skinModel==='slim' && templateName==='alex'")
        window.run_js("dialog.close()")
        window.run_js("location.reload()")
        wait("document.querySelector('h1')?.textContent==='Мой мир' && document.body.classList.contains('light')")
        wait("document.body.dataset.library==='list' && document.documentElement.style.fontSize==='115%' && document.body.classList.contains('hide-hints') && reducedMotion()")
        window.run_js("settings();resetAppearance();saveSettings()")
        wait("!dialog.open && state.appearance.library==='cards' && state.appearance.scale===100")
        wait("pack().icon.id==='apple' && $('.cards img').naturalWidth>0")
        window.run_js("details();archivePack()")
        wait("!state.packs.length && !dialog.open")
        window.run_js("document.querySelector('.cards button').click()")
        wait("$('h1').textContent==='Мой мир'")
        assert read(root/"settings.json")["nick"]=="GG_Test"
        assert (root/"skin.png").is_file()
        window.run_js("webPadConnected=true; navigator.getGamepads=()=>[{mapping:'standard',axes:[0,0],buttons:[]}]")
        wait("fullPad && padActive")
        window.run_js("settings()")
        wait("$('#padMode').value==='auto'")
        window.run_js("""
          window.tapPad=i=>{
            padInput({buttons:Array.from({length:16},(_,n)=>({pressed:n===i})),axes:[]},600)
            padInput({buttons:[],axes:[]},610)
          }
          $('#padMode').focus();tapPad(15)
        """)
        wait("draft.padMode==='auto' && $('#padMode').value==='auto'")
        window.run_js("$('#padMode').focus();tapPad(0);tapPad(13)")
        wait("picker?.box.open && document.activeElement===picker.rows[1] && draft.padMode==='auto'")
        window.run_js("tapPad(1)")
        wait("!picker && dialog.open && document.activeElement===$('#padMode') && $('#padMode').value==='auto'")
        window.run_js("tapPad(0);tapPad(13);tapPad(0)")
        wait("!picker && draft.padMode==='on' && $('#padMode').value==='on'")
        window.run_js("tapPad(0);tapPad(12);window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}))")
        wait("!picker && dialog.open && draft.padMode==='on' && $('#padMode').value==='on'")
        window.run_js("details();$('#iconField').focus();tapPad(0)")
        wait("$('#itemGrid') && document.activeElement.matches('#itemGrid button')")
        window.run_js("tapPad(5);tapPad(4);tapPad(1)")
        wait("!$('#itemPanel') && $('#iconField').dataset.item==='apple' && document.activeElement===$('#iconField')")
        window.run_js("tapPad(0)")
        wait("$('#itemGrid')")
        window.run_js("$('#itemPanel .between:nth-child(3) button').focus();tapPad(0);rename()")
        wait("!dialog.open && !pack().icon && $('.cards svg.art') && $('h1 svg.art')")
        window.run_js("settings()")
        wait("$('#padMode')")
        window.run_js("window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}))")
        wait("!dialog.open")
        window.run_js("window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}))")
        wait("dialog.open && document.activeElement.matches('.stay')")
        window.run_js("padInput({buttons:[{pressed:false},{pressed:true}],axes:[0,0]},500)")
        wait("!dialog.open")
        window.run_js("settings();draft.padMode='off';saveSettings()")
        wait("!fullPad && !dialog.open")
        window.run_js("settings();draft.padMode='auto';saveSettings()")
        wait("fullPad && !dialog.open")
        window.run_js("navigator.getGamepads=()=>[];webPadConnected=false")
        wait("!fullPad && !padActive")
        assert read(root/"settings.json")["padMode"]=="auto"
        window.run_js("settings();draft.padMode='on';saveSettings()")
        wait("fullPad && !dialog.open")
        window.run_js("padInput({buttons:Array.from({length:9},(_,i)=>({pressed:i===8})),axes:[0,0]},800)")
        wait("dialog.open && document.activeElement.matches('.stay')")
        window.run_js("padMove('right')")
        wait("document.activeElement.textContent==='Выйти'")
        (root/"passed").touch()
        window.run_js("document.activeElement.click()")
        if not window.events.closed.wait(4):
            (root/"passed").unlink()
            raise RuntimeError("Exit confirmation did not close the window")
        print("Desktop test passed")
    except Exception:
        import sys
        if sys.stderr is None:
            from pathlib import Path
            Path("self-test.log").write_text(traceback.format_exc(), encoding="utf-8")
        traceback.print_exc()
    finally:
        if not window.events.closed.is_set():
            window.destroy()
