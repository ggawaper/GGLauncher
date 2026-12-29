from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import unittest
from unittest.mock import patch
import zipfile

from engine import save, safe, read, Install, launch_args
from launcher import Launcher
import mods


class LauncherTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        save(self.root/"catalog.json", {"1.21.1": {"id":"1.21.1","type":"release"}})
        self.app = Launcher(self.root)
        self.add("First")

    def add(self, name):
        reply = self.app.call("create", dict(version="1.21.1", loader="Vanilla", build="", name=name))
        self.assertIn("value", reply)
        return reply["value"]["current"]

    def test_local_skin(self):
        import game_skin, io
        from PIL import Image
        game=self.app._dir(self.app._data["current"])
        client=self.root/"versions/1.21.1/1.21.1.jar"
        client.parent.mkdir(parents=True)
        path="assets/minecraft/textures/entity/player/"
        with zipfile.ZipFile(client,"w") as jar:
            jar.writestr(path+"wide/steve.png",b"")
            jar.writestr(path+"slim/makena.png",b"")
            jar.writestr("version.json",'{"pack_version":{"resource":34}}')
        data=io.BytesIO()
        Image.new("RGBA",(64,64),"green").save(data,"PNG")
        original=b'lang:ru_ru\r\nresourcePacks:["vanilla","file/mine.zip"]\r\n'
        options=game/"options.txt"
        options.write_bytes(original)
        def apply(png):
            game_skin.apply(self.root,game,"1.21.1","0"*31+"4",png)
        apply(data.getvalue())
        apply(data.getvalue())
        self.assertEqual(options.read_text().count(game_skin.FILE),1)
        with zipfile.ZipFile(game/"resourcepacks"/game_skin.FILE) as jar:
            self.assertIn(path+"slim/makena.png",jar.namelist())
        apply(None)
        self.assertEqual(options.read_bytes(),original)

    def test_profile_skin(self):
        import io,base64,time
        from PIL import Image
        buf=io.BytesIO()
        Image.new("RGBA",(64,64),"red").save(buf,"PNG")
        args=dict(profile="GG_Test",png=base64.b64encode(buf.getvalue()).decode())
        with patch("account.requests.post") as post:
            self.assertIn("error",self.app.call("publishSkin",args))
            self.app._user=dict(name="GG_Test",access_token="test")
            self.app._expires=time.monotonic()+300
            self.app.call("skin",args)
            post.assert_not_called()
            post.return_value.status_code=200
            self.assertIn("value",self.app.call("publishSkin",args))
            self.assertEqual(post.call_args.kwargs["data"]["variant"],"classic")
            args["model"]="slim"
            self.assertIn("value",self.app.call("publishSkin",args))
            self.assertEqual(post.call_args.kwargs["data"]["variant"],"slim")
            self.assertEqual(Launcher(self.root)._state()["skinModel"],"slim")
            self.assertFalse(post.call_args.kwargs["allow_redirects"])

    def test_custom_cover(self):
        from PIL import Image
        picture = self.root / "cover.png"
        Image.new("RGB", (1920, 1080), "purple").save(picture)
        with patch("launcher.webview.windows") as windows:
            windows[0].create_file_dialog.return_value = [str(picture)]
            preview = self.app._dispatch("pickCover", {})
        self.assertFalse((self.root / "covers").exists())
        look = dict(cover="custom", background=preview["id"], accent="#Ab0033", scale=120)
        prefs = dict(nick="Player", light=False, color=0, ram=4, appearance=look)
        self.assertIn("value", self.app.call("settings", prefs))
        picture.unlink()
        restarted = Launcher(self.root)
        self.assertEqual(restarted.call("cover", {})["value"], preview["image"])
        self.assertEqual(restarted._state()["appearance"]["accent"], "#ab0033")
        look["background"] = "0" * 64
        self.assertIn("error", restarted.call("settings", prefs))
        self.assertEqual(restarted.call("cover", {})["value"], preview["image"])

    @patch("launcher.VERSION", "0.4.11")
    @patch("launcher.requests.get")
    def test_release_check(self, get):
        from launcher import RELEASES
        response = get.return_value.__enter__.return_value
        response.is_redirect = True
        with self.app._busy:
            for tag, available in [("v0.4.2",False),("0.4.11",False),("v0.4.12",True),("v0.10.0",True)]:
                response.headers = {"Location": RELEASES+"/tag/"+tag}
                self.assertEqual(self.app.call("checkUpdates", {})["value"],
                                 {"latest":tag.lstrip("v"),"available":available})
        for location in [RELEASES+"/tag/v1.0.0-beta", "https://example.org/tag/v1.0.0", ""]:
            response.headers = {"Location":location}
            self.assertIn("error", self.app.call("checkUpdates", {}))
        get.side_effect = mods.requests.Timeout()
        self.assertIn("error", self.app.call("checkUpdates", {}))
        with patch("launcher.webbrowser.open", return_value=True) as browser:
            self.app.call("openRelease", {"url":"https://example.org"})
            browser.assert_called_once_with(RELEASES+"/latest")

    def test_auto_update_preference(self):
        self.assertTrue(self.app._state()["autoUpdates"])
        self.app.call("settings",dict(nick="Alex",ram=3,color=2,light=True,autoUpdates=False))
        self.assertFalse(Launcher(self.root)._state()["autoUpdates"])

    @staticmethod
    def mock_release(path, release, report, stopped):
        path.write_bytes((mods.GGPAD_DIR/path.name).read_bytes())

    @patch("mods._download_ggpad", new=mock_release.__func__)
    def test_ggpad(self):
        for mc, valid, low, high in [("26.4.1","68.0.1","68.0.0","69.0.0"),
                                     ("1.21.11","61.0.8","61.0.7","62.0.0")]:
            save(self.root/"catalog.json", {mc: {"id":mc, "type":"release"}})
            opts = dict(version=mc, loader="Forge", name="Pad", ggpad=True)
            with patch("launcher.loaders", return_value=[high, valid, low]):
                result = self.app.call("loaders", dict(opts, withGGPad=True))["value"]
                self.assertEqual(result["ggpad"], [valid])
                for build in (low, high):
                    self.assertIn("error", self.app.call("create", dict(opts, build=build)))
                pid = self.app.call("create", dict(opts, build=valid))["value"]["current"]
            jar = mods.ggpad_jar(mc,"Forge",valid)
            path = self.app._dir(pid)/"mods"/jar.name
            self.assertEqual(path.read_bytes(),jar.read_bytes())
            self.assertIn("error", self.app.call("installGGPad",dict(id=pid)))
            removed = self.app.call("remove",dict(id=pid,project="ggpad"))["value"]
            self.assertIn(pid, removed["ggpadAvailable"])
            self.assertFalse(path.exists())
            added = self.app.call("installGGPad",dict(id=pid))["value"]
            self.assertNotIn(pid, added["ggpadAvailable"])
            self.assertTrue(path.exists())
            self.assertIsNone(mods.ggpad_jar(mc,"Fabric",valid))

    @patch("mods._download_ggpad", new=mock_release.__func__)
    def test_all_ggpad_profiles(self):
        targets = read(Path(__file__).with_name("GGPad-ports") / "versions.json")
        self.assertEqual(set(targets), set(mods.GGPAD))
        for mc, build in targets.items():
            with self.subTest(mc=mc):
                save(self.root/"catalog.json", {mc: {"id":mc, "type":"release"}})
                opts = dict(version=mc, loader="Forge", name="Pad "+mc, build=build)
                with patch("launcher.loaders", return_value=[build]):
                    offer = self.app.call("loaders", dict(opts, withGGPad=True))["value"]
                    self.assertEqual(offer["ggpad"], [build])
                    state = self.app.call("create", opts)["value"]
                pid = state["current"]
                self.assertIn(pid, state["ggpadAvailable"])
                added = self.app.call("installGGPad", dict(id=pid))["value"]
                self.assertNotIn(pid, added["ggpadAvailable"])
                jar = self.app._dir(pid)/"mods"/f"GGPad-1.4.0-mc{mc}.jar"
                with zipfile.ZipFile(jar) as z:
                    self.assertIn("dev/ggpad/GGPad.class", z.namelist())
                    self.assertIn(mc.encode(), z.read("mcmod.info" if mc=="1.12.2" else "META-INF/mods.toml"))
                self.assertIsNone(mods.ggpad_jar(mc, "Vanilla", build))
                self.assertIsNone(mods.ggpad_jar(mc, "Forge", build+".0"))
        self.assertIsNone(mods.ggpad_jar("1.12.2", "Forge", "14.23.5.2858"))
        self.assertIsNone(mods.ggpad_jar("1.21.2", "Forge", "52.1.22"))

    def test_optifine_ggpad_exceptions(self):
        for mc, build in mods.GGPAD_OPTIFINE.items():
            with self.subTest(mc=mc):
                self.assertIsNotNone(mods.ggpad_jar(mc, "Forge", build))
                self.assertIsNone(mods.ggpad_jar(mc, "Fabric", build))
                self.assertIsNone(mods.ggpad_jar(mc, "Forge", build+".0"))
        self.assertIsNone(mods.ggpad_jar("1.16.5", "Forge", "36.1.1"))

    def test_legacy_forge_client(self):
        ver, build = "1.12.2", "14.23.5.2847"
        coord = f"net.minecraftforge:forge:{ver}-{build}"
        profile = dict(inheritsFrom=ver, libraries=[
            dict(name=coord), dict(name="server", clientreq=False),
            dict(name="org.scala-lang:scala-library:2.11.1", checksums=["abc"])])
        setup = dict(install=dict(path=coord), versionInfo=profile)
        with zipfile.ZipFile(self.root/"installer.jar", "w") as archive:
            archive.writestr(f"forge-{ver}-{build}-universal.jar", b"universal")
            installer = Install(self.root)
            with self.assertRaises(ValueError):
                installer.legacy_forge(archive, setup, ver, "14.23.5.2846")
            result = installer.legacy_forge(archive, setup, ver, build)
        forge, scala = result["libraries"]
        path = self.root/"libraries"/forge["downloads"]["artifact"]["path"]
        self.assertEqual(path.read_bytes(), b"universal")
        self.assertEqual(scala["sha1"], "abc")

    def test_forge_ignores_inherited_vanilla_module(self):
        args = ["java", "-DignoreList=forge-,1.20.1-forge-47.4.32.jar"]
        profile = dict(installed="1.20.1-forge-47.4.32", version="1.20.1")
        prefs = dict(java=__file__, nick="Test", uuid="0"*32, ram=2)
        with patch("engine.command.get_minecraft_command", return_value=args):
            command = launch_args(self.root, self.root, profile, prefs)
        self.assertEqual(command[1].split(",")[-1], "1.20.1.jar")

    @patch("mods.time.sleep")
    def test_ggpad_retry(self, sleep):
        pack = dict(version="1.16.5", loader="Forge", build="36.1.0", mods=[])
        def download(path, *args):
            if not path.exists():
                path.write_bytes(b"partial")
                raise mods.requests.Timeout()
            self.mock_release(path, *args)
        with patch("mods._download_ggpad", side_effect=download) as fetch:
            mods.install_ggpad(self.root, pack, self.app._report, lambda:False)
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(pack["mods"][0]["id"], "ggpad")

    def test_ggpad_integrity(self):
        pack = dict(version="1.21.11", loader="Forge", build="61.0.8", mods=[])
        with patch("mods._download_ggpad", side_effect=lambda path,*a: path.write_bytes(b"bad")):
            with self.assertRaisesRegex(ValueError, "сумма"):
                mods.install_ggpad(self.root, pack, self.app._report, lambda:False)
        with self.assertRaises(InterruptedError):
            mods.install_ggpad(self.root, pack, self.app._report, lambda:True)
        self.assertFalse(pack["mods"])
        self.assertFalse((self.root/"mods").exists())

    def test_optifine_catalog(self):
        page = "".join(f"adloadx?f={name}.jar<td class='colForge'>{build}</td></tr>" for name,build in [
            ("OptiFine_1.12.2_HD_U_G5", "Forge #2847"),
            ("OptiFine_1.18.1_HD_U_H5", "Forge #39.1.0"),
            ("preview_OptiFine_1.21.8_HD_U_J6_pre16", "Forge 58.1.0"),
            ("OptiFine_1.21.8_HD_U_J6", "NeoForge #119"),
            ("OptiFine_1.21.8_HD_U_J5", "Forge N/A")])
        with patch.object(mods,"_opt_catalog",(0,{})), patch("mods.request") as get, patch("mods.loaders",return_value=["14.23.5.2847","14.23.5.2859"]):
            get.return_value.text=page
            self.assertEqual(list(mods.optifine_versions("1.12.2")), ["14.23.5.2847"])
            self.assertEqual(list(mods.optifine_versions("1.18.1")), ["39.1.0"])
            self.assertFalse(mods.optifine_versions("1.21.8"))
            self.assertEqual(mods.optifine_versions("1.21.8", True), {"58.1.0":"preview_OptiFine_1.21.8_HD_U_J6_pre16.jar"})

    def test_auto_optifine(self):
        from io import BytesIO
        from unittest.mock import MagicMock
        name = "OptiFine_1.21.11_HD_U_J9.jar"
        data = BytesIO()
        with zipfile.ZipFile(data, "w") as jar:
            jar.writestr("optifine/Installer.class", b"test")
        page = MagicMock(text=f"adloadx?f={name}<td class='colForge'>Forge 61.0.8</td></tr>"
                              f"adloadx?f=preview_{name}<td class='colForge'>Forge 61.0.9</td></tr>")
        mirror = MagicMock(text=f"downloadx?f={name}&amp;x=abcdef")
        download = MagicMock()
        download.__enter__.return_value = download
        download.iter_content.return_value = [data.getvalue()]
        pid = self.app._data["current"]
        pack = self.app._pack(pid)
        pack.update(loader="Forge", version="1.21.11", build="61.0.9")
        with patch.object(mods,"_opt_catalog",(0,{})), patch("mods.request",side_effect=[page,mirror,download]) as get:
            self.assertEqual(self.app.call("optVersions",pack)["value"],["61.0.8"])
            self.assertIn("error",self.app.call("installOptiFine",dict(id=pid)))
            pack["build"]="61.0.8"
            with self.assertRaises(InterruptedError):
                mods.install_optifine(self.app._dir(pid),pack,self.app._report,lambda:True)
            self.assertFalse(pack["mods"])
            self.assertIn("value",self.app.call("installOptiFine",dict(id=pid)))
            self.assertEqual((self.app._dir(pid)/"mods"/name).read_bytes(),data.getvalue())
            self.assertEqual(pack["mods"][0]["id"],"optifine")
            self.assertIn("error",self.app.call("installOptiFine",dict(id=pid)))
            self.assertEqual(get.call_count,3)

    def test_fabric_graphics(self):
        p = dict(loader="Fabric",version="1.21.11",build="0.20.1",mods=[])
        def release(pid, vid, deps):
            return dict(project_id=pid,id=vid,game_versions=[p["version"]],loaders=["fabric"],
                        version_type="release",dependencies=deps,files=[dict(primary=True,filename=pid+".jar",
                        hashes={"sha512":"0"*128},url="https://cdn.modrinth.com/test.jar")])
        iris = release(mods.IRIS,"iris1",[dict(dependency_type="required",project_id=mods.SODIUM,version_id="pin")])
        sodium = release(mods.SODIUM,"pin",[])
        with patch("mods.request") as get:
            get.return_value.json.side_effect=[[iris],sodium,[sodium]]
            pair=mods.plan(p,mods.IRIS,graphics=True)
            self.assertEqual([m["version"] for m in pair],["iris1","pin"])
            self.assertTrue(get.call_args.args[0].endswith("/version/pin"))
            self.assertEqual(len(mods.plan(p,mods.SODIUM,graphics=True)),1)
        p["mods"]=pair
        with self.assertRaises(ValueError):
            mods.install_graphics(self.root,p,True,lambda *a:None,lambda:False)
        with self.assertRaises(ValueError):
            mods.remove(self.root,p,mods.SODIUM)
        with self.assertRaises(ValueError):
            mods.install_graphics(self.root,dict(p,loader="Forge"),True,lambda *a:None,lambda:False)

    def test_java_only_on_save(self):
        executable=self.root/"java.exe"
        executable.touch()
        with patch("launcher.webview.windows") as windows:
            windows[0].create_file_dialog.return_value=[str(executable)]
            self.assertEqual(self.app._dispatch("java",{}),str(executable))
        self.assertEqual(self.app._data["java"],"")
        args=dict(nick="Player",ram=4,color=0,light=False,selectedJava=str(executable))
        self.app._dispatch("settings",args)
        self.assertEqual(read(self.root/"settings.json")["java"],str(executable))

    def test_history(self):
        pid=self.app._data["current"]
        with patch("launcher.Install.install",return_value=("1.21.1","java")):
            self.assertIn("value",self.app.call("install",dict(id=pid)))
        with patch("launcher.Install.install",side_effect=InterruptedError("stop")):
            self.assertIn("error",self.app.call("install",dict(id=pid)))
        with patch("launcher.Install.install",side_effect=ValueError("broken")):
            self.assertIn("error",self.app.call("install",dict(id=pid)))
        history=Launcher(self.root).call("history",{})["value"]
        self.assertEqual([x["status"] for x in history],["error","cancel","done"])
        self.assertEqual(history[2]["path"],str(self.app._dir(pid)))
        self.assertEqual(history[2]["source"],"Mojang")
        self.assertIsNone(self.app._transfers.active)

    def test_catalog_curse(self):
        import mod_catalog
        mod_catalog.cf_categories.cache_clear()
        self.addCleanup(mod_catalog.cf_categories.cache_clear)
        row=dict(id=9,name="Example",authors=[dict(name="Creator")],summary="Details",downloadCount=12,
                 dateModified="2025-01-03",categories=[dict(name="Magic")])
        with patch("mod_catalog.curse",side_effect=[[dict(id=7,name="Magic")],
                   dict(data=[row],pagination=dict(totalCount=13)),[dict(displayName="A",fileDate="2025-01-01",releaseType=1)]]) as get:
            pack=dict(version="1.21.1",loader="Fabric")
            data=mod_catalog.browse(pack,dict(source="CurseForge",category="7",page=1,order="downloads"))
            self.assertEqual(data["items"][0]["id"],"cf9")
            self.assertEqual(get.call_args.kwargs["categoryId"],7)
            self.assertEqual(get.call_args.kwargs["index"],12)
            self.assertEqual(mod_catalog.releases(pack,"cf9")[0]["channel"],"release")

    def test_isolated(self):
        a = self.app._data["current"]
        b = self.add("First")
        self.assertNotEqual(a,b)
        world = self.app._dir(a)/"saves"/"World"
        world.mkdir(parents=True)
        self.app.call("archive", {"id": a})
        self.assertTrue(world.exists())
        self.app.call("restore", {})
        self.assertEqual(Launcher(self.root)._dir(a),world.parent.parent)

    def test_traversal(self):
        with self.assertRaises(ValueError):
            safe(self.root, "../GGLauncher-foreign")
        reply = self.app.call("create", dict(version="../x", loader="Vanilla",build="",name="Y"))
        self.assertIn("error", reply)

    def test_offline(self):
        data=self.app._data
        pid=data["current"]
        pack=self.app._pack(pid)
        pack.update(installed="1.21.1", component="java-runtime-delta")
        java=self.root/"java"
        java.touch()
        data["java"]=str(java)
        save(self.root/"versions/1.21.1/1.21.1.json",
             dict(id="1.21.1", type="release", libraries=[],mainClass="Main",
                  arguments={"game":["--username","${auth_player_name}","--uuid","${auth_uuid}"]}))
        with patch("requests.sessions.Session.request",side_effect=AssertionError):
            cmd=launch_args(self.root,self.app._dir(pid),pack,data)
        self.assertEqual(cmd[-3],"Player")
        initial=cmd[-1]
        self.app.call("settings",dict(nick="Alex",ram=3,color=2,light=True))
        self.assertEqual(Launcher(self.root)._data["uuid"],initial)
        self.assertIn("error",self.app.call("settings",dict(nick="bad name")))

    def test_corrupted_file(self):
        item=self.root/"client"
        item.write_bytes(b"old")
        with patch("engine.request") as request, patch("engine.time.sleep"):
            request.return_value.__enter__.return_value.iter_content.return_value=[b"bad"]
            with self.assertRaises(ValueError):
                Install(self.root).download(item,dict(sha1=hashlib.sha1(b"ok").hexdigest(),url="x"))
        self.assertEqual(item.read_bytes(),b"old")
        self.assertFalse((self.root/"client.part").exists())

    def test_dependencies(self):
        pack=dict(loader="Fabric",version="1.21.1",mods=[])
        def response(pid, deps):
            return dict(project_id=pid,id=pid+"v1",game_versions=["1.21.1"],loaders=["fabric"],
                        files=[dict(primary=True,filename=pid+".jar",url="https://cdn.modrinth.com/test",
                                    hashes={"sha512":"test"})],version_type="release",
                        dependencies=[dict(project_id=d,dependency_type="required") for d in deps])
        with patch("mods.request") as request:
            request.return_value.json.side_effect=[[response("A",["B","B"])],[response("B",[])]]
            pack["mods"]=mods.plan(pack,"A")
        self.assertEqual(len(pack["mods"]),2)
        with self.assertRaises(ValueError):
            mods.remove(self.root,pack,"B")

    def test_pad_auto(self):
        self.app._detect_pad=lambda:True
        with patch("launcher.webview.windows") as windows:
            toggle=windows[0].toggle_fullscreen
            self.assertTrue(self.app.status()["fullscreen"])
            self.assertTrue(self.app.status()["fullscreen"])
            toggle.assert_called_once()
            self.app._detect_pad=lambda:False
            self.assertTrue(self.app.status(True)["fullscreen"])
            self.assertFalse(self.app.status()["fullscreen"])
            self.assertEqual(toggle.call_count,2)
            self.app._settings(dict(nick="Alex",ram=3,color=2,light=True,padMode="on"))
            self.assertTrue(self.app.status()["fullscreen"])
            with self.assertRaises(ValueError):
                self.app._settings(dict(padMode="wrong"))

    def test_cancel(self):
        with self.assertRaises(InterruptedError):
            Install(self.root,cancelled=lambda:True).download(self.root/"file",{})

    def test_folder(self):
        target=self.root/".minecraft"
        with patch("launcher.minecraft_folder",return_value=target),patch("launcher.reveal") as opened:
            self.app.call("folder",{})
            opened.assert_called_once_with(target)
            self.assertTrue(target.is_dir())

    def test_import(self):
        p=dict(loader="Forge",version="1.21.1",mods=[])
        for name,entry,opt in [("[Forge] Example.jar","META-INF/mods.toml",False),
                               ("OptiFine_1.21.1_HD_U_X.jar","optifine/Installer.class",True)]:
            src=self.root/name
            with zipfile.ZipFile(src,"w") as archive:
                archive.writestr(entry,b"test")
            mods.import_jar(self.root,p,src,opt)
            with self.assertRaises(ValueError):
                mods.import_jar(self.root,p,src,opt)
            self.assertTrue((self.root/"mods"/name).exists())
        self.assertEqual(len(p["mods"]),2)

    def test_curseforge(self):
        def file(i,depends):
            return dict(id=i,fileName=f"[Forge] test{i}.jar",gameVersions=["1.21.1"],
                        releaseType=1,hashes=[dict(algo=1,value="1"*40)],
                        downloadUrl="https://edge.forgecdn.net/file",
                        dependencies=[dict(relationType=3,modId=x) for x in depends])
        p=dict(loader="Forge",version="1.21.1",mods=[])
        with patch("mods.curse",side_effect=[[file(12,[34])],[file(34,[])]]):
            plan=mods.plan(p,"cf12")
        self.assertEqual([m["id"] for m in plan],["cf12","cf34"])
        self.assertEqual(plan[0]["requires"],["cf34"])
        with patch("mods.curse",return_value=[dict(file(12,[]),downloadUrl=None)]):
            with self.assertRaises(ValueError):
                mods.plan(p,"cf12")


if __name__=="__main__":
    unittest.main()
