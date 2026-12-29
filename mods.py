"""Modrinth downloads. Resolve required dependencies before touching the instance."""
import requests
import json
import html
import time
import os
from zipfile import ZipFile
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import urlparse
from zipfile import is_zipfile
from engine import loaders, MODRINTH, request, safe, digest, Install


OPT_SITE = "https://optifine.net/"
_opt_catalog = (0, {})


def optifine_versions(version, preview=False):
    global _opt_catalog
    expires, catalog = _opt_catalog
    if time.monotonic() >= expires:
        page = html.unescape(request(OPT_SITE+"downloads", allow_redirects=False).text)
        catalog = {}
        for row in re.split(r"</tr\s*>", page, flags=re.I):
            jar = re.search(r"adloadx\?f=((?:preview_)?OptiFine_([\d.]+)_HD_U_\w+\.jar)\b", row)
            forge = re.search(r"""class=['"]colForge['"][^>]*>\s*Forge\s*#?\s*(\d+(?:\.\d+)*)\s*<""", row, re.I)
            if jar and forge:
                catalog.setdefault(jar[2], []).append((forge[1], jar[1]))
        if not catalog:
            raise ValueError("Не удалось прочитать каталог OptiFine. Повторите позже.")
        _opt_catalog = time.monotonic()+600, catalog
    result = {}
    builds = None
    for build, name in sorted(catalog.get(version, []), key=lambda row: row[1].startswith("preview_")):
        if not preview and name.startswith("preview_"):
            continue
        if "." not in build:
            # Older pages only publish the final Forge build number.
            if builds is None:
                builds = loaders(version, "Forge")
            matches = [b for b in builds if b.endswith("."+build)]
            if len(matches) != 1:
                continue
            build = matches[0]
        result.setdefault(build, name)
    return result


def install_optifine(game, pack, report, stopped, preview=False):
    if pack["loader"] != "Forge":
        raise ValueError("Для OptiFine нужен Forge")
    if any(m["id"] == "optifine" for m in pack["mods"]) or any(
            p.name.lower().startswith(("optifine_", "preview_optifine_")) for p in (game/"mods").glob("*.jar")):
        raise ValueError("OptiFine уже установлен")
    report("Проверяем совместимость OptiFine")
    versions = optifine_versions(pack["version"], preview)
    name = versions.get(pack["build"])
    if not name:
        hint = " Поддерживается Forge " + ", ".join(versions) if versions else ""
        raise ValueError("Для этой сборки нет OptiFine с подтверждённой совместимостью."+hint)
    if stopped():
        raise InterruptedError("Установка отменена")
    mirror = OPT_SITE+"adloadx?f="+name
    page = html.unescape(request(mirror, allow_redirects=False).text)
    link = re.search(r"downloadx\?f="+re.escape(name)+r"&x=[a-fA-F0-9]+\b", page)
    if not link:
        raise ValueError("Сайт OptiFine не предоставил ссылку на файл. Повторите позже.")
    report("Скачиваем "+name)
    with TemporaryDirectory(dir=game) as tmp:
        path = Path(tmp)/name
        with request(OPT_SITE+link[0], stream=True, allow_redirects=False,
                     headers={"Referer":mirror}) as response, path.open("wb") as out:
            total = int(response.headers.get("Content-Length",0))
            for block in response.iter_content(65536):
                if stopped():
                    raise InterruptedError("Установка отменена")
                if out.tell()+len(block)>64*1024*1024:
                    raise ValueError("Превышен допустимый размер OptiFine")
                out.write(block)
                report("Скачиваем "+name, out.tell(), total)
        if stopped():
            raise InterruptedError("Установка отменена")
        report("Проверяем и устанавливаем OptiFine")
        import_jar(game, pack, path, optifine=True)


# Minecraft version -> (minimum Forge in the same major series, GitHub release)
GGPAD_DIR = Path(__file__).parent / "bundled" / "ggpad"
GGPAD_HASHES = json.loads((GGPAD_DIR / "sha256.json").read_bytes())
GGPAD = {
    game: (tuple(map(int, minimum.split("."))), release)
    for game, (minimum, release) in json.loads(
        (GGPAD_DIR / "compatibility.json").read_text(encoding="utf-8")
    ).items()
}


