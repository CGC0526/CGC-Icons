#!/usr/bin/env python3
"""Stage source-bound artwork resolutions without changing old image paths."""
import argparse
from datetime import datetime
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from zoneinfo import ZoneInfo

from PIL import Image
from restore_app_icon import APP, BASE, EVIDENCE, HASH, asset_path, git_blob, slug
from reference_geometry import apple_original_geometry

PLAN="IconSet/Qure-Color-Apps/Reference-Geometry-Plan.json"
REFERENCE="IconSet/Qure-Color-Apps/Reference"
NEW_ID="app-apple-intelligence-white"
NEW_PATH=f"{REFERENCE}/AppleIntelligence-White.png"
NEW_NAME="Apple 智能 · 白底"
POLICY="catalog-policy.json"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path,v):
    Path(path).write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


def git(*args):
    return subprocess.check_output(["git",*args])


def fixed(pin):
    return git("show",f"{pin[len(BASE):].split('/',1)[0]}:{asset_path(pin)}")


def official_site(url):
    u=urlsplit(url)
    return (u.scheme=="https" and (u.hostname=="apple.com" or u.hostname.endswith((".apple.com",".mzstatic.com")))
            and not any((u.username,u.password,u.query,u.fragment,u.port)))


class AppleRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not official_site(newurl):
            raise ValueError("official reference redirected outside approved sources")
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def verified_stock(url,digest):
    if not official_site(url):
        raise ValueError("official source URL is not a direct Apple asset")
    local=os.environ.get("CGC_STOCK_CACHE")
    cached=(Path(local)/hashlib.sha256(url.encode()).hexdigest()) if local else None
    if cached and cached.is_file():
        raw=cached.read_bytes()
    else:
        with build_opener(AppleRedirects()).open(Request(url,headers={"User-Agent":"CGC-Icons reference verification"}),timeout=15) as f:
            raw=f.read(5*1024*1024+1)
    if len(raw)>5*1024*1024 or hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError("official reference bytes changed since review")
    return Image.open(BytesIO(raw)).convert("RGBA")


def exact_png(raw):
    a=Image.open(BytesIO(raw),formats=("PNG",))
    if a.width!=512 or a.height!=512 or getattr(a,"n_frames",1)!=1 or a.mode!="RGBA":
        raise ValueError("expected a static 512 px RGBA reference export")
    return a


def target_name(ident, mode=None):
    suffix="-FrameAligned" if mode=="frame-alpha" else ""
    return f"{REFERENCE}/{ident}{suffix}.png"


def render(plan):
    app={r["icon_id"]:r for r in read(APP)["icons"]}
    if plan.get("screenshot"):
        exact_png(Path(NEW_PATH).read_bytes())
    for ident,change in plan["edits"].items():
        row=app[ident]
        if row["url"]!=change["current"]:
            raise ValueError(f"review no longer matches current version: {ident}")
        kind=change["mode"]
        if kind in {"old-frame","old-motif","old-reference"}:
            previous=change["old"]
            raw=fixed(previous)
            path=asset_path(previous)
            exact_png(raw)
            if Path(path).is_file() and Path(path).read_bytes()==raw:
                print(f"reuse exact {ident} fixed URL")
                continue
            new=target_name(ident)
            if Path(new).exists():raise ValueError("existing reference asset cannot be replaced")
            Path(new).write_bytes(raw)
            continue
        if not apple_original_geometry(row):
            raise ValueError("Apple-only reference composition operation")
        source=exact_png(fixed(row["url"]))
        if kind=="pair-align":
            if "input" in change:
                source=exact_png(fixed(change["input"]))
            s,dx,dy=change["transform"]
            if not (.96<=s<=1.095 and abs(dx)<=6 and abs(dy)<=5):
                raise ValueError("unexpected pair registration")
            derivative=source.transform((512,512),Image.Transform.AFFINE,
                (s,0,256*(1-s)+dx,0,s,256*(1-s)+dy),Image.Resampling.BICUBIC,fillcolor=(0,0,0,0))
        elif kind=="frame-alpha":
            # Original paired perimeter while keeping the already registered RGB
            # (Apple source pixels extend across the complete current plate).
            original=exact_png(fixed(change["old"]))
            derivative=source.copy()
            derivative.putalpha(original.getchannel("A"))
        elif kind=="official-canvas":
            orig=verified_stock(change["official"],change["sha256"])
            if orig.width!=orig.height:
                raise ValueError("registered Apple source is not square")
            x,y,xx,yy=row["corner_box"]
            if xx-x!=yy-y:
                raise ValueError("plate is not square")
            resized=orig.convert("RGB").resize((xx-x,yy-y),Image.Resampling.LANCZOS)
            frozen=source.convert("RGB")
            frozen.paste(resized,(x,y))
            derivative=frozen.convert("RGBA")
            derivative.putalpha(source.getchannel("A"))
        else:
            raise ValueError("unknown geometry edit")
        new=Path(target_name(ident,kind))
        if new.exists(): raise ValueError("existing reference asset cannot be replaced")
        derivative.save(new,"PNG",compress_level=6)
        print(f"preserve native registration: {ident}")


