#!/usr/bin/env python3
"""Migrate geographic PNGs without touching their prior pins and fill regional abbreviation coverage."""
from argparse import ArgumentParser
from collections import Counter
from colorsys import rgb_to_hsv
from hashlib import sha1
from io import BytesIO
from pathlib import Path, PurePosixPath
from subprocess import check_output
from urllib.parse import quote
import json, re, os
from datetime import datetime
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont

from check_artwork_changes import APP, EVIDENCE, image_path, slug, snapshot
from check_release_links import pinned_image_path

AREA="IconSet/Qure-Color-Area-Extended"
MANIFEST=f"{AREA}/Regional-Sources.json"
ASSET=f"{AREA}/Regional"
BASE="https://raw.githubusercontent.com/CGC0526/CGC-Icons/"
QURE="https://raw.githubusercontent.com/Koolson/Qure/"
QPIN="b16b260625f873266f6a6a9b88710132774997b8"
MAPS={
 "World_Map": "world", "Asia_Map": "asia", "China_Map": "china", "United_States_Map": "united-states",
 "Europe_Map": "europe", "Africa_Map": "africa", "America_Map": "americas",
 "LA_Map":"latin-america", "Oceania_Map":"oceania",
}
SHORT={"ES-CT":"CAT","ES-GA":"GAL","ES-PV":"BAS","GB-ENG":"ENG","GB-NIR":"NIR","GB-SCT":"SCT","GB-WLS":"WLS",
       "SH-AC":"ASC","SH-HL":"SHN","SH-TA":"TDC"}
ZH={"HK":"香港","MO":"澳门","TW":"台湾","JP":"日本","US":"美国","GB":"英国","CN":"中国","KR":"韩国","SG":"新加坡",
    "DE":"德国","FR":"法国","RU":"俄罗斯","AU":"澳大利亚","CA":"加拿大","TH":"泰国","MY":"马来西亚","LA":"老挝",
    "IN":"印度","PH":"菲律宾","BR":"巴西","AR":"阿根廷","EG":"埃及","TR":"土耳其","UA":"乌克兰",
    "FI":"芬兰","AQ":"南极洲","EU":"欧盟","UN":"联合国","NZ":"新西兰","VN":"越南","ID":"印度尼西亚"}
FORE=(255,255,255)
RESAMPLE=Image.Resampling.LANCZOS

def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))

def write(p,x):
    Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def git(*args):
    return check_output(["git",*args])

def fixed(url, local=False):
    path=pinned_image_path(url)
    if local:
        return Path(path).read_bytes()
    ref=url[len(BASE):].split("/",1)[0]
    return git("show",ref+":"+path)

def rgb_hex(rgb):
    return "#"+"".join(f"{n:02x}" for n in rgb)

def white_contrast(c):
    def srgb(n):
        n=n/255
        return n/12.92 if n<=.04045 else ((n+.055)/1.055)**2.4
    return 1.05/(.05+sum(srgb(x)*w for x,w in zip(c,(.2126,.7152,.0722))))

