#!/usr/bin/env python3
"""Preview or restore one catalog icon, or register a pinned read-only catalog snapshot."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from datetime import date
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import unicodedata
from urllib import error, request
import zlib

from check_artwork_changes import APP, EVIDENCE, slug
from release_stable import BASE, NoRedirects, check_image, check_pin, git_blob, read_limited, safe_file
from validate_catalog import HASH, MAX_BODY, pairs, safe_image_url

SNAPSHOTS = "docs/catalog-snapshots.json"
INDEXES = {"apps": "Apps.json", "vpn": "VPN.json", "flags": "Flags.json"}
ID = re.compile(r"[a-z0-9][a-z0-9._:-]{0,119}")
DOC_LIMIT = 16 * 1024 * 1024
# Display identity, collection membership, and lookup metadata belong to the
# current entry. All other fields describe the selected artwork version.
IDENTITY = {
    "icon_id", "name", "app", "catalog_section", "group", "region", "style",
    "subcategory", "apple_platform", "platforms", "brand_family", "variant",
    "search_aliases", "aliases", "alias", "previous_display_name", "usage",
    "bundle", "current_product_name", "product_status", "status_reference",
    "name_review",
}


def run_git(root: Path, *args: str) -> bytes:
    proc = subprocess.run(
        ["git", "-C", str(root), *args], stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, check=False, timeout=30,
    )
    if proc.returncode:
        raise ValueError("Git history unavailable; use a complete trusted CGC-Icons checkout and full commit SHA")
    return proc.stdout


def ancestor(root: Path, ref: str) -> None:
    if not HASH.fullmatch(ref):
        raise ValueError("use a full 40-character repository commit SHA")
    if Path(os.fsdecode(run_git(root, "rev-parse", "--show-toplevel").strip())).resolve() != root.resolve():
        raise ValueError("run from the repository checkout")
    if run_git(root, "cat-file", "-t", ref).strip() != b"commit":
        raise ValueError("reference must be a commit, not a tree or blob")
    run_git(root, "merge-base", "--is-ancestor", ref, "HEAD")


def git_doc(root: Path, commit: str, path: str) -> bytes:
    ref = f"{commit}:{path}"
    if int(run_git(root, "cat-file", "-s", ref)) > DOC_LIMIT:
        raise ValueError(f"historical file is too large: {path}")
    return run_git(root, "show", ref)


def parse_json(value: bytes) -> dict:
    obj = json.loads(value, object_pairs_hook=pairs)
    if not isinstance(obj, dict):
        raise ValueError("expected a JSON object")
    return obj


def encode(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def icon_rows(manifest: dict) -> list[dict]:
    rows = manifest.get("icons")
    if not isinstance(rows, list) or not rows or any(not isinstance(x, dict) for x in rows):
        raise ValueError("invalid or empty icon list")
    return rows


def choose(rows: list[dict], icon_id: str) -> dict:
    found = [row for row in rows if row.get("icon_id") == icon_id]
    if len(found) != 1:
        raise ValueError("icon ID missing or ambiguous")
    return found[0]


def historical(rows: list[dict], current: dict, legacy_name: str | None) -> dict:
    if any("icon_id" in row for row in rows):
        if legacy_name is not None:
            raise ValueError("legacy name is only for snapshots that predate icon IDs")
        return choose(rows, current["icon_id"])
    if legacy_name is None or legacy_name != current["name"]:
        raise ValueError("pre-ID snapshot: supply --legacy-name with the unchanged exact display name")
    found = [row for row in rows if row.get("name") == legacy_name]
    if len(found) != 1:
        raise ValueError("exact legacy name is missing or ambiguous")
    for key in ("app", "style", "variant"):
        if found[0].get(key) != current.get(key):
            raise ValueError("legacy row does not match the current application and variant")
    return found[0]


def asset_path(url: str) -> str:
    if not safe_image_url(url, pin=True):
        raise ValueError("expected an immutable first-party PNG URL")
    return check_pin(url, "")


def fetch_exact(url: str, limit: int) -> bytes:
    req = request.Request(url, headers={"User-Agent": "CGC-Icons-Snapshot-Verify"})
    for attempt in range(2):
        try:
            with request.build_opener(NoRedirects()).open(req, timeout=12) as response:
                data = response.read(limit + 1)
            if len(data) > limit:
                raise ValueError("public response exceeds size limit")
            return data
        except error.HTTPError as exc:
            if exc.code not in {408, 429, 500, 502, 503, 504} or attempt:
                raise ValueError(f"immutable URL returned HTTP {exc.code}") from exc
        except (error.URLError, TimeoutError) as exc:
            if attempt:
                raise ValueError("immutable URL temporarily unavailable; nothing was written") from exc
    raise AssertionError("unreachable")


def load_current(root: Path, rel: str) -> tuple[Path, bytes, dict]:
    file = safe_file(root, rel)
    data = read_limited(file, DOC_LIMIT)
    obj = parse_json(data)
    if encode(obj) != data:
        raise ValueError(f"{rel} is not canonically formatted; refusing unrelated edits")
    return file, data, obj


def blob_at(root: Path, ref: str, path: str) -> str:
    # A symlink is also a Git blob, but must never qualify as a published image.
    listing = run_git(root, "ls-tree", "-z", ref, "--", path)
    head, separator, actual = listing.partition(b"\t")
    if not separator or actual != os.fsencode(path) + b"\0":
        raise ValueError(f"historical or current tracked image path is missing: {path}")
    mode, typ, digest = head.split()
    if mode not in {b"100644", b"100755"} or typ != b"blob":
        raise ValueError(f"not a regular tracked PNG: {path}")
    return digest.decode("ascii")


def verify_artwork(root: Path, commit: str, url: str, declared_size=None) -> str:
    path = asset_path(url)
    expected = blob_at(root, commit, path)
    if blob_at(root, "HEAD", path) != expected:
        raise ValueError("historical PNG is not present with the same bytes at HEAD; will not overwrite")
    data = read_limited(safe_file(root, path), MAX_BODY)
    if git_blob(data) != expected:
        raise ValueError("current worktree PNG differs from HEAD; nothing was changed")
    size = check_image(data)
    if declared_size is not None and (type(declared_size) is not int or size != declared_size):
        raise ValueError("historical PNG does not match its recorded dimensions")
    if fetch_exact(url, MAX_BODY) != data:
        raise ValueError("live pinned PNG differs from historical Git bytes; nothing was changed")
    return expected


def replacement(current: dict, previous: dict) -> dict:
    out = {k: (v if k in IDENTITY else previous[k])
           for k, v in current.items() if k in IDENTITY or k in previous}
    out.update({k: v for k, v in previous.items() if k not in IDENTITY and k not in out})
    return out


def stage(path: Path, data: bytes, exits: ExitStack) -> Path:
    fd, name = tempfile.mkstemp(prefix=".cgc-catalog-", dir=path.parent)
    tmp = Path(name)
    exits.callback(tmp.unlink, missing_ok=True)
    with os.fdopen(fd, "wb") as out:
        os.fchmod(out.fileno(), stat.S_IMODE(path.stat().st_mode))
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    return tmp


def install(changes: list[tuple[Path, bytes, bytes]]) -> None:
    for path, before, _ in changes:
        if path.read_bytes() != before:
            raise ValueError("files changed during preflight; retry from the current checkout")
    with ExitStack() as exits:
        staged = [(path, stage(path, before, exits), stage(path, after, exits))
                  for path, before, after in changes if before != after]
        done = []
        try:
            for path, before, after in staged:
                os.replace(after, path)
                done.append((path, before))
        except BaseException:
            for path, before in reversed(done):
                os.replace(before, path)
            raise


def restore(root: Path, icon_id: str, commit: str, legacy_name: str | None = None,
            apply: bool = False) -> None:
    if not ID.fullmatch(icon_id):
        raise ValueError("invalid icon ID")
    ancestor(root, commit)
    src, src_old, manifest = load_current(root, APP)
    rows = icon_rows(manifest)
    current = choose(rows, icon_id)
    previous = historical(icon_rows(parse_json(git_doc(root, commit, APP))), current, legacy_name)
    asset_path(current["url"])
    if not isinstance(previous.get("source"), str) or not previous["source"].strip():
        raise ValueError("historical source record is missing")
    url = previous["url"]
    path = asset_path(url)
    digest = verify_artwork(root, commit, url, previous.get("size"))
    print(f"{current['name']} [{icon_id}]\n  current: {current['url']}\n  restore: {url} [{digest}]")
    if url == current["url"]:
        print("This exact pinned version is already current; no files changed.")
        return
    dst, evidence_old, evidence = load_current(root, EVIDENCE)
    if evidence.get("schema_version") != 1 or not isinstance(evidence.get("reviews"), dict):
        raise ValueError("unexpected artwork review schema")
    evidence["reviews"]["app:" + current["name"]] = {
        "fingerprint": slug([url, path, digest]),
        "status": "source-only",
        "source": url,
        "reviewed_on": date.today().isoformat(),
        "note": f"Restore the previously published PNG and its exact source metadata from {commit}.",
    }
    rows[rows.index(current)] = replacement(current, previous)
    if apply:
        install([(src, src_old, encode(manifest)), (dst, evidence_old, encode(evidence))])
        print("Local manifest and review updated. Regenerate indexes, gallery and rights tables; nothing has been pushed.")
    else:
        print("Preflight passed; no files changed. Use --apply to update the local manifest and review.")


def snapshot_record(ref: str, label: str) -> dict:
    return {"id": "catalog-" + ref[:12], "label": label, "ref": ref,
            **{key: BASE + ref + "/" + path for key, path in INDEXES.items()}}


def index_entries(value: bytes) -> dict[str, str]:
    manifest = parse_json(value)
    if not isinstance(manifest.get("name"), str) or not manifest["name"].strip():
        raise ValueError("client index lacks a name")
    names = set()
    result = {}
    for row in icon_rows(manifest):
        name, url = row.get("name"), row.get("url")
        if not isinstance(name, str) or not name.strip() or name != name.strip():
            raise ValueError("client index has an invalid icon name")
        key = unicodedata.normalize("NFKC", name).casefold()
        if key in names:
            raise ValueError("client index has a duplicated icon name")
        asset_path(url)
        names.add(key)
        result[name] = url
    return result


def validate_snapshot_manifest(doc: dict) -> list[dict]:
    if not isinstance(doc, dict):
        raise ValueError("invalid snapshot index schema")
    rows = doc.get("snapshots")
    if doc.get("version") != 1 or not isinstance(rows, list):
        raise ValueError("invalid snapshot index schema")
    seen_ids, seen_refs = set(), set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid snapshot row")
        ref, label = row.get("ref"), row.get("label")
        if (not isinstance(ref, str) or not HASH.fullmatch(ref) or not valid_label(label)
                or row != snapshot_record(ref, label)
                or row["id"] in seen_ids or ref in seen_refs):
            raise ValueError("noncanonical or duplicate snapshot row")
        seen_ids.add(row["id"])
        seen_refs.add(ref)
    return rows


def verify_snapshot_transition(previous: dict, current: dict) -> None:
    """Retain already published fallback URLs; labels can still be clarified."""
    before = validate_snapshot_manifest(previous)
    after = {row["id"]: row for row in validate_snapshot_manifest(current)}
    for row in before:
        newer = after.get(row["id"])
        if newer is None or any(newer[k] != row[k] for k in ("ref", *INDEXES)):
            raise ValueError(f"Retain existing immutable snapshot: {row['id']}")


def valid_label(label) -> bool:
    return (isinstance(label, str) and bool(label) and len(label) <= 80 and label == label.strip()
            and not any(unicodedata.category(c).startswith("C") for c in label))


def register_snapshot(root: Path, commit: str, label: str | None = None, apply: bool = False) -> None:
    ancestor(root, commit)
    if label is None:
        label = f"图标库固定版 · {commit[:12]}"
    if not valid_label(label):
        raise ValueError("invalid snapshot label")
    record = snapshot_record(commit, label)
    checked = {}
    for key, path in INDEXES.items():
        local = git_doc(root, commit, path)
        checked[key] = index_entries(local)
        if fetch_exact(record[key], DOC_LIMIT) != local:
            raise ValueError(f"public immutable index does not match Git: {path}")
    if not checked["vpn"].items() <= checked["apps"].items():
        raise ValueError("VPN snapshot entries do not match its application snapshot")
    dst, before, doc = load_current(root, SNAPSHOTS)
    entries = validate_snapshot_manifest(doc)
    matches = [entry for entry in entries if entry["id"] == record["id"]]
    if matches:
        if matches[0]["ref"] != record["ref"]:
            raise ValueError("snapshot ID collides with a different commit")
        print("This immutable snapshot is already registered; no files changed.")
        return
    print(json.dumps(record, ensure_ascii=False, indent=2))
    if apply:
        entries.insert(0, record)
        install([(dst, before, encode(doc))])
        print("Local snapshot index updated; current import links and repository history are unchanged.")
    else:
        print("Snapshot preflight passed; no files changed. Use --apply to register it.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    r = commands.add_parser("restore", help="restore one current icon without changing its name or category")
    r.add_argument("icon_id", metavar="ID")
    r.add_argument("--legacy-name", help="required exact unchanged display name for pre-ID snapshots")
    s = commands.add_parser("snapshot", help="register an immutable, independently importable catalog snapshot")
    s.add_argument("--label")
    for cmd in (r, s):
        cmd.add_argument("--from-commit", required=True, metavar="SHA")
        cmd.add_argument("--apply", action="store_true", help="write local metadata; the default only previews")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    try:
        if args.mode == "restore":
            restore(root, args.icon_id, args.from_commit, args.legacy_name, args.apply)
        else:
            register_snapshot(root, args.from_commit, args.label, args.apply)
    except (KeyError, OSError, ValueError, zlib.error, subprocess.TimeoutExpired) as exc:
        print(f"Catalog operation stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
