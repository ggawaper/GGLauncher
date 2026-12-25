"""Source-specific browsing, independent from the install queue."""
import json
import re
from functools import lru_cache
from urllib.parse import urlparse
from engine import request, MODRINTH
from mods import curse, cf_params

PAGE=12
CATEGORIES={"optimization":"Оптимизация","adventure":"Приключения","decoration":"Декор",
            "equipment":"Экипировка","food":"Еда","game-mechanics":"Механики","library":"Библиотеки",
            "magic":"Магия","management":"Управление","minigame":"Мини-игры","mobs":"Мобы",
            "social":"Общение","storage":"Хранение","technology":"Технологии","transportation":"Транспорт",
            "utility":"Инструменты","worldgen":"Генерация мира"}
SORT={"relevance":1,"downloads":6,"updated":3,"newest":11}


@lru_cache(maxsize=1)
def cf_categories():
    return {str(c["id"]):c["name"] for c in curse("categories",gameId=432,classId=6)}


def logo(url):
    if url and urlparse(url).scheme=="https" and urlparse(url).netloc in {
        "cdn.modrinth.com","media.forgecdn.net","mediafilez.forgecdn.net","edge.forgecdn.net"}:
        return url
    return ""


def browse(pack,args):
    query=str(args.get("query",""))[:100]
    offset=max(0,int(args.get("page",0)))*PAGE
    sort=args.get("order","relevance")
    category=args.get("category","")
    if sort not in SORT or pack["loader"] not in ("Fabric","Forge"):
        raise ValueError("Проверьте параметры поиска")
    if args.get("source")=="CurseForge":
        categories=cf_categories()
        params=dict(gameId=432,classId=6,searchFilter=query,index=offset,pageSize=PAGE,
                    sortField=SORT[sort],sortOrder="desc",**cf_params(pack))
        if category in categories:
            params["categoryId"]=int(category)
        result=curse("mods/search",full=True,**params)
        hits=[dict(id="cf"+str(int(r["id"])),title=r["name"],author=", ".join(a["name"] for a in r["authors"]),
                   summary=r["summary"],downloads=r["downloadCount"],updated=r["dateModified"][:10],
                   tags=[c["name"] for c in r["categories"]],image=logo((r.get("logo") or {}).get("thumbnailUrl")))
              for r in result["data"]]
        total=min(996,result["pagination"]["totalCount"])
    else:
        categories=CATEGORIES
        facets=[["project_type:mod"],["categories:"+pack["loader"].lower()],
                ["versions:"+pack["version"]],["client_side!=unsupported"]]
        if category in categories:
            facets.append(["categories:"+category])
        result=request(MODRINTH+"search",params=dict(facets=json.dumps(facets),query=query,
                       index=sort,limit=PAGE,offset=offset)).json()
        hits=[dict(id=r["project_id"],title=r["title"],author=r["author"],summary=r["description"],
                   downloads=r["downloads"],updated=r["date_modified"][:10],image=logo(r.get("icon_url")),
                   tags=[categories[c] for c in r["categories"] if c in categories])
              for r in result["hits"] if re.fullmatch("[a-zA-Z0-9]+",r["project_id"])]
        total=result["total_hits"]
    return dict(items=hits,total=total,categories=categories,size=PAGE)


def releases(pack,pid):
    if not re.fullmatch("[a-zA-Z0-9]+",pid):
        raise ValueError("Неизвестный проект")
    if re.fullmatch("cf[0-9]+",pid):
        rows=curse("mods/"+pid[2:]+"/files",**cf_params(pack))
        return [dict(name=r["displayName"],date=r["fileDate"][:10],channel={1:"release",2:"beta",3:"alpha"}[r["releaseType"]])
                for r in rows if r.get("isAvailable",True)][:6]
    rows=request(MODRINTH+"project/"+pid+"/version",params={"loaders":json.dumps([pack["loader"].lower()]),
                 "game_versions":json.dumps([pack["version"]])}).json()
    return [dict(name=r["name"],date=r["date_published"][:10],channel=r["version_type"]) for r in rows[:6]]
