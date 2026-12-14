#!/usr/bin/env python3
"""Draw matched regional map tiles from fixed Natural Earth geographical outlines."""
from argparse import ArgumentParser
from collections import Counter
from colorsys import rgb_to_hsv
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from math import radians, sin, cos, atan2, sqrt, hypot, fabs
from pathlib import Path, PurePosixPath
from urllib.parse import quote
from zoneinfo import ZoneInfo
import json
from PIL import Image, ImageDraw, ImageChops
from build_regional_variants import AREA, ASSET, BASE, MANIFEST, flag_palette, white_contrast, rgb_hex, fixed, git, load, write
from check_artwork_changes import EVIDENCE, image_path, slug

PIN="f1890d9f152c896d250a77557a5751a93d494776"
SOURCE=f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{PIN}/geojson/"
LAYERS={
 "0_countries":"239eec57ac17f100a11e2536cffc56752c318b50ae765b0918ff7aab4ce8f255",
 "0_map_units":"57da82be755f4afccd8f3b14251bb2752f5df1395f47d2d86f817470c4a48862",
 "0_map_subunits":"76896018b9265072d8063e118e46df765be0ceb54a803b1a2571ebe25b36a071",
 "1_states_provinces":"22d0e3ad85eb3e27f17cabf8ba2d50e554fbc27a87796ff891d958185da62fb5"}
SUB={"GB-ENG":"ENG","GB-NIR":"NIR","GB-WLS":"WLS","GB-SCT":"SCT","SH-AC":"BAC","SH-HL":"SHS","SH-TA":"SHT",
     "IC":"ESC","DG":"IOD","CP":"CLP"}
ESP={"ES-CT":"Cataluña","ES-GA":"Galicia","ES-PV":"País Vasco"}
NO_GEOMETRY={"ARAB","ASEAN","CEFTA","EAC","EU","PC","UN"}
W=288; S=4
RES=Image.Resampling.LANCZOS
EVIDENCE_MAP=f"{AREA}/Map-Coverage.json"

def path(layer): return f"ne_10m_admin_{layer}.geojson"

def layers(folder):
    out={}
    for k,digest in LAYERS.items():
        raw=(Path(folder)/path(k)).read_bytes()
        if sha256(raw).hexdigest()!=digest:raise ValueError(f"source bytes changed for {k}")
        out[k]=json.loads(raw)["features"]
    return out

def components(f):
    g=f["geometry"]
    if g["type"]=="Polygon":return [g["coordinates"]]
    if g["type"]=="MultiPolygon":return g["coordinates"]
    raise ValueError("Unexpected outline geometry")

def choose(ds,code):
    if code in SUB:
        k="0_map_subunits"
        return k,[f for f in ds[k] if f["properties"]["SU_A3"]==SUB[code]]
    if code in ESP:
        k="1_states_provinces"
        return k,[f for f in ds[k] if f["properties"].get("admin")=="Spain" and f["properties"].get("region")==ESP[code]]
    if code=="US":
        k="0_map_subunits"; member={"USB","USK","USH"}
        return k,[f for f in ds[k] if f["properties"]["SU_A3"] in member]
    for k in ("0_countries","0_map_units","0_map_subunits"):
        hits=[f for f in ds[k] if f["properties"].get("ISO_A2")==code or f["properties"].get("ISO_A2_EH")==code]
        if code in {"FR","BR","KZ"}:
            exact={"FR":"France","BR":"Brazil","KZ":"Kazakhstan"}[code]
            hits=[f for f in hits if f["properties"]["NAME"]==exact]
        if hits:return k,hits
    return "",[]

def area(ring):
    return abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(ring,ring[1:])))/2

def bounds(ring):
    return min(p[0] for p in ring),min(p[1] for p in ring),max(p[0] for p in ring),max(p[1] for p in ring)

def origin(poly):
    pts=poly[0]
    lon=atan2(sum(sin(radians(p[0])) for p in pts),sum(cos(radians(p[0])) for p in pts))
    lat=sum(radians(p[1]) for p in pts)/len(pts)
    return lon,lat

