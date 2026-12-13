#!/usr/bin/env python3
"""Apply individually reviewed optical adjustments inside existing continuous App plates."""
import argparse
from datetime import date
from io import BytesIO
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageFilter
from apple_photo_corner import PROFILE
from reference_geometry import apple_original_geometry
from restore_app_icon import APP, BASE, EVIDENCE, HASH, asset_path, git_blob, slug

TARGET = "IconSet/Qure-Color-Apps/Optical"
PLAN = "IconSet/Qure-Color-Apps/Optical-Fit.json"
NOTE = "深浅底 24／32 px 同类对照后，主体作等比微调；固定底板、外缘、品牌原色及旧链接。"


def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def write(p, value):
    Path(p).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def git(*args):
    return subprocess.check_output(["git", *args])


def adjust(image, box, motif, scale, dx, dy):
    if not (0.92 <= scale <= 1.10 and abs(dx) <= 8 and abs(dy) <= 8
            and (scale != 1 or dx or dy)):
        raise ValueError("fit must be a small, nonzero proportional adjustment")
    if image.mode != "RGBA":
        raise ValueError("expected RGBA source")
    x,y,xx,yy = box
    u,v,uu,vv = motif
    if not (0 < u < uu < 1 and 0 < v < vv < 1):
        raise ValueError("invalid reviewed motif bounds")
    sx,sy,ex,ey = (x+u*(xx-x),y+v*(yy-y),x+uu*(xx-x),y+vv*(yy-y))
    px,py = (sx+ex)/2,(sy+ey)/2
    tx,ty = px+dx,py+dy
    nw,nh = (ex-sx)*scale/2,(ey-sy)*scale/2
    ix,iy = int(min(sx,tx-nw))-8,int(min(sy,ty-nh))-8
    jx,jy = int(max(ex,tx+nw))+9,int(max(ey,ty+nh))+9
    # Feather only through the margin around the isolated mark, never next to the
    # tile edge or through the mark, its outline, cutouts or signature highlights.
    ax,ay = max(ix-27,x+17),max(iy-27,y+17)
    bx,by = min(jx+27,xx-17),min(jy+27,yy-17)
    if min(ix-ax,iy-ay,bx-jx,by-jy) < 12:
        raise ValueError("motif or its filter footprint would approach the plate edge")
    original_alpha = image.getchannel("A")
    base = np.asarray(original_alpha)
    if (base[iy:jy,ix:jx] < 250).any():
        raise ValueError("optical transform would cross an internal transparency or tile corner")
    def feather(n, l, u, a, b):
        c=np.arange(n,dtype=float)
        s=np.minimum(np.clip((c-a)/(l-a),0,1),np.clip((b-c)/(b-u),0,1))
        return s*s*(3-2*s)
    weight = np.multiply.outer(feather(image.height,iy,jy,ay,by),feather(image.width,ix,jx,ax,bx))
    transform=(1/scale,0,px-tx/scale,0,1/scale,py-ty/scale)
    opaque=original_alpha.point(lambda q:255 if q==255 else 0)
    destination=opaque.filter(ImageFilter.MinFilter(11))
    # Cubic sampling of RGB near the source's transparent corner can otherwise
    # pick up hidden black RGB even though we restore the output alpha afterward.
    source_support=opaque.filter(ImageFilter.MinFilter(7)).transform(
        image.size, Image.Transform.AFFINE, transform, Image.Resampling.NEAREST,fillcolor=0)
    weight[(np.asarray(destination)!=255)|(np.asarray(source_support)!=255)]=0
    matte = Image.fromarray(np.rint(weight*255).astype(np.uint8))
    rgb = image.convert("RGB")
    moved = rgb.transform(image.size, Image.Transform.AFFINE, transform, Image.Resampling.BICUBIC)
    out = Image.composite(moved,rgb,matte).convert("RGBA")
    out.putalpha(original_alpha)
    if out.tobytes()==image.tobytes():
        raise ValueError("transform did not change any visible motif pixels")
    return out