# Additional exact Forge builds for GGPad 1.4.0 with OptiFine. Keep the
# general minimum intact: intermediate builds have not been verified.
GGPAD_OPTIFINE = {
    "1.12.2": "14.23.5.2847", "1.16.5": "36.1.0", "1.20.6": "50.1.19",
    "1.21.3": "53.0.25", "1.21.4": "54.1.0", "1.21.8": "58.1.0",
    "1.21.10": "60.1.0",
}


def ggpad_jar(version, loader, build):
    if loader != "Forge" or version not in GGPAD or not isinstance(build, str):
        return None
    minimum, release = GGPAD[version]
    parts = build.split(".")
    if len(parts) != len(minimum) or not all(re.fullmatch(r"[0-9]{1,6}", n) for n in parts):
        return None
    forge = tuple(map(int, parts))
    extra = release == "1.4.0" and GGPAD_OPTIFINE.get(version) == build
    if forge[0] != minimum[0] or (forge < minimum and not extra):
        return None
    path = GGPAD_DIR / f"GGPad-{release}-mc{version}.jar"
    return path if path.name in GGPAD_HASHES else None


def has_ggpad(pack, game=None):
    if any(m["id"] == "ggpad" or m["name"].lower().startswith("ggpad-") for m in pack["mods"]):
        return True
    return game is not None and any(p.name.lower().startswith("ggpad-") for p in (game/"mods").glob("*.jar"))


def _download_ggpad(path, release, report, stopped):
    url = f"https://github.com/ggawaper/GGPad/releases/download/v{release}/{path.name}"
    report("Скачиваем с GitHub " + path.name)
    with requests.Session() as session:
        for attempt in range(2):
            if stopped():
                raise InterruptedError("Установка отменена")
            with session.get(url, stream=True, timeout=(12, 45), allow_redirects=False) as response:
                if response.is_redirect and attempt == 0:
                    url = response.headers["Location"]
                    if urlparse(url).scheme != "https" or urlparse(url).hostname != "release-assets.githubusercontent.com":
                        raise ValueError("Неизвестный адрес загрузки GGPad")
                    continue
                if response.status_code != 200:
                    raise ValueError(f"GitHub не предоставил GGPad (HTTP {response.status_code})")
                total = int(response.headers.get("Content-Length", 0))
                with path.open("wb") as out:
                    for block in response.iter_content(65536):
                        if stopped():
                            raise InterruptedError("Установка отменена")
                        if out.tell()+len(block) > 16*1024*1024:
                            raise ValueError("Превышен допустимый размер GGPad")
                        out.write(block)
                        report("GitHub · " + path.name, out.tell(), total)
                return


def install_ggpad(game, pack, report, stopped):
    jar = ggpad_jar(pack["version"], pack["loader"], pack["build"])
    if not jar:
        raise ValueError("Для этой версии Minecraft и Forge нет совместимого GGPad")
    if has_ggpad(pack, game):
        raise ValueError("GGPad уже есть в сборке. Сначала уберите предыдущую версию.")
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/jar.name
        for attempt in range(3):
            try:
                _download_ggpad(path, GGPAD[pack["version"]][1], report, stopped)
                break
            except (requests.Timeout, requests.ConnectionError, requests.exceptions.ChunkedEncodingError):
                if stopped():
                    raise InterruptedError("Установка отменена")
                if attempt == 2:
                    raise
                report("Нет ответа от GitHub. Повторяем загрузку GGPad…")
                time.sleep(attempt+1)
        if stopped():
            raise InterruptedError("Установка отменена")
        if digest(path, "sha256") != GGPAD_HASHES[jar.name]:
            raise ValueError("Контрольная сумма GGPad не совпадает с выпуском GitHub")
        import_jar(game, pack, path)
    pack["mods"][-1].update(id="ggpad", version=GGPAD[pack["version"]][1])


