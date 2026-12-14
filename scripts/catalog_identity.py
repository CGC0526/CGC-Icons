#!/usr/bin/env python3
"""Keep catalog identity independent of display names, file names and release URLs."""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import unicodedata
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
APP = "IconSet/Qure-Color-Apps/Sources.json"
POLICY = "catalog-policy.json"
STABLE = "Stable/Index.json"
FLAGS = "Flags.json"
FLAG_PREFIX = "https://raw.githubusercontent.com/CGC0526/CGC-Icons/"
FLAG_ROOT = "IconSet/Qure-Color-Area-Extended/"
FLAG_REGISTRY = "regional_assets_by_id"
QURE_ORIGINAL_PATH = re.compile(r"IconSet/Qure-Color-Area-Extended/Regional/QureOriginal/[A-Z]{2}\.png")


def regional_png_size(path):
    """Allow original-size Qure flag references in their dedicated namespace only."""
    return (144, 144) if QURE_ORIGINAL_PATH.fullmatch(path) else (288, 288)

FLAG_RULE = re.compile(r"flag-[a-z0-9]+(?:-[a-z0-9]+)*")
RULE = re.compile(r"app-[a-z0-9]+(?:-[a-z0-9]+)*")
PIN = re.compile(r"[a-f0-9]{40}")
KNOWN_VARIANT_SUFFIX = re.compile(r"(?:-FamilyFit|-LibraryFit|-Optical|-StoreCGC|-CGC-Detail)$", re.I)


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load(root, name):
    return json.loads((root / name).read_text(encoding="utf-8"))


def slug(value):
    v = unicodedata.normalize("NFKD", value)
    v = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1-\2", v)
    v = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", v)
    return re.sub("[^a-z0-9]+", "-", v.lower()).strip("-")[:88].rstrip("-")


def by_id(rows):
    out = {}
    for row in rows:
        value = row.get("icon_id")
        if not isinstance(value, str) or len(value) > 120 or not RULE.fullmatch(value):
            raise ValueError(f"{row.get('name')!r}: missing or invalid permanent icon_id")
        if value in out:
            raise ValueError(f"Duplicate permanent icon ID: {value}")
        out[value] = row
    return out


def legacy_flag_id(row):
    """Reconstruct the published ID only when reading a pre-registry baseline."""
    stem = PurePosixPath(unquote(urlsplit(row["url"]).path)).stem.lower()
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", stem):
        raise ValueError(f"Unusable fixed flag ID: {row['name']!r}")
    return "flag-" + stem


def regional_asset(row):
    # Ignore the pinned revision, but require the correct repository and PNG path.
    url = urlsplit(row["url"])
    prefix, separator, tail = row["url"].removeprefix(FLAG_PREFIX).partition("/")
    path = unquote(tail)
    if (not separator or not PIN.fullmatch(prefix) or url.query or url.fragment
            or not path.startswith(FLAG_ROOT) or not path.endswith(".png")
            or any(part in {"", ".", ".."} for part in path.split("/"))
            or any(c in path for c in ("\\", "\x00"))):
        raise ValueError(f"{row['name']!r}: expected a fixed regional PNG URL")
    return path.removeprefix(FLAG_ROOT)


def regional_ids(rows, policy):
    """Resolve all active regional entries from explicit, committed ID bindings."""
    registry = policy.get(FLAG_REGISTRY)
    if not isinstance(registry, dict):
        raise ValueError(f"Missing {FLAG_REGISTRY} in {POLICY}")
    bindings = {}
    for identity, path in registry.items():
        if not isinstance(identity, str) or len(identity) > 120 or not FLAG_RULE.fullmatch(identity):
            raise ValueError(f"Invalid permanent regional ID: {identity!r}")
        if path is None:
            continue  # Approved retirement; reserve the ID permanently.
        if not isinstance(path, str) or path in bindings:
            raise ValueError(f"Invalid or duplicate regional asset binding: {path!r}")
        bindings[path] = identity

    indexed = {}
    for row in rows:
        path = regional_asset(row)
        if path in indexed:
            raise ValueError(f"Duplicate regional catalog path: {path!r}")
        if path not in bindings:
            raise ValueError(f"Regional PNG not registered: {path!r}; keep the existing ID when replacing it")
        indexed[path] = bindings[path]
    if bindings.keys() - indexed.keys():
        raise ValueError(f"Stale regional asset binding: {sorted(bindings.keys() - indexed.keys())[0]!r}")
    return indexed