def orient(polys,key):
    def rank(poly):
        cx,cy=origin(poly)
        r=[(((radians(x)-cx+3.14159265359)%(2*3.14159265359))-3.14159265359,radians(y)) for x,y in poly[0]]
        return area(r)*max(.04,cos(cy))
    bx,by=origin(max(polys,key=rank))
    if key=="AQ": bx,by=0,radians(-90)
    elif key=="RU":bx,by=radians(98),radians(60)
    elif key in {"US","USB"}:bx,by=radians(-97),radians(38)
    elif key=="USK":bx,by=radians(-152),radians(63)
    elif key=="USH":bx,by=radians(-157),radians(21)
    elif key in {"KI","TV","FM","MH","UM","SH","NZ"}:
        # Weight island centers by area, not boundary vertex count.
        points=[(rank(p),origin(p)) for p in polys]; total=sum(r for r,xy in points)
        if total>0:
            bx=atan2(sum(w*sin(lon) for w,(lon,lat) in points),sum(w*cos(lon) for w,(lon,lat) in points))
            by=sum(w*lat for w,(lon,lat) in points)/total
    sb,cb=sin(by),cos(by)
    def f(pt):
        x,y=map(radians,pt[:2]);dl=x-bx; sl,cl=sin(y),cos(y); sdl,cdl=sin(dl),cos(dl)
        k=sqrt(2/max(.000001,1+sb*sl+cb*cl*cdl))
        return k*cl*sdl,-k*(cb*sl-sb*cl*cdl)
    result=[[list(map(f,ring)) for ring in p] for p in polys]
    return [p for p in result if area(p[0])>0]

def render_mask(polys,key,extents,filter_remote=True):
    world=orient(polys,key)
    if not world: return None
    major=max(world,key=lambda x:area(x[0]))
    l,t,r,b=bounds(major[0]); span=max(r-l,b-t)
    kept=[]
    for p in world:
        # Do not let a distant ocean outlier reduce an entire irregular
        # archipelago to a few pixels. Preserve meaningful nearby islands.
        a,c,z,d=bounds(p[0])
        if area(p[0])<area(major[0])*.00035:continue
        if filter_remote and max(l-z,a-r,t-d,c-b)>max(span*1.7, radians(6.5)):
            continue
        kept.append(p)
    lo,hi,ri,bo=bounds([q for p in kept for q in p[0]])
    if not (ri>lo and bo>hi):return None
    X,Y,U,V=extents
    sw,sh=(ri-lo),(bo-hi)
    ratio=min((U-X)/sw,(V-Y)/sh)
    tx=(X+U)/2-(lo+ri)/2*ratio
    ty=(Y+V)/2-(hi+bo)/2*ratio
    mask=Image.new("L",(W*S,W*S)); by_poly=Image.new("L",mask.size)
    for p in kept:
        # Add separately to avoid erasing neighboring polygons when a
        # territory polygon has an interior ring.
        by_poly.paste(0,(0,0,*by_poly.size))
        d=ImageDraw.Draw(by_poly)
        for j,ring in enumerate(p):
            v=[(round((x*ratio+tx)*S),round((y*ratio+ty)*S)) for x,y in ring]
            if len(v)>=3:d.polygon(v,fill=(255 if j==0 else 0))
        mask=ImageChops.lighter(mask,by_poly)
    return mask, len(kept)!=len(world)

