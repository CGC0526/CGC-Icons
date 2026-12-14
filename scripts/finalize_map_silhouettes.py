#!/usr/bin/env python3
"""Use only the geographic silhouette: transparent canvas and perceptual fit."""
from argparse import ArgumentParser
from colorsys import rgb_to_hsv, hsv_to_rgb
from datetime import datetime
from hashlib import sha1
from io import BytesIO
from math import sqrt
from pathlib import Path,PurePosixPath
from urllib.parse import quote
from zoneinfo import ZoneInfo
import numpy as np
from PIL import Image, ImageDraw
from build_regional_variants import AREA, ASSET, BASE, MANIFEST, fixed, flag_palette, git, load, rgb_hex, write
from build_region_maps import choose, geography_mask, layers
from finalize_regional_colors import tint, white_contrast
from check_artwork_changes import EVIDENCE, image_path, slug

OUT=f"{ASSET}/Silhouette"
PROOF=f"{AREA}/Silhouette-Review.json"
RES=Image.Resampling.LANCZOS
W=288
SS=4

# A legacy letter tile is only recolored if its flag has no meaningful
# supporting pigment. Distinctive red disks/crosses, or recognized colors of
# an equal-band flag, remain legitimate even when not the largest area.
QURE_CORRECTIONS={}

def box_alpha(fl):
    return fl.point(lambda n:255 if n>=24 else 0).getbbox()

