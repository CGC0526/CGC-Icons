#!/usr/bin/env python3
"""Apply Qure-like upright gradients to existing geographic silhouettes."""
from argparse import ArgumentParser
from colorsys import rgb_to_hsv
from datetime import datetime
from hashlib import sha1
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
from PIL import Image
from build_regional_variants import AREA, ASSET, BASE, MANIFEST, fixed, git, load, rgb_hex, write
from finalize_map_silhouettes import qa, tone, relative_luminance
from check_artwork_changes import EVIDENCE, image_path, slug

PROOF=f"{AREA}/Map-Gradient-Review.json"
OUT=f"{ASSET}/QureStyle"
# Profiles measured against the actual Qure China/America (red), U.S./
# Europe/world (blues), Oceania (green), Asia (gold), and Africa (neutral).
# The profiles target luminance, not a universal RGB tint.
STOPS={
    "red": (.270,.162,.085), "amber": (.376,.238,.106), "green": (.281,.175,.101),
    "cyan": (.278,.156,.071), "blue": (.257,.145,.061), "navy": (.207,.121,.052),
    "purple": (.263,.155,.069), "neutral": (.328,.196,.092),
}
NOTE="按轮廓面积、细长程度和岛屿分布选用不同渐变；保持现有旗帜代表色、透明轮廓、比例和大小。"

def family(rgb):
    h,s,_=rgb_to_hsv(*(x/255 for x in rgb))
    if s<.21:return "neutral"
    if h<.058 or h>=.928:return "red"
    if h<.194:return "amber"
    if h<.444:return "green"
    if h<.556:return "cyan"
    if h<.706:return "navy" if relative_luminance(rgb)<.123 else "blue"
    return "purple"

def sample(im,rng):
    a=np.asarray(im.convert("RGBA"));ys,xs=np.nonzero(a[:,:,3]>=248)
    q1,q2=np.quantile(ys,rng)
    p=a[ys,xs,:3][(ys>=q1)&(ys<=q2)]
    return tuple(int(round(x)) for x in np.median(p,axis=0))

def finish(im,row):
    # Deliberately reuse the exact approved alpha. This keeps the useful
    # mainland a crisp silhouette and retains recognized island fragments.
    a=im.getchannel("A"); box=a.point(lambda q:255 if q>=128 else 0).getbbox()
    w,h=box[2]-box[0],box[3]-box[1]
    c=sample(im,(.24,.66))
    f=family(c)
    lo,mid,hi=STOPS[f]
    filled=sum(k*v/255 for k,v in enumerate(a.histogram()))/(w*h)
    gentle=min(w,h)*2.6<max(w,h) or row.get("island_inset") or filled<.29
    if gentle:
        # A dark tail on a very thin shape is undetectable on a dark UI.
        # Lift only the local low stop; leave the contour itself intact.
        hi=max(hi,.122,mid*.73)
        lo=lo*.87+mid*.13
    if row.get("region_code")=="LA": # Keep user-approved darker Laos identity.
        shade=(36,86,164)
        colors=[tone(shade,t) for t in (.211,.113,.052)]
        f="navy"
    else:
        colors=[tone(c,t) for t in (lo,mid,hi)]
    points=np.array(colors,dtype=float)
    p=np.clip((np.arange(288)-box[1])/max(1,h-1),0,1)
    # Two smooth segments share a single midpoint and a continuous slope.
    x=np.where(p<=.53,p/.53,(p-.53)/.47)
    weight=x if gentle else x*x*(3-2*x)
    line=(np.where((p<=.53)[:,None],points[0],points[1])*(1-weight[:,None])+
          np.where((p<=.53)[:,None],points[1],points[2])*weight[:,None])
    raw=np.empty((288,288,4),dtype=np.uint8)
    raw[:,:,:3]=np.clip(np.rint(line),0,255).astype(np.uint8)[:,None,:]
    raw[:,:,3]=np.asarray(a)
    out=Image.fromarray(raw)
    assert out.getchannel("A").tobytes()==a.tobytes()
    qa(out,row["name"])
    return out,f,[rgb_hex(x) for x in colors],("柔和渐变" if gentle else "分层渐变")

