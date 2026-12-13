#!/usr/bin/env python3
"""Audit existing App variants and adapt only confidently identified square plates."""
import argparse
from collections import Counter
from datetime import date
from functools import lru_cache
from io import BytesIO
import json
from pathlib import Path
import subprocess
from urllib.parse import quote

import numpy as np
from PIL import Image, ImageDraw
from reference_geometry import apple_original_geometry
from apple_photo_corner import PROFILE, STENCIL_PROFILE, CANONICAL_BOX, mask, patches
from restore_app_icon import APP, EVIDENCE, BASE, HASH, asset_path, git_blob, slug

ROOT = Path(__file__).resolve().parents[1]
DEST = "IconSet/Qure-Color-Apps/Continuous"
SCOPE = {"通用策略图标", "地区与地图策略图标", "趣味策略图标", "网络服务商图标"}
NOTE = "按用户提供的清晰样板统一连续圆角；保留原有底板外接尺寸、品牌配色、主体构图及上一版固定链接。"
OVERRIDES = "IconSet/Qure-Color-Apps/Continuous-Corner-Review.json"


def read(path):
    return json.loads(Path(path).read_text())


def write(path, doc):
    Path(path).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def trees(ref):
    out = {}
    for l in git("ls-tree", "-r", "-z", ref, "IconSet").split(b"\0"):
        if l:
            m, p = l.split(b"\t")
            out[p.decode()] = m.split()[-1].decode()
    return out


@lru_cache(maxsize=1)
def models():
    candidates = []
    for r in range(0, 49, 2):
        im = Image.new("L", (96, 96))
        ImageDraw.Draw(im).rounded_rectangle((0, 0, 95, 95), radius=r, fill=255)
        candidates.append((r, np.asarray(im) >= 128))
    candidates.append((-1, np.asarray(mask((96, 96), (0, 0, 96, 96))) >= 128))
    return candidates


