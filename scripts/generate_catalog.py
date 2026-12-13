#!/usr/bin/env python3
"""Generate published catalog files from Sources.json and catalog-policy.json.

Edit the ordered Sources.icons, then run python3 scripts/generate_catalog.py.
For the VPN display order, active names in policy's vpn_preferred_order come
first; remove stale names at your convenience (warned, not a check failure).
Unlisted eligible VPN entries follow in Sources order. VPN exclusions are
separate, explicit decisions and stale exclusions are rejected.
"""
from __future__ import annotations

import argparse
from datetime import date
from itertools import groupby
import json
from pathlib import Path
import sys
import unicodedata

import refresh_overview
from catalog_identity import verify_policy, STABLE

ROOT = Path(__file__).resolve().parents[1]
SOURCES = "IconSet/Qure-Color-Apps/Sources.json"
POLICY = "catalog-policy.json"
VPN_SECTION = "VPN 与网络代理"
CATEGORIES_PREAMBLE = """# CGC 应用图标库分类目录

- [应用图标库导入地址](https://raw.githubusercontent.com/CGC0526/CGC-Icons/main/Apps.json)
- 共 **{count:,} 枚**，包含主图、备选版本和通用策略图标。
- Apple、Google、Microsoft 保留品牌专区；其余应用按用途分类。各区把常用、主流应用放前面，较少用或用途较专的放后面。这是便于查找的顺序，不是实时下载榜。
- 同一应用的原版、透明版和其他版本相邻。Surge 的多个官方外观各自与对应透明版相邻。通用策略图标单独收录，不混入 App 分类。
- 客户端导入索引仍是平铺列表；下表序号用于查看实际排列，不是额外添加的图标。

- GitHub Mobile 归入 Microsoft 专区；Telegram 和 iMe 归入「社交与通讯」。

- 地区代码和地图、网络服务商、趣味图标各有独立分类，不混入 VPN 客户端专区。Qure Color 和 Orz-3 mini 的导入记录见[移植与去重清单](Qure-Orz3-Import.md)。

- NACY 和 ZZSJ 的截图重建款在「网络服务商图标」前段。

- 「游戏与动漫」分类区分同系列的 PC、手游、国服和国际版。见[新增游戏图源清单](Games-Sources.md)。

| 顺序 | 类别 | 序号范围 | 图标数 |
| ---: | --- | ---: | ---: |
"""


def read_json(root, path):
    value = json.loads((root / path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected JSON object")
    return value


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def nonempty_text(value, field):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"{field}: expected non-empty text without leading or trailing whitespace")
    return value


def validate_rows(source):
    rows = source.get("icons")
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{SOURCES}: expected a nonempty icons array")
    name_keys = set()
    for pos, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"{SOURCES}: icons[{pos}] is not an object")
        for key in ("name", "url", "app", "style", "catalog_section"):
            nonempty_text(row.get(key), f"{SOURCES}: icons[{pos}].{key}")
        name = unicodedata.normalize("NFKC", row["name"]).casefold()
        if name in name_keys:
            raise ValueError(f"{SOURCES}: duplicate icon name {row['name']!r}")
        name_keys.add(name)
    return rows


def derive_sections(rows):
    sections, seen = [], set()
    start = 1
    for section, items in groupby(rows, key=lambda row: row["catalog_section"]):
        if section in seen:
            raise ValueError(f"{SOURCES}: category {section!r} is split across the catalog")
        seen.add(section)
        entries = list(items)
        end = start + len(entries) - 1
        sections.append({
            "section": section,
            "start": start,
            "end": end,
            "icons": len(entries),
            "apps": len({row["app"] for row in entries}),
            "first": entries[0]["name"],
            "last": entries[-1]["name"],
        })
        start = end + 1
    if [item["section"] for item in sections[:3]] != ["Apple", "Google", "Microsoft"]:
        raise ValueError(f"{SOURCES}: expected Apple → Google → Microsoft at the start")
    return sections