def geography_mask(code,feat):
    if code=="US":
        masks=[]
        placement={"USB":(45,69,245,184),"USK":(49,185,112,222),"USH":(127,196,181,220)}
        for f in feat:
            ident=f["properties"]["SU_A3"]
            masks.append(render_mask(components(f),ident,placement[ident])[0])
        mask=masks[0]
        for m in masks[1:]:mask=ImageChops.lighter(mask,m)
        partial=True
    else:
        polys=[p for f in feat for p in components(f)]
        result=render_mask(polys,code,(37,69,251,219))
        if result is None:return None
        mask,partial=result
    def measure(m,size):
        return sum(px>=112 for px in m.resize((size,size),RES).get_flattened_data())
    panel=False
    weight=measure(mask,32)
    if code!="US" and weight<12:
        # Use source-derived main-island insets for places where one shared
        # scale leaves all island outlines illegible. Never imply the islands
        # are adjacent or at the same map scale.
        orig=[p for f in feat for p in components(f)]
        def key(p):
            x,y=origin(p)
            ring=[(((radians(lon)-x+3.14159265359)%(2*3.14159265359))-3.14159265359,radians(lat)) for lon,lat in p[0]]
            return area(ring)*max(.04,cos(y))
        parts=sorted(orig,key=key,reverse=True)
        n=3 if len(parts)>=3 and key(parts[2])>.14*key(parts[0]) else (2 if len(parts)>=2 and key(parts[1])>.11*key(parts[0]) else 1)
        cells={1:[(46,68,242,220)],2:[(41,83,139,210),(151,83,247,210)],
               3:[(40,102,104,198),(111,102,177,198),(184,102,248,198)]}[n]
        layers=[render_mask([p],"inset",box)[0] for p,box in zip(parts[:n],cells)]
        candidate=layers[0]
        for q in layers[1:]:candidate=ImageChops.lighter(candidate,q)
        if measure(candidate,32)>weight:
            mask=candidate;panel=True;partial=True
    box=mask.getbbox()
    w,h=box[2]-box[0],box[3]-box[1]
    # Bring visually heavy silhouettes down slightly and give thin outlines
    # more room, but apply one scale factor to the whole mask, never stretch.
    weight=measure(mask,32)
    factor=max(.87,sqrt(119/weight)) if weight>119 else (min(1.09,220*S/w,164*S/h) if weight<49 else 1.0)
    if code=="US":factor=1.0
    if abs(factor-1)>.002:
        cropped=mask.crop(box)
        sz=tuple(max(1,round(x*factor)) for x in cropped.size)
        moved=Image.new("L",mask.size)
        moved.paste(cropped.resize(sz,RES),((W*S-sz[0])//2,(W*S-sz[1])//2));mask=moved
    occupied=measure(mask,32)
    if occupied<8 or measure(mask,24)<4:return None
    return mask,partial,occupied,panel

def map_image(ds,code,feat,color):
    result=geography_mask(code,feat)
    if result is None:return None
    mask,partial,occupied,panel=result
    def mix(c,target,x):return tuple(round(p*(1-x)+target*x) for p in c)
    top=mix(color,255,.13)
    while white_contrast(top)<4.55:top=mix(top,0,.035)
    bottom=mix(top,0,.24)
    plate_mask=Image.new("L",mask.size); ImageDraw.Draw(plate_mask).rounded_rectangle((13*S,50*S,275*S-1,238*S-1),radius=31*S,fill=255)
    layer=Image.new("RGB",mask.size); d=ImageDraw.Draw(layer)
    for y in range(50*S,238*S):
        f=(y-50*S)/(188*S-1)
        d.line((13*S,y,275*S-1,y),fill=tuple(round(a*(1-f)+z*f) for a,z in zip(top,bottom)))
    im=Image.new("RGBA",mask.size); im.paste(layer,(0,0),plate_mask); im.paste((255,255,255,255),(0,0),mask)
    return im.resize((288,288),RES),partial,occupied,panel

def match_flag_color(flag,code_tile):
    if code_tile is not None:
        r,g,b=flag_palette(code_tile)
        preferred,sat,val=rgb_to_hsv(r/255,g/255,b/255)
        chip=flag.convert("RGBA").resize((72,72),RES)
        seen=0; near=[]
        for pr,pg,pb,a in chip.get_flattened_data():
            if a<246:continue
            seen+=1
            h,s,v=rgb_to_hsv(pr/255,pg/255,pb/255)
            if .055>=min(abs(h-preferred),1-abs(h-preferred)) and s>=.32 and v>=.22:
                near.append((pr,pg,pb))
        if seen and len(near)>=seen*.065:
            mode=Counter(tuple((v+4)//8 for v in px) for px in near).most_common(1)[0][0]
            same=[px for px in near if tuple((v+4)//8 for v in px)==mode]
            return tuple(round(sum(q[i] for q in same)/len(same)) for i in range(3))
    return flag_palette(flag)

def render(folder,local):
    ds=layers(folder)
    flags={PurePosixPath(image_path(x["url"])).stem:x for x in load("Flags.json")["icons"]
           if image_path(x["url"]).startswith(f"{AREA}/Flags/")}
    original=load(MANIFEST); codes={r["code"]:r for r in original["icons"] if r.get("code")}
    old=[r for r in original["icons"] if r.get("style")!="regional-map-matched"]
    records=[]; omitted={}
    known={image_path(x["url"]):x for x in load("Flags.json")["icons"]}
    for code, entry in flags.items():
        if code in NO_GEOMETRY:
            omitted[code]="组织旗帜，不对应单一地理轮廓";continue
        if code=="UM":
            omitted[code]="岛礁横跨多个海域，合为单一轮廓在小尺寸下不可读";continue
        key, features=choose(ds,code)
        if not features: omitted[code]="未找到可对应的可靠轮廓";continue
        im=Image.open(BytesIO(fixed(entry["url"],local)))
        variant=codes[code]
        preferred=Image.open(BytesIO(fixed(known[variant["path"]]["url"],local))) if variant.get("previous_image") else None
        color=match_flag_color(im,preferred)
        asset=map_image(ds,code,features,color)
        if asset is None: omitted[code]="缩小至 32 px 后轮廓不清";continue
        img, partial,weight,panel=asset
        file=f"{ASSET}/shape-{code.lower()}.png"
        p=Path(file)
        if p.exists() and not local: raise ValueError(f"Cannot replace a published map: {file}")
        img.save(p,compress_level=8)
        n=entry["name"].removesuffix(".png").replace("_"," ")
        note="按地理数据绘制轮廓，保留方位并等比放入圆角底板；底色取本库同地区旗帜主色。"
        if code=="US":note+="阿拉斯加和夏威夷以独立小图保留，非比例尺拼合。"
        elif panel:note+="采用主要岛屿分图，分图之间不按实际位置或统一比例尺排列。"
        elif partial:note+="小图标保留主要陆块，省略部分微小或偏远岛礁。"
        records.append({"path":file,"name":f"{n} · 地图.png","catalog_section":"地图轮廓","style":"regional-map-matched",
          "aliases":list(dict.fromkeys(codes[code]["aliases"]+[f"{code} 地图",f"{n} map"])),
          "region_code":code,"source":SOURCE+path(key),"source_collection":"Natural Earth v5.1.2",
          "source_features":[f["properties"].get("SU_A3") or f["properties"]["adm1_code"] for f in features],
          "color_source":entry["url"],"reference_color":rgb_hex(color),"silhouette_pixels_32":weight,"island_inset":panel,"treatment":note})
    assert len(records)+len(omitted)==len(flags), omitted
    write(MANIFEST,{**original,"icons":old+records})
    write(EVIDENCE_MAP,{"version":1,"data_source":f"https://github.com/nvkelso/natural-earth-vector/tree/{PIN}","coverage":len(flags),
                     "maps":len(records),"not_included":omitted})
    print(f"Matched maps: {len(records)}; omitted: {omitted}")

def activate(asset):
    assert git("rev-parse","HEAD").decode().strip()==asset
    info=load(MANIFEST)["icons"]; flags=load("Flags.json")
    # Preserve every old row byte-field after regrouping; only append new IDs.
    original={image_path(x["url"]):x for x in flags["icons"]}
    assert len(original)==len(flags["icons"])
    codes={r["code"]:r for r in info if r.get("code")}
    maps={r["region_code"]:r for r in info if r.get("region_code")}
    evidence=load(EVIDENCE)
    today=datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    old_region={"CN":"map-china","US":"map-united-states"}
    catalog=[]
    used=set()
    def keep(x):
        p=image_path(x["url"])
        assert p not in used
        used.add(p);catalog.append(x)
    for p, x in original.items():
        if not p.startswith(f"{AREA}/Flags/"):continue
        code=PurePosixPath(p).stem
        keep(x);keep(original[codes[code]["path"]])
        if code in maps:
            row=maps[code]; path=row["path"]; pin=f"{BASE}{asset}/{quote(path,safe='/')}"
            f={k:row[k] for k in ("name","catalog_section","style","aliases")}
            catalog.append({**f,"url":pin})
            blob=git("rev-parse",f"{asset}:{path}").decode().strip()
            evidence["reviews"]["flag:"+row["name"]]={"fingerprint":slug([pin,path,blob]),"status":"source-only",
                    "source":row["source"],"reviewed_on":today,"note":row["treatment"]}
        if code in old_region:keep(original[f"{ASSET}/{old_region[code]}.png"])
    for p,x in original.items():
        if p not in used:keep(x)
    assert len(used)==len(original) and len(catalog)==len(original)+len(maps)
    assert len({x["name"] for x in catalog})==len(catalog)
    write("Flags.json",{**flags,"description":"Powered by CGC · 更新日期："+today,"icons":catalog})
    write(EVIDENCE,evidence)

if __name__=="__main__":
    ap=ArgumentParser(); sub=ap.add_subparsers(dest="command",required=True)
    p=sub.add_parser("render");p.add_argument("--data",required=True);p.add_argument("--local-preview",action="store_true")
    q=sub.add_parser("activate");q.add_argument("--asset",required=True)
    a=ap.parse_args()
    if a.command=="render":render(a.data,a.local_preview)
    else:activate(a.asset)
