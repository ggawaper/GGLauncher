"""Persistent transfer journal. Store destinations and provider labels, never signed URLs."""
from pathlib import Path
import time
from engine import read,save


class Transfers:
    def __init__(self,root):
        self.file=root/"downloads.json"
        self.root=root
        self.active=None
        self.warning=""
        try:
            self.history=read(self.file) if self.file.exists() else []
        except (ValueError,OSError):
            self.history=[]

    def begin(self,action,pack,plan):
        folder=self.root/"instances"/pack["id"]
        name=pack["name"]
        source={"installOptiFine":"OptiFine","installGraphics":"Modrinth","installGGPad":"GGLauncher",
                "importJar":"Локальный файл","create":"GGLauncher"}.get(action)
        title={"installOptiFine":"OptiFine","installGraphics":"Sodium / Iris",
               "installGGPad":"GGPad","importJar":"Импорт JAR","create":"GGPad"}.get(action)
        if action=="install":
            source="Mojang"+(" + "+pack["loader"] if pack["loader"]!="Vanilla" else "")
            title=name+" · "+pack["version"]
        elif action=="add" and plan:
            title=plan[0]["name"]
            source="CurseForge" if "sha1" in plan[0] else "Modrinth"
        if not source:
            return
        self.active=dict(title=title,pack=name,instance=pack["id"],kind="pack" if action=="install" else "mod",
                         source=source,path=str(folder if action=="install" else folder/"mods"),
                         time=int(time.time()*1000),status="active")
        if action=="install":
            self.active["cache"]=str(self.root/"versions"/pack["version"])
        self.before=len(pack["mods"])

    def finish(self,pack,error=None):
        entry=self.active
        self.active=None
        if not entry:
            return
        added=pack["mods"][self.before:] if entry["kind"]=="mod" else []
        if not added and entry["source"]=="Локальный файл" and not error:
            return
        status=("cancel" if isinstance(error,InterruptedError) else "error") if error else "done"
        rows=[dict(entry,status=status,title=m["name"],path=str(Path(entry["path"])/m["name"]))
              for m in added] or [dict(entry,status=status)]
        self.history=(rows+self.history)[:500]
        save(self.file,self.history)
