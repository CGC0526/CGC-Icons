#!/usr/bin/env python3
"""Create a focused, visually reviewable contact sheet of published regional icon versions."""
import argparse
import html
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PINNED_URL = re.compile(r"https://raw\.githubusercontent\.com/CGC0526/CGC-Icons/[0-9a-f]{40}/[^?#<>\s]+\.png", re.ASCII)
SIZES = (32, 48)


def by_name(payload):
    return {row["name"]: row for row in payload["icons"]}


def preview(rows, previous=None):
    previous = previous or {}
    out = ["""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>地区图标 · 小尺寸验收</title>
<style>
body{font:15px system-ui,sans-serif;margin:1rem auto;max-width:60rem;padding:0 1rem;color:#182030}
article{border-bottom:1px solid #d8dce3;padding:.5rem 0 1rem}
h2{overflow-wrap:anywhere;font-size:1rem}
section{display:flex;flex-wrap:wrap;gap:.25rem}
figure{margin:.2rem 0;text-align:center}
.swatch{display:grid;place-items:center;width:68px;height:68px}
.light{background:#f7f8fa}.dark{background:#151821}
figcaption{font-size:.75rem}
</style><h1>地区图标 · 32 / 48 px 验收</h1>
<p>检查深浅底辨识度、透明边缘、细线或岛群细节、对比与留白。这里的图片是固定在线版本；图片无法加载时不能验收。</p>"""]
    if not rows:
        out.append("<p>没有新图或图片地址变化。</p>")
    for row in rows:
        name = row["name"]
        out.append(f"<article><h2>{html.escape(name)}</h2>")
        variants = [(row["url"], "现用款")]
        old = previous.get(name)
        if old and old["url"] != row["url"]:
            variants.insert(0, (old["url"], "旧固定款"))
        for url, label in variants:
            if not PINNED_URL.fullmatch(url):
                raise ValueError(f"不是受支持的固定 PNG 地址：{name}")
            src = html.escape(url, quote=True)
            out.append(f'<p><a href="{src}">{label} · 打开固定 PNG</a></p><section>')
            for size in SIZES:
                for mode, caption in (("light", "浅底"), ("dark", "深底")):
                    out.append(f'<figure><div class="swatch {mode}"><img src="{src}" alt="{html.escape(name, quote=True)}" width="{size}" height="{size}"></div><figcaption>{size} px · {caption}</figcaption></figure>')
            out.append("</section>")
        out.append("</article>")
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-ref", help="只对比该提交以后新增或改地址的图")
    parser.add_argument("--name", action="append", default=[], help="完整现用图名；可重复")
    parser.add_argument("--all", action="store_true", help="明确预览全部地区图标")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not (args.base_ref or args.name or args.all):
        parser.error("请指定 --base-ref、--name 或 --all。")
    now = by_name(json.loads((ROOT / "Flags.json").read_text(encoding="utf-8")))
    old = {}
    if args.base_ref:
        sha = subprocess.check_output(
            ["git", "rev-parse", "--verify", "--end-of-options", args.base_ref + "^{commit}"], cwd=ROOT, text=True
        ).strip()
        old = by_name(json.loads(subprocess.check_output(["git", "show", f"{sha}:Flags.json"], cwd=ROOT)))
    unknown = set(args.name) - now.keys()
    if unknown:
        parser.error("未知图名：" + ", ".join(sorted(unknown)))
    rows = [row for name, row in now.items() if args.all or name in args.name or
            (args.base_ref and old.get(name, {}).get("url") != row["url"])]
    args.output.write_text(preview(rows, old), encoding="utf-8")
    print(f"{len(rows)} 枚 · {args.output}")


if __name__ == "__main__":
    main()