def render(local):
    book={image_path(x["url"]):x for x in load("Flags.json")["icons"]}
    p=load(MANIFEST); actions=[]; original=[]; preserved=[]
    maps=[r for r in p["icons"] if r["catalog_section"]=="地图轮廓"]
    assert len(maps)==269 and not any(r.get("region_code")=="US" for r in maps)
    for r in maps:
        old=r["path"]; entry=book[old]; im=Image.open(BytesIO(fixed(entry["url"],local))).convert("RGBA")
        if not r.get("region_code"):
            qa(im,r["name"])
            q=[sample(im, pair) for pair in [(.07,.20),(.43,.57),(.80,.93)]]
            original.append({"name":r["name"],"url":entry["url"],"profile":[rgb_hex(x) for x in q]})
            continue
        out,f,colors,mode=finish(im,r)
        c1=sample(im,(.06,.20));c2=sample(im,(.80,.94))
        strength=relative_luminance(c1)-relative_luminance(c2)
        if r.get("region_code")=="LA" or (strength>=.105 and mode=="柔和渐变"):
            reason="保留用户已确认的老挝深蓝款。" if r.get("region_code")=="LA" else "现有渐变和小尺寸对比已合适，保留。"
            preserved.append({"name":r["name"],"url":entry["url"],"reason":reason})
            continue
        new=f"{OUT}/{Path(old).name}"
        assert out.tobytes()!=im.tobytes()
        path=Path(new);path.parent.mkdir(exist_ok=True,parents=True)
        assert local or not path.exists(),path
        out.save(path,compress_level=8)
        actions.append({"name":r["name"],"old":old,"new":new,"previous_image":entry["url"],"family":f,
                        "stops":colors,"mode":mode,"alpha_sha256":__import__("hashlib").sha256(im.getchannel("A").tobytes()).hexdigest()})
    assert len(original)==9 and len(actions)+len(preserved)==260
    write(PROOF,{"version":1,"reference_maps":original,"preserved_drawn_variants":preserved,"revised":actions})
    from collections import Counter
    print(len(actions),"edited",Counter(x["mode"] for x in actions),"; preserved",len(original)+len(preserved))

def activate(asset,base):
    assert git("rev-parse","HEAD").decode().strip()==asset
    p=load(MANIFEST);items={r["path"]:r for r in p["icons"]}
    book=load("Flags.json");catalog={image_path(r["url"]):r for r in book["icons"]}
    e=load(EVIDENCE); archive=load("archived-source-evidence.json")
    date=datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    for x in load(PROOF)["revised"]:
        old,new=x["old"],x["new"]; row=items[old]; f=catalog[old]
        assert f["url"]==x["previous_image"]
        raw=fixed(f["url"]); blob=sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
        assert git("rev-parse",f"{base}:{old}").decode().strip()==blob
        archive[old]={"blob":blob,"pinned_image":f["url"],"source":row["source"],"note":"保留旧渐变版本及固定链接。"}
        f["url"]=BASE+asset+"/"+new
        row["path"]=new;row["previous_gradient_image"]=x["previous_image"]
        row["gradient_stops"]=x["stops"];row["gradient_style"]=x["mode"];row["treatment"]+="；"+x["mode"]+"。"+NOTE
        new_blob=git("rev-parse",f"{asset}:{new}").decode().strip()
        e["reviews"]["flag:"+f["name"]]={"fingerprint":slug([f["url"],new,new_blob]),"status":"source-only",
                                        "source":row["source"],"reviewed_on":date,"note":NOTE}
    book["description"]="Powered by CGC · 更新日期："+date
    write(MANIFEST,p);write("Flags.json",book);write(EVIDENCE,e);write("archived-source-evidence.json",archive)

if __name__=="__main__":
    p=ArgumentParser();s=p.add_subparsers(dest="cmd",required=True)
    q=s.add_parser("render");q.add_argument("--local-preview",action="store_true")
    q=s.add_parser("activate");q.add_argument("--asset",required=True);q.add_argument("--base",required=True)
    a=p.parse_args()
    if a.cmd=="render":render(a.local_preview)
    else:activate(a.asset,a.base)
