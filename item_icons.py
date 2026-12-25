"""Build the launcher's item palette from the player's Minecraft Java resources."""
import base64
import io
import json
import re
from functools import lru_cache
from zipfile import ZipFile, BadZipFile

from PIL import Image, ImageChops
from engine import Install, catalog, read, safe


def resources(root, download, stop):
    # Modern clients have a dedicated inventory definition per item.
    def number(path):
        return tuple(map(int, path.stem.split(".")))
    jars = (p for p in (root/"versions").glob("*/*.jar") if re.fullmatch(r"\d+(?:\.\d+)+",p.stem))
    for path in sorted(jars, key=number, reverse=True):
        if not path.with_suffix(".json").exists():
            continue
        try:
            with ZipFile(path) as z:
                if "assets/minecraft/items/diamond.json" in z.NameToInfo:
                    return path, read(path.with_suffix(".json"))
        except (BadZipFile, ValueError):
            continue
    if not download:
        return None, None
    entries = catalog(root)
    ver = next(k for k,v in entries.items() if v["type"]=="release" and re.fullmatch(r"\d+(?:\.\d+)+",k))
    base = safe(root, "versions/"+ver)
    client = base/(ver+".jar")
    inst = Install(root, cancelled=stop)
    inst.download(client.with_suffix(".json"), entries[ver])
    data = read(client.with_suffix(".json"))
    inst.download(client,data["downloads"]["client"])
    return client,data


def russian(root, data, download, stop):
    meta = data.get("assetIndex")
    if not meta:
        return {}
    inst = Install(root, cancelled=stop)
    index = safe(root/"assets", "indexes/"+meta["id"]+".json")
    if not index.exists():
        if not download:
            return {}
        inst.download(index, meta)
    key = read(index)["objects"]["minecraft/lang/ru_ru.json"]["hash"]
    if not re.fullmatch("[a-f0-9]{40}",key):
        return {}
    rel = key[:2]+"/"+key
    path = root/"assets"/"objects"/rel
    if not path.exists():
        if not download:
            return {}
        inst.download(path,dict(url="https://resources.download.minecraft.net/"+rel,sha1=key))
    return read(path)


def model_ref(node):
    if isinstance(node,str):
        return node.removeprefix("minecraft:")
    if isinstance(node,list):
        return next((r for n in node if (r:=model_ref(n))),None)
    if isinstance(node,dict):
        for k in ("on_false","fallback","base","model","models","entries","cases","on_true"):
            if k in node and (r:=model_ref(node[k])):
                return r


def project(top, left, right, height=16):
    # Isometric inventory preview. Map output pixels back to each 16x16 face.
    canvas = Image.new("RGBA",(64,64))
    y = (16-height)//2
    for tex, matrix, shade in (
        (left,(.5,0,0,-.25,.5,-8-y*.5),200),
        (right,(.5,0,-16,.25,.5,-24-y*.5),158),
        (top,(.25,.5,-8-y*.5,-.25,.5,8-y*.5),255)):
        if shade<255:
            tex=ImageChops.multiply(tex,Image.new("RGBA",tex.size,(shade,shade,shade,255)))
            tex=tex.crop((0,0,16,height))
        canvas.alpha_composite(tex.transform(canvas.size,Image.Transform.AFFINE,matrix))
    return canvas


