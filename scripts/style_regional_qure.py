#!/usr/bin/env python3
"""Style-only pass: Qure vertical color profiles without retouching any geometry."""
import argparse
from colorsys import hsv_to_rgb, rgb_to_hsv
from datetime import datetime
from hashlib import sha1, sha256
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
from PIL import Image, ImageDraw
from build_regional_variants import AREA, BASE, MANIFEST, git, load, rgb_hex, write
from catalog_identity import FLAG_REGISTRY, regional_asset
from check_artwork_changes import EVIDENCE, image_path, slug
from finalize_map_silhouettes import box_alpha

W=288
BOOK="Flags.json"
BADGE="地区缩写"
MAP="地图轮廓"
REFERENCE="https://github.com/Koolson/Qure/blob/b16b260625f873266f6a6a9b88710132774997b8/Other/QureColor-Area.json"
US="美国地图 · Qure.png"
CN="中国地图 · Qure.png"

def rgb(value):
    return np.array([int(value[i:i+2],16) for i in (1,3,5)],dtype=np.float64)

def palette_rows(img, badge):
    px=np.asarray(img);a=px[:,:,3];b=box_alpha(img.getchannel("A"))
    if badge:
        # Side columns contain only the plate; glyphs stay in the original raster.
        indices=np.r_[20:36,252:268]
        bg=np.median(px[:,indices,:3],axis=1)
        anchor=np.median(bg[126:162],axis=0)
    else:
        ys,xs=np.where(a>=240)
        lo,hi=np.quantile(ys,[.38,.64])
        keep=(ys>=lo)&(ys<=hi)
        anchor=np.median(px[ys[keep],xs[keep],:3],axis=0)
    return px,a,b,anchor

def rgb_from(h,s,v):
    return hsv_to_rgb(h%1,min(1,max(0,s)),min(1,max(0,v)))

def shared_stops(anchor, flag=None):
    h,s,v=rgb_to_hsv(*np.asarray(anchor)/255)
    if flag is not None:
        fh,fs,fv=rgb_to_hsv(*flag/255)
        if fs>.25:
            dh=(fh-h+.5)%1-.5;h+=float(np.clip(dh*.64,-.026,.026))
            s=max(s,min(.9,fs)*.80)
        # Amber tends to get muddy when contrast is pushed by reducing V.
        # Recover a little of the actual flag's hue/brightness without bleaching it.
        v+=float(np.clip((fv-v)*(.34 if .055<h<.17 else .17),-.022,.083))
    h%=1
    amber=(.052<h<.162 and s>.28)
    blue=(.53<h<.73 and s>.26)
    # Keep this as an adjustment, not a destructive palette substitution.
    v=float(np.clip(v+.015,.40,.88))
    bump=.155 if amber else .131
    fall=.183 if blue or amber else .157
    return np.asarray([rgb_from(h-(.010 if blue else -.008 if amber else 0),s-.105,v+bump),
                       rgb_from(h,s,v),
                       rgb_from(h+(.024 if blue else -.012 if amber else 0),s+.12,v-fall)])*255

def reference_stops(img):
    p=np.asarray(img);a=p[:,:,3];b=box_alpha(img.getchannel("A"));y=np.arange(W)
    stops=[]
    for f in (.035,.51,.965):
        i=b[1]+f*(b[3]-b[1]-1)
        sample=p[np.logical_and(a>=238,(abs(y-i)<=5)[:,None]),:3]
        if not len(sample):
            iy,ix=np.nonzero(a>=238); q=np.quantile(iy,f)
            sample=p[iy[np.abs(iy-q)<=5],ix[np.abs(iy-q)<=5],:3]
        stops.append(np.median(sample,axis=0))
    return np.array(stops)

def lines(stops,b):
    t=(np.arange(W)-b[1])/max(1,b[3]-b[1]-1)
    # A smooth almost-linear progression with one shared midpoint, no seam.
    t=np.clip(t,0,1)
    t=.90*t+.10*t*t*(3-2*t)
    return np.column_stack([np.interp(t,[0,.51,1],stops[:,i]) for i in range(3)])

