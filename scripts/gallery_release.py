"""Assemble a versioned gallery bundle without changing public client catalogs."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "gallery-release.json"
REPO = "https://raw.githubusercontent.com/CGC0526/CGC-Icons/"
FILES = {
    "compact": ("docs/catalog.json", "catalog.json"),
    "regions": ("docs/regional-gallery.json", "regional-gallery.json"),
    "stable": ("docs/stable-index.json", "stable-index.json"),
    "discovery": ("docs/discovery.json", "discovery.json"),
    "snapshots": ("docs/catalog-snapshots.json", "catalog-snapshots.json"),
    "meta": ("docs/rights/app-sources.json", "rights/app-sources.json"),
    "flagmeta": ("docs/rights/flag-sources.json", "rights/flag-sources.json"),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def discovery_projection(root):
    """Drop stale pins only; remap neighbour indexes without changing their order."""
    z = json.loads((root / "docs/catalog.json").read_bytes())
    prior = json.loads((root / "docs/discovery.json").read_bytes())
    columns = ("ids", "pins", "near", "py")
    count = len(prior["ids"])
    if prior.get("version") != 1 or any(not isinstance(prior[k], list) or len(prior[k]) != count for k in columns):
        raise ValueError("Discovery index arrays are not aligned")
    if len(set(prior["ids"])) != count:
        raise ValueError("Duplicate discovery IDs")
    urls = [z["prefixes"][x[0]] + "/" + x[1] if isinstance(x, list)
            else str(x).removeprefix(REPO) for x in z["urls"]]
    hits = {row[7]: urls[row[1]] for s in ("apps", "flags") for row in z["collections"][s]}
    def matched(uid, pin):
        live = hits.get(uid)
        return bool(live and isinstance(pin, str) and (pin == live or
                    (len(pin) in (12, 40) and live.startswith(pin))))
    keep = {i: j for j, i in enumerate(i for i, uid in enumerate(prior["ids"])
                                         if matched(uid, prior["pins"][i]))}
    if not keep:
        raise ValueError("No version-matched discovery records")
    output = {"version": 1}
    for key in columns:
        output[key] = ([[keep[j] for j in prior[key][i] if j in keep] for i in keep]
                       if key == "near" else [prior[key][i] for i in keep])
    return prior, output


def validate_alignment(blobs):
    z = json.loads(blobs["compact"])
    regions = json.loads(blobs["regions"])
    if {r[7] for r in z["collections"]["flags"]} != set(regions["byId"]):
        raise ValueError("Regional grouping and catalog don't contain the same IDs")
    if {r[0]: r[7] for r in z["collections"]["flags"]} != regions["byName"]:
        raise ValueError("Regional grouping and catalog disagree on names")
    stable = json.loads(blobs["stable"])["icons"]
    # The compact and full registries need the same pinned URL/path pairs.
    def url(row):
        v = z["urls"][int(row)]
        return REPO + z["prefixes"][v[0]] + "/" + v[1] if isinstance(v, list) else v
    if not {(url(i), path) for i, path in z["stable"].items()} <= {
            (r["pinned_url"], r["path"]) for r in stable}:
        raise ValueError("Stable and catalog disagree")


def artifacts(root=ROOT):
    blobs = {name: (root / git_path).read_bytes() for name, (git_path, _) in FILES.items()}
    validate_alignment(blobs)
    files = {name: {"path": git_path, "local": local, "size": len(blobs[name]),
                    "sha256": sha(blobs[name])} for name, (git_path, local) in FILES.items()}
    version = sha(encoded(files))
    return {"version": 1, "release": version, "files": files}, blobs


def prepare(root=ROOT, check=False):
    stable = (root / "Stable/Index.json").read_bytes()
    generated = root / "docs/stable-index.json"
    if not generated.is_file() or generated.read_bytes() != stable:
        if check:
            raise ValueError("Packaged Stable index is out of date")
        generated.write_bytes(stable)
    prior, projected = discovery_projection(root)
    path = root / "docs/discovery.json"
    if prior != projected:
        if check:
            raise ValueError("Discovery contains stale IDs or image revisions")
        # Keep schema keys and deterministic serialisation; this is not model inference.
        path.write_bytes(encoded(projected))
        print(f"Discovery: retired or obsolete pins removed ({len(prior['ids']) - len(projected['ids'])}).")
    manifest, _ = artifacts(root)
    p = root / "docs" / MANIFEST
    wanted = encoded(manifest)
    if check:
        if not p.is_file() or p.read_bytes() != wanted:
            raise ValueError("Gallery manifest is out of date")
    else:
        p.write_bytes(wanted)
    return manifest


def bundle(root, out, commit=None):
    """Copy only gallery data; existing versioned preview files remain untouched."""
    manifest = prepare(root, check=True)
    _, blobs = artifacts(root)
    if commit:
        import re
        if not re.fullmatch(r"[0-9a-f]{40}", commit) or commit == "0" * 40:
            raise ValueError("The package revision must be a full Git SHA")
        pinned = subprocess.check_output(["git", "show", f"{commit}:docs/{MANIFEST}"], cwd=root)
        if pinned != encoded(manifest):
            raise ValueError("Public commit does not match the generated gallery manifest")
        manifest["commit"] = commit
    for name, (_, local) in FILES.items():
        dst = out / local
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(blobs[name])
    (out / MANIFEST).write_bytes(encoded(manifest))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--bundle", type=Path, help="stage the coherent data files in a site checkout")
    p.add_argument("--commit", help="fixed public commit for a packaged copy")
    args = p.parse_args()
    if args.bundle:
        bundle(ROOT, args.bundle, args.commit)
    else:
        if args.commit:
            p.error("--commit requires --bundle")
        m = prepare(check=args.check)
        print("Gallery release " + m["release"][:12] + ": consistent data")


if __name__ == "__main__":
    main()
