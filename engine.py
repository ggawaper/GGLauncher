"""Download verified Minecraft files into a shared cache, run in isolated instances."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlparse, quote
from xml.etree import ElementTree
from zipfile import ZipFile
import hashlib
import json
import os
import re
import shutil
import threading
import time
import uuid

import requests
from minecraft_launcher_lib import command, runtime, natives
from minecraft_launcher_lib._helper import get_library_path, parse_rule_list
from minecraft_launcher_lib.mod_loader._forge import Forge

VERSION = "0.4.12"
MOJANG = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
FABRIC = "https://meta.fabricmc.net/v2/versions/loader/"
FORGE = "https://maven.minecraftforge.net/net/minecraftforge/forge/"
MODRINTH = "https://api.modrinth.com/v2/"
HOSTS = {
    "optifine.net",
    "api.curseforge.com", "edge.forgecdn.net", "mediafilez.forgecdn.net", "media.forgecdn.net",
    "piston-meta.mojang.com", "launchermeta.mojang.com", "piston-data.mojang.com",
    "launcher.mojang.com", "resources.download.minecraft.net", "libraries.minecraft.net",
    "meta.fabricmc.net", "maven.fabricmc.net", "maven.minecraftforge.net",
    "repo.maven.apache.org", "repo1.maven.org", "api.modrinth.com", "cdn.modrinth.com",
}
_local = threading.local()


def safe(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or path == root.resolve():
        raise ValueError("Недопустимый путь файла")
    return path


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        temp.write_bytes(data if isinstance(data, bytes) else
                         json.dumps(data, ensure_ascii=False, indent=2).encode())
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def read(path):
    return json.loads(path.read_bytes())


def request(url, **kw):
    if not hasattr(_local, "session"):
        _local.session = requests.Session()
        _local.session.headers["User-Agent"] = "GGLauncher/" + VERSION + " (Minecraft Java desktop)"
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in HOSTS:
        raise ValueError("Неизвестный источник файлов")
    # File downloads retry the entire transfer in Install.download.
    for attempt in range(3):
        try:
            r = _local.session.get(url, timeout=(12, 45), **kw)
            break
        except (requests.Timeout, requests.ConnectionError):
            if kw.get("stream") or attempt == 2:
                raise
            time.sleep(attempt+1)
    r.raise_for_status()
    if r.status_code != 200:
        raise ValueError("Получен неполный ответ от " + parsed.hostname)
    return r


def catalog(root, refresh=False):
    path = root / "catalog.json"
    if not path.exists() or refresh:
        data = request(MOJANG).json()
        rows = {v["id"]: v for v in data["versions"] if "/" not in v["id"] and "\\" not in v["id"]}
        if not rows:
            raise ValueError("Каталог пуст")
        save(path, rows)
    return read(path)


def loaders(version, kind):
    if kind == "Vanilla":
        return []
    if kind == "Fabric":
        items = request(FABRIC + quote(version, safe="")).json()
        return [v["loader"]["version"] for v in items if v["loader"]["stable"]]
    if kind == "Forge":
        xml = ElementTree.fromstring(request(FORGE + "maven-metadata.xml").content)
        values = [e.text[len(version)+1:] for e in xml.findall(".//version")
                  if e.text and e.text.startswith(version+"-")]
        return sorted(values, key=lambda x: list(map(int, re.findall(r"\d+", x))), reverse=True)
    raise ValueError("Неизвестный загрузчик")


def digest(path, algorithm="sha1"):
    with path.open("rb") as f:
        return hashlib.file_digest(f, algorithm).hexdigest()


class Install:
    def __init__(self, root, report=lambda *args: None, cancelled=lambda: False):
        self.root, self.report, self.cancelled = root, report, cancelled

    def check(self):
        if self.cancelled():
            raise InterruptedError("Загрузка отменена")

    def download(self, path, item, progress_label=None):
        self.check()
        algo = "sha512" if "sha512" in item else "sha1"
        expected = item[algo].lower()
        if path.is_file() and digest(path, algo) == expected:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".part")
        for attempt in range(3):
            try:
                with request(item["url"], stream=True) as response, tmp.open("wb") as stream:
                    for part in response.iter_content(256 * 1024):
                        self.check()
                        stream.write(part)
                        if progress_label:
                            total=int(response.headers.get("Content-Length") or 0)
                            self.report(progress_label+" · "+path.name,stream.tell(),total)
                if digest(tmp, algo) != expected:
                    raise ValueError("Контрольная сумма не совпала у " + path.name)
                tmp.replace(path)
                return
            except (requests.RequestException, ValueError):
                if attempt == 2:
                    raise
                time.sleep(0.5 * (attempt+1))
            finally:
                tmp.unlink(missing_ok=True)

    def batch(self, label, tasks):
        self.report(label, 0, len(tasks))
        if len(tasks)==1:
            path,meta=next(iter(tasks.items()))
            self.download(path,meta,label)
            self.report(label,1,1)
            return
        pool = ThreadPoolExecutor(max_workers=12)
        try:
            jobs = [pool.submit(self.download, dest, meta) for dest, meta in tasks.items()]
            for n, job in enumerate(as_completed(jobs), 1):
                job.result()
                self.report(label, n, len(tasks))
        finally:
            pool.shutdown(wait=True, cancel_futures=True)

    def java(self, component):
        self.report("Подбор Java", 0, 0)
        platform = runtime._get_jvm_platform_string()
        available = request(runtime._JVM_MANIFEST_URL).json().get(platform, {}).get(component)
        if not available:
            raise ValueError("Java недоступна на этой платформе. Укажите путь в настройках.")
        folder = safe(self.root, f"runtime/{component}/{platform}/{component}")
        manifest = folder.parent / "manifest.json"
        self.download(manifest, available[0]["manifest"])
        files = read(manifest)["files"]
        tasks, links, programs = {}, [], []
        for rel, item in files.items():
            dest = safe(folder, rel)
            if item["type"] == "file":
                tasks[dest] = item["downloads"]["raw"]
                if item.get("executable"):
                    programs.append(dest)
            elif item["type"] == "directory":
                dest.mkdir(parents=True, exist_ok=True)
            elif item["type"] == "link":
                safe(folder, dest.parent / item["target"])
                links.append((folder / rel, item["target"]))
        self.batch("Установка Java", tasks)
        if os.name != "nt":
            for dest in programs:
                dest.chmod(0o755)
            for dest, target in links:
                if not dest.is_symlink() and not dest.exists():
                    dest.symlink_to(target)
        executable = runtime.get_executable_path(component, self.root)
        if not executable:
            raise ValueError("Не найден исполняемый файл Java")
        return executable

    def libraries(self, data, native_path):
        tasks, extract = {}, []
        libs = self.root / "libraries"
        for lib in data["libraries"]:
            if not parse_rule_list(lib.get("rules", []), {}):
                continue
            downloads = lib.get("downloads", {})
            artifact = downloads.get("artifact")
            if artifact and artifact.get("url"):
                tasks[safe(libs, artifact["path"])] = artifact
            elif "downloads" not in lib:
                dest = safe(libs, Path(get_library_path(lib["name"], self.root)))
                base = lib.get("url", "https://libraries.minecraft.net/").rstrip("/")
                url = base + "/" + dest.relative_to(libs).as_posix()
                checksum = lib.get("sha1") or request(url+".sha1").text.strip().split()[0]
                tasks[dest] = {"url": url, "sha1": checksum}
            native = natives.get_natives(lib) if "natives" in lib else ""
            if native:
                item = downloads["classifiers"][native]
                dest = safe(libs, item["path"])
                tasks[dest] = item
                extract.append((dest, lib.get("extract", {}).get("exclude", [])))
        self.batch("Библиотеки", tasks)
        for dest, excludes in extract:
            with ZipFile(dest) as z:
                for file in z.namelist():
                    if not file.endswith("/") and not any(file.startswith(x) for x in excludes):
                        save(safe(native_path, file), z.read(file))

    def assets(self, data, game):
        if "assetIndex" not in data:
            return
        assets = self.root / "assets"
        meta = data["assetIndex"]
        index = safe(assets, "indexes/" + meta["id"] + ".json")
        self.download(index, meta)
        info = read(index)
        tasks = {}
        for item in info["objects"].values():
            key = item["hash"]
            rel = key[:2]+"/"+key
            tasks[assets/"objects"/rel] = {
                "url": "https://resources.download.minecraft.net/" + rel, "sha1": key}
        self.batch("Ресурсы игры", tasks)
        for flag, target in [("virtual", assets/"virtual"/meta["id"]), ("map_to_resources", game/"resources")]:
            if info.get(flag):
                for name, item in info["objects"].items():
                    key = item["hash"]
                    dest = safe(target, name)
                    if not dest.exists():
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(assets/"objects"/key[:2]/key, dest)

    def install(self, pack, game, custom_java=""):
        self.report("Каталог Mojang", 0, 0)
        if custom_java and not Path(custom_java).is_file():
            raise ValueError("Указанный файл Java недоступен. Проверьте настройки.")
        ver = pack["version"]
        entry = catalog(self.root)[ver]
        base = safe(self.root, "versions/"+ver)
        manifest = base/(ver+".json")
        self.download(manifest, entry)
        data = read(manifest)
        client = data.get("downloads", {}).get("client")
        if not client:
            raise ValueError("Клиент этой версии недоступен")
        component = data.get("javaVersion", {}).get("component", "jre-legacy")
        java = custom_java or self.java(component)
        files = {base/(ver+".jar"): client}
        if data.get("logging"):
            log = data["logging"]["client"]["file"]
            files[safe(self.root/"assets"/"log_configs", log["id"])] = log
        self.batch("Клиент Minecraft", files)
        (base/"natives").mkdir(exist_ok=True)
        self.libraries(data, base/"natives")
        self.assets(data, game)
        self.check()
        if pack["loader"] == "Vanilla":
            return ver, component
        return self.loader(pack, java), component

    def loader(self, pack, java):
        ver, kind, lv = pack["version"], pack["loader"], pack["build"]
        self.report("Установка " + kind, 0, 0)
        if kind == "Fabric":
            profile = request(FABRIC + f"{quote(ver)}/{quote(lv)}/profile/json").json()
            name = f"fabric-loader-{lv}-{ver}"
            self.libraries(profile, self.root/"versions"/ver/"natives")
        else:
            forge = Forge()
            name = forge.get_installed_version(ver, lv)
            url = forge.get_installer_url(ver, lv)
            installer = safe(self.root, "installers/"+name+".jar")
            self.download(installer, {"url": url, "sha1": request(url+".sha1").text.strip().split()[0]})
            with TemporaryDirectory() as temp, ZipFile(installer) as z:
                setup = json.loads(z.read("install_profile.json"))
                if "version.json" in z.namelist():
                    profile = json.loads(z.read("version.json"))
                elif (ver, lv) == ("1.12.2", "14.23.5.2847"):
                    profile = self.legacy_forge(z, setup, ver, lv)
                    setup = {"libraries": []}
                else:
                    raise ValueError("Неподдерживаемый формат установщика Forge")
                for rel in z.namelist():
                    if rel.startswith("maven/") and rel.endswith(".jar"):
                        save(safe(self.root/"libraries", rel[6:]), z.read(rel))
                patch = Path(temp)/"client.lzma"
                if "data/client.lzma" in z.namelist():
                    save(patch, z.read("data/client.lzma"))
                self.libraries(setup, self.root/"versions"/ver/"natives")
                self.libraries(profile, self.root/"versions"/ver/"natives")
                if setup.get("processors"):
                    self.report("Настройка Forge", 0, 0)
                    forge._forge_processors(setup, str(self.root), temp, str(patch), str(installer),
                                            {"setStatus": lambda _: self.check()}, java)
        profile.update(id=name, jar=ver, inheritsFrom=ver)
        save(safe(self.root, f"versions/{name}/{name}.json"), profile)
        return name

    def legacy_forge(self, archive, setup, version, build):
        # Older installers embed the universal JAR instead of running processors.
        coordinate = f"net.minecraftforge:forge:{version}-{build}"
        profile = setup["versionInfo"]
        if setup["install"]["path"] != coordinate or profile["inheritsFrom"] != version:
            raise ValueError("Версия установщика Forge не совпадает с выбранной")
        dest = safe(self.root/"libraries", Path(get_library_path(coordinate, self.root)))
        save(dest, archive.read(f"forge-{version}-{build}-universal.jar"))
        profile["libraries"] = [lib for lib in profile["libraries"] if lib.get("clientreq", True)]
        for lib in profile["libraries"]:
            if lib["name"].startswith("org.scala-lang:") and lib.get("checksums"):
                lib["sha1"] = lib["checksums"][0]
            if lib["name"] == coordinate:
                lib["downloads"] = {"artifact": {"url": "", "path": dest.relative_to(
                    self.root/"libraries").as_posix(), "sha1": digest(dest)}}
        return profile


def launch_args(root, game, pack, settings, account=None):
    java = settings["java"] or runtime.get_executable_path(pack["component"], root)
    if not java or not Path(java).is_file():
        raise ValueError("Java не найдена. Восстановите сборку или укажите Java в настройках.")
    username = account["name"] if account else settings["nick"]
    options = dict(username=username, uuid=account["id"] if account else settings["uuid"],
                   token=account["access_token"] if account else "0",
                   executablePath=java, launcherName="GGLauncher", launcherVersion=VERSION,
                   gameDirectory=str(game), enableLoggingConfig=True,
                   nativesDirectory=str(root/"versions"/pack["version"]/"natives"),
                   jvmArguments=[f"-Xmx{settings['ram']}G", "-Dlog4j2.formatMsgNoLookups=true"])
    args = command.get_minecraft_command(pack["installed"], root, options)
    # Forge's module loader must ignore the inherited vanilla client on the classpath.
    # Our launcher uses <version>.jar instead of a copy named after the Forge profile.
    if "-forge-" in pack["installed"]:
        vanilla = pack["version"] + ".jar"
        for index, arg in enumerate(args):
            if arg.startswith("-DignoreList=") and vanilla not in arg.split("=", 1)[1].split(","):
                args[index] = arg + "," + vanilla
    return [v.replace("${clientid}", settings.get("client", "") or "0").replace("${auth_xuid}", "0")
            for v in args]
