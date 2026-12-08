#!/usr/bin/env python3
"""Refresh the repository README overview from live checkout indices."""
import argparse
import json
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://raw.githubusercontent.com/CGC0526/CGC-Icons/main/"
BEGIN, END = "<!-- overview:start -->", "<!-- overview:end -->"
ROWS = (
    ("应用与策略组", "Apps.json", "Apps-Categories.md"),
    ("VPN 专库", "VPN.json", "IconSet/Qure-Color-Apps/README.md#vpn-与网络代理"),
    ("地区旗帜", "Flags.json", "IconSet/Qure-Color-Area-Extended/Preview.jpg"),
)

def read_json(p):
    return json.loads((ROOT / p).read_text(encoding="utf-8"))

def build(text, *, read_json=read_json):
    if text.count(BEGIN) != 1 or text.count(END) != 1:
        raise ValueError("README overview markers must occur once")
    a, rest = text.split(BEGIN, 1)
    _, b = rest.split(END, 1)
    sections = read_json("IconSet/Qure-Color-Apps/Sources.json")["catalog_sections"]
    stable = read_json("Stable/Index.json")["icons"]
    new = ["## 三套图标库", "", "| 图标库 | 数量 | 详情 / 预览 | 导入 |", "| --- | ---: | --- | --- |"]
    for name, filename, preview in ROWS:
        size = len(read_json(filename)["icons"])
        raw = BASE + filename
        loon = "https://www.nsloon.com/openloon/import?iconset=" + quote(raw, safe="")
        new.append(f"| {name} | {size:,} | [查看]({preview}) | [JSON 地址]({raw}) · [Loon 一键导入]({loon}) |")
    new.extend(("", f"应用库共 **{len(sections)} 类**。另有 **{len(stable)} 个**可选的稳定单图地址。VPN 专库是应用库的精选子集，不计入总数两次。"))
    return a + BEGIN + "\n" + "\n".join(new) + "\n" + END + b

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="fail if overview counts are stale")
    args = cli.parse_args()
    p = ROOT / "README.md"
    previous = p.read_text(encoding="utf-8")
    desired = build(previous)
    if args.check:
        if desired != previous:
            raise SystemExit("README counts are stale. Run python3 scripts/refresh_overview.py")
        print("README overview matches all published indices.")
    else:
        p.write_text(desired, encoding="utf-8")
        print("Regenerated README overview.")
if __name__ == "__main__":
    main()