def check_regional_transition(old_rows, old_policy, rows, policy):
    before = (regional_ids(old_rows, old_policy) if FLAG_REGISTRY in old_policy
              else {regional_asset(row): legacy_flag_id(row) for row in old_rows})
    after = regional_ids(rows, policy)
    previous = old_policy.get(FLAG_REGISTRY, {i: p for p, i in before.items()})
    registry = policy[FLAG_REGISTRY]
    for identity, path in previous.items():
        if identity not in registry:
            raise ValueError(f"Regional ID disappeared: {identity!r}; do not reassign or delete it")
        if path is None and registry[identity] is not None:
            raise ValueError(f"Retired regional ID cannot be reused: {identity!r}")
    for identity in registry.keys() - previous.keys():
        if registry[identity] is None:
            raise ValueError(f"Cannot retire an unknown regional ID: {identity!r}")
    old_names = {row["name"]: before[regional_asset(row)] for row in old_rows}
    for row in rows:
        path = regional_asset(row)
        identity = after[path]
        if before.get(path, identity) != identity or old_names.get(row["name"], identity) != identity:
            raise ValueError(f"Published regional icon must keep its existing ID: {row['name']!r}")
    # Artwork preflight separately requires explicit approval for delisting.


def assign_missing(rows):
    """Seed IDs only when absent, never recalculate an existing ID."""
    assigned = by_id([r for r in rows if "icon_id" in r])
    count = 0
    for row in rows:
        if "icon_id" in row:
            continue
        p = PurePosixPath(unquote(urlsplit(row["url"]).path))
        token = slug(KNOWN_VARIANT_SUFFIX.sub("", p.stem))
        digest = sha256((row["name"] + "\n" + row["url"]).encode()).hexdigest()
        candidate = "app-" + (token or "icon-" + digest[:10])
        if candidate in assigned:
            candidate += "-" + digest[:10]
        if candidate in assigned:
            raise ValueError(f"Unresolvable icon ID collision: {row['name']}")
        row["icon_id"] = candidate
        assigned[candidate] = row
        count += 1
    return count


def alias_projection(rows, policy):
    if policy.get("identity_version") != 1:
        raise ValueError("catalog-policy.json: identity_version must be 1")
    old = policy.get("search_aliases", {})
    if old != {}:
        raise ValueError("Move name-keyed aliases to search_aliases_by_id")
    src = by_id(rows)
    hints = policy.get("search_aliases_by_id")
    if not isinstance(hints, dict):
        raise ValueError("search_aliases_by_id must be an object")
    out = {}
    for key, values in hints.items():
        if (key not in src or not isinstance(values, list) or not values
                or any(not isinstance(x, str) or not x.strip() or x.strip() != x for x in values)):
            raise ValueError(f"Unknown icon or invalid search aliases for {key!r}")
        if len(values) != len(set(values)):
            raise ValueError(f"Repeated search aliases for {key!r}")
        out[src[key]["name"]] = values
    return out


def verify_policy(rows, policy, flags, stable):
    alias_projection(rows, policy)
    active = set(by_id(rows))
    flag_ids = set(regional_ids(flags, policy).values())
    s = {r["id"] for r in stable}
    m = policy.get("stable_links_by_id")
    if not isinstance(m, dict):
        raise ValueError("stable_links_by_id must be an object")
    for key, value in m.items():
        if (key not in active and key not in flag_ids) or not isinstance(value, str) or value not in s:
            raise ValueError(f"Unknown icon or Stable ID: {key!r} → {value!r}")


def check_transition(old_rows, new_rows, policy):
    """A rename, reorder, repartition or file replacement cannot silently change identity."""
    alias_projection(new_rows, policy)
    before = by_id([r for r in old_rows if r.get("icon_id")])
    after = by_id(new_rows)
    after_names = {r["name"]: r for r in new_rows}
    old_ids_by_url = defaultdict(set)
    new_ids_by_url = defaultdict(set)
    for value, row in before.items():
        old_ids_by_url[row["url"]].add(value)
    for value, row in after.items():
        new_ids_by_url[row["url"]].add(value)
    for value, row in before.items():
        if value in after:
            if row["app"] != after[value]["app"]:
                raise ValueError(f"Cannot reuse {value!r} for a different app")
            continue
        if row["name"] in after_names:
            raise ValueError(f"Permanent ID changed for {row['name']!r}")
        if new_ids_by_url[row["url"]] - old_ids_by_url[row["url"]]:
            raise ValueError(f"Renamed or cloned icon must keep {value!r}; use search aliases")
        # A removed row is still checked separately by the owner-approval artwork guard.