def style_badge(img,stops):
    px,a,b,_=palette_rows(img,True)
    field=lines(stops,b)
    s=np.r_[24:41,246:264]
    plate=np.median(px[:,s,:3],axis=1)
    old_white=np.full(W,np.nan)
    mid=px[:,45:243,:3]; lo=mid.min(2);hi=mid.max(2)
    for y in range(b[1]+8,b[3]-8):
        ink=(hi[y]-lo[y]<=7)&(lo[y]>195)&(px[y,45:243,3]>=245)
        if ink.sum()>=7:
            p=np.median(mid[y,ink,:])
            if p>plate[y].max()+7:old_white[y]=p
    idx=np.flatnonzero(np.isfinite(old_white))
    if len(idx)>15:
        white=np.interp(np.arange(W),idx,old_white[idx])
    else:
        white=np.full(W,252.)
    base=plate[:,None,:]
    vector=white[:,None,None]-base
    den=np.square(vector).sum(2)
    t=np.clip(((px[:,:,:3]-base)*vector).sum(2)/np.maximum(den,1),0,1)
    # Geometry is not resampled. Use the old glyph coverage in the old pixels.
    # Only normalize tiny noise outside the old central ink area.
    t[:,:28]=0;t[:,260:]=0
    t[:b[1]+7]=0;t[b[3]-7:]=0
    t[t<.015]=0
    warmwhite=np.interp(np.arange(W),[b[1]+30,b[3]-28],[247,232])
    out=np.empty_like(px)
    out[:,:,:3]=np.clip(np.rint(field[:,None,:]*(1-t[:,:,None])+warmwhite[:,None,None]*t[:,:,None]),0,255)
    out[:,:,3]=a
    out[a==0,:3]=0
    assert np.count_nonzero(t>.8)>180
    return Image.fromarray(out),int(np.count_nonzero(t>.8))

def style_map(img,stops):
    px,a,b,_=palette_rows(img,False)
    w,h=b[2]-b[0],b[3]-b[1]
    delicate=min(w,h)/max(w,h)<.43 or a.sum()/255/(w*h)<.24
    c=stops.copy()
    if delicate:
        # Same hues and direction, softer low stop for water/shoreline details.
        c[0]=.90*c[0]+.10*c[1]
        c[2]=.57*c[2]+.43*c[1]
    def tinted(c):
        out=np.empty_like(px)
        out[:,:,:3]=np.rint(lines(c,b))[:,None,:]
        out[:,:,3]=a
        out[a==0,:3]=0
        return Image.fromarray(out)

    def visible(im):
        counts=[]
        for n in (24,32):
            thumb=im.resize((n,n),Image.Resampling.LANCZOS)
            for bg in (255,37):
                tile=Image.new("RGBA",thumb.size,(bg,bg,bg,255))
                tile.alpha_composite(thumb)
                err=np.abs(np.asarray(tile)[:,:,:3].astype(int)-bg)
                counts.append(np.count_nonzero(err.max(2)>=32))
        return np.asarray(counts)

    original=visible(img)
    bound=np.minimum(.79*original,original-3)
    out=tinted(c)
    if np.any(visible(out)<bound):
        # Instead of closing dark gaps or enlarging islands, recover visibility
        # from the last approved shoreline treatment.
        readback=reference_stops(img)
        for weight in (.2,.4,.6,.8,1.):
            q=(1-weight)*c+weight*readback
            candidate=tinted(q)
            if np.all(visible(candidate)>=bound):
                out,c=candidate,q
                break
        else:
            raise ValueError("Map visibility would regress")
    return out,c


def sha_git(raw):
    return sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()

