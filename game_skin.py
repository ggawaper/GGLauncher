"""Per-instance default texture override for the launcher's local player."""
import io
import json
import re
import struct
import uuid
from zipfile import ZipFile, ZIP_DEFLATED
from PIL import Image
from engine import safe,save

FILE="GGLauncher-local-skin.zip"
NAMES="alex ari efe kai makena noor steve sunny zuri".split()


def arm_texture(png, slim):
    # Resource packs can change textures but not the player's UUID-based geometry.
    a,b=(4,3) if slim else (3,4)
    img=Image.open(io.BytesIO(png)).convert("RGBA")
    for x,y in ((40,16),(40,32),(32,48),(48,48)):
        src=img.crop((x,y,x+16,y+16))
        img.paste((0,0,0,0),(x,y,x+16,y+16))
        for u,v,w,h,dest in ((4,0,a,4,4),(4+a,0,a,4,4+b),(0,4,4,12,0),
                            (4,4,a,12,4),(4+a,4,4,12,4+b),(8+a,4,a,12,8+b)):
            part=src.crop((u,v,u+w,v+h))
            if not v or u in (4,8+a):
                part=part.resize((b,h),Image.Resampling.NEAREST)
            img.paste(part,(x+dest,y+v))
    buf=io.BytesIO()
    img.save(buf,"PNG")
    return buf.getvalue()


def texture_path(jar,player):
    a,b,c,d=struct.unpack(">iiii",uuid.UUID(player).bytes)
    code=a^b^c^d
    base="assets/minecraft/textures/entity/"
    if base+"player/wide/steve.png" in jar.NameToInfo:
        index=code%18
        model="slim" if index<9 else "wide"
        return base+"player/"+model+"/"+NAMES[index%9]+".png"
    if code%2 and base+"alex.png" in jar.NameToInfo:
        return base+"alex.png"
    return base+"steve.png"


def apply(root,game,version,player,png,model="classic"):
    options=safe(game,"options.txt")
    target=safe(game,"resourcepacks/"+FILE)
    if not png and not target.exists():
        return
    original=options.read_bytes() if options.exists() else b""
    text=original.decode("utf-8")
    lines=text.splitlines(keepends=True)
    legacy=re.fullmatch(r"1\.(?:[6-9]|1[012])(?:\.\d+)?",version)
    entry=FILE if legacy else "file/"+FILE
    if png:
        client=safe(root,"versions/"+version+"/"+version+".jar")
        if not client.exists():
            return
        with ZipFile(client) as jar:
            path=texture_path(jar,player)
            if path not in jar.NameToInfo:
                return
            data=json.loads(jar.read("version.json")) if "version.json" in jar.NameToInfo else {}
        formats=data.get("pack_version",{})
        major=formats.get("resource_major",formats.get("resource",3))
        if not formats:
            major=next((v for pattern,v in (("1.[6-8]",1),("1.(9|10)",2),("1.13",4))
                        if re.fullmatch(pattern.replace(".",r"\.")+r"(\.\d+)?",version)),3)
        info=dict(pack_format=major,description="GGLauncher · Local skin")
        if major>=65:
            current=[major,formats.get("resource_minor",0)]
            info.update(min_format=current,max_format=current)
        if not original and data.get("world_version"):
            lines.append("version:"+str(data["world_version"])+"\n")
        slim="/slim/" in path or path.endswith("/entity/alex.png")
        if slim!=(model=="slim"):
            png=arm_texture(png,slim)
        if major==1 and not version.startswith("1.8"):
            img=Image.open(io.BytesIO(png))
            buf=io.BytesIO()
            img.crop((0,0,64,32)).save(buf,"PNG")
            png=buf.getvalue()
        archive=io.BytesIO()
        with ZipFile(archive,"w",ZIP_DEFLATED) as z:
            z.writestr("pack.mcmeta",json.dumps({"pack":info}))
            z.writestr(path,png)
        save(target,archive.getvalue())
    found=False
    for i,line in enumerate(lines):
        key,_,value=line.partition(":")
        if key not in ("resourcePacks","incompatibleResourcePacks"):
            continue
        try:
            items=json.loads(value)
            if not isinstance(items,list):
                raise ValueError()
        except ValueError:
            raise ValueError("Не удалось прочитать список ресурспаков в options.txt. Файл оставлен без изменений.")
        result=[item for item in items if item not in (FILE,"file/"+FILE)]
        if key=="resourcePacks":
            found=True
            if png:
                result.append(entry)
        if result!=items:
            lines[i]=key+":"+json.dumps(result,ensure_ascii=False,separators=(",",":"))+line[len(line.rstrip("\r\n")):]
    if png and not found:
        if lines and not lines[-1].endswith("\n"):
            lines.append("\n")
        lines.append("resourcePacks:"+json.dumps([entry])+"\n")
    output="".join(lines).encode()
    if output!=original:
        save(options,output)