def placement(layer,label):
    # Use silhouette area as well as width/height. A thin country can reach a
    # longer dimension than a dense one, but both keep safe outer whitespace.
    a=layer if layer.mode=="L" else layer.getchannel("A")
    if not a.getbbox():raise ValueError(f"empty map {label}")
    l,t,r,b=box_alpha(a)
    w,h=r-l,b-t
    hist=a.histogram()
    mass=sum(k*v/255 for k,v in enumerate(hist))
    max_w,max_h=(226,216)
    if label in {"CN","map-china"}:max_w,max_h=(206,184)
    if label in {"US","map-united-states"}:max_w,max_h=(221,200)
    scale=min(max_w*SS/w,max_h*SS/h,sqrt(14500*SS**2/max(1,mass)))
    aa=np.asarray(a,dtype=np.float64)
    xbar=float((aa.sum(0)*np.arange(a.width)).sum()/aa.sum())
    ybar=float((aa.sum(1)*np.arange(a.height)).sum()/aa.sum())
    xcen=(l+r)/2;ycen=(t+b)/2
    dx=max(-7,min(7,(xcen-xbar)*scale/SS*.27))
    dy=max(-7,min(7,(ycen-ybar)*scale/SS*.27))
    # Use a single scale factor for both axes, including inset groups.
    lw,lh=max(1,round(w*scale)),max(1,round(h*scale))
    cropped=layer.crop((l,t,r,b)).resize((lw,lh),RES)
    output=Image.new(layer.mode,(W*SS,W*SS))
    output.paste(cropped,((W*SS-lw)//2+round(dx*SS),(W*SS-lh)//2+round(dy*SS)))
    return output

def relative_luminance(x):
    def linear(q):
        c=q/255
        return c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4
    return linear(x[0])*.2126+linear(x[1])*.7152+linear(x[2])*.0722

def tone(ref,target):
    # Keep hue and as much saturation as possible. For blue and green dyes
    # adjust value perceptually so the same PNG is legible on both themes.
    h,s,v=rgb_to_hsv(*(z/255 for z in ref))
    sat=s
    for i in range(32):
        if relative_luminance(tuple(round(z*255) for z in hsv_to_rgb(h,sat,1)))>=target:break
        sat=max(0,sat-.025)
    lo,hi=0.,1.
    for _ in range(19):
        v=(lo+hi)/2
        rgb=tuple(round(z*255) for z in hsv_to_rgb(h,sat,v))
        if relative_luminance(rgb)<target:lo=v
        else:hi=v
    return tuple(round(z*255) for z in hsv_to_rgb(h,sat,hi))

def colorized(mask,color,label):
    placed=placement(mask,label)
    bounds=box_alpha(placed); top=tone(color,.252);bottom=tone(color,.130)
    field=Image.new("RGB",placed.size)
    d=ImageDraw.Draw(field)
    y0,y1=bounds[1],bounds[3]
    d.rectangle((0,0,W*SS-1,y0),fill=top)
    d.rectangle((0,y1-1,W*SS-1,W*SS-1),fill=bottom)
    for y in range(y0,y1):
        f=(y-y0)/max(1,y1-y0-1)
        d.line((0,y,W*SS-1,y), fill=tuple(round(a*(1-f)+b*f) for a,b in zip(top,bottom)))
    field.putalpha(placed)
    return field.resize((W,W),RES),top,bottom

def qa(im,key):
    assert im.mode=="RGBA" and im.size==(W,W)
    a=im.getchannel("A"); bb=box_alpha(a)
    assert bb and min(bb[:2])>=18 and max(bb[2:])<=270, (key,bb)
    n={}
    for size in (24,32):
        thumb=im.resize((size,size),RES)
        n[str(size)]=sum(x>=88 for x in thumb.getchannel("A").get_flattened_data())
        assert n[str(size)]>=(4 if size==24 else 7),(key,size,n)
        minimum=[]
        for bg in ((255,255,255),(37,37,39)):
            # Visible fill must differ sufficiently from both backgrounds.
            # Measure per-pixel RGB difference after compositing.
            bgim=Image.new("RGBA",thumb.size,bg+(255,));bgim.alpha_composite(thumb)
            count=sum(max(abs(a-b) for a,b in zip(p[:3],bg))>=32 for p in bgim.get_flattened_data())
            minimum.append(count)
        assert min(minimum)>=3,(key,size,minimum)
    return bb,n

def render(folder,local):
    ds=layers(folder); man=load(MANIFEST)["icons"]; flags=load("Flags.json")["icons"]
    book={image_path(x["url"]):x for x in flags}
    region_flags={PurePosixPath(p).stem:x for p,x in book.items() if p.startswith(f"{AREA}/Flags/")}
    seen=[]
    for row in man:
        old=row["path"]; current=book[old]
        code=row.get("region_code"); path=PurePosixPath(old)
        if code:
            k,features=choose(ds,code)
            assert features,(code,k)
            gm=geography_mask(code,features)
            assert gm,(code,k)
            base=row.get("final_plate_top") or row["reference_color"]
            if code in QURE_CORRECTIONS:base="#"+QURE_CORRECTIONS[code][0]
            new,top,bottom=colorized(gm[0],tuple(bytes.fromhex(base.removeprefix("#"))),code)
            note="地图本体按旗帜主色着色；无底板，保留投影轮廓，按可见面积和重心等比适配。"
            extra={"foreground_top":rgb_hex(top),"foreground_bottom":rgb_hex(bottom)}
        elif row["catalog_section"]=="地图轮廓":
            im=Image.open(BytesIO(fixed(current["url"],local))).convert("RGBA")
            new=placement(im,path.stem).resize((W,W),RES)
            note="沿用原彩色透明轮廓；仅按可见面积与重心等比适配画布，不添加底板。"
            extra={}
        elif row.get("code") in QURE_CORRECTIONS:
            code=row["code"]; hx,reason=QURE_CORRECTIONS[code]
            color=tuple(bytes.fromhex(hx));assert white_contrast(color)>=4.5
            im=Image.open(BytesIO(fixed(current["url"],local))).convert("RGBA")
            new=tint(im,color);assert im.getchannel("A").tobytes()==new.getchannel("A").tobytes()
            note=reason+"；保留缩写字形、底板轮廓和大小。"
            extra={"final_plate_top":"#"+hx,"palette_reference":region_flags[code]["url"]}
        else:continue
        new_path=f"{OUT if row['catalog_section']=='地图轮廓' else ASSET+'/ReviewedCodes'}/{path.name}"
        p=Path(new_path);p.parent.mkdir(parents=True,exist_ok=True)
        if p.exists() and not local:raise ValueError("Do not overwrite a published PNG")
        bw,small=qa(new,row["name"])
        new.save(p,compress_level=8)
        seen.append({"old":old,"new":new_path,"previous_image":current["url"],"name":row["name"],"note":note,
                     "bounds":bw,"small_visible":small,"metadata":extra})
    assert len(seen)==270+len(QURE_CORRECTIONS),len(seen)
    write(PROOF,{"version":1,"map_count":270,"entries":seen})
    print(f"270 transparent silhouette maps; {len(QURE_CORRECTIONS)} Qure code corrections")

def activate(asset,base):
    assert git("rev-parse","HEAD").decode().strip()==asset
    data=load(MANIFEST);rows={r["path"]:r for r in data["icons"]}
    book=load("Flags.json");catalog={image_path(x["url"]):x for x in book["icons"]}
    evidence=load(EVIDENCE); archive=load("archived-source-evidence.json")
    today=datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    for x in load(PROOF)["entries"]:
        old,new=x["old"],x["new"]; row=rows[old]; idx=catalog[old]
        assert x["previous_image"]==idx["url"]
        raw=fixed(idx["url"]); blob=sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
        assert git("rev-parse",f"{base}:{old}").decode().strip()==blob
        archive[old]={"blob":blob,"pinned_image":idx["url"],"source":row["source"],"note":"上一版本及固定链接保留。"}
        idx["url"]=BASE+asset+"/"+quote(new,safe="/")
        row["path"]=new;row["previous_style_image"]=x["previous_image"]
        row.update(x["metadata"])
        row["treatment"]+="；"+x["note"]
        new_blob=git("rev-parse",f"{asset}:{new}").decode().strip()
        evidence["reviews"]["flag:"+idx["name"]]={"fingerprint":slug([idx["url"],new,new_blob]),"status":"source-only",
           "source":row["source"],"reviewed_on":today,"note":x["note"]}
    book["description"]="Powered by CGC · 更新日期："+today
    write(MANIFEST,data);write("Flags.json",book);write(EVIDENCE,evidence);write("archived-source-evidence.json",archive)

if __name__=="__main__":
    p=ArgumentParser();subs=p.add_subparsers(dest="cmd",required=True)
    s=subs.add_parser("render");s.add_argument("--data",required=True);s.add_argument("--local-preview",action="store_true")
    a=subs.add_parser("activate");a.add_argument("--asset",required=True);a.add_argument("--base",required=True)
    v=p.parse_args()
    if v.cmd=="render":render(v.data,v.local_preview)
    else:activate(v.asset,v.base)