def contact(rows,out):
    s=Image.new("RGB",(7*137,((len(rows)+6)//7)*121),(239,239,240))
    d=ImageDraw.Draw(s)
    for n,(name,old,new) in enumerate(rows):
        x=n%7*137+6;y=n//7*121+3
        for j,src in enumerate((old,new)):
            for k,bg in enumerate(((255,255,255),(38,38,40))):
                tile=Image.new("RGBA",(51,45),bg+(255,))
                thumb=src.resize((46,46),Image.Resampling.LANCZOS)
                tile.alpha_composite(thumb,(2,-1))
                s.paste(tile.convert("RGB"),(x+56*j,y+46*k))
        d.text((x,y+94),name,fill="black")
    s.save(out)

def render(temp):
    manifest=load(MANIFEST)["icons"]; current={image_path(x["url"]):x for x in load(BOOK)["icons"]}
    badges=[r for r in manifest if r["catalog_section"]==BADGE]
    maps=[r for r in manifest if r["catalog_section"]==MAP]
    assert len(badges)==271 and len(maps)==268
    def local(r):
        path=Path(r["path"]);im=Image.open(path).convert("RGBA")
        assert im.size==(W,W)
        return im
    palette={code:reference_stops(local(next(r for r in maps if r["name"]==n)))
             for code,n in (("US",US),("CN",CN))}
    plan=[]; examples={BADGE:[],MAP:[]}; keep=[]
    for r in badges+maps:
        name=r["name"];old=r["path"];cat=r["catalog_section"];is_code=cat==BADGE
        img=local(r)
        k=(r.get("code") if is_code else r.get("region_code"))
        if is_code:
            _,_,_,anchor=palette_rows(img,True)
            flag=rgb(r["plate_reference_color"]) if r.get("plate_reference_color") else None
            colors=palette.get(k)
            if colors is None:
                colors=shared_stops(anchor,flag)
                if k:palette[k]=colors
            out,c=style_badge(img,colors)
        else:
            if r.get("source_collection")=="Qure Color" or name in {US,CN}:
                keep.append(name);continue
            _,_,_,anchor=palette_rows(img,False)
            colors=palette[k] if k in palette else shared_stops(anchor)
            out,colors=style_map(img,colors)
        alpha=img.getchannel("A").tobytes()
        assert out.getchannel("A").tobytes()==alpha and out.size==img.size
        assert out.tobytes()!=img.tobytes()
        p=Path(AREA)/"Regional"/"QureUnified"/("Codes" if is_code else "Maps")/Path(old).name
        p.parent.mkdir(exist_ok=True,parents=True)
        out.save(p,compress_level=8)
        plan.append({"name":name,"old":old,"new":str(p),"pin":current[old]["url"],"kind":cat,
                     "stops":[rgb_hex(np.rint(c).astype(int)) for c in colors],"alpha_sha256":sha256(alpha).hexdigest()})
        examples[cat].append((Path(old).stem,img,out))
    assert len({e["new"] for e in plan})==len(plan)
    for cat,prefix in ((BADGE,"codes"),(MAP,"maps")):
        for i in range(0,len(examples[cat]),56):
            contact(examples[cat][i:i+56],temp/f"{prefix}-{i//56}.png")
    write(temp/"plan.json",plan)
    print(f"{len(examples[BADGE])} abbreviations, {len(examples[MAP])} maps styled, {len(keep)} existing Qure maps retained.")

def activate(temp,asset,base):
    plan=load(temp/"plan.json")
    catalog=load(BOOK); rows=load(MANIFEST)
    by_path={image_path(r["url"]):r for r in catalog["icons"]};meta={r["path"]:r for r in rows["icons"]}
    policy=load("catalog-policy.json"); evidence=load(EVIDENCE); archive=load("archived-source-evidence.json")
    ids={p:i for i,p in policy[FLAG_REGISTRY].items()}
    today=datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    for x in plan:
        p,q=x["old"],x["new"];row=by_path[p];record=meta[p];pin=row["url"]
        assert pin==x["pin"] and row["name"]==x["name"]
        raw=Path(p).read_bytes()
        assert git("rev-parse",f"{base}:{p}").decode().strip()==sha_git(raw)
        assert sha256(Image.open(q).getchannel("A").tobytes()).hexdigest()==x["alpha_sha256"]
        archive[p]={"blob":sha_git(raw),"pinned_image":pin,"source":record["source"],"note":"上一配色及固定链接保留。"}
        identity=ids[regional_asset(row)]
        row["url"]=BASE+asset+"/"+q;policy[FLAG_REGISTRY][identity]=regional_asset(row);record["path"]=q
        record["previous_unified_style_image"]=pin
        record["qure_style_reference"]=REFERENCE
        record["qure_unified_stops"]=x["stops"]
        note=("统一为 Qure 式纵向渐变，字面作浅白到柔白过渡；保留旗帜色系、原字形位置和原底板轮廓。"
              if x["kind"]==BADGE else "与同地区缩写共用色系和明暗方向，细长或碎岛降低暗部反差；原地图透明轮廓逐像素保留。")
        record["treatment"]+="；"+note
        blob=git("rev-parse",f"{asset}:{q}").decode().strip()
        evidence["reviews"]["flag:"+row["name"]]={"fingerprint":slug([row["url"],q,blob]),"status":"source-only",
            "source":record["source"],"reviewed_on":today,"note":note}
    catalog["description"]="Powered by CGC · 更新日期："+today
    for p,data in ((BOOK,catalog),(MANIFEST,rows),("catalog-policy.json",policy),(EVIDENCE,evidence),("archived-source-evidence.json",archive)):
        write(p,data)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["render","activate"]);parser.add_argument("--workspace",type=Path,required=True)
    parser.add_argument("--asset");parser.add_argument("--base")
    a=parser.parse_args()
    a.workspace.mkdir(parents=True,exist_ok=True)
    if a.mode=="render":
        render(a.workspace)
    elif a.asset and a.base:
        activate(a.workspace,a.asset,a.base)
    else:
        parser.error("activate requires --asset and --base")
