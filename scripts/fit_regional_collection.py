"""Match the existing flag canvas, safely scale badges and transparent maps."""
from argparse import ArgumentParser
from collections import Counter
from datetime import datetime
from hashlib import sha1
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
from PIL import Image, ImageDraw
from build_regional_variants import AREA, ASSET, BASE, MANIFEST, fixed, git, load, write
from finalize_map_silhouettes import qa, box_alpha
from check_artwork_changes import EVIDENCE, image_path, slug

PROOF=f"{AREA}/Regional-Optical-Fit.json"
OUT=f"{ASSET}/Aligned"
MAP_SCALE=1.055
CANVAS=288

def bounds(im):
    return im.getchannel("A").point(lambda a:255 if a>=128 else 0).getbbox()

def warp(im,s,source,target):
    cx,cy=source; x,y=target
    return im.transform((CANVAS,CANVAS),Image.Transform.AFFINE,
                        (1/s,0,cx-x/s,0,1/s,cy-y/s),
                        Image.Resampling.BICUBIC,fillcolor=(0,0,0,0))

def badge_fit(im,target):
    a,b,c,d=bounds(im);x,y,z,w=target
    p=((a+c)/2,(b+d)/2);q=((x+z)/2,(y+w)/2)
    sx=(z-x)/(c-a);sy=(w-y)/(d-b)
    assert abs(sx/sy-1)<.013
    midpoint=(sx+sy)/2
    best=None
    for step in [0,1,-1,2,-2,3,-3,4,-4,5,-5,6,-6]:
        factor=midpoint+step*.001
        candidate=warp(im,factor,p,q);before=bounds(candidate)
        score=sum(abs(g-h) for g,h in zip(before,target))
        if best is None or score<best[0]:best=(score,candidate,factor)
        if score==0:break
    assert best and best[0]<=2,(target,bounds(im),best[0] if best else None)
    return best[1],best[2]