def classify(row, a):
    if row["catalog_section"] in SCOPE:
        return "strategy", None
    if "transparent" in row["style"] or row.get("variant") == "透明":
        return "transparent", None
    ys, xs = np.where(a >= 128)
    if not len(ys):
        return "empty", None
    x, y, xx, yy = map(int, (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    w, h = xx - x, yy - y
    box = (x, y, xx, yy)
    if min(w, h) < 40 or abs(w - h) > max(3, min(w, h) * .02):
        return "asymmetric", box
    s = np.asarray(Image.fromarray(a[y:yy, x:xx]).resize((96, 96), Image.Resampling.BILINEAR)) >= 128
    if not s[15:81, 15:81].all():
        return "not-solid", box
    if s.all():
        return "square", box
    if (s != s[:, ::-1]).mean() > .025 or (s != s[::-1, :]).mean() > .025:
        return "asymmetric", box
    err, r = min(((s != model).mean(), r) for r, model in models())
    if err > .012:
        return "irregular", box
    if r >= 36:
        return "circle", box
    return "rounded", box


def exterior_of_convex_plate(a):
    """Protect negative-space artwork, including holes open to a straight edge."""
    ys, xs = np.where(a >= 128)
    xmin, xmax = np.full(a.shape[0], a.shape[1]), np.full(a.shape[0], -1)
    np.minimum.at(xmin, ys, xs)
    np.maximum.at(xmax, ys, xs)
    points = sorted({(int(x), int(y)) for y in np.where(xmax >= 0)[0] for x in (xmin[y], xmax[y])})
    def chain(points):
        out = []
        for x,y in points:
            while len(out) >= 2:
                ux,uy = out[-2]
                vx,vy = out[-1]
                if (vx-ux)*(y-uy) > (vy-uy)*(x-ux):
                    break
                out.pop()
            out.append((x,y))
        return out[:-1]
    solid = Image.new("1", (a.shape[1],a.shape[0]))
    ImageDraw.Draw(solid).polygon(chain(points)+chain(reversed(points)), fill=1)
    return ~np.asarray(solid)


def apply_mask(rgba, box, stencil=False):
    arr = np.array(rgba)
    original = arr[:, :, 3].copy()
    expected = np.asarray(mask(rgba.size, box))
    if stencil:
        allowed = np.zeros(original.shape, dtype=bool)
        for x, y, xx, yy in patches(box):
            allowed[y:yy,x:xx] = True
        exterior = exterior_of_convex_plate(original)
        target = np.where(allowed & exterior, expected, np.where(allowed, np.minimum(original, expected), original))
    else:
        target = expected
    if np.array_equal(original, target):
        return None
    # Never invent colors inside the design. Fill only the immediate exposed
    # plate perimeter with the closest fully opaque pixel in its row or column.
    need = (target > 0) & (original < 250)
    if stencil:
        need &= target > original
    if need.any():
        opaque = original >= 250
        y, x = np.where(need)
        row, col = np.indices(original.shape)
        lx = np.maximum.accumulate(np.where(opaque, col, -10000), axis=1)[y, x]
        rx = np.minimum.accumulate(np.where(opaque, col, 10000)[:, ::-1], axis=1)[:, ::-1][y, x]
        ty = np.maximum.accumulate(np.where(opaque, row, -10000), axis=0)[y, x]
        by = np.minimum.accumulate(np.where(opaque, row, 10000)[::-1, :], axis=0)[::-1, :][y, x]
        dist = np.stack((x-lx, rx-x, y-ty, by-y), axis=1)
        best = dist.argmin(axis=1)
        max_fill = max(12, round(min(box[2]-box[0], box[3]-box[1]) * .05))
        if np.any(np.take_along_axis(dist, best[:, None], axis=1) > max_fill):
            bad = np.take_along_axis(dist, best[:, None], axis=1)[:, 0] > max_fill
            if not stencil:
                raise ValueError("replacement would expose too much unverified background")
            target[y[bad],x[bad]] = original[y[bad],x[bad]]
            y,x,lx,rx,ty,by,best = [v[~bad] for v in (y,x,lx,rx,ty,by,best)]
        src_y = np.choose(best, (y, y, ty, by))
        src_x = np.choose(best, (lx, rx, x, x))
        arr[y, x, :3] = arr[src_y, src_x, :3]
    arr[:, :, 3] = target
    arr[target == 0, :3] = 0
    return Image.fromarray(arr)


def render(output, preview=None):
    rows = read(APP)["icons"]
    config = read(OVERRIDES) if Path(OVERRIDES).exists() else {}
    commit_trees = {}
    head = trees("HEAD")
    images = {}
    included, audit = [], Counter()
    for row in rows:
        ident, url = row["icon_id"], row["url"]
        path, pin = asset_path(url), url[len(BASE):].split("/", 1)[0]
        if pin not in commit_trees:
            commit_trees[pin] = trees(pin)
        digest = commit_trees[pin][path]
        data = Path(path).read_bytes() if head.get(path) == digest else git("cat-file", "blob", digest)
        if git_blob(data) != digest:
            raise ValueError(f"exact input blob mismatch: {ident}")
        with Image.open(BytesIO(data), formats=("PNG",)) as original:
            if getattr(original, "n_frames", 1) != 1 or original.width != row["size"] or original.width != original.height:
                raise ValueError(f"invalid original image: {ident}")
            original = original.convert("RGBA")
        if apple_original_geometry(row) or row.get("parallel_frame_reference"):
            audit["reference-locked"] += 1
            continue
        k, box = classify(row, np.asarray(original)[:, :, 3])
        stencil = False
        if ident in config:
            selection = config[ident]
            if selection["action"] == "keep":
                k = "reviewed-keep"
            elif k not in {"strategy", "transparent"}:
                k = "rounded"
                box = tuple(selection.get("box", box))
                stencil = selection["action"] == "stencil"
            else:
                raise ValueError("override cannot apply a plate to strategy or transparent")
        if row.get("layout_profile") == "CGC-Round-464-R104":
            if k not in {"square", "rounded"}:
                raise ValueError(f"registered square was missed: {ident}")
            box = CANONICAL_BOX
        if k not in {"square", "rounded"}:
            audit[k] += 1
            continue
        try:
            updated = apply_mask(original, box, stencil)
        except ValueError:
            audit["preserved-unsafe-fill"] += 1
            print(f"Strict edge review required: {ident}", flush=True)
            continue
        if updated is None:
            audit["already-exact"] += 1
            continue
        rel = Path(DEST) / (ident + ".png")
        if rel.exists() or rel in images:
            raise ValueError(f"generated path already exists: {rel}")
        buf = BytesIO()
        updated.save(buf, "PNG", compress_level=6)
        result = buf.getvalue()
        rel.parent.mkdir(parents=True, exist_ok=True)
        rel.write_bytes(result)
        item = {"id": ident, "old": url, "path": rel.as_posix(), "box": box, "blob": git_blob(result), "stencil": stencil}
        included.append(item)
        audit["converted"] += 1
        if preview and (row["catalog_section"] not in images or row.get("layout_profile")):
            # Small, names-free contact sheets for group and deep/light comparisons.
            images.setdefault(row["catalog_section"], (original, updated))
    if set(config) - {r["icon_id"] for r in rows}:
        raise ValueError("unknown reviewed override")
    write(output, {"counts": dict(audit), "rows": included})
    print(dict(audit))
    if preview:
        line = 112
        canvas = Image.new("RGB", (448, ((len(images)+1)//2)*line), "#FFFFFF")
        for i, (a,b) in enumerate(images.values()):
            l,t=(i%2)*224,(i//2)*line
            canvas.paste("#1C1C1E", (l,t+72,l+224,t+112))
            for j, icon in enumerate((a,b)):
                tile=icon.resize((104,104),Image.Resampling.LANCZOS)
                canvas.paste(tile,(l+j*112+4,t+2),tile)
        canvas.save(preview)


def activate(plan, commit):
    if not HASH.fullmatch(commit) or git("rev-parse", "HEAD").decode().strip() != commit:
        raise ValueError("expected a full fixed asset commit checked out at HEAD")
    planned = read(plan)["rows"]
    by_id = {r["id"]: r for r in planned}
    if not planned or len(planned) != len(by_id):
        raise ValueError("empty or duplicate render plan")
    manifest, evidence, archived = read(APP), read(EVIDENCE), read("archived-source-evidence.json")
    current = trees(commit)
    for row in manifest["icons"]:
        change = by_id.pop(row["icon_id"], None)
        if not change:
            continue
        previous = row["url"]
        path = change["path"]
        if (previous != change["old"] or path != f"{DEST}/{row['icon_id']}.png"
                or current[path] != change["blob"]):
            raise ValueError("stale plan or wrong committed image")
        original = asset_path(previous)
        prev_pin = previous[len(BASE):].split("/", 1)[0]
        before = git("rev-parse", f"{prev_pin}:{original}").decode().strip()
        if before == current.get(original) and original not in archived:
            archived[original] = {"blob": before, "pinned_image": previous,
                                  "source": row["source"], "note": "圆角统一前发布的同款固定图。"}
        url = BASE + commit + "/" + quote(path)
        row["url"] = url
        row["layout_profile"] = STENCIL_PROFILE if change["stencil"] else PROFILE
        row["corner_box"] = change["box"]
        row["corner_previous_image"] = previous
        row["treatment"] = (str(row.get("treatment") or "").rstrip("。；") + "；" + NOTE).lstrip("；")
        evidence["reviews"]["app:" + row["name"]] = {
            "fingerprint": slug([url, path, change["blob"]]), "status": "source-only",
            "source": previous, "reviewed_on": date.today().isoformat(), "note": NOTE,
        }
    if by_id:
        raise ValueError("render plan points to missing icon IDs")
    write(APP, manifest)
    write(EVIDENCE, evidence)
    write("archived-source-evidence.json", archived)
    print(f"Activated {len(planned)} fixed corner PNGs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    r = commands.add_parser("render")
    r.add_argument("--output", required=True)
    r.add_argument("--preview")
    a = commands.add_parser("activate")
    a.add_argument("--plan", required=True)
    a.add_argument("--asset-commit", required=True)
    args = parser.parse_args()
    if args.mode == "render":
        render(args.output, args.preview)
    else:
        activate(args.plan, args.asset_commit)
