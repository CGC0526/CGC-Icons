#!/usr/bin/env python3
"""Review flag-derived palettes, update only selected color channels, never move artwork."""
from argparse import ArgumentParser
from collections import Counter
from datetime import datetime
from hashlib import sha1
from io import BytesIO
from pathlib import Path, PurePosixPath
from urllib.parse import quote
from zoneinfo import ZoneInfo
import numpy as np
from PIL import Image
from build_regional_variants import AREA, ASSET, BASE, MANIFEST, fixed, flag_palette, git, load, rgb_hex, white_contrast, write
from check_artwork_changes import EVIDENCE, image_path, slug

TARGET=f"{ASSET}/Final"
AUDIT=f"{AREA}/Regional-Colors.json"
# Editorial judgments after inspecting flag/code/map contact sheets. Each
# choice belongs to a color on that flag; the grade is for contrast, not
# a substitute for the official flag artwork or a statutory color value.
REVIEW={
 "AM":("a75c12","保留三色旗的杏橙代表色，提纯偏棕的旧色。"),
 "AR":("2675a7","取旗帜浅天蓝，用更清晰的同系蓝统一两款。"),
 "BE":("936707","黑黄红中的金黄作识别色，避免偏橄榄。"),
 "BN":("986808","黄色旗底，调整为适合白字的暖金。"),
 "BT":("aa570f","主色从暗黄绿校到旗面的橙金色。"),
 "CF":("23599e","取旗面横带的蓝色，不把黄、绿混成橄榄。"),
 "CG":("256c40","取斜三色旗主绿，避免混成黄绿。"),
 "CM":("a93436","取旗面中央红色，保留红色与黄色原有区别。"),
 "CO":("9b6a04","保留占半面的黄色，以暖金显示，不偏橄榄。"),
 "CY":("9d5428","白旗面取岛形铜橙作为可识别辅色。"),
 "DE":("986815","保留三色旗的金色，缩写与地图使用同一暖金底。"),
 "EC":("9b6a04","保留占半面的旗帜黄，改为不偏绿的暖金。"),
 "ES-CT":("9d6908","取金黄旗地，保留与西班牙红底款的识别区别。"),
 "FI":("17658d","取白底蓝十字，缩写和地图统一为更接近旗面的蓝。"),
 "GN":("ae363c","三色旗选首列红色，与邻近同色系旗帜拉开。"),
 "IN":("aa5509","选旗面上部的藏红花橙，统一两款，白图不被亮底吞没。"),
 "JM":("287648","使用圣安德鲁十字两侧的绿色，替换偏橄榄金的旧底。"),
 "ML":("287747","取三色旗首列绿，与旗面主色及同组变体协调。"),
 "MO":("187d6b","统一为旗面绿青色，而不是地图偏暗、缩写偏亮的两种色调。"),
 "MZ":("247645","取旗面上方绿色，不把黄黑边界误作主色。"),
 "NU":("9e6904","保留旗面黄色，改为不发绿的暖金。"),
 "RO":("2658a2","取旗面三色中的蓝，替换偏橄榄底。"),
 "ST":("2b7744","取旗面上下缘绿，减少旧底偏暗的青灰。"),
 "TD":("263d78","选旗面较深的蓝，保留与罗马尼亚蓝底的深浅差。"),
 "UN":("2975a7","保留联合国蓝色底，略压亮度改善白字识别。"),
 "VA":("986808","白黄旗面选黄色，暖金代替黄绿底。"),
 "VC":("2b7340","取旗面绿菱形与绿条的绿色，用鲜明实色提高清晰度。"),
 "VI":("835821","白色旗面选鹰徽的金棕识别色，去掉偏绿的褐底。"),
 "ZW":("2c713b","取旗面外侧绿条，不以黑黄混色为主色。")
}
EXACT_KEEP={"HK":"保留用户截图的红底参考款。","JP":"保留用户截图的红底参考款。"}
def colored(rgb):
    return max(rgb)-min(rgb)>=26 and max(rgb)>=48

def tint(original,target):
    raw=np.array(original.convert("RGBA"))
    rgb=raw[:,:,:3].astype(float); alpha=raw[:,:,3].copy()
    h,w=alpha.shape
    opaque=(alpha>=250)
    # Read pigments along each side (away from the centered motif);
    # a modal color avoids the antialias band or a stray outer highlight.
    rowbase=[]
    for y in range(h):
        samples=[tuple(int(q) for q in rgb[y,x]) for x in list(range(26,54))+list(range(w-54,w-26))
                 if opaque[y,x] and colored(rgb[y,x])]
        rowbase.append(Counter(samples).most_common(1)[0][0] if samples else None)
    known=[i for i,q in enumerate(rowbase) if q is not None]
    assert known
    denom=max(1,known[-1]-known[0])
    for y in range(h):
        if rowbase[y] is None:rowbase[y]=rowbase[min(known,key=lambda j:abs(j-y))]
    before=np.asarray(rowbase,float)[:,None,:]
    offset=np.clip((np.arange(h)-known[0])/denom,0,1)
    top=np.asarray(target,float); bottom=top*.76
    after=(top[None,:]*(1-offset[:,None])+bottom[None,:]*offset[:,None])[:,None,:]
    # Recover white pigment coverage from the old plate color and preserve
    # both the white symbol and its antialias coverage. The transparent
    # contour byte channel is copied as-is.
    axis=255-before
    coverage=np.clip(np.sum((rgb-before)*axis,axis=2,keepdims=True)/np.sum(axis*axis,axis=2,keepdims=True),0,1)
    new=rgb+(after-before)*(1-coverage)
    protected=(np.max(rgb,axis=2)-np.min(rgb,axis=2)<18)&(np.min(rgb,axis=2)>225)
    rgb=np.where(protected[:,:,None],rgb,new)
    raw[:,:,:3]=np.where(alpha[:,:,None]>0,np.rint(np.clip(rgb,0,255)),raw[:,:,:3]).astype(np.uint8)
    assert np.array_equal(alpha,raw[:,:,3])
    return Image.fromarray(raw)

