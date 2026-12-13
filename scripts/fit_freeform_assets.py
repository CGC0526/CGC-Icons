#!/usr/bin/env python3
"""Proportional fit for explicitly reviewed App silhouettes and nonflag strategy icons."""
import argparse
from datetime import datetime
from io import BytesIO
import json
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo

from PIL import Image
from reference_geometry import apple_original_geometry
from restore_app_icon import APP, BASE, EVIDENCE, HASH, asset_path, git_blob, slug

STABLE = "Stable/Index.json"
PROV = "Stable/Provenance.json"
ARCHIVE = "archived-source-evidence.json"
OUT = "IconSet/Qure-Color-Apps/Adaptive"
NOTE = "对照浅色和深色背景的小尺寸显示后，仅对原图等比缩放或微调视觉重心；保留轮廓、构形、配色和旧图地址。"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path,value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n", encoding="utf-8")


def git(*args):
    return subprocess.check_output(["git",*args])


def current():
    app,stable=read(APP),read(STABLE)
    return app,stable,{"apps":{r["icon_id"]:r for r in app["icons"]},
                       "stable":{r["id"]:r for r in stable["icons"]}}


def fixed_bytes(url):
    pin = url[len(BASE):].split("/",1)[0]
    return git("show",f"{pin}:{asset_path(url)}")


def select(db, key, item):
    typ,ident=key.split(":",1)
    row=db[typ][ident]
    if typ=="apps":
        if (apple_original_geometry(row) or row.get("parallel_frame_reference") or row.get("corner_box") or row.get("layout_profile") or row["catalog_section"]=="地区与地图策略图标"
            or any(x in row["name"] for x in ("旗帜","旗幟","国旗","國旗"))):
            raise ValueError(f"protected edges, or regional assets excluded: {key}")
        pin=row["url"]
    else:
        if ident.startswith("apple-") and "透明" not in row["name"]:
            raise ValueError("Apple strategy artwork retains its original proportions")
        if ident.startswith("flag-"):
            raise ValueError("published flags are excluded from this fit")
        pin=row["pinned_url"]
    if pin!=item["from"]:
        raise ValueError(f"release input is not the version reviewed: {key}")
    return typ,ident,row,pin


def fit(icon, scale, dx, dy):
    if (not (0.90<=scale<=1.165 and abs(dx)<=.055 and abs(dy)<=.055)
            or (scale==1 and dx==dy==0)):
        raise ValueError("only small optical edits are allowed")
    icon=icon.convert("RGBA")
    before=icon.getchannel("A")
    if before.getextrema()!=(0,255):
        raise ValueError("preserve a full-bleed or wholly translucent silhouette")
    w,h=icon.size
    bb=before.point(lambda q:255 if q>=128 else 0).getbbox()
    if not bb:
        raise ValueError("no visible silhouette")
    x,y,xx,yy=bb
    if scale > 1.11 and max((xx-x)/w,(yy-y)/h)*scale > .76:
        raise ValueError("larger corrections are reserved for clearly undersized artwork")
    X=lambda v:(v-w/2)*scale+w/2+dx*w
    Y=lambda v:(v-h/2)*scale+h/2+dy*h
    if not(0.8<=X(x)<X(xx)<=w-.8 and .8<=Y(y)<Y(yy)<=h-.8):
        raise ValueError("fitted silhouette would go through the safe canvas boundary")
    after=icon.transform(icon.size, Image.Transform.AFFINE, (
        1/scale,0,w/2-(w/2+dx*w)/scale,0,1/scale,h/2-(h/2+dy*h)/scale),
        Image.Resampling.BICUBIC,fillcolor=(0,0,0,0))
    a,b=before.histogram(),after.getchannel("A").histogram()
    ratio=sum(i*b[i] for i in range(256))/sum(i*a[i] for i in range(256))
    if abs(ratio-scale**2)>.035 or after.tobytes()==icon.tobytes():
        raise ValueError("lost or invalid artwork in optical transformation")
    return after


