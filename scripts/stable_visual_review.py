#!/usr/bin/env python3
"""Create a self-contained before/after report for changed stable icons."""
import argparse
from base64 import b64encode
from html import escape
from io import BytesIO
import json
import os
from math import hypot
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageChops, ImageDraw, ImageStat

from check_artwork_changes import APP, image_path
from apple_photo_corner import PROFILE, STENCIL_PROFILE, CANONICAL_BOX, LEGACY_CANONICAL_BOX, mask as continuous_mask, patches

from stable_provenance import INDEX, from_git, icon_index, read

SIZES = (24, 32, 104)
BACKGROUNDS = ("#FFFFFF", "#1C1C1E")
Image.MAX_IMAGE_PIXELS = 4_194_304


ROUND_PROFILE = "CGC-Round-464-R104"


def round_profile_alpha():
    """Canonical opaque tile on a transparent 512px canvas; keep the motif separate."""
    n, s = 464, 4
    hi = Image.new("L", (n * s, n * s))
    ImageDraw.Draw(hi).rounded_rectangle((0, 0, n * s - 1, n * s - 1), radius=104 * s, fill=255)
    tile = hi.resize((n, n), Image.Resampling.LANCZOS)
    tile = tile.point(lambda value: 0 if value <= 3 else 255 if value >= 252 else value)
    canvas = Image.new("L", (512, 512))
    canvas.paste(tile, (24, 24))
    return canvas.tobytes()


def verify_app_layout(rows, load_png):
    expected = round_profile_alpha()
    checked = 0
    for row in rows:
        profile = row.get("layout_profile")
        if profile not in (ROUND_PROFILE, PROFILE, STENCIL_PROFILE):
            continue
        path = image_path(row["url"])
        if not path:
            raise ValueError(f'{row["name"]}: rounded profile needs a local, pinned PNG')
        with Image.open(BytesIO(load_png(path)), formats=("PNG",)) as image:
            if image.mode != "RGBA" or getattr(image, "n_frames", 1) != 1:
                raise ValueError(f'{row["name"]}: expected a static RGBA square')
            if profile == ROUND_PROFILE:
                correct = image.size == (512, 512) and image.getchannel("A").tobytes() == expected
            else:
                box = row.get("corner_box", list(LEGACY_CANONICAL_BOX))
                if (not isinstance(box, list) or len(box) != 4 or any(type(n) is not int for n in box)
                        or image.size[0] != image.size[1] or image.width != row.get("size")):
                    raise ValueError(f'{row["name"]}: invalid continuous corner canvas or plate bounds')
                rendered = continuous_mask(image.size, box)
                alpha = image.getchannel("A")
                if profile == STENCIL_PROFILE:
                    correct = all(
                        ImageChops.subtract(alpha.crop(b), rendered.crop(b)).getbbox() is None
                        for b in patches(box)
                    )
                else:
                    correct = alpha.tobytes() == rendered.tobytes()
            if not correct:
                raise ValueError(f'{row["name"]}: wrong canonical {profile} tile outline')
        checked += 1
    return checked


def verify_new_app_layout(rows, previous):
    """A new marked plate must use the new canonical canvas and visible bounds."""
    known = {row.get("icon_id") for row in previous}
    for row in rows:
        layout = row.get("layout_profile")
        if not layout or row.get("icon_id") in known:
            continue
        if (layout not in (PROFILE, STENCIL_PROFILE) or row.get("size") != 512
                or row.get("corner_box", list(CANONICAL_BOX)) != list(CANONICAL_BOX)):
            raise ValueError(f'{row["name"]}: new square tiles require the canonical 480px continuous outline')


def decode(data):
    with Image.open(BytesIO(data), formats=("PNG",)) as src:
        if getattr(src, "n_frames", 1) != 1 or max(src.size) > 2048:
            raise ValueError("expected a static PNG no larger than 2048 px")
        return src.convert("RGBA")


def fit(image, size):
    width, height = image.size
    scale = size / max(width, height)
    return image.resize((max(1, round(width * scale)), max(1, round(height * scale))),
                        Image.Resampling.LANCZOS)