def activate(p,commit):
    if not HASH.fullmatch(commit) or git("rev-parse","HEAD").decode().strip()!=commit:
        raise ValueError("use the fixed reviewed asset commit")
    manifest=read(APP);evidence=read(EVIDENCE);archived=read("archived-source-evidence.json")
    catalogs=read(POLICY)
    stamp=datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    def evidence_for(row,path,src,description):
        blob=git("rev-parse",f"{commit}:{path}").decode().strip()
        evidence["reviews"]["app:"+row["name"]]={"fingerprint":slug([row["url"],path,blob]),
            "status":"source-only","source":src,"reviewed_on":stamp,"note":description}
    for row in manifest["icons"]:
        ident=row["icon_id"]
        if ident not in p["edits"]:continue
        v=p["edits"][ident]
        old=row["url"]
        original_path=asset_path(old)
        if original_path not in archived and Path(original_path).read_bytes()==fixed(old):
            archived[original_path]={"blob":git_blob(Path(original_path).read_bytes()),"pinned_image":old,
                                     "source":row["source"],"note":"保留此次参考几何复核前的固定图。"}
        previous=v.get("old",v.get("anchor",old))
        if v["mode"].startswith("old-"):
            path=asset_path(previous)
            if Path(path).is_file() and Path(path).read_bytes()==fixed(previous):
                row["url"]=previous
            else:
                path=target_name(ident)
                row["url"]=BASE+commit+"/"+path
        else:
            path=target_name(ident,v["mode"])
            row["url"]=BASE+commit+"/"+path
        row.pop("motif_fit",None)
        row["reference_geometry"]={"reference_image":previous,"previous_image":old,
                                   "mode":v["mode"],"note":v["note"]}
        if "official" in v: row["reference_geometry"]["official_asset"]=v["official"]
        if "matched_plate_id" in v:
            row["reference_geometry"]["matched_plate"]=BASE+commit+"/"+target_name(v["matched_plate_id"])
        if "input" in v:
            row["reference_geometry"]["input_image"]=v["input"]
        if v["mode"] in {"old-frame","frame-alpha"}:
            for k in ("layout_profile","corner_box","corner_previous_image"):
                row.pop(k,None)
            row["parallel_frame_reference"]=previous
        row["treatment"]=v["note"]+"；上一版固定链接继续保留。"
        evidence_for(row,path,previous,v["note"])
    if p.get("screenshot"):
        if any(r["icon_id"]==NEW_ID or r["name"]==NEW_NAME for r in manifest["icons"]):
            raise ValueError("duplicate Apple Intelligence entry")
        pin=BASE+commit+"/"+NEW_PATH
        row={"app":"Apple Intelligence","name":NEW_NAME,"group":"办公工具","region":"海外",
             "style":"user-screenshot","source":"用户提供的 Apple 智能白底图标截图（仅使用底板图案）",
             "method":"owner-screenshot-native-icon-crop","size":512,"brand_family":"Apple",
             "source_size_px":[180,180],"catalog_section":"Apple","icon_id":NEW_ID,
             "reference_geometry":{"mode":"whole-screenshot-isotropic-crop","plate_bounds":[24,24,488,488],
                                   "note":"按 180×180 截图底板整图等比输出；不移动、不单独缩放环形标志。"},
             "treatment":"沿用截图原白底、圆角、虹环颜色和主体留白；只清除图标外部手机背景，再整图等比缩放。不是对官方版本的识别声明。",
             "url":pin}
        pos=max(i for i,r in enumerate(manifest["icons"]) if r["app"]=="Siri" and r["catalog_section"]=="Apple")
        manifest["icons"].insert(pos+1,row)
        catalogs["search_aliases_by_id"][NEW_ID]=["Apple智能","Apple Intelligence","苹果智能","白底虹环"]
        evidence_for(row,NEW_PATH,pin,"用户提供的同版 Apple 智能截图。仅裁出底板并等比导出，保留原版主体配比。")
    write(APP,manifest);write(EVIDENCE,evidence);write("archived-source-evidence.json",archived);write(POLICY,catalogs)


if __name__=="__main__":
    cmd=argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--plan",default=PLAN)
    s=cmd.add_subparsers(dest="cmd",required=True);s.add_parser("render")
    a=s.add_parser("activate");a.add_argument("--asset-commit",required=True)
    args=cmd.parse_args()
    p=read(args.plan)
    if args.cmd=="render":render(p)
    else:activate(p,args.asset_commit)
