"""Opt-in check of the actual desktop bridge with an isolated profile."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import time
import webview
from engine import save


def run():
    from __main__ import Launcher, PAGE
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        log = Path.cwd()/"gg-network-test.log"
        app = Launcher(root)
        app._data["autoUpdates"] = False
        app._detect_pad = lambda: False
        save(root/"catalog.json", {"1.21.1":{"id":"1.21.1","type":"release"}})
        app._data.update(current="test",packs=[dict(id="test",name="Test",loader="Fabric",
            version="1.21.1",build="0.20.1",mods=[],installed="")])
        (root/"instances/test").mkdir(parents=True)
        w = webview.create_window("Network test",PAGE,js_api=app,hidden=True)
        def check():
            def wait(expr):
                start = time.monotonic()
                while not w.evaluate_js("Boolean("+expr+")"):
                    error=w.evaluate_js("document.querySelector('#error')?.textContent")
                    if error or time.monotonic()-start>70:
                        raise RuntimeError(error or w.evaluate_js("document.body.innerText"))
                    time.sleep(.15)
            with log.open("w",encoding="utf-8") as out:
                try:
                    wait("document.querySelector('h1')?.textContent==='Test'")
                    w.run_js("createPack()")
                    wait("document.querySelector('#ver')?.value==='1.21.1'")
                    for kind in ("Forge","Fabric"):
                        w.run_js(f"$('#loader').value='{kind}'; loadBuilds()")
                        wait("$('#build').value && !$('#savePack').disabled")
                        print(kind,w.evaluate_js("$('#build').value"),file=out,flush=True)
                    wait("!$('#sodiumWrap').hidden && $('#irisWrap').hidden")
                    w.run_js("$('#sodium').click()")
                    wait("!$('#irisWrap').hidden && $('#iris').checked && $('#build').disabled")
                    w.run_js("$('#savePack').click()")
                    wait("!busy && screen==='mods' && pack().mods.some(m=>m.id==='YL57xq9U') && pack().mods.some(m=>m.id==='AANobbMI')")
                    print("Fabric graphics",w.evaluate_js("pack().mods.map(m=>m.name)"),file=out,flush=True)
                    w.run_js("switchMods(0)")
                    wait("pack().id==='test' && $('#query') && $('.graphics')")
                    wait("$('#category').options.length>1")
                    w.run_js("$('#category').value='optimization';$('#sortMods').value='downloads';searchMods()")
                    wait("lastSearch.category==='optimization' && $('#results .projectCard')")
                    w.run_js("$('#pages button:last-child').click()")
                    wait("lastSearch.page===1")
                    w.run_js("$('#category').value='';$('#sortMods').value='relevance'")
                    w.run_js("$('#query').value='Sodium';searchMods()")
                    wait("$('#results button')")
                    print("Modrinth search OK",file=out,flush=True)
                    w.run_js("$('#results button').click()")
                    wait("$('#releases .row')")
                    w.run_js("$('#panel .primary').click()")
                    wait("screen==='plan'")
                    wait("$('#panel .primary')")
                    w.run_js("$('#panel .primary').click()")
                    wait("pack().mods.length===1")
                    wait("$('#query').value==='Sodium' && $('#results').textContent.includes('Установлен')")
                    w.run_js("downloads()")
                    wait("$('#journal article') && journal.length>=3 && journal[0].source==='Modrinth' && journal[0].path.endsWith('.jar')")
                    print("Catalog, releases and history OK",file=out,flush=True)
                    print(next((root/'instances/test/mods').glob('*.jar')).name,file=out)
                    (root/'passed').touch()
                except Exception as exc:
                    print(str(exc)[:650],file=out)
                finally:
                    w.destroy()
        webview.start(check,gui="edgechromium" if sys.platform=="win32" else None)
        return int(not (root/'passed').exists())