def search(pack, query, source="Modrinth"):
    if source == "CurseForge":
        rows = curse("mods/search", gameId=432, classId=6, searchFilter=query[:100],
                     pageSize=20, **cf_params(pack))
        return [dict(id="cf"+str(int(r["id"])), title=r["name"],
                     author=", ".join(a["name"] for a in r["authors"])) for r in rows]
    facets = [["project_type:mod"], ["categories:"+pack["loader"].lower()],
              ["versions:"+pack["version"]], ["client_side!=unsupported"]]
    result = request(MODRINTH+"search", params={"facets": json.dumps(facets),
                     "query": str(query)[:100], "limit": 12}).json()
    return [{"id": r["project_id"], "title": r["title"], "author": r["author"]}
            for r in result["hits"] if re.fullmatch("[a-zA-Z0-9]+", r["project_id"])]


SODIUM = "AANobbMI"
IRIS = "YL57xq9U"


def plan(pack, project, *, graphics=False):
    if re.fullmatch("cf[0-9]+", project):
        return cf_plan(pack, project)
    chosen = {m["id"]: m for m in pack["mods"]}
    resolved = []
    loader, mc = pack["loader"].lower(), pack["version"]
    params = {"loaders": json.dumps([loader]), "game_versions": json.dumps([mc])}

    def resolve(pid, specific=None):
        if len(chosen) > 250 or len(resolved) > 40:
            raise ValueError("Слишком много зависимостей")
        if not re.fullmatch("[A-Za-z0-9]+", pid or ""):
            raise ValueError("Не удалось определить обязательную зависимость")
        if pid in chosen:
            if specific and chosen[pid]["version"] != specific:
                raise ValueError("Нужна другая версия мода " + chosen[pid]["name"])
            return
        if specific and re.fullmatch("[A-Za-z0-9]+", specific):
            versions = [request(MODRINTH+"version/"+specific).json()]
        else:
            versions = request(MODRINTH+"project/"+pid+"/version", params=params).json()
        candidates = [v for v in versions if v["project_id"] == pid and mc in v["game_versions"]
                      and loader in v["loaders"]]
        if graphics and pid in (SODIUM, IRIS):
            candidates = [v for v in candidates if v["version_type"] == "release"]
            if pid == IRIS and SODIUM in chosen:
                candidates = [v for v in candidates if all(
                    d.get("version_id") in (None,chosen[SODIUM]["version"])
                    for d in v["dependencies"] if d.get("project_id")==SODIUM and d["dependency_type"]=="required")]
            if not candidates:
                label = "Iris" if pid == IRIS else "Sodium"
                raise ValueError(f"Нет совместимого релиза {label} для этой сборки Fabric {mc}.")
        v = min(candidates, key=lambda x: {"release":0,"beta":1}.get(x["version_type"],2),default=None)
        if not v:
            raise ValueError("Нет совместимого выпуска " + pid)
        file = next((f for f in sorted(v["files"], key=lambda f: not f["primary"])
                     if f["filename"].lower().endswith(".jar")), None)
        if not file or urlparse(file["url"]).hostname != "cdn.modrinth.com":
            raise ValueError("Нет JAR на CDN Modrinth")
        name = file["filename"]
        check_name(name)
        item = dict(id=pid, version=v["id"], name=name, sha512=file["hashes"]["sha512"],
                    url=file["url"], requires=[], excludes=[], channel=v["version_type"])
        chosen[pid] = item
        resolved.append(item)
        for dep in v["dependencies"]:
            if dep["dependency_type"] == "required":
                required = dep.get("project_id")
                if not required and re.fullmatch("[a-zA-Z0-9]+",dep.get("version_id") or ""):
                    required = request(MODRINTH+"version/"+dep["version_id"]).json()["project_id"]
                item["requires"].append(required)
                resolve(required, dep.get("version_id"))
            elif dep["dependency_type"] == "incompatible":
                item["excludes"].append(dep.get("project_id"))

    resolve(project)
    if graphics:
        resolve(SODIUM)
    for m in chosen.values():
        if any(pid in chosen for pid in m["excludes"]):
            raise ValueError("Конфликт модов с " + m["name"])
    return resolved


