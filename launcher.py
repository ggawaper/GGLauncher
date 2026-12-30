"""GGLauncher desktop API. No HTTP endpoint for native operations."""
import base64
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from urllib.parse import unquote, urlparse
import webview
import requests
from filelock import FileLock, Timeout
from PIL import Image

import account
import game_skin
import appearance
import mods
import mod_catalog
from transfers import Transfers
import item_icons
from zipfile import ZipFile, BadZipFile
from engine import VERSION, Install, catalog, launch_args, loaders, read, save, safe

APP = Path(__file__).resolve().parent
PAGE = (APP/"ui"/"index.html").as_uri()
RELEASES = "https://github.com/ggawaper/GGLauncher/releases"


def check_updates():
    # GitHub resolves /latest to a stable release without using the REST API quota.
    with requests.get(RELEASES + "/latest", allow_redirects=False, stream=True,
                      headers={"User-Agent": "GGLauncher/" + VERSION}, timeout=(5, 10)) as response:
        response.raise_for_status()
        match = re.fullmatch(re.escape(RELEASES) + r"/tag/v?([0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9})",
                             response.headers.get("Location", ""))
        if not response.is_redirect or not match:
            raise ValueError("Не удалось определить стабильную версию GGLauncher на GitHub.")
        latest = match[1]
        available = tuple(map(int, latest.split("."))) > tuple(map(int, VERSION.split(".")))
        return dict(latest=latest, available=available)


def xinput_detector():
    """Detect idle controllers before the web view receives the first button press."""
    if os.name == "nt":
        import ctypes
        try:
            get_state = ctypes.WinDLL("xinput1_4.dll", winmode=0x800).XInputGetState
            buffer = ctypes.create_string_buffer(16)
            return lambda: any(get_state(i, buffer) == 0 for i in range(4))
        except (OSError, AttributeError):
            pass
    return lambda: False


def default_root():
    if sys.platform == "darwin" and APP.parent.name == "Resources" and APP.parent.parent.parent.suffix == ".app":
        portable = APP.parent.parent.parent.parent / "portable"
        if portable.is_dir():
            return portable
    if getattr(sys, "frozen", False):
        folder = Path(sys.executable).parent
        if sys.platform == "darwin" and folder.parent.parent.suffix == ".app":
            folder = folder.parent.parent.parent
        portable = folder / "portable"
        if portable.is_dir():
            return portable
    if os.name == "nt":
        return Path(os.environ["LOCALAPPDATA"]) / "GGLauncher"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/GGLauncher"
    xdg_data = Path(os.environ.get("XDG_DATA_HOME", ""))
    return (xdg_data if xdg_data.is_absolute() else Path.home()/".local/share") / "GGLauncher"


def standard_skins(root, download, stop):
    base="assets/minecraft/textures/entity/"
    paths={f"player/{shape}/{name}.png":(model,name)
           for shape,model in (("wide","classic"),("slim","slim")) for name in game_skin.NAMES}
    paths.update({"steve.png":("classic","steve"),"alex.png":("slim","alex")})
    result={"classic":{},"slim":{}}
    def clients():
        for folder in (root, minecraft_folder()):
            local = (p for p in (folder/"versions").glob("*/*.jar")
                     if re.fullmatch(r"\d+(?:\.\d+)+",p.stem))
            yield from sorted(local,key=lambda p:tuple(map(int,p.stem.split("."))),reverse=True)
        if download:
            yield item_icons.resources(root,True,stop)[0]
    for path in clients():
        try:
            with ZipFile(path) as jar:
                for suffix,(model,name) in paths.items():
                    key=base+suffix
                    if name in result[model]:
                        continue
                    if key not in jar.NameToInfo or jar.getinfo(key).file_size>100000:
                        continue
                    raw=jar.read(key)
                    with Image.open(io.BytesIO(raw)) as im:
                        if im.format=="PNG" and im.size==(64,64):
                            im.verify()
                            result[model][name]=base64.b64encode(raw).decode("ascii")
                if all(len(group)==len(game_skin.NAMES) for group in result.values()):
                    break
        except (OSError,ValueError,BadZipFile):
            continue
    return result