def narrow_badge(im,target):
    # Nepal's naturally narrow flag is the one size exception. Adapt the
    # backing separately, then place the original letters with one scale.
    l,t,r,b=bounds(im);x,y,z,w=target; ss=4
    old=np.asarray(im,dtype=float)
    left=round(l+(r-l)*.17)
    right=round(r-(r-l)*.17)
    samples=np.column_stack([old[:,left,:3],old[:,right,:3]]).reshape(288,2,3)
    bg=np.minimum(samples[:,0,:],samples[:,1,:])
    Y0,Y1=round(t+(b-t)*.14),round(b-(b-t)*.14)
    X0,X1=l+15,r-15
    sub=old[Y0:Y1,X0:X1,:3]
    field=bg[Y0:Y1,None,:]
    white=255-field
    coverage=np.sum((sub-field)*white,axis=2)/np.maximum(1,np.sum(white*white,axis=2))
    mask=Image.fromarray(np.rint(np.clip((coverage-.035)/.965,0,1)*255).astype(np.uint8))
    glyph=mask.crop(mask.getbbox())
    f=min(1,(z-x-24)/glyph.width,(w-y-36)/glyph.height)
    glyph=glyph.resize((round(glyph.width*f*ss),round(glyph.height*f*ss)),Image.Resampling.LANCZOS)
    plate=Image.new("RGBA",(288*ss,288*ss))
    clip=Image.new("L",plate.size)
    ImageDraw.Draw(clip).rounded_rectangle((x*ss,y*ss,z*ss-1,w*ss-1),radius=24*ss,fill=255)
    layer=Image.new("RGB",plate.size);d0=ImageDraw.Draw(layer)
    for yy in range(y*ss,w*ss):
        old_y=min(b-1,max(t,round(t+(yy/ss-y)*(b-t)/(w-y))))
        d0.line((x*ss,yy,z*ss-1,yy),fill=tuple(int(c) for c in bg[old_y]))
    plate.paste(layer,(0,0),clip)
    plate.paste((255,255,255,255),(((x+z)*ss-glyph.width)//2,((y+w)*ss-glyph.height)//2),glyph)
    out=plate.resize((288,288),Image.Resampling.LANCZOS)
    assert bounds(out)==target,(bounds(out),target)
    return out,f

def render(local):
    p=load(MANIFEST)
    book={image_path(x["url"]):x for x in load("Flags.json")["icons"]}
    flags={name:row for name,row in book.items() if name.startswith(f"{AREA}/Flags/")}
    dims=Counter(bounds(Image.open(BytesIO(fixed(row["url"],local))).convert("RGBA")) for row in flags.values())
    normal,count=dims.most_common(1)[0]
    assert len(flags)==270 and count==269 and normal==(3,43,285,245)
    plan=[]
    for row in p["icons"]:
        old=row["path"]; existing=book[old]
        before=Image.open(BytesIO(fixed(existing["url"],local))).convert("RGBA")
        assert before.size==(CANVAS,CANVAS)
        if row["catalog_section"]=="地区缩写":
            target=normal
            if row.get("code")=="NP":
                target=bounds(Image.open(BytesIO(fixed(flags[f"{AREA}/Flags/NP.png"]["url"],local))).convert("RGBA"))
                result,factor=narrow_badge(before,target)
                note="以尼泊尔原旗面的窄幅外接宽高为准，单独适配圆角底板；NP 字形保持等比，旗面不变。"
            else:
                result,factor=badge_fit(before,target)
                note="缩写底板对齐标准旗面的 282×202 可见边界，整图等比处理，保留字形、圆角风格与配色。"
        elif row["catalog_section"]=="地图轮廓":
            edge=max(abs(x-CANVAS/2) for x in box_alpha(before.getchannel("A")))
            factor=min(MAP_SCALE,125/max(1,edge))
            assert factor>=1.025,(row["name"],factor)
            result=warp(before,factor,(CANVAS/2,CANVAS/2),(CANVAS/2,CANVAS/2))
            qa(result,row["name"])
            assert result.getchannel("A").histogram()[0]>.59*CANVAS**2
            note=f"透明地图在原视觉适配基础上等比放大 {(factor-1)*100:.1f}%；保持安全留白，不加底板，不改变色调或轮廓比例。"
        else:raise ValueError(row["name"])
        new=f"{OUT}/{Path(old).name}"
        file=Path(new);file.parent.mkdir(exist_ok=True,parents=True)
        assert local or not file.exists(),file
        assert result.size==(CANVAS,CANVAS) and result.getpixel((0,0))[3]==0
        result.save(file,compress_level=8)
        plan.append({"name":row["name"],"category":row["catalog_section"],"old":old,"new":new,"previous_image":existing["url"],
          "previous_bounds":bounds(before),"current_bounds":bounds(result),"uniform_scale":round(factor,5),"note":note})
    c=Counter(x["category"] for x in plan)
    assert c=={"地区缩写":271,"地图轮廓":270},c
    assert len({x["new"] for x in plan})==len(plan)
    print("Code sizes:",Counter(tuple(x["current_bounds"]) for x in plan if x["category"]=="地区缩写"))
    write(PROOF,{"version":1,"standard_flag_bounds":normal,"flag_geometry_exception":"NP","map_uniform_increase":MAP_SCALE,"entries":plan})

def activate(asset,base):
    assert git("rev-parse","HEAD").decode().strip()==asset
    p=load(MANIFEST);source={r["path"]:r for r in p["icons"]}
    book=load("Flags.json");catalog={image_path(r["url"]):r for r in book["icons"]}
    e=load(EVIDENCE); archive=load("archived-source-evidence.json")
    today=datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    for x in load(PROOF)["entries"]:
        old,new=x["old"],x["new"]; src=source[old]; f=catalog[old]
        assert f["url"]==x["previous_image"]
        raw=fixed(f["url"]); blob=sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
        assert git("rev-parse",f"{base}:{old}").decode().strip()==blob
        archive[old]={"blob":blob,"pinned_image":f["url"],"source":src["source"],"note":"上一尺寸版本与固定链接保留。"}
        f["url"]=BASE+asset+"/"+new
        src["path"]=new;src["previous_fit_image"]=x["previous_image"]
        src["optical_fit"]={"visible_bounds":x["current_bounds"],"uniform_scale":x["uniform_scale"]}
        src["treatment"]+="；"+x["note"]
        new_blob=git("rev-parse",f"{asset}:{new}").decode().strip()
        e["reviews"]["flag:"+f["name"]]={"fingerprint":slug([f["url"],new,new_blob]),"status":"source-only",
                                        "source":src["source"],"reviewed_on":today,"note":x["note"]}
    book["description"]="Powered by CGC · 更新日期："+today
    write(MANIFEST,p);write("Flags.json",book);write(EVIDENCE,e);write("archived-source-evidence.json",archive)

if __name__=="__main__":
    p=ArgumentParser();s=p.add_subparsers(dest="cmd",required=True)
    r=s.add_parser("render");r.add_argument("--local-preview",action="store_true")
    a=s.add_parser("activate");a.add_argument("--base",required=True);a.add_argument("--asset",required=True)
    q=p.parse_args()
    if q.cmd=="render":render(q.local_preview)
    else:activate(q.asset,q.base)