def install_graphics(game, pack, iris, report, cancelled):
    if pack["loader"] != "Fabric":
        raise ValueError("Для этой установки нужен Fabric")
    report("Подбираем версии на Modrinth")
    items = plan(pack, IRIS if iris else SODIUM, graphics=True)
    if not items:
        raise ValueError("Выбранные моды уже установлены")
    targets = {m["id"] for m in items}
    for path in (game/"mods").glob("*.jar"):
        if not is_zipfile(path):
            continue
        with ZipFile(path) as jar:
            if "fabric.mod.json" not in jar.namelist():
                continue
            info = jar.getinfo("fabric.mod.json")
            if info.file_size > 1024*1024:
                continue
            try:
                mod_id = json.loads(jar.read(info)).get("id")
            except (ValueError, AttributeError):
                continue
            if (mod_id=="sodium" and SODIUM in targets) or (mod_id=="iris" and IRIS in targets):
                raise ValueError("В сборке уже есть "+path.name+". Дубликат не установлен.")

    def check_loader(src, item):
        if item["id"] not in (SODIUM,IRIS):
            return
        with ZipFile(src) as jar:
            meta = json.loads(jar.read("fabric.mod.json"))
        if meta["id"] != ("iris" if item["id"]==IRIS else "sodium"):
            raise ValueError("Неверный мод в файле "+src.name)
        rule = meta.get("depends",{}).get("fabricloader","")
        minimum = re.fullmatch(r">=\s*(\d+\.\d+\.\d+)", str(rule))
        if minimum and tuple(map(int,pack["build"].split("."))) < tuple(map(int,minimum[1].split("."))):
            raise ValueError("Для "+src.name+" нужен Fabric Loader от "+minimum[1])

    install(game, items, report, cancelled, validate=check_loader)
    pack["mods"].extend(items)


def install(game, items, report, cancelled, validate=None):
    folder = safe(game, "mods")
    folder.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=game) as tmp:
        tasks = {safe(Path(tmp), m["name"]): m for m in items}
        if len(tasks) != len(items):
            raise ValueError("Совпадают имена файлов")
        Install(game, report, cancelled).batch("Загрузка модов", tasks)
        moved = []
        try:
            for src in tasks:
                dest = safe(folder, src.name)
                if cancelled():
                    raise InterruptedError("Установка отменена")
                if not is_zipfile(src):
                    raise ValueError("Повреждён файл "+src.name)
                if validate:
                    validate(src, tasks[src])
                if dest.exists():
                    if digest(src,"sha512")==digest(dest,"sha512"):
                        continue
                    raise ValueError("В mods уже есть другой файл "+src.name)
                src.rename(dest)
                moved.append(dest)
        except Exception:
            for dest in moved:
                dest.unlink(missing_ok=True)
            raise


def remove(game, pack, pid):
    if any(pid in m["requires"] for m in pack["mods"]):
        raise ValueError("От этого мода зависят другие моды сборки")
    item = next(m for m in pack["mods"] if m["id"] == pid)
    path = safe(game/"mods", item["name"])
    if path.exists():
        algorithm="sha512" if "sha512" in item else "sha1"
        if digest(path, algorithm) != item[algorithm]:
            raise ValueError("Файл был изменён вручную. Проверьте папку mods.")
        path.unlink()
    pack["mods"].remove(item)


def check_name(name):
    if not re.fullmatch(r'[^.<>:"/\\|?*\x00-\x1f][^<>:"/\\|?*\x00-\x1f]*\.jar',name,re.I):
        raise ValueError("Некорректное имя JAR")


def curse(route, full=False, **params):
    key=os.environ.get("CURSEFORGE_API_KEY")
    if not key:
        raise ValueError("Для поиска нужен CURSEFORGE_API_KEY. Можно скачать JAR на сайте и импортировать его.")
    result=request("https://api.curseforge.com/v1/"+route, params=params,
                   headers={"x-api-key":key},allow_redirects=False).json()
    return result if full else result["data"]