def flag_palette(flag):
    # Use only opaque pixels; prefer the largest saturated hue family rather
    # than the white background or small anti-aliased edge highlights.
    rgb={}
    for r,g,b,a in flag.convert("RGBA").resize((72,72),RESAMPLE).getdata():
        if a<246:continue
        h,s,v=rgb_to_hsv(r/255,g/255,b/255)
        if s>=.33 and v>=.23:
            # Center bins on integer hue steps; wrap around red.
            k=int(h*24+.5)%24
            rgb.setdefault(k,[]).append((r,g,b))
    if not rgb:return (67,72,83)
    weights={k:len(rgb.get((k-1)%24,[]))*.45+len(group)+len(rgb.get((k+1)%24,[]))*.45 for k,group in rgb.items()}
    dominant=rgb[max(weights,key=weights.get)]
    # Quantized mode resists antialias/fringing; gradient is applied later.
    mode=Counter(tuple((n+4)//8 for n in p) for p in dominant).most_common(1)[0][0]
    group=[p for p in dominant if tuple((n+4)//8 for n in p)==mode]
    return tuple(round(sum(p[i] for p in group)/len(group)) for i in range(3))

def badge(words,color,font_path):
    S=4; W=H=288
    l,t,r,b=13,50,275,238
    def mix(c, target, ratio):
        return tuple(round(p*(1-ratio)+target*ratio) for p in c)
    top=mix(color,255,.13)
    while white_contrast(top)<4.55:
        top=mix(top,0,.035)
    bottom=mix(top,0,.24)
    box=(l*S,t*S,r*S-1,b*S-1)
    im=Image.new("RGBA",(W*S,H*S))
    mask=Image.new("L",im.size);ImageDraw.Draw(mask).rounded_rectangle(box,radius=31*S,fill=255)
    plate=Image.new("RGB",im.size)
    d=ImageDraw.Draw(plate)
    for y in range(t*S,b*S):
        f=(y-t*S)/(S*(b-t)-1)
        line=tuple(round(a*(1-f)+z*f) for a,z in zip(top,bottom))
        d.line((box[0],y,box[2],y),fill=line)
    im.paste(plate,(0,0),mask)
    d=ImageDraw.Draw(im); size= (116 if len(words)==2 else 100)*S
    while True:
        font=ImageFont.truetype(font_path,size)
        x,y,xx,yy=d.textbbox((0,0),words,font=font)
        if xx-x<=218*S and yy-y<=105*S: break
        size-=2*S
    d.text(((W*S-(xx-x))/2-x,((t+b)*S-(yy-y))/2-y),words,font=font,fill=FORE+(255,))
    assert white_contrast(top)>=4.5
    return im.resize((W,H),RESAMPLE),top

def build(local=False):
    apps=load(APP)["icons"]; flags=load("Flags.json")["icons"]
    assert all(image_path(f["url"]).startswith(f"{AREA}/Flags/") for f in flags)
    index={PurePosixPath(image_path(x["url"])).stem:x for x in flags}
    codes={}
    maps={}
    for r in apps:
        part=r.get("source_name","")
        if r.get("catalog_section")!="地区与地图策略图标" or not r["source"].startswith(f"{QURE}{QPIN}/"):continue
        if part in MAPS:maps[part]=r
        elif r["name"]==f"地区代码 · {part} · Qure" and (part in index or part=="UK"):codes[part]=r
    assert len(codes)==27 and len(maps)==9 and len(index)==270
    fs=os.environ.get("REGION_FONT","/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    out=[]
    def emit(file,img,record):
        path=f"{ASSET}/{file}.png"
        p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
        assert img.mode=="RGBA" and img.size==(288,288)
        box=img.getchannel("A").point(lambda a:255 if a>=128 else 0).getbbox()
        assert box and all(0<x<288 for x in box) and max(box[2]-box[0],box[3]-box[1])>=160, (path,box)
        img.save(p,compress_level=8)
        out.append({"path":path,**record})
    def copy(old,file,name,category,aliases,code=None):
        im=Image.open(BytesIO(fixed(old["url"],local))).convert("RGBA")
        img=im.resize((288,288),RESAMPLE)
        emit(file,img,{"name":name,"catalog_section":category,"style":"regional-map" if category=="地图轮廓" else "regional-code",
                       "aliases":aliases+([old["name"]] if old["name"]!=name else []),"code":code,
                       "source":old["source"],"source_collection":"Qure Color","previous_image":old["url"],"previous_app_id":old["icon_id"],
                       "treatment":"沿用本库同款固定图，将原画布等比导出至地区库 288 px；保留配色、构图和透明边缘。"})
    for code,x in index.items():
        shown="UK" if code=="GB" else SHORT.get(code,code)
        english=Path(x["name"]).stem.replace("_"," ")
        aliases=list(dict.fromkeys([code,shown,english]+([ZH[code]] if code in ZH else [])))
        label=f"{english} · {shown}.png"
        if code in codes and code!="LA" or (code=="GB" and "UK" in codes):
            copy(codes["UK" if code=="GB" else code],f"code-{code.lower()}",label,"地区缩写",aliases,code)
        else:
            flag=Image.open(BytesIO(fixed(x["url"],local)))
            base=flag_palette(flag);im,top=badge(shown,base,fs)
            emit(f"code-{code.lower()}",im,{"name":label,"catalog_section":"地区缩写","style":"regional-code","aliases":aliases,
                  "code":code,"display":shown,"source":x["url"],"reference_color":rgb_hex(base),"upper_plate_color":rgb_hex(top),
                  "treatment":"本库重新排字绘制；圆角彩色底板取对应旗帜的主要有色调，浅色调适度压暗确保白字可读。"})
    # Qure's supplementary LA is retained as a legacy regional abbreviation;
    # it is not substituted for the independently generated Lao flag code.
    copy(codes["LA"],"code-qure-la","LA · Qure 旧版.png","地区缩写",["Qure LA","LA 缩写旧版"])
    for k,file in MAPS.items():
        r=maps[k]
        copy(r,f"map-{file}",r["name"]+".png","地图轮廓",[k.replace("_"," "),file,k])
    assert len(out)==280 and {r["code"] for r in out if r.get("code")}==set(index)
    write(MANIFEST,{"version":1,"icons":out})
    print(f"{len(out)} regional assets; {len(index)} destinations; {len(codes)+len(maps)} migrated")

def activate(asset,base):
    if git("rev-parse","HEAD").decode().strip()!=asset:raise ValueError("use exact asset commit")
    rows=load(MANIFEST)["icons"]; original=load(APP); flags=load("Flags.json")
    evidence=load(EVIDENCE);archive=load("archived-source-evidence.json")
    old,tree=snapshot(Path.cwd(),base)
    moves={r["previous_app_id"]:r for r in rows if r.get("previous_app_id")}
    date=datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    for row in original["icons"]:
        ident=row["icon_id"]
        if ident not in moves:continue
        x=moves[ident]
        assert x["previous_image"]==row["url"]
        path=pinned_image_path(row["url"]); data=fixed(row["url"])
        blob=sha1(f"blob {len(data)}\0".encode()+data).hexdigest()
        if tree.get(path)==blob and path not in archive:
            archive[path]={"blob":blob,"pinned_image":row["url"],"source":row["source"],
                           "note":"地区库改用 288 px 版，保留原应用库固定链接。"}
        key="app:"+row["name"]
        evidence["removals"][key]={"fingerprint":old[key]["fingerprint"],"approved_by":"CGC0526","approved_on":date,
                                 "reason":"按要求迁移到地区旗帜库；旧 PNG 和固定链接保留。"}
    original["icons"]=[r for r in original["icons"] if r["icon_id"] not in moves]
    for x in rows:
        path=x["path"]; pin=f"{BASE}{asset}/{quote(path,safe='/')}"
        blob=git("rev-parse",f"{asset}:{path}").decode().strip()
        f={"name":x["name"],"url":pin,"catalog_section":x["catalog_section"],"style":x["style"],"aliases":x["aliases"]}
        flags["icons"].append(f)
        evidence["reviews"]["flag:"+x["name"]]={"fingerprint":slug([pin,path,blob]),"status":"source-only",
                                                "source":x["source"],"reviewed_on":date,"note":x["treatment"]}
    flags["description"]="Powered by CGC · 更新日期："+date
    write(APP,original);write("Flags.json",flags);write(EVIDENCE,evidence);write("archived-source-evidence.json",archive)

if __name__=="__main__":
    ap=ArgumentParser(); sub=ap.add_subparsers(dest="cmd",required=True)
    p=sub.add_parser("render");p.add_argument("--local-preview",action="store_true")
    p=sub.add_parser("activate");p.add_argument("--asset",required=True);p.add_argument("--base",required=True)
    a=ap.parse_args()
    if a.cmd=="render": build(a.local_preview)
    else: activate(a.asset,a.base)