def palette(z, ru, stop=lambda:False):
    base="assets/minecraft/"
    en=json.loads(z.read(base+"lang/en_us.json"))
    @lru_cache(None)
    def texture(key):
        path=base+"textures/"+key.removeprefix("minecraft:")+".png"
        if path not in z.NameToInfo:
            return None
        with Image.open(io.BytesIO(z.read(path))) as im:
            side=min(im.size)
            return im.crop((0,0,side,side)).convert("RGBA").resize((16,16),Image.Resampling.NEAREST)

    @lru_cache(None)
    def model(key):
        path=base+"models/"+key+".json"
        return json.loads(z.read(path)) if path in z.NameToInfo else {}

    def preview(name, ref):
        tex={}
        for _ in range(12):
            if not ref:
                break
            obj=model(ref)
            tex={**obj.get("textures",{}),**tex}
            ref=obj.get("parent","").removeprefix("minecraft:")

        def face(*keys):
            for key in keys:
                value=tex.get(key,"")
                for _ in range(8):
                    if isinstance(value,dict): value=value.get("sprite","")
                    if not value.startswith("#"):
                        break
                    value=tex.get(value[1:],"")
                if value and (im:=texture(value)):
                    return im

        sprite=face("layer0") or texture("item/"+name)
        if sprite:
            sprite=sprite.copy()
            for layer in ("layer1","layer2"):
                if overlay:=face(layer):
                    sprite.alpha_composite(overlay)
            return sprite
        if name.endswith("_banner"):
            cloth=texture("block/"+name[:-7]+"_wool")
            im=Image.new("RGBA",(16,16))
            im.paste(cloth.resize((10,13)),(3,1))
            im.paste((119,85,54,255),(7,14,9,16))
            return im
        key=name.removeprefix("waxed_")
        head={"player_head":"player/wide/steve","creeper_head":"creeper/creeper","zombie_head":"zombie/zombie",
              "piglin_head":"piglin/piglin","skeleton_skull":"skeleton/skeleton",
              "wither_skeleton_skull":"skeleton/wither_skeleton"}.get(name)
        if head and base+"textures/entity/"+head+".png" in z.NameToInfo:
            sheet=Image.open(io.BytesIO(z.read(base+"textures/entity/"+head+".png"))).convert("RGBA")
            def part(x,y):
                return sheet.crop((x,y,x+8,y+8)).resize((16,16),Image.Resampling.NEAREST)
            return project(part(8,0),part(8,8),part(16,8))
        if key=="chest" or key.endswith("_chest"):
            kind={"chest":"normal","trapped_chest":"trapped","ender_chest":"ender","copper_chest":"copper"}.get(key,"copper_"+key.split("_")[0])
            file=base+"textures/entity/chest/"+kind+".png"
            if file in z.NameToInfo:
                sheet=Image.open(io.BytesIO(z.read(file))).convert("RGBA")
                front=Image.new("RGBA",(14,14))
                front.paste(sheet.crop((14,14,28,19)),(0,0))
                front.paste(sheet.crop((14,33,28,42)),(0,5))
                front.paste((199,199,199,255),(6,3,8,7))
                return project(sheet.crop((14,0,28,14)).resize((16,16)),front.resize((16,16)),front.resize((16,16)))
        if name.endswith("_bed") and name!="straw_bed":
            cloth=texture("block/"+name[:-4]+"_wool").copy()
            cloth.paste((245,245,245,255),(0,0,16,5))
            return project(cloth,cloth,cloth,8)
        default=texture("block/"+key) or face("all","side","front","particle","texture","top","end","cross","wall","bottom",*tex)
        if not default:
            return None
        if face("cross","plant"):
            return default
        top=face("up","top","end") or default
        side=face("side","east","all") or default
        front=face("front","north") or side
        if name=="grass_block" or name.endswith("_leaves"):
            top=ImageChops.multiply(top,Image.new("RGBA",top.size,(128,194,81,255)))
            if name.endswith("_leaves"):
                side=front=top
        height=8 if name.endswith("_slab") else 2 if name.endswith(("_carpet","_pressure_plate")) else 16
        return project(top,front,side,height)

    rows={}
    for path in z.namelist():
        match=re.fullmatch(base+r"items/([a-z0-9_]+)\.json",path)
        if not match or match[1]=="air":
            continue
        if stop():
            raise InterruptedError("Загрузка отменена")
        name=match[1]
        key="item.minecraft."+name
        if key not in en:
            key="block.minecraft."+name
        english=en.get(key,name.replace("_"," "))
        im=preview(name,model_ref(json.loads(z.read(path))))
        if im is None or not im.getbbox():
            continue
        out=io.BytesIO()
        im.save(out,"PNG",compress_level=2)
        rows[name]=dict(id=name,title=ru.get(key,english),en=english,
                        png=base64.b64encode(out.getvalue()).decode("ascii"))
    texture.cache_clear()
    model.cache_clear()
    return rows