def cf_params(pack):
    return dict(gameVersion=pack["version"],modLoaderType={"Forge":1,"Fabric":4}[pack["loader"]])


def cf_plan(pack, project):
    known={m["id"]:m for m in pack["mods"]}
    items=[]
    def resolve(pid):
        if pid in known:
            return
        if len(items)>=40:
            raise ValueError("Слишком много зависимостей")
        files=curse("mods/"+pid[2:]+"/files", **cf_params(pack))
        matches=[f for f in files if f.get("isAvailable",True) and pack["version"] in f["gameVersions"]
                 and f["fileName"].lower().endswith(".jar")]
        if not matches:
            raise ValueError("Нет совместимого файла CurseForge "+pid)
        f=min(matches,key=lambda x:x["releaseType"])
        sha=next((h["value"].lower() for h in f["hashes"] if h["algo"]==1),None)
        url=f.get("downloadUrl")
        if not url or urlparse(url).hostname not in ("edge.forgecdn.net","mediafilez.forgecdn.net","media.forgecdn.net") or not sha:
            raise ValueError("Автозагрузка недоступна. Скачайте JAR на CurseForge и импортируйте вручную.")
        check_name(f["fileName"])
        def deps(kind):
            return ["cf"+str(int(d["modId"])) for d in f["dependencies"] if d["relationType"]==kind]
        m=dict(id=pid,name=f["fileName"],url=url,sha1=sha,version=str(f["id"]),
               requires=deps(3),excludes=deps(5),channel={1:"release",2:"beta",3:"alpha"}[f["releaseType"]])
        known[pid]=m
        items.append(m)
        for d in m["requires"]:
            resolve(d)
    resolve(project)
    for mod in known.values():
        if any(d in known for d in mod["excludes"]):
            raise ValueError("Конфликт с "+mod["name"])
    return items


def import_jar(game,pack,path,optifine=False):
    check_name(path.name)
    if pack["loader"]=="Vanilla" or not is_zipfile(path):
        raise ValueError("Нужен корректный мод Forge или Fabric в формате JAR")
    with ZipFile(path) as jar:
        names=set(jar.namelist())
        opt=any(n.lower().endswith("optifine/optifinetransformationservice.class") or
                n=="optifine/Installer.class" for n in names)
        if optifine or opt:
            if not opt or pack["loader"]!="Forge" or not path.name.lower().removeprefix("preview_").startswith("optifine_"+pack["version"].lower()+"_"):
                raise ValueError("Выберите оригинальный OptiFine для Forge "+pack["version"])
            if any(m["id"]=="optifine" for m in pack["mods"]):
                raise ValueError("Сначала уберите предыдущий OptiFine")
        elif pack["loader"]=="Fabric" and "fabric.mod.json" not in names:
            raise ValueError("Нет описания Fabric в JAR")
        elif pack["loader"]=="Forge" and not names.intersection({"META-INF/mods.toml","mcmod.info"}):
            raise ValueError("Нет описания Forge в JAR")
    folder=safe(game,"mods")
    folder.mkdir(parents=True,exist_ok=True)
    sha=digest(path,"sha512")
    if any(m.get("sha512")==sha or m["name"].lower()==path.name.lower() for m in pack["mods"]):
        raise ValueError("Мод уже установлен")
    dest=safe(folder,path.name)
    if dest.exists():
        raise ValueError("В mods уже есть такой файл")
    with TemporaryDirectory(dir=game) as tmp:
        import shutil
        staged=Path(tmp)/path.name
        shutil.copyfile(path,staged)
        if digest(staged,"sha512")!=sha:
            raise ValueError("Файл изменился при копировании")
        staged.rename(dest)
    pack["mods"].append(dict(id="optifine" if opt else "jar"+sha[:20],name=path.name,sha512=sha,
                             version="local",requires=[],excludes=[]))