def render(config):
    _,_,db=current()
    for key,p in read(config).items():
        typ,ident,row,pin=select(db,key,p)
        raw=fixed_bytes(pin)
        with Image.open(BytesIO(raw),formats=("PNG",)) as img:
            if img.width!=img.height or getattr(img,"n_frames",1)!=1:
                raise ValueError("invalid original PNG")
            if typ=="stable" and (git_blob(raw)!=row["sha"] or Path(row["path"]).read_bytes()!=raw):
                raise ValueError("existing stable bytes do not match their fixed release")
            adjusted=fit(img,p["scale"],p["dx"],p["dy"])
        dst=Path(OUT)/typ/(ident+".png")
        if dst.exists():
            raise ValueError("will not overwrite an existing version")
        dst.parent.mkdir(parents=True,exist_ok=True)
        adjusted.save(dst,"PNG",compress_level=6)
        print(f'{key}: {p["scale"]:.3f} ({p["dx"]:+.3f},{p["dy"]:+.3f})')


def activate(plan,commit):
    if not HASH.fullmatch(commit) or git("rev-parse","HEAD").decode().strip()!=commit:
        raise ValueError("activate from the exact fixed asset commit")
    app,stable,db=current()
    evidence,provenance,archived=read(EVIDENCE),read(PROV),read(ARCHIVE)
    stamp=datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    for key,p in read(plan).items():
        typ,ident,row,old=select(db,key,p)
        path=f"{OUT}/{typ}/{ident}.png"
        data=git("show",f"{commit}:{path}")
        pin=BASE+commit+"/"+path
        digest=git_blob(data)
        if typ=="apps":
            prior=asset_path(old)
            if prior not in archived and Path(prior).read_bytes()==fixed_bytes(old):
                archived[prior]={"blob":git_blob(Path(prior).read_bytes()),"pinned_image":old,
                                 "source":row["source"],"note":"视觉比例微调前的同款固定图。"}
            row["url"]=pin
            row["treatment"]=(str(row.get("treatment") or "").rstrip("。；")+"；"+NOTE).lstrip("；")
            row["motif_fit"]={"previous_image":old,"scale":p["scale"],"dx_fraction":p["dx"],"dy_fraction":p["dy"],
                              "reason":p["reason"]}
            identity="app:"+row["name"]
            fingerprint=slug([pin,path,digest])
        else:
            if Path(row["path"]).read_bytes()!=fixed_bytes(old):
                raise ValueError("stable bytes changed before activation")
            history=provenance["icons"][ident]
            source=history[-1]
            if source["kind"]=="legacy-unverified":
                raise ValueError("keep unverified historical artwork unchanged")
            history.append({"artifact_sha":digest,"kind":source["kind"],
                "reference":source["reference"],"note":NOTE+" "+p["reason"]+" 上一版固定图："+old,
                "date":stamp,"previous_sha":row["sha"]})
            if source["reference"]:
                archived[path]={"blob":digest,"pinned_image":pin,"source":source["reference"],"note":p["reason"]}
            row.update(pinned_url=pin,sha=digest,source_type="repository-pinned")
            Path(row["path"]).write_bytes(data)
            identity="stable:"+ident
            fingerprint=slug([[pin,digest],row["path"],digest])
            # The new immutable PNG is also a physically retained repository
            # asset, distinct from the Stable mirror visited by the review gate.
            evidence["reviews"]["archive:"+path]={"fingerprint":slug([digest,path,digest]),
                "status":"source-only","source":old,"reviewed_on":stamp,"note":NOTE}
        evidence["reviews"][identity]={"fingerprint":fingerprint,"status":"source-only","source":old,
                                      "reviewed_on":stamp,"note":NOTE}
    write(APP,app)
    write(STABLE,stable)
    write(PROV,provenance)
    write(EVIDENCE,evidence)
    write(ARCHIVE,archived)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--plan",required=True)
    cmds=cli.add_subparsers(dest="mode",required=True)
    cmds.add_parser("render")
    ac=cmds.add_parser("activate")
    ac.add_argument("--asset-commit",required=True)
    opt=cli.parse_args()
    if opt.mode=="render":
        render(opt.plan)
    else:
        activate(opt.plan,opt.asset_commit)
