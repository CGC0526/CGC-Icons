#!/usr/bin/env python3
"""Require version-bound evidence on new/changed artwork and explicit approval on removals."""
import argparse
from datetime import date
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
from urllib.parse import unquote, urlsplit

APP = "IconSet/Qure-Color-Apps/Sources.json"
FLAGS = "IconSet/Qure-Color-Area-Extended/"
COMPAT = "IconSet/Original-Compatibility/Sources.json"
STABLE = "Stable/Index.json"
EVIDENCE = "artwork-review.json"
HEX = re.compile(r"[0-9a-f]{40}")


def canonical(v):
    return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def slug(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def safe_reference(value):
    try:
        p = urlsplit(value)
    except (ValueError, AttributeError, TypeError):
        return False
    return (p.scheme == "https" and bool(p.hostname and "." in p.hostname)
            and not (p.username or p.password or p.query or p.fragment)
            and not p.hostname.endswith((".local", ".internal", ".localhost"))
            and not re.fullmatch(r"[0-9a-f:.]+",p.hostname))


def apple_artwork_reference(value):
    if not safe_reference(value):
        return False
    host=urlsplit(value).hostname
    return (host in {"apps.apple.com","itunes.apple.com","testflight.apple.com","mzstatic.com"}
            or host.endswith(".mzstatic.com"))


def safe_artwork_source(value, apple_authorized=False):
    """Accept Apple artwork only with an explicit, version-bound publication record."""
    return safe_reference(value) and (apple_authorized or not apple_artwork_reference(value))


def image_path(url):
    p=urlsplit(url)
    a=unquote(p.path).strip("/").split("/",3)
    return a[3] if p.hostname=="raw.githubusercontent.com" and len(a)==4 and a[:2]==["CGC0526","CGC-Icons"] else None


def git(root,*args):
    return subprocess.check_output(["git",*args], cwd=root)


def snapshot(root, ref):
    def read(p):
        return json.loads(git(root,"show",f"{ref}:{p}"))
    result={}
    covered=set()
    tree={}
    for row in git(root,"ls-tree","-r","-z",ref).decode().split("\0"):
        if row:
            meta,p=row.split("\t",1)
            tree[p]=meta.split()[-1]
    def add(kind,key,version,link=None,path=None):
        row=f"{kind}:{key}"
        if row in result:
            raise ValueError(f"Duplicate asset identity: {row}")
        if path:
            covered.add(path)
        result[row]={"fingerprint":slug([version,path,tree.get(path)]),"link":link,"path":path}
    for x in read(APP)["icons"]:
        p=image_path(x["url"])
        add("app",x["name"],x["url"],x["url"],p)
    # Membership in the VPN subset is user-facing. Removing it is a delisting even if the App remains.
    for x in read("VPN.json")["icons"]:
        add("vpn",x["name"],x["url"],x["url"],image_path(x["url"]))
    for x in read("Flags.json")["icons"]:
        p=image_path(x["url"])
        add("flag",x["name"],x["url"],x["url"],p)
    for x in read(STABLE)["icons"]:
        add("stable",x["id"],[x["pinned_url"],x["sha"]],x["url"],x["path"])
    for x in read(COMPAT)["icons"]:
        add("compat", x["file"], x["sha"], None, "IconSet/Original-Compatibility/"+x["file"])
    for p,sha in tree.items():
        if p in covered or not (p.startswith(("IconSet/","Stable/")) or p=="Orz3-Clarity-Preview.jpg"):
            continue
        if PurePosixPath(p).suffix.lower() in {".png",".svg",".webp",".ico",".jpg",".jpeg",".gif",".icns",".avif"}:
            add("archive",p,sha,None,p)
    # Track all physical files separately for deletion, even if their pinned catalog URLs survive.
    return result, tree


def regional_renames(root, base, head):
    """Pair changed regional labels only when the permanent catalog ID survives."""
    from catalog_identity import FLAGS as INDEX, POLICY, FLAG_REGISTRY, regional_asset, regional_ids

    def read(ref, path):
        return json.loads(git(root, "show", f"{ref}:{path}"))

    def names(ref, policy):
        rows = read(ref, INDEX)["icons"]
        ids = regional_ids(rows, policy)
        return {ids[regional_asset(row)]: "flag:" + row["name"] for row in rows}

    before, after = read(base, POLICY), read(head, POLICY)
    if FLAG_REGISTRY not in before or FLAG_REGISTRY not in after:
        return {}
    old_names, new_names = names(base, before), names(head, after)
    return {name: new_names[key] for key, name in old_names.items()
            if key in new_names and name != new_names[key]}


def align_regional_names(old, new, renames):
    result = dict(old)
    for before, after in renames.items():
        # Never hide a removal by overwriting or reusing another display key.
        if before not in old or after in old or before in new or after not in new:
            raise ValueError(f"Ambiguous regional rename: {before!r} → {after!r}")
        result[after] = result.pop(before)
    return result


def changes(old,new,oldtree,newtree):
    changed={k:v["fingerprint"] for k,v in new.items()
             if (k not in old or v!=old[k]) and not (k.startswith("archive:") and v["path"] in oldtree
             and oldtree[v["path"]]==newtree.get(v["path"]))}
    removed={k:v["fingerprint"] for k,v in old.items()
             if not k.startswith("archive:") and (k not in new or (k.startswith("stable:") and old[k]["link"]!=new[k]["link"]))}
    for p,b in oldtree.items():
        if p not in newtree and p.startswith(("IconSet/","Stable/")) and PurePosixPath(p).suffix.lower() in {".png",".svg",".webp",".ico",".jpg",".jpeg",".gif",".icns",".avif"}:
            removed["file:"+p]=slug(b)
    return changed, removed


def valid_date(v):
    try:
        return isinstance(v,str) and date.fromisoformat(v).isoformat()==v
    except ValueError:
        return False


def validate(changed, removed, review):
    problems=[]
    for k,f in changed.items():
        d=review["reviews"].get(k,{})
        # A VPN row only reuses the corresponding app asset, and its identity is unchanged
        # when the very same URL appears in both catalogs. The caller verifies the subset.
        if k.startswith("vpn:"):
            continue
        state=d.get("status")
        source=d.get("source")
        evidence=d.get("evidence")
        evidence_ok=safe_reference(evidence)
        apple_authorized=(state=="user-authorized" and d.get("scope")=="public-redistribution"
                          and evidence_ok and not apple_artwork_reference(evidence))
        source_ok=safe_artwork_source(source,apple_authorized)
        if state=="source-only":
            documented=source_ok
        elif state in {"upstream-terms","project-owned","user-authorized"}:
            documented=evidence_ok
        elif state=="provisional":
            # Existing explicit provisional approvals remain valid.
            documented=(source_ok and evidence_ok and d.get("approved_by")=="CGC0526"
                        and valid_date(d.get("approved_on")))
        else:
            documented=False
        if (d.get("fingerprint")!=f or not documented
                or (source is not None and not source_ok)
                or (evidence is not None and not evidence_ok)
                or not valid_date(d.get("reviewed_on"))
                or len(str(d.get("note","")).strip())<6):
            problems.append(f"REVIEW {k} {f}: attach a version-matched source (source-only) or an authorization reference.")
    for k,f in removed.items():
        d=review["removals"].get(k,{})
        if (d.get("fingerprint")!=f or d.get("approved_by")!="CGC0526"
                or not valid_date(d.get("approved_on")) or len(str(d.get("reason","")).strip())<6):
            problems.append(f"REMOVAL {k} {f}: retain artwork, listing and stable URL unless the owner explicitly authorized this removal.")
    return problems


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-ref",required=True)
    p.add_argument("--head-ref",default="HEAD")
    links = p.add_mutually_exclusive_group()
    links.add_argument("--network", action="store_true",
                       help="verify changed pins online (default in GitHub Actions)")
    links.add_argument("--offline", action="store_true",
                       help="check identity, provenance and removal rules without fetching assets")
    a=p.parse_args()
    if not HEX.fullmatch(a.base_ref) or (a.head_ref!="HEAD" and not HEX.fullmatch(a.head_ref)):
        p.error("use complete commit hashes, or HEAD for --head-ref")
    root=Path(__file__).resolve().parents[1]
    from catalog_identity import check_transition
    try:
        old_rows=json.loads(git(root,"show",f"{a.base_ref}:{APP}"))["icons"]
        new_rows=json.loads(git(root,"show",f"{a.head_ref}:{APP}"))["icons"]
        catalog_policy=json.loads(git(root,"show",f"{a.head_ref}:catalog-policy.json"))
        check_transition(old_rows,new_rows,catalog_policy)
        from reference_geometry import require_reference_geometry
        require_reference_geometry(new_rows)
    except ValueError as exc:
        raise SystemExit(f"ICON ID: {exc}") from None
    from restore_app_icon import SNAPSHOTS, verify_snapshot_transition
    try:
        old_snapshot = {"version": 1, "snapshots": []}
        if git(root,"ls-tree",a.base_ref,"--",SNAPSHOTS).strip():
            old_snapshot=json.loads(git(root,"show",f"{a.base_ref}:{SNAPSHOTS}"))
        new_snapshot=json.loads(git(root,"show",f"{a.head_ref}:{SNAPSHOTS}"))
        verify_snapshot_transition(old_snapshot,new_snapshot)
    except (ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"SNAPSHOTS: {exc}") from None
    from release_impact import report as release_impact
    try:
        release_impact(root, a.base_ref, a.head_ref)
    except ValueError as exc:
        raise SystemExit(f"RELEASE IMPACT: {exc}") from None
    old,oldtree=snapshot(root,a.base_ref)
    new,newtree=snapshot(root,a.head_ref)
    policy=json.loads(git(root,"show",f"{a.head_ref}:{EVIDENCE}"))
    if policy.get("schema_version")!=1 or not isinstance(policy.get("reviews"),dict) or not isinstance(policy.get("removals"),dict):
        raise SystemExit("Invalid artwork evidence schema")
    try:
        aligned=align_regional_names(old,new,regional_renames(root,a.base_ref,a.head_ref))
    except ValueError as exc:
        raise SystemExit(f"REGIONAL RENAME: {exc}") from None
    c,d=changes(aligned,new,oldtree,newtree)
    failures=validate(c,d,policy)
    if failures:
        raise SystemExit("\n".join(failures))
    if not a.offline and (a.network or os.environ.get("GITHUB_ACTIONS")=="true"):
        from check_release_links import verify_changed_links
        count, failures=verify_changed_links(root,a.base_ref,a.head_ref)
        if failures:
            raise SystemExit("\n".join(failures))
        print(f"Release links: {count} new/changed pinned PNG(s) verified against release bytes.")
    print(f"Artwork review: {len(c)} added/changed identities; {len(d)} removals with recorded approval.")


if __name__=="__main__":
    main()
