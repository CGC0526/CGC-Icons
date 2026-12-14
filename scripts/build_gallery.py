#!/usr/bin/env python3
"""Generate the website-only snapshot from the canonical catalog files.

Snapshot schema v1: rows in each collection contain
[name, URL index, app?, category?, style?, region?, per-icon aliases?, icon_id?].
Legacy stable matches use the exact pinned URL; stable_links is keyed by permanent icon_id.
"""
import argparse
import gzip
import json
import subprocess
from pathlib import Path

from catalog_identity import alias_projection, regional_asset, regional_ids
from restore_app_icon import validate_snapshot_manifest

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/catalog.json"
REPO = "https://raw.githubusercontent.com/CGC0526/CGC-Icons/"
FILES = {
    "apps": "Apps.json", "vpn": "VPN.json", "flags": "Flags.json",
    "metadata": "IconSet/Qure-Color-Apps/Sources.json",
    "stable": "Stable/Index.json", "policy": "catalog-policy.json",
}


def load(key):
    return json.loads((ROOT / FILES[key]).read_bytes())


def optional_strings(value):
    return [i for i in (value if isinstance(value, list) else [value])
            if isinstance(i, str) and i]


def snapshot():
    policy = load("policy")
    flags = load("flags")["icons"]
    flag_ids = regional_ids(flags, policy)
    meta = load("metadata")["icons"]
    by_url = {row["url"]: row for row in meta}
    by_name = {row["name"]: row for row in meta}
    urls, ids, prefixes, prefix_ids = [], {}, [], {}
    collections = {}
    for key in ("apps", "vpn", "flags"):
        entries = collections[key] = []
        for row in (flags if key == "flags" else load(key)["icons"]):
            name, url = row["name"], row["url"]
            if url not in ids:
                ids[url] = len(urls)
                tail = url.removeprefix(REPO)
                if tail != url and "/" in tail:
                    prefix, filename = tail.rsplit("/", 1)
                    if prefix not in prefix_ids:
                        prefix_ids[prefix] = len(prefixes)
                        prefixes.append(prefix)
                    urls.append([prefix_ids[prefix], filename])
                else:
                    urls.append(url)
            if key == "flags":
                record = {**row, "icon_id": flag_ids[regional_asset(row)]}
            else:
                record = {**(by_name.get(name) or by_url.get(url, {})), **row}
            app = record.get("app")
            if app in (name, name.split(" · ")[0]):
                app = None
            aliases = next((record[k] for k in ("aliases", "search_aliases", "alias")
                            if record.get(k) is not None), None)
            category = record.get("catalog_section") or record.get("group")
            entry = [name, ids[url], app, category, record.get("style"),
                     record.get("region"), optional_strings(aliases) or None, record.get("icon_id")]
            while len(entry) > 2 and not entry[-1]:
                entry.pop()
            entries.append(entry)
    stable = {}
    stable_rows = load("stable")["icons"]
    for row in stable_rows:
        pinned = row.get("pinned_url")
        target = row.get("url")
        if pinned in ids and isinstance(target, str) and target.startswith(REPO + "main/"):
            stable[str(ids[pinned])] = target.removeprefix(REPO + "main/")
    stable_ids = {row["id"]: row for row in stable_rows}
    stable_links = {}
    for identity, sid in policy["stable_links_by_id"].items():
        row = stable_ids[sid]
        stable_links[identity] = {k: row[k] for k in ("id", "path", "pinned_url")}
    return {"v": 1, "prefixes": prefixes, "urls": urls, "collections": collections,
            "stable": stable, "stable_links": stable_links, "aliases": alias_projection(meta, policy)}


def check_snapshots():
    path = "docs/catalog-snapshots.json"
    local = ROOT / path
    if local.is_file():
        content = local.read_bytes()
    else:
        # The existing CI checkout may be sparse. Missing from the commit is an
        # error; missing from the working tree alone is not.
        try:
            content = subprocess.check_output(["git", "show", f"HEAD:{path}"], cwd=ROOT)
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"Missing {path}") from exc
    validate_snapshot_manifest(json.loads(content))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="exit nonzero if the checked-in gallery snapshot is stale")
    args = parser.parse_args()
    try:
        check_snapshots()
    except (OSError, ValueError) as error:
        parser.exit(1, f"Catalog snapshots: {error}\n")
    result = (json.dumps(snapshot(), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
              + "\n").encode()
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_bytes() != result:
            parser.exit(1, "docs/catalog.json is stale; run python3 scripts/build_gallery.py\n")
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_bytes(result)
    before = sum((ROOT / p).stat().st_size for p in FILES.values())
    gzip_before = sum(len(gzip.compress((ROOT / p).read_bytes(), mtime=0)) for p in FILES.values())
    print(f"Gallery initial indexes: {before:,} → {len(result):,} bytes raw; "
          f"{gzip_before:,} → {len(gzip.compress(result, mtime=0)):,} bytes gzip.")


if __name__ == "__main__":
    main()
