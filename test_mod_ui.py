"""Opt-in live WebView test. Temporary profile, no Java launch."""
from launcher import Launcher, PAGE, webview, Path
from tempfile import TemporaryDirectory
import time,traceback

def check(w):
    def wait(expr):
        start=time.monotonic()
        while not w.evaluate_js('Boolean('+expr+')'):
            if time.monotonic()-start>55 or w.evaluate_js("document.querySelector('#error')!==null"):
                raise RuntimeError(w.evaluate_js('document.body.innerText'))
            time.sleep(.2)
    try:
        wait("document.querySelector('h1')?.textContent==='Test'")
        w.run_js("document.querySelectorAll('nav button')[2].click()")
        wait("document.querySelector('#query')")
        w.run_js("$('#query').value='Sodium';$('#query').nextElementSibling.click()")
        wait("$('#results button')")
        w.run_js("$('#results button').click()")
        wait("screen==='project'")
        w.run_js("$('#panel .primary').click()")
        wait("screen==='plan'")
        wait("$('#panel .primary')")
        w.run_js("$('#panel .primary').click()")
        wait("pack().mods.length===1")
        print('Downloaded', list((root/'instances/test/mods').glob('*.jar')))
        assert any((root/'instances/test/mods').glob('*.jar'))
        (root/'passed').touch()
    except Exception:
        traceback.print_exc()
    finally:
        w.destroy()

if __name__=='__main__':
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        app=Launcher(root)
        (root/'instances/test').mkdir(parents=True)
        app._data.update(current='test',packs=[dict(id='test',name='Test',loader='Fabric',version='1.21.1',build='0.20.1',mods=[],installed='')])
        w=webview.create_window('Test',PAGE,js_api=app,hidden=True)
        webview.start(check,w,gui='edgechromium')
        assert (root/'passed').exists()