def planned(plan):
    config=read(plan)
    if not config or not isinstance(config,dict):
        raise ValueError("no explicitly reviewed choices")
    return config


def render(plan):
    picks=planned(plan)
    for row in read(APP)["icons"]:
        ident=row["icon_id"]
        if ident not in picks:
            continue
        p=picks.pop(ident)
        if apple_original_geometry(row) or row.get("parallel_frame_reference"):
            raise ValueError(f"reference-locked geometry: {ident}")
        if row.get("layout_profile")!=PROFILE or row["url"]!=p["from"]:
            raise ValueError(f"current source is not the exact reviewed tile: {ident}")
        local=asset_path(row["url"])
        pin=row["url"][len(BASE):].split("/",1)[0]
        raw=git("show",f"{pin}:{local}")
        if Path(local).read_bytes()!=raw:
            raise ValueError("source worktree bytes disagree with the fixed published PNG")
        with Image.open(BytesIO(raw),formats=("PNG",)) as im:
            out=adjust(im,row["corner_box"],p["motif"],p["scale"],p["dx"],p["dy"])
        dst=Path(TARGET)/(ident+".png")
        if dst.exists():raise ValueError("will not overwrite an existing prepared asset")
        dst.parent.mkdir(parents=True,exist_ok=True)
        out.save(dst,"PNG",compress_level=6)
        print(f'{ident}: {p["scale"]:.3f} ({p["dx"]:+d},{p["dy"]:+d})')
    if picks:
        raise ValueError(f"missing reviewed rows: {', '.join(picks)}")


def activate(commit, plan):
    if not HASH.fullmatch(commit) or git("rev-parse","HEAD").decode().strip()!=commit:
        raise ValueError("check out the fixed asset commit before applying the index")
    picks=planned(plan)
    manifest,evidence,archive=read(APP),read(EVIDENCE),read("archived-source-evidence.json")
    for row in manifest["icons"]:
        ident=row["icon_id"]
        if ident not in picks:
            continue
        p=picks.pop(ident)
        previous=row["url"]
        if previous!=p["from"]:
            raise ValueError("planned source no longer current")
        local=asset_path(previous)
        if local not in archive:
            b=git_blob(Path(local).read_bytes())
            oldpin=previous[len(BASE):].split("/",1)[0]
            if git("rev-parse",f"{oldpin}:{local}").decode().strip()==b:
                archive[local]={"blob":b,"pinned_image":previous,"source":row["source"],
                                "note":"主体自适应前的同款连续圆角。"}
        path=f"{TARGET}/{ident}.png"
        blob=git("rev-parse",f"{commit}:{path}").decode().strip()
        url=BASE+commit+"/"+path
        row["url"]=url
        row["treatment"]=str(row.get("treatment","")).rstrip("。；")+"；"+NOTE
        row["motif_fit"]={"previous_image":previous,"scale":p["scale"],"dx":p["dx"],"dy":p["dy"],"motif_box":p["motif"],"reason":p["reason"]}
        evidence["reviews"]["app:"+row["name"]]={"fingerprint":slug([url,path,blob]),"status":"source-only",
            "source":previous,"reviewed_on":date.today().isoformat(),"note":NOTE}
    if picks:
        raise ValueError("missing rows at activation")
    write(APP,manifest)
    write(EVIDENCE,evidence)
    write("archived-source-evidence.json",archive)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan",default=PLAN,help="explicitly reviewed per-icon version and fit parameters")
    sub=parser.add_subparsers(dest="mode",required=True)
    sub.add_parser("render")
    ac=sub.add_parser("activate")
    ac.add_argument("--asset-commit",required=True)
    args=parser.parse_args()
    if args.mode=="render":
        render(args.plan)
    else:
        activate(args.asset_commit,args.plan)
