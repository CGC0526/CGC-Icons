#!/usr/bin/env python3
"""Enforce which artwork editions may enter the live regional catalog."""
import argparse
import json
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit
import subprocess

AREA = "IconSet/Qure-Color-Area-Extended/"
PREFIX = "https://raw.githubusercontent.com/CGC0526/CGC-Icons/"
ORIGINAL = AREA + "Regional/QureOriginal/"
STYLED = AREA + "Flags/QureStyle/"
EDITIONS = ("qure-flag-original", "qure-style-flag")


def check_editions(rows, coverage, originals, archive):
    if coverage.get("flag_catalog_mode") != "qure-original-or-style":
        raise ValueError("The live flag catalog must use Qure originals or Qure-style variants")
    original_codes = {x["code"] for x in originals["variants"]}
    styled = coverage["qure_style_references"]
    official = {x["image"] for x in coverage["official_references"].values()}
    historical = {x["pinned_image"] for x in archive.values()}
    seen = {}
    for row in rows:
        url = row["url"]
        path = unquote(urlsplit(url).path).split("/", 4)[-1]
        if path.startswith(AREA + "Flags/Official/") or path in official or url in historical:
            raise ValueError(f'Reference or archived artwork cannot be active: {row["name"]}')
        original = path.startswith(ORIGINAL)
        extension = path.startswith(STYLED)
        style = row.get("style")
        if (original != (style == EDITIONS[0]) or extension != (style == EDITIONS[1]) or
                (path.startswith(AREA + "Flags/") and not extension)):
            raise ValueError(f'Invalid publication edition: {row["name"]}')
        if not (original or extension):
            continue
        code = PurePosixPath(path).stem
        valid = (code in original_codes and path == ORIGINAL + code + ".png" if original
                 else code not in original_codes and styled.get(code, {}).get("image") == path)
        if not url.startswith(PREFIX) or not valid or code in seen:
            raise ValueError(f'Unexpected or duplicate edition for {code}: {row["name"]}')
        seen[code] = (style, url)
    if set(seen) != original_codes | styled.keys() or original_codes & styled.keys():
        raise ValueError("The registered flag editions and live flag catalog disagree")
    return seen


def impact(before, after):
    return [(code, before.get(code), after.get(code))
            for code in sorted(before.keys() | after.keys()) if before.get(code) != after.get(code)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-ref")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]

    def read(path):
        return json.loads((root / path).read_text(encoding="utf8"))

    try:
        after = check_editions(read("Flags.json")["icons"], read(AREA + "coverage.json"),
                               read(AREA + "refined-originals.json"), read("archived-source-evidence.json"))
        print(f"Live flag editions: {len(after)}; no reference or archived artwork.")
        if args.base_ref:
            cmd = ["git", "show", args.base_ref + ":Flags.json"]
            old = json.loads(subprocess.check_output(cmd, cwd=root))
            before = {row["url"].rsplit("/", 1)[1].removesuffix(".png"): (row.get("style"), row["url"])
                      for row in old["icons"] if row.get("style") in EDITIONS}
            delta = impact(before, after)
            print(f"Flag display changes ({len(delta)}; does not imply a change to Stable):")
            for code, previous, current in delta:
                print(f'  flag {code}: {previous[0] if previous else "not listed"} -> '
                      f'{current[0] if current else "not listed"}'
                      + (" (fixed artwork link changed)" if previous and current else ""))
    except (ValueError, KeyError) as exc:
        raise SystemExit(f"Flag edition check failed: {exc}") from None


if __name__ == "__main__":
    main()