def pinned_blob(url, bare_dir, trees):
    p = urlsplit(url)
    a = unquote(p.path).split("/", 4)
    if p.hostname != "raw.githubusercontent.com" or len(a) != 5 or not PIN.fullmatch(a[3]):
        return None
    if a[1:3] != ["CGC0526", "CGC-Icons"]:
        return None
    commit, path = a[3:]
    if commit not in trees:
        proc = subprocess.run(["git", f"--git-dir={bare_dir}", "ls-tree", "-rz", commit],
                              capture_output=True)
        trees[commit] = {}
        if not proc.returncode:
            for item in filter(None, proc.stdout.split(b"\0")):
                meta, fn = item.split(b"\t", 1)
                trees[commit][fn.decode()] = meta.split()[-1].decode()
    return trees[commit].get(path)


def bootstrap_stable(rows, flags, stable, bare_dir=None):
    """Map only a provable exact URL or identical Git blob, never by a display name."""
    by_pin = defaultdict(set)
    by_blob = defaultdict(set)
    for r in stable:
        by_pin[r["pinned_url"]].add(r["id"])
        by_blob[r["sha"]].add(r["id"])
    result, proof, trees = {}, {}, {}
    for x in rows + flags:
        ident = x.get("icon_id") or legacy_flag_id(x)
        current = x["url"]
        possible = by_pin[current].copy()
        method = "exact pin"
        if not possible:
            layout = x.get("layout_review") or {}
            previous = [x.get("previous_image_url"), layout.get("previous_image_url"), x.get("source_asset")]
            possible = set().union(*(by_pin[u] for u in previous if isinstance(u, str)))
            method = "previous pin"
        if not possible and bare_dir:
            blob = pinned_blob(current, bare_dir, trees)
            possible = by_blob[blob].copy()
            method = "identical Git blob"
        if len(possible) == 1:
            result[ident] = possible.pop()
            proof[ident] = method
    return dict(sorted(result.items())), proof


def bootstrap(root, bare):
    source = load(root, APP); rows = source["icons"]
    policy = load(root, POLICY)
    if policy.get("identity_version"):
        raise ValueError("This repository is already migrated; use --assign for new entries")
    n = assign_missing(rows)
    names = {r["name"]: r["icon_id"] for r in rows}
    old_aliases = policy.get("search_aliases", {})
    old_order = policy.pop("vpn_preferred_order")
    if set(old_aliases) - names.keys():
        raise ValueError("Resolve stale alias names before migrating")
    # CLI v1 tolerated an obsolete ordering preference as a warning, not a real entry.
    order = [names[x] for x in old_order if x in names]
    exclude = policy["vpn_category_exclusions"]
    for x in exclude:
        x["icon_id"] = names[x.pop("name")]
    flags, stable = load(root, FLAGS)["icons"], load(root, STABLE)["icons"]
    links, proof = bootstrap_stable(rows, flags, stable, bare)
    policy.update(identity_version=1, search_aliases={},
                  search_aliases_by_id={names[x]: v for x, v in old_aliases.items()},
                  vpn_preferred_ids=order, stable_links_by_id=links)
    policy[FLAG_REGISTRY] = dict(sorted((legacy_flag_id(row), regional_asset(row)) for row in flags))
    verify_policy(rows, policy, flags, stable)
    dump(root / APP, source);dump(root / POLICY, policy)
    print(f"Assigned {n} application/strategy icon IDs; {len(links)} proven Stable relations.")
    print("Stable proofs:", ", ".join(f"{k}: {len([x for x in proof.values() if x==k])}" for k in sorted(set(proof.values()))))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--assign", action="store_true", help="assign only missing IDs")
    mode.add_argument("--bootstrap", action="store_true", help="one-time migration of legacy names to IDs")
    p.add_argument("--bare", help="optional local Git object store for exact blob matching during bootstrap")
    args = p.parse_args()
    try:
        if args.bootstrap:
            bootstrap(ROOT, args.bare)
        else:
            src = load(ROOT, APP)
            changed = assign_missing(src["icons"])
            if changed:
                dump(ROOT / APP, src)
            print(f"{changed} missing IDs assigned; previously assigned IDs left untouched.")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        p.exit(1, f"Identity check: {exc}\n")


if __name__ == "__main__":
    main()
