#!/usr/bin/env python3
"""Read-only release scope preview for exact catalog/Stable pairs."""
import argparse
import json
from pathlib import Path

from check_artwork_changes import APP, STABLE, HEX, git

SCOPES = ("catalog-only", "stable-only", "both")


def read(root, ref):
    def file(path):
        return json.loads(git(root, "show", f"{ref}:{path}"))

    policy = file("catalog-policy.json")
    app = {row["icon_id"]: row["url"] for row in file(APP)["icons"] if row.get("icon_id")}
    stable = {row["id"]: (row["pinned_url"], row["sha"], row["url"])
              for row in file(STABLE)["icons"]}
    return policy.get("stable_links_by_id", {}), app, stable


def impact(old, new):
    old_links, old_apps, old_stable = old
    links, apps, stable = new
    rows = {}
    for key in sorted(old_apps.keys() | apps.keys()):
        old_pair, pair = old_links.get(key), links.get(key)
        app = apps.get(key)
        app_changed = old_apps.get(key) != app
        stable_changed = bool(pair and stable.get(pair) != old_stable.get(pair))
        rel_changed = old_pair != pair
        if not (app_changed or stable_changed or rel_changed):
            continue
        if pair and (app is None or pair not in stable):
            raise ValueError(f"Mapped row is missing: {key} / {pair}")
        if rel_changed:
            outcome = "mapping-changed"
        elif app_changed and stable_changed:
            outcome = "both" if app == stable[pair][0] else "both-different-pins"
        elif app_changed:
            outcome = "catalog-only"
        else:
            outcome = "stable-only"
        rows[key] = {"scope": outcome, "stable_id": pair,
                     "catalog_pin": app, "stable_pin": stable[pair][0] if pair else None}
    return rows


def report(root, base, head, icon_id=None, expect=None):
    old, new = read(root, base), read(root, head)
    rows = impact(old, new)
    if icon_id:
        row = rows.get(icon_id)
        if not row or row["scope"] != expect:
            actual = row["scope"] if row else "unchanged"
            raise ValueError(f"{icon_id}: expected {expect}; actual {actual}")
        print(json.dumps({icon_id: row}, ensure_ascii=False, indent=2))
        return
    print("Release impact (read-only; no inferred pair or automatic replacement):")
    # Keep CI concise, but distinguish stable-only changes with no gallery match.
    for key, row in rows.items():
        if row["stable_id"] or key in old[0]:
            print(f"  {key} / {row['stable_id'] or '(unlinked)'}: {row['scope']}")
    for key in sorted(old[2].keys() | new[2].keys()):
        if key not in set(new[0].values()) and old[2].get(key) != new[2].get(key):
            print(f"  {key}: stable-only (no gallery mapping)")
    print(f"  {sum(r['scope']=='catalog-only' and not r['stable_id'] for r in rows.values())}"
          " catalog-only changes without a Stable mapping")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-ref", required=True)
    parser.add_argument("--head-ref", default="HEAD")
    parser.add_argument("--icon-id")
    parser.add_argument("--expect", choices=SCOPES)
    args = parser.parse_args()
    if (not HEX.fullmatch(args.base_ref) or (args.head_ref != "HEAD" and not HEX.fullmatch(args.head_ref))
            or bool(args.icon_id) != bool(args.expect)):
        parser.error("use full commit hashes (or HEAD) and supply --icon-id with --expect")
    try:
        report(Path(__file__).resolve().parents[1], args.base_ref, args.head_ref, args.icon_id, args.expect)
    except ValueError as exc:
        raise SystemExit(f"Release plan stopped: {exc}") from None


if __name__ == "__main__":
    main()
