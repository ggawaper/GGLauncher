from pathlib import Path
import traceback
import mods
import sys
from engine import read, save, loaders, Install, launch_args, runtime

root = Path(".test-data").resolve()
data = read(root/"test.json")
p = data["pack"]
java = runtime.get_executable_path(p["component"], root)
for kind in sys.argv[1:] or ["Fabric", "Forge"]:
    try:
        p.update(loader=kind, build=loaders(p["version"],kind)[0],mods=[])
        print(kind,p["build"],flush=True)
        p["installed"]=Install(root,lambda x,n,total: print(x,n,total,flush=True) if n==0 else None).loader(p,java)
        save(root/(kind+".json"),data)
        args=launch_args(root,root/"instances"/kind,p,data["settings"])
        print("Missing", [x for x in args[args.index("-cp")+1].split(";") if not Path(x).exists()])
        if kind=="Fabric":
            results=mods.search(p,"Sodium")
            print("Modrinth",results[:2])
            print([m["name"] for m in mods.plan(p,results[0]["id"])])
    except Exception:
        traceback.print_exc()