def derive_vpn(rows, policy):
    eligible = {row["icon_id"]: row for row in rows if row["catalog_section"] == VPN_SECTION}
    if not eligible:
        raise ValueError(f"{SOURCES}: expected category {VPN_SECTION!r}")
    exclusions = policy.get("vpn_category_exclusions")
    if not isinstance(exclusions, list):
        raise ValueError(f"{POLICY}: expected vpn_category_exclusions array")
    excluded = set()
    for item in exclusions:
        if not isinstance(item, dict):
            raise ValueError(f"{POLICY}: each VPN exclusion needs an icon_id and reason")
        name = nonempty_text(item.get("icon_id"), f"{POLICY}: exclusion icon_id")
        nonempty_text(item.get("reason"), f"{POLICY}: exclusion reason")
        if name not in eligible or name in excluded:
            raise ValueError(f"{POLICY}: stale or duplicate VPN exclusion {name!r}")
        excluded.add(name)
    remaining = {name: row for name, row in eligible.items() if name not in excluded}

    order = policy.get("vpn_preferred_ids")
    if not isinstance(order, list):
        raise ValueError(f"{POLICY}: expected vpn_preferred_ids array")
    ordered, warnings, seen = [], [], set()
    for raw in order:
        name = nonempty_text(raw, f"{POLICY}: VPN preference icon_id")
        if name in seen:
            raise ValueError(f"{POLICY}: duplicate VPN preference {name!r}")
        seen.add(name)
        if name not in remaining:
            warnings.append(name)
        else:
            ordered.append(remaining.pop(name))
    return ordered + list(remaining.values()), warnings


def index(name, description, rows):
    return {
        "name": name,
        "description": description,
        "icons": [{"name": row["name"], "url": row["url"]} for row in rows],
    }


def categories_markdown(rows, sections):
    text = CATEGORIES_PREAMBLE.format(count=len(rows))
    for pos, section in enumerate(sections, 1):
        label = section["section"].replace("\\", "\\\\").replace("|", "\\|")
        text += f"| {pos} | {label} | {section['start']}–{section['end']} | {section['icons']} |\n"
    return text


def plan(root):
    source = read_json(root, SOURCES)
    policy = read_json(root, POLICY)
    rows = validate_rows(source)
    verify_policy(rows, policy, read_json(root, "Flags.json")["icons"], read_json(root, STABLE)["icons"])
    vpn, warnings = derive_vpn(rows, policy)
    sections = derive_sections(rows)
    updated = policy.get("apps_updated_on")
    if not isinstance(updated, str) or date.fromisoformat(updated).isoformat() != updated:
        raise ValueError(f"{POLICY}: apps_updated_on must be a YYYY-MM-DD date")

    apps_index = index(
        "CGC 应用图标",
        f"Powered by CGC · 更新日期：{updated}（分类内常用优先） · 共 {len(rows)} 个图标（含类别及备选）",
        rows,
    )
    software = len({row["app"] for row in vpn})
    dual = sum(row["style"] == "transparent-dual" for row in vpn)
    transparency = f"（含 {dual} 枚两种底色均可辨认的透明款）" if dual else ""
    vpn_index = index(
        "CGC VPN 与网络代理",
        f"Powered by CGC · Windows / macOS / Android / iOS · {software} 款软件 · {len(vpn)} 枚图标{transparency}",
        vpn,
    )
    files = {
        "Apps.json": json_text(apps_index),
        "VPN.json": json_text(vpn_index),
        "Apps-Categories.md": categories_markdown(rows, sections),
    }
    if source.get("catalog_sections") != sections:
        source["catalog_sections"] = sections
        files[SOURCES] = json_text(source)
    planned_json = {SOURCES: source, "Apps.json": apps_index, "VPN.json": vpn_index}

    def read_planned(path):
        return planned_json[path] if path in planned_json else read_json(root, path)

    files["README.md"] = refresh_overview.build(
        (root / "README.md").read_text(encoding="utf-8"), read_json=read_planned
    )
    return files, warnings


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="list stale output files and fail without writing")
    args = cli.parse_args()
    try:
        files, warnings = plan(ROOT)
        stale = [
            (name, desired)
            for name, desired in files.items()
            if not (ROOT / name).is_file()
            or (ROOT / name).read_bytes() != desired.encode("utf-8")
        ]
        if warnings:
            print("Ignoring obsolete VPN ordering preferences: " + ", ".join(warnings), file=sys.stderr)
        if args.check and stale:
            print("Stale generated files: " + ", ".join(name for name, _ in stale), file=sys.stderr)
            print("Run python3 scripts/generate_catalog.py", file=sys.stderr)
            return 1
        for name, desired in stale:
            (ROOT / name).write_bytes(desired.encode("utf-8"))
            print(f"Regenerated {name}")
        if not stale:
            print("Published catalog files are up to date.")
    except (OSError, ValueError, KeyError) as exc:
        print(f"Catalog generation failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