def minecraft_folder():
    if os.name == "nt":
        return Path(os.environ["APPDATA"])/".minecraft"
    if sys.platform=="darwin":
        return Path.home()/"Library/Application Support/minecraft"
    return Path.home()/".minecraft"


def reveal(path):
    if os.name == "nt":
        os.startfile(str(path))
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)],
                         env=external_environment())


def external_environment():
    if sys.platform != "linux" or not getattr(sys, "frozen", False):
        return None
    env = os.environ.copy()
    if "LD_LIBRARY_PATH_ORIG" in env:
        env["LD_LIBRARY_PATH"] = env.pop("LD_LIBRARY_PATH_ORIG")
    else:
        env.pop("LD_LIBRARY_PATH", None)
    return env


def message(ex):
    if isinstance(ex, requests.HTTPError):
        return f"Сервис {ex.response.url.split('/')[2]} вернул HTTP {ex.response.status_code}. Повторите позже."
    if isinstance(ex, requests.RequestException):
        host = urlparse(getattr(ex.request, "url", "") or "").hostname or "сервис"
        if isinstance(ex, requests.exceptions.SSLError):
            return f"Не удалось проверить сертификат {host}."
        if isinstance(ex, requests.Timeout):
            return f"Истекло время ожидания ответа от {host}."
        if isinstance(ex, requests.exceptions.ProxyError):
            return f"Не удалось подключиться к {host} через прокси."
        if isinstance(ex, requests.ConnectionError):
            return f"Не удалось установить соединение с {host}. Повторите попытку."
        return "Не удалось подключиться к сервису. Проверьте сеть и повторите."
    if isinstance(ex, (ValueError, InterruptedError, OSError)) and not isinstance(ex, subprocess.SubprocessError):
        return str(ex)[:300]
    if isinstance(ex, subprocess.CalledProcessError):
        return "Установщик Forge завершился с ошибкой. Проверьте версию Java."
    return "Операция не выполнена (" + type(ex).__name__ + "). Повторите попытку."