def render(local):
    book=load("Flags.json")
    rows=load(MANIFEST)["icons"]
    by_path={image_path(x["url"]):x for x in book["icons"]}
    codes={r["code"]:r for r in rows if r.get("code")}
    maps={r["region_code"]:r for r in rows if r.get("region_code")}
    f={PurePosixPath(k).stem:x for k,x in by_path.items() if k.startswith(f"{AREA}/Flags/")}
    assert len(f)==270 and set(f)==set(codes) and not set(REVIEW)-set(f)
    report={}
    for code,flag in f.items():
        paired=[r for r in (codes[code],maps.get(code)) if r]
        images=[Image.open(BytesIO(fixed(by_path[r["path"]]["url"],local))).convert("RGBA") for r in paired]
        source=Image.open(BytesIO(fixed(flag["url"],local))).convert("RGBA")
        colors=[rgb_hex(flag_palette(x)) for x in images]
        tracked={"flag":flag["url"],"flag_primary_sample":rgb_hex(flag_palette(source)),"previous_visible_colors":colors,
                 "reason":EXACT_KEEP.get(code,"核对旗面与相邻两款；已相符，不换图。"),"edited":[]}
        if code in REVIEW:
            hx,note=REVIEW[code]; chosen=tuple(bytes.fromhex(hx))
            assert white_contrast(chosen)>=4.5,(code,white_contrast(chosen))
            tracked["reason"]=note;tracked["matched_plate_top"]="#"+hx
            for row,im in zip(paired,images):
                old=row["path"]; new=f"{TARGET}/{PurePosixPath(old).name}"
                p=Path(new);p.parent.mkdir(parents=True,exist_ok=True)
                if p.exists() and not local:raise ValueError(f"Preserve published existing file {p}")
                changed=tint(im,chosen)
                assert changed.size==im.size==(288,288)
                assert changed.getchannel("A").tobytes()==im.getchannel("A").tobytes()
                assert changed.tobytes()!=im.tobytes()
                changed.save(p,compress_level=8)
                tracked["edited"].append({"old":old,"new":new,"previous_image":by_path[old]["url"]})
        report[code]=tracked
    write(AUDIT,{"version":1,"review_count":len(report),"regions":report})
    print(f'{len(report)} reviewed, {len(REVIEW)} changed groups, {sum(len(v["edited"]) for v in report.values())} updated PNGs')

def activate(asset,base):
    assert git("rev-parse","HEAD").decode().strip()==asset
    report=load(AUDIT)["regions"];data=load(MANIFEST);book=load("Flags.json");e=load(EVIDENCE);archive=load("archived-source-evidence.json")
    catalog={image_path(x["url"]):x for x in book["icons"]}; rows={r["path"]:r for r in data["icons"]}
    today=datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    for group in report.values():
        for x in group["edited"]:
            old,new=x["old"],x["new"]; row=rows[old]; pin=catalog[old]
            assert pin["url"]==x["previous_image"]
            blob=git("rev-parse",f"{base}:{old}").decode().strip()
            prior=fixed(pin["url"])
            assert blob==sha1(f"blob {len(prior)}\0".encode()+prior).hexdigest()
            archive[old]={"blob":blob,"pinned_image":pin["url"],"source":row["source"],"note":"旧配色版本及原固定链接保留。"}
            url=BASE+asset+"/"+quote(new,safe="/"); pin["url"]=url;row["path"]=new
            row["palette_previous"]=x["previous_image"];row["final_plate_top"]=group["matched_plate_top"]
            row["palette_reference"]=group["flag"];row["treatment"]+="；最终色调："+group["reason"]+" 不改轮廓、字形、尺寸和透明边缘。"
            new_blob=git("rev-parse",f"{asset}:{new}").decode().strip()
            e["reviews"]["flag:"+pin["name"]]={"fingerprint":slug([url,new,new_blob]),"status":"source-only",
                "source":row["source"],"reviewed_on":today,"note":row["treatment"]}
    book["description"]="Powered by CGC · 更新日期："+today
    write(MANIFEST,data);write("Flags.json",book);write(EVIDENCE,e);write("archived-source-evidence.json",archive)

if __name__=="__main__":
    a=ArgumentParser(); s=a.add_subparsers(dest="cmd",required=True)
    p=s.add_parser("render");p.add_argument("--local-preview",action="store_true")
    p=s.add_parser("activate");p.add_argument("--asset",required=True);p.add_argument("--base",required=True)
    v=a.parse_args()
    if v.cmd=="render":render(v.local_preview)
    else:activate(v.asset,v.base)
