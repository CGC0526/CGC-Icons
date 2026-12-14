#!/usr/bin/env python3
"""Lift under-readable map shadows without changing hue or alpha geometry."""
import argparse
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from PIL import Image

from build_regional_variants import AREA, BASE, MANIFEST, git, load, write
from catalog_identity import FLAG_REGISTRY, regional_asset
from check_artwork_changes import EVIDENCE, image_path, slug
from style_regional_qure import contact, sha_git

DARK=(37,37,39)
LIGHT=(255,255,255)
MAP="地图轮廓"


def luminance(rgb):
    c=np.asarray(rgb,dtype=np.float64)/255
    return np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4) @ [.2126,.7152,.0722]


def contrast(rgb, bg):
    a,b=luminance(rgb),luminance(bg)
    return (np.maximum(a,b)+.05)/(np.minimum(a,b)+.05)


def metrics(im, bg=DARK):
    src=np.asarray(im)
    solid=src[:,:,3]>=230
    if solid.sum()<20:
        solid=src[:,:,3]>=160
    body=float(np.quantile(contrast(src[:,:,:3][solid],bg),.25))
    small=[]
    for n in (24,32):
        thumb=im.resize((n,n),Image.Resampling.LANCZOS)
        a=np.asarray(thumb)[:,:,3]
        shape=a>=128
        if shape.sum()<6:
            shape=a>=max(72,.6*a.max())
        tile=Image.new("RGBA",thumb.size,bg+(255,))
        tile.alpha_composite(thumb)
        small.append(float(np.quantile(contrast(np.asarray(tile)[:,:,:3][shape],bg),.35)))
    return body,min(small)


def boost(im, amount):
    src=np.array(im)
    rgb=src[:,:,:3]/255.
    lo,hi=rgb.min(2,keepdims=True),rgb.max(2,keepdims=True)
    l=(lo+hi)*.5
    # Raise deep shadows more than already-luminous highlights; keep monotonic.
    t=np.clip(l/.70,0,1)
    delta=amount*(.24+.76*(1-t*t*(3-2*t)))
    lifted=np.minimum(l+delta,1)
    d=1-np.abs(2*l-1)
    ratio=np.divide(1-np.abs(2*lifted-1),d,out=np.zeros_like(l),where=d>0)
    # Adjust only HSL lightness, preserving the same hue and saturation.
    out=(rgb-l)*ratio+lifted
    src[:,:,:3]=np.where(src[:,:,3,None]>0,np.round(np.clip(out,0,1)*255),0)
    return Image.fromarray(src)


def adjustment(im):
    b=metrics(im)
    if b[0]>=1.82 and b[1]>=1.76:
        return None
    light=metrics(im,LIGHT)
    latest=None
    for rate in (.018,.027,.036,.045,.054,.063,.072,.081):
        new=boost(im,rate)
        m=metrics(new)
        l=metrics(new,LIGHT)
        # Do not trade away legibility on the bright theme.
        if any(after<min(2.2,before*.88) for after,before in zip(l,light)):
            break
        latest=(new,rate,b,m)
        if m[0]>=1.99 and m[1]>=1.86:
            break
    if latest and latest[3][1]>=b[1]+.07:
        return latest
    return None


def run_render(temp):
    book={image_path(r["url"]):r for r in load("Flags.json")["icons"]}
    maps=[r for r in load(MANIFEST)["icons"] if r["catalog_section"]==MAP]
    assert len(maps)==268
    plan=[]; previews=[]
    for r in maps:
        p=r["path"];im=Image.open(p).convert("RGBA")
        assert im.size==(288,288)
        fit=adjustment(im)
        if fit is None:
            continue
        out,amount,b,m=fit
        alpha=im.getchannel("A").tobytes()
        assert out.getchannel("A").tobytes()==alpha
        path=Path(AREA)/"Regional"/"DarkReadable"/Path(p).name
        path.parent.mkdir(exist_ok=True,parents=True)
        out.save(path,compress_level=8)
        plan.append({"old":p,"new":str(path),"pin":book[p]["url"],"name":r["name"],"lift":amount,
                     "before":b,"after":m,"alpha":sha256(alpha).hexdigest()})
        previews.append((Path(p).stem,im,out))
    assert len({x["new"] for x in plan})==len(plan)
    write(temp/"plan.json",plan)
    for i in range(0,len(previews),49):
        contact(previews[i:i+49],temp/f"colors-{i//49}.png")
    print(f"Dark-background screening: {len(maps)} maps; {len(plan)} lifted.")
    for x in sorted(plan,key=lambda x:x["before"][1]):
        print(x["name"],x["lift"],[round(z,2) for z in x["before"]],[round(z,2) for z in x["after"]])


def run_activate(temp,asset,base):
    catalog=load("Flags.json");manifest=load(MANIFEST)
    old_rows={image_path(r["url"]):r for r in catalog["icons"]}
    sources={r["path"]:r for r in manifest["icons"]}
    policy=load("catalog-policy.json");evidence=load(EVIDENCE);archive=load("archived-source-evidence.json")
    ids={p:i for i,p in policy[FLAG_REGISTRY].items()}
    today=datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    note="深色背景可读性微调：只轻抬偏暗区域，保留主色色相、渐变方向、原透明轮廓及尺寸。"
    for x in load(temp/"plan.json"):
        p,q=x["old"],x["new"];row=old_rows[p];s=sources[p]
        assert row["catalog_section"]==MAP and row["name"]==x["name"] and row["url"]==x["pin"]
        assert sha256(Image.open(q).getchannel("A").tobytes()).hexdigest()==x["alpha"]
        old_blob=sha_git(Path(p).read_bytes())
        assert old_blob==git("rev-parse",f"{base}:{p}").decode().strip()
        archive[p]={"blob":old_blob,"pinned_image":row["url"],"source":s["source"],"note":"保留微调前渐变及固定链接。"}
        identity=ids[regional_asset(row)]
        row["url"]=BASE+asset+"/"+q
        policy[FLAG_REGISTRY][identity]=regional_asset(row)
        s["path"]=q;s["previous_dark_readability_image"]=x["pin"];s["treatment"]+="；"+note
        s["dark_readability_adjustment"]={"max_hsl_lightness_lift":x["lift"]}
        blob=git("rev-parse",f"{asset}:{q}").decode().strip()
        evidence["reviews"]["flag:"+row["name"]]={"fingerprint":slug([row["url"],q,blob]),"status":"source-only",
                                                  "source":s["source"],"reviewed_on":today,"note":note}
    for p,obj in (("Flags.json",catalog),(MANIFEST,manifest),("catalog-policy.json",policy),
                  (EVIDENCE,evidence),("archived-source-evidence.json",archive)):
        write(p,obj)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("render","activate"))
    parser.add_argument("--workspace",type=Path,required=True)
    parser.add_argument("--asset");parser.add_argument("--base")
    a=parser.parse_args()
    a.workspace.mkdir(exist_ok=True,parents=True)
    if a.mode=="render":
        run_render(a.workspace)
    elif a.asset and a.base:
        run_activate(a.workspace,a.asset,a.base)
    else:
        parser.error("activate requires --asset and --base")