class Launcher:
    def __init__(self, root, steam_deck=False):
        self._root = root.resolve()
        root.mkdir(parents=True, exist_ok=True)
        self._file = root/"settings.json"
        if not self._file.exists():
            save(self._file, dict(nick="Player", uuid=uuid.uuid4().hex, ram=4, light=False,
                                  color=0, java="", packs=[], current="", client=""))
        self._data = read(self._file)
        self._data.setdefault("padMode", "auto")
        self._data.setdefault("autoUpdates", True)
        default_appearance = {**appearance.DEFAULTS, "theme": "light" if self._data["light"] else "dark"}
        self._data["appearance"] = appearance.normalize(self._data.get("appearance"), default_appearance)
        self._selected_cover = None
        self._detect_pad = xinput_detector()
        self._steam_deck = steam_deck
        self._fullscreen = False
        self._display_lock = threading.Lock()
        self._user = None
        self._game = None
        self._busy = threading.Lock()
        self._stop = threading.Event()
        self._progress = None
        self._plans = {}
        self._transfers = Transfers(self._root)
        self._icons = {}
        self._selected_java = None
        self._skin = root/"skin.png"
        self._exit = None

    def _pack(self, pid):
        for pack in self._data["packs"]:
            if pack["id"] == pid:
                return pack
        raise ValueError("Сборка не найдена")

    def _dir(self, pid):
        self._pack(pid)
        return safe(self._root, "instances/"+pid)

    def _state(self):
        return dict(**self._data, account=self._user["name"] if self._user else "",
                    ggpadAvailable=[p["id"] for p in self._data["packs"]
                                    if mods.ggpad_jar(p["version"], p["loader"], p["build"])
                                    and not mods.has_ggpad(p, self._dir(p["id"]))],
                    curseEnabled=bool(os.environ.get("CURSEFORGE_API_KEY")),
                    historyWarning=self._transfers.warning,
                    root=str(self._root), version=VERSION,
                    skin=base64.b64encode(self._skin.read_bytes()).decode() if self._skin.exists() else "")

    def _report(self, label, n=0, total=0):
        self._progress = dict(label=label, n=n, total=total)

    def status(self, browser_pad=False):
        connected = bool(browser_pad) or self._detect_pad()
        mode = self._data["padMode"]
        desired = mode == "on" or (mode == "auto" and (connected or self._steam_deck))
        with self._display_lock:
            if not self._game and desired != self._fullscreen and webview.windows:
                webview.windows[0].toggle_fullscreen()
                self._fullscreen = desired
        return dict(progress=self._progress, transfer=self._transfers.active, running=self._game, exit=self._exit,
                    connected=connected, fullscreen=self._fullscreen)

    def cancel(self):
        self._stop.set()

    def _refresh_user(self):
        if self._user and time.monotonic() > self._expires:
            self._report("Обновление входа")
            try:
                self._user = account.msa.complete_refresh(
                    self._data["client"], None, None, self._user["refresh_token"])
                self._expires = time.monotonic()+3000
            except Exception:
                raise ValueError("Сессия истекла. Войдите в Microsoft ещё раз.") from None

    def _start(self, pid):
        if self._game:
            raise ValueError("Игра уже запущена")
        pack = self._pack(pid)
        game = self._dir(pid)
        if not pack["installed"] or not game.is_dir():
            raise ValueError("Сначала установите сборку")
        self._refresh_user()
        args = launch_args(self._root, game, pack, self._data, self._user)
        png = self._skin.read_bytes() if not self._user and self._skin.is_file() else None
        game_skin.apply(self._root,game,pack["version"],self._data["uuid"],png,self._data.get("skinModel","classic"))
        log = game/"launcher.log"
        token = self._user["access_token"].encode() if self._user else None
        proc = subprocess.Popen(args, cwd=game, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env=external_environment(),
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._game, self._exit = pid, None

        def watch():
            try:
                try:
                    with log.open("wb") as stream:
                        for line in proc.stdout:
                            stream.write(line.replace(token, b"[redacted]") if token else line)
                            stream.flush()
                except OSError:
                    for _ in proc.stdout:
                        pass
            finally:
                proc.stdout.close()
                self._exit = dict(code=proc.wait(), pid=pid, time=time.time())
                self._game = None

        threading.Thread(target=watch, daemon=True).start()

    def _settings(self, args):
        mode = args.get("padMode", self._data["padMode"])
        if mode not in ("auto","on","off"):
            raise ValueError("Неизвестный режим геймпада")
        nick = args["nick"].strip()
        if not re.fullmatch(r"[a-zA-Z0-9_]{3,16}", nick):
            raise ValueError("Ник должен содержать 3–16 латинских букв, цифр или знаков _")
        ram, color = int(args["ram"]), int(args["color"])
        if not 1 <= ram <= 32 or not 0 <= color <= 3:
            raise ValueError("Проверьте параметры")
        old_look = self._data["appearance"]
        look = appearance.normalize(args.get("appearance"), old_look)
        if "appearance" not in args and bool(args["light"]) != self._data["light"]:
            look["theme"] = "light" if args["light"] else "dark"
        cover = look["background"]
        if cover and cover != old_look["background"]:
            if not self._selected_cover or self._selected_cover[0] != cover:
                raise ValueError("Выберите изображение фона заново")
        if look["cover"] == "custom" and not cover:
            raise ValueError("Выберите изображение для фона")
        java = self._data["java"]
        if args.get("resetJava"):
            java = ""
        elif args.get("selectedJava"):
            if args["selectedJava"] != self._selected_java or not Path(self._selected_java).is_file():
                raise ValueError("Выберите Java заново")
            java = self._selected_java
        if cover and cover != old_look["background"]:
            save(self._cover_path(cover), self._selected_cover[1])
        self._data.update(nick=nick, ram=ram, color=color, light=look["theme"] == "light",
                          padMode=mode, java=java, appearance=look,
                          autoUpdates=bool(args.get("autoUpdates", self._data["autoUpdates"])))

    def _cover_path(self, cover):
        return safe(self._root, f"covers/{cover}.jpg")

    def _identity(self, action, args):
        if action == "offline":
            self._user = None
            return
        client = str(uuid.UUID(args["client"].strip()))
        self._report("Завершите вход в браузере")
        try:
            user = account.login(client, self._stop.is_set)
        except (ValueError, requests.RequestException):
            raise
        except Exception as ex:
            raise ValueError("Не удалось получить профиль Minecraft. Проверьте доступ приложения и аккаунт. "
                             +type(ex).__name__) from None
        self._user = user
        self._data["client"] = client
        self._expires = time.monotonic()+3000

    def _icon(self, key):
        if not key:
            return None
        if key not in self._icons:
            raise ValueError("Выберите предмет из каталога")
        return self._icons[key]

    def _dispatch(self, action, args):
        pid = args.get("id")
        if action == "state":
            return self._state()
        if action=="projectSite":
            project=args["project"]
            if not re.fullmatch("[a-zA-Z0-9]+",project):
                raise ValueError("Неизвестный проект")
            if re.fullmatch("cf[0-9]+",project):
                url="https://www.curseforge.com/projects/"+project[2:]
            else:
                url="https://modrinth.com/mod/"+project
            webbrowser.open(url)
            return True
        if action == "standardSkins":
            return standard_skins(self._root,args.get("download",False),self._stop.is_set)
        if action == "itemIcons":
            download = args.get("download", False)
            if not self._icons:
                path,data = item_icons.resources(self._root,download,self._stop.is_set)
                if path is None:
                    return None
                ru = item_icons.russian(self._root,data,download,self._stop.is_set)
                with ZipFile(path) as jar:
                    self._icons = item_icons.palette(jar,ru,self._stop.is_set)
                if not self._icons:
                    raise ValueError("В клиенте нет каталога предметов")
            return list(self._icons.values())
        if action == "quit":
            if self._game:
                raise ValueError("Сначала закройте Minecraft")
            threading.Timer(0.15, webview.windows[0].destroy).start()
            return True
        if action == "versions":
            return [[v["id"], v["type"]] for v in catalog(self._root, args.get("refresh")).values()]
        if action == "optVersions":
            versions = mods.optifine_versions(args["version"], args.get("preview", False))
            return versions if args.get("details") else list(versions)
        if action == "loaders":
            if args["version"] not in catalog(self._root):
                raise ValueError("Неизвестная версия")
            builds = loaders(args["version"], args["loader"])
            if args.get("withGGPad"):
                return dict(builds=builds, ggpad=[b for b in builds
                            if mods.ggpad_jar(args["version"], args["loader"], b)])
            return builds
        if pid:
            pack = self._pack(pid)
            game = self._dir(pid)
            if pid == self._game and action not in ("folder", "instance", "modsFolder", "select", "log"):
                raise ValueError("Закройте игру перед изменением сборки")
        if action == "create":
            ver, loader, build = args["version"], args["loader"], args["build"]
            if ver not in catalog(self._root):
                raise ValueError("Сначала обновите каталог")
            if loader != "Vanilla":
                if not re.fullmatch(r"[\w.+-]+", build) or build not in loaders(ver, loader):
                    raise ValueError("Выберите совместимый загрузчик")
            pid = uuid.uuid4().hex
            name = args["name"].strip()[:32] or f"{loader} {ver}"
            game = self._root/"instances"/pid
            new_pack = dict(id=pid, name=name, loader=loader, build=build,
                            version=ver, installed="", mods=[])
            new_pack["icon"] = self._icon(args.get("icon"))
            if args.get("ggpad"):
                self._transfers.begin("create",new_pack,None)
                mods.install_ggpad(game, new_pack, self._report, self._stop.is_set)
            else:
                game.mkdir(parents=True)
            self._data["packs"].append(new_pack)
            self._data["current"] = pid
        elif action == "select":
            self._data["current"] = pack["id"]
        elif action == "rename":
            if "icon" in args and args["icon"] != (pack.get("icon") or {}).get("id"):
                pack["icon"] = self._icon(args["icon"])
            pack["name"] = args["name"].strip()[:32] or pack["name"]
        elif action == "archive":
            self._data.setdefault("archive", []).append(pack)
            self._data["packs"].remove(pack)
            if self._data["current"] == pid:
                self._data["current"] = self._data["packs"][0]["id"] if self._data["packs"] else ""
        elif action == "restore":
            pack = self._data["archive"].pop()
            self._data["packs"].append(pack)
            self._data["current"] = pack["id"]
        elif action == "install":
            if self._game:
                raise ValueError("Закройте игру перед установкой")
            game.mkdir(parents=True, exist_ok=True)
            installer = Install(self._root, self._report, self._stop.is_set)
            pack["installed"], pack["component"] = installer.install(pack, game, self._data["java"])
        elif action == "play":
            self._start(pid)
        elif action == "folder":
            directory=minecraft_folder()
            directory.mkdir(parents=True,exist_ok=True)
            reveal(directory)
        elif action == "modsFolder":
            folder=safe(game,"mods")
            folder.mkdir(parents=True,exist_ok=True)
            reveal(folder)
            return True
        elif action == "instance":
            game.mkdir(parents=True, exist_ok=True)
            reveal(game)
        elif action == "website":
            webbrowser.open({"CurseForge":"https://www.curseforge.com/minecraft/search?class=mc-mods",
                             "OptiFine":"https://optifine.net/downloads"}[args["source"]])
        elif action == "installGraphics":
            mods.install_graphics(game, pack, args.get("iris",True), self._report, self._stop.is_set)
            self._plans.pop(pid,None)
        elif action == "installOptiFine":
            mods.install_optifine(game, pack, self._report, self._stop.is_set, args.get("preview", False))
            self._plans.pop(pid, None)
        elif action == "installGGPad":
            mods.install_ggpad(game, pack, self._report, self._stop.is_set)
            self._plans.pop(pid, None)
        elif action == "importJar":
            paths=webview.windows[0].create_file_dialog(webview.FileDialog.OPEN,
                        file_types=("Java Archive (*.jar)",))
            if paths:
                mods.import_jar(game,pack,Path(paths[0]),args.get("optifine",False))
                self._plans.pop(pid,None)
        elif action == "log":
            file = game/"launcher.log"
            if not file.exists():
                raise ValueError("Журнал появится после запуска игры")
            reveal(file)
        elif action == "root":
            reveal(self._root)
        elif action == "java":
            paths = webview.windows[0].create_file_dialog(webview.FileDialog.OPEN)
            if paths:
                path = Path(paths[0])
                if path.name.lower() not in ("java", "java.exe", "javaw.exe") or not path.is_file():
                    raise ValueError("Выберите исполняемый файл java или java.exe")
                self._selected_java = str(path)
                return self._selected_java
            return None
        elif action == "settings":
            self._settings(args)
        elif action == "pickCover":
            paths = webview.windows[0].create_file_dialog(
                webview.FileDialog.OPEN, file_types=("Images (*.png;*.jpg;*.jpeg;*.webp)",))
            if not paths:
                return None
            cover, content = self._selected_cover = appearance.import_cover(Path(paths[0]))
            return {"id": cover, "image": base64.b64encode(content).decode()}
        elif action == "cover":
            cover = self._data["appearance"]["background"]
            if cover:
                path = self._cover_path(cover)
                if path.is_file():
                    return base64.b64encode(path.read_bytes()).decode()
            return ""
        elif action in ("login", "offline"):
            self._identity(action, args)
        elif action in ("skin","publishSkin"):
            model=args.get("model","classic")
            if model not in ("classic","slim"):
                raise ValueError("Неизвестная модель скина")
            if len(args["png"]) > 100000:
                raise ValueError("Слишком большой файл")
            image = Image.open(io.BytesIO(base64.b64decode(args["png"], validate=True)))
            if image.format != "PNG" or image.size != (64, 64):
                raise ValueError("Нужен PNG размером 64 × 64")
            buf = io.BytesIO()
            image.convert("RGBA").save(buf, "PNG")
            if action=="publishSkin":
                if not self._user or self._user["name"]!=args.get("profile"):
                    raise ValueError("Сначала войдите в нужный профиль Microsoft")
                self._refresh_user()
                account.upload_skin(self._user["access_token"],buf.getvalue(),model)
            save(self._skin, buf.getvalue())
            self._data["skinModel"]=model
            name=args.get("character","")
            self._data["skinCharacter"]=name if name in game_skin.NAMES else ""
        elif action == "export":
            paths = webview.windows[0].create_file_dialog(webview.FileDialog.SAVE,
                         save_filename="skin.png", file_types=("PNG (*.png)",))
            if paths:
                path = Path(paths if isinstance(paths, str) else paths[0])
                if path.suffix.lower() != ".png":
                    raise ValueError("Укажите расширение .png")
                save(path, self._skin.read_bytes())
        elif action == "search":
            return mods.search(pack, args["query"],args.get("source","Modrinth"))
        elif action == "plan":
            plan = mods.plan(pack, args["project"])
            self._plans[pid] = plan
            return [m["name"]+(" · "+m["channel"] if m.get("channel","release")!="release" else "") for m in plan]
        elif action == "add":
            plan = self._plans[pid]
            mods.install(game, plan, self._report, self._stop.is_set)
            pack["mods"].extend(plan)
            self._plans.pop(pid,None)
        elif action == "remove":
            self._plans.pop(pid, None)
            mods.remove(game, pack, args["project"])
        else:
            raise ValueError("Неизвестное действие")
        save(self._file, self._data)
        return self._state()

    def call(self, action, args):
        if webview.windows and unquote(webview.windows[0].get_current_url() or "") != unquote(PAGE):
            return {"error": "Операция доступна только в окне GGLauncher"}
        if action in ("browse","releases","history","checkUpdates","openRelease"):
            try:
                if action == "checkUpdates":
                    return {"value": check_updates()}
                if action == "openRelease":
                    if not webbrowser.open(RELEASES + "/latest"):
                        raise ValueError("Не удалось открыть GitHub в браузере.")
                    return {"value": True}
                if action=="history":
                    return {"value":self._transfers.history}
                pack=self._pack(args["id"])
                return {"value":mod_catalog.browse(pack,args) if action=="browse" else
                        mod_catalog.releases(pack,args["project"])}
            except Exception as ex:
                return {"error":message(ex)}
        if not self._busy.acquire(False):
            return {"error": "Дождитесь окончания текущей операции"}
        self._stop.clear()
        pack=None
        error=None
        try:
            if action in ("install","add","installGraphics","installOptiFine","installGGPad","importJar"):
                pack=self._pack(args["id"])
                self._transfers.begin(action,pack,self._plans.get(args["id"]))
            return {"value": self._dispatch(action, args)}
        except Exception as ex:
            error=ex
            return {"error": message(ex)}
        finally:
            try:
                if self._transfers.active:
                    self._transfers.finish(pack or (self._pack(self._data["current"]) if not error else {"mods":[]}),error)
            except OSError:
                self._transfers.warning="История доступна только до закрытия лаунчера"
            finally:
                self._progress = None
                self._busy.release()


def main(test=None, steam_deck=False):
    if sys.platform == "linux":
        os.environ.setdefault("QT_API", "pyside6")
    root = default_root() if test is None else test
    root.mkdir(parents=True, exist_ok=True)
    with FileLock(root/"launcher.lock", timeout=0):
        api = Launcher(root, steam_deck=steam_deck)
        api._fullscreen = steam_deck and api._data["padMode"] != "off"
        window = webview.create_window("GGLauncher", PAGE,
                       js_api=api, width=1280, height=800, min_size=(860, 600), fullscreen=api._fullscreen,
                       background_color="#0e1116", hidden=test is not None and not os.getenv("GITHUB_ACTIONS"))
        def closing():
            if api._game or api._busy.locked():
                threading.Thread(target=window.run_js, args=(
                    "fail('Сначала закройте игру или дождитесь окончания операции.')",), daemon=True).start()
                return False
            return True
        window.events.closing += closing
        check = None
        if test is not None:
            from desktop_test import exercise
            api._data["autoUpdates"] = False
            api._detect_pad = lambda: False
            check = lambda: exercise(window, root)
        renderer = {"win32": "edgechromium", "linux": "qt"}.get(sys.platform)
        webview.start(check, gui=renderer,
                      icon=str(APP/"ui"/("GGLauncher.ico" if os.name=="nt" else "GGLauncher.png")))


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--network-test"]:
            from network_test import run
            sys.exit(run())
        elif sys.argv[1:] == ["--self-test"]:
            from tempfile import TemporaryDirectory
            from desktop_test import prepare
            with TemporaryDirectory(prefix="GGLauncher-") as directory:
                root = Path(directory)
                prepare(root)
                main(root)
                if not (root/"passed").exists():
                    sys.exit(1)
        else:
            main(steam_deck="--steam-deck" in sys.argv[1:])
    except Timeout:
        if os.name == "nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, "GGLauncher уже открыт.", "GGLauncher", 64)
        else:
            print("GGLauncher уже открыт.", file=sys.stderr)