def on_background(image, size, bg):
    square = Image.new("RGBA", (size, size), bg)
    # Fit the whole canvas, including transparent margins, without distorting it.
    copy = fit(image, size)
    square.alpha_composite(copy, ((size - copy.width) // 2, (size - copy.height) // 2))
    return square.convert("RGB")


def geometry(image):
    image = image.resize((128, 128), Image.Resampling.LANCZOS)
    solid = image.getchannel("A").point(lambda a: 255 if a >= 128 else 0)
    bounds = solid.getbbox()
    if not bounds:
        return None
    l, t, r, b = bounds
    return ((r-l)/128, (b-t)/128, ((l+r)/2-64)/128, ((t+b)/2-64)/128,
            min(l,t,128-r,128-b)/128)


def visible_fraction(image, bg, size=32):
    # Brightness alone misses colored marks on similarly luminous backgrounds.
    sample = on_background(image, size, bg)
    alpha = fit(image, size)
    mask = Image.new("L", (size, size))
    mask.paste(alpha.getchannel("A"), ((size-alpha.width)//2, (size-alpha.height)//2))
    diff = ImageChops.difference(sample, Image.new("RGB", sample.size, bg))
    relevant = [max(pixel) for pixel, a in zip(diff.get_flattened_data(), mask.get_flattened_data()) if a >= 128]
    return sum(p >= 32 for p in relevant) / max(1, len(relevant))


def sharpness(image, bg):
    # Edge strength at 32 px relative to the same image's broad-scale edges.
    mono = on_background(image, 32, bg).convert("L")
    broad = mono.resize((16, 16), Image.Resampling.BOX)
    def strength(img):
        w, h = img.size
        horiz = ImageChops.difference(img.crop((1,0,w,h)), img.crop((0,0,w-1,h)))
        vert = ImageChops.difference(img.crop((0,1,w,h)), img.crop((0,0,w,h-1)))
        return sum(ImageStat.Stat(part).rms[0] for part in (horiz, vert))
    return strength(mono) / max(1, strength(broad))


def warnings(old, new):
    a, b = geometry(old) if old is not None else None, geometry(new)
    if b is None:
        return ["无足够不透明的主体，检查是否误抠或全透明"]
    if old is not None and old.tobytes() == new.tobytes() and old.size == new.size:
        return []
    notes = []
    if a:
        if max(a[:2]) - max(b[:2]) >= .05:
            notes.append("可见主体长边较上一版缩小 ≥5 个百分点")
        if hypot(b[2]-a[2], b[3]-a[3]) >= .045:
            notes.append("主体边界的中心较上一版移动 ≥4.5%")
        if b[4] <= .008 and a[4] >= .02:
            notes.append("主体比旧版更贴边，检查是否裁切")
    elif hypot(b[2], b[3]) >= .10:
        notes.append("主体边界中心偏移 ≥10%，请核对视觉重心")
    for bg, label in zip(BACKGROUNDS, ("浅底", "深底")):
        new_vis = visible_fraction(new, bg)
        if new_vis < .45 or (old is not None and visible_fraction(old, bg) - new_vis >= .20):
            notes.append(f"{label} 32 px 主体对比偏低或明显下降")
        elif old is not None and sharpness(old, bg) - sharpness(new, bg) > .10:
            notes.append(f"{label} 32 px 边缘细节可能变弱")
    return notes


def fingerprints(image):
    return tuple(on_background(image, 24, bg) for bg in BACKGROUNDS)


def is_near(a, b):
    scores = []
    for x, y in zip(a, b):
        diff = ImageChops.difference(x, y)
        rms = ImageStat.Stat(diff).rms
        scores.append(sum(v*v for v in rms) / 3)
    return max(scores) <= 7**2


def png_uri(image):
    out = BytesIO()
    image.save(out, format="PNG")
    return "data:image/png;base64," + b64encode(out.getvalue()).decode("ascii")


def preview(image, bg):
    if image is None:
        return "<span>无</span>"
    return "".join(
        f'<figure><img alt="{size} px" width="{size}" height="{size}" src="{png_uri(on_background(image,size,bg))}">'
        f'<figcaption>{size} px</figcaption></figure>'
        for size in SIZES
    )


def fmt_box(image):
    box = geometry(image) if image is not None else None
    if box is None:
        return "无"
    w,h,x,y,margin = box
    return f"主体 {w:.0%} × {h:.0%}；中心偏移 {x:+.1%} / {y:+.1%}；最小边距 {margin:.1%}"


def report(index, old_index, base, baseline):
    changed = [k for k in index if baseline or k not in old_index or index[k]["sha"] != old_index[k]["sha"]]
    removed = sorted(old_index.keys() - index.keys())
    if removed:
        raise ValueError("stable paths removed: " + ", ".join(removed))
    if not changed:
        return ("", 0, 0)
    images = {k: decode(Path(row["path"]).read_bytes()) for k,row in index.items()}
    fp = {k: fingerprints(image) for k,image in images.items()}
    parts = []
    flagged = 0
    for k in changed:
        row = index[k]
        new = images[k]
        old = decode(from_git(base, old_index[k]["path"])) if k in old_index else None
        notes = [] if baseline else warnings(old,new)
        peers = [key for key in fp if key != k and is_near(fp[k], fp[key])]
        if peers and not baseline:
            notes.append("疑似相近：" + "、".join(index[key]["name"] for key in peers[:6]))
        flagged += bool(notes)
        parts.append(
            f'<section><h2>{escape(row["name"])} <small>{escape(k)}</small></h2>'
            f'<p>旧：{fmt_box(old)}<br>新：{fmt_box(new)}</p>'
            + (f'<ul>{"".join("<li>"+escape(note)+"</li>" for note in notes)}</ul>'
                if notes else "<p>没有自动提示；仍需核对原色、白边、镂空与小尺寸辨识度。</p>")
            + '<table><thead><tr><th>背景</th><th>上一版</th><th>本次</th></tr></thead><tbody>'
            + "".join(f'<tr><th>{label}</th><td>{preview(old,bg)}</td><td>{preview(new,bg)}</td></tr>'
                      for bg,label in zip(BACKGROUNDS,("浅色","深色")))
            + "</tbody></table></section>"
        )
    html = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CGC Icons 图标对照</title><style>
body{margin:24px auto;padding:0 16px;max-width:860px;font:15px system-ui;color:#202424;background:#f4f6f7}
section{padding:16px;margin:14px 0;border-radius:12px;background:#fff;overflow:auto} small,figcaption{color:#4d5759}
h2{margin:.3em 0} table{border-collapse:collapse}th,td{padding:6px;border:1px solid #ddd}
td{min-width:176px;white-space:nowrap} figure{display:inline-block;margin:2px;vertical-align:bottom;text-align:center}
img{display:block} ul{padding-left:22px;color:#8a3500}</style>
<h1>CGC Icons 图标对照</h1>"""
    mode = "当前基线，只展示已发布图，不等于重新审美验收" if baseline else "仅列变化的稳定图标，提示不等于不通过"
    return (html + f"<p>{mode}。{len(changed)} 枚，{flagged} 枚有提示。手机宽度不足时可横滑表格。</p>"
            + ''.join(parts) + "</html>", len(changed), flagged)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--base-ref")
    modes.add_argument("--baseline", action="store_true", help="show current published stable icons")
    parser.add_argument("--output", type=Path, default=Path("stable-visual-review.html"))
    args = parser.parse_args()
    try:
        if args.base_ref:
            head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
            rows = read(APP)["icons"]
            verify_new_app_layout(rows, json.loads(from_git(args.base_ref, APP))["icons"])
            checked = verify_app_layout(rows, lambda path: from_git(head, path))
            print(f"App layout profiles: {checked} rounded tile outline(s) verified.")
        index = icon_index(read(INDEX))
        old = icon_index(json.loads(from_git(args.base_ref, INDEX))) if args.base_ref else {}
        html, num, flagged = report(index, old, args.base_ref, args.baseline)
        if num:
            args.output.write_text(html, encoding="utf-8")
        print(f"Stable visual review: {num} image(s), {flagged} flagged. " + (str(args.output) if num else "No report needed."))
        if name := os.environ.get("GITHUB_OUTPUT"):
            with open(name, "a", encoding="utf-8") as out:
                print(f"images={num}", file=out)
        if name := os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(name, "a", encoding="utf-8") as out:
                print(f"Stable visual review: **{num}** image(s), **{flagged}** flagged."
                      + (" Open the stable-visual-review artifact for the PNG comparisons." if num else ""), file=out)
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        sys.exit(f"Visual review error: {error}")


if __name__ == "__main__":
    main()
