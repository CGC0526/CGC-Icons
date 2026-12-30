#!/usr/bin/env python3
"""Prepare, preflight and verify one CGC Icons release without writing remote state."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import PackageNotFoundError, version
import os
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote
sys.dont_write_bytecode = True

from catalog_identity import FLAGS, POLICY, check_regional_transition, load, regional_png_size
from check_release_links import (
    Candidate,
    LinkRejected,
    LinkUnverified,
    MAX_BODY,
    fetch_png,
    pinned_image_path,
    static_png_info,
    verify_candidate,
)
from check_stable_release import REPO

ROOT = Path(__file__).resolve().parents[1]
HEX = re.compile(r"[0-9a-f]{40}", re.ASCII)
CHECKS = (
    ("validate_catalog.py",),
    ("generate_catalog.py", "--check"),
    ("refresh_overview.py", "--check"),
    ("build_rights_register.py", "--check"),
    ("build_gallery.py", "--check"),
    ("gallery_release.py", "--check"),
)
GENERATORS = (
    "generate_catalog.py",
    "refresh_overview.py",
    "build_rights_register.py",
    "build_gallery.py",
    "gallery_release.py",
)


def run_git(*args, root=ROOT):
    return subprocess.check_output(["git", *args], cwd=root)


def sha(value):
    if not HEX.fullmatch(value) or value == "0" * 40:
        raise argparse.ArgumentTypeError("use a complete, nonzero Git commit SHA")
    return value


def check_python(root=ROOT):
    # Using one minor gives local GitHub runner environments the same wheel ABI.
    expected = (root / ".python-version").read_text(encoding="ascii").strip()
    actual = ".".join(str(x) for x in sys.version_info[:2])
    if actual != expected:
        raise ValueError(f"Expected Python {expected}, found {actual}; use the release virtual environment.")
    for line in (root / "requirements-release.txt").read_text(encoding="ascii").splitlines():
        if not line or line.startswith("#"):
            continue
        name, expected_version = line.split("==", 1)
        try:
            installed = version(name)
        except PackageNotFoundError:
            installed = "not installed"
        if installed != expected_version:
            raise ValueError(
                f"{name} must be {expected_version}, found {installed}; install requirements-release.txt."
            )


def call(*args, module=False):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    command = [sys.executable, "-m", *args] if module else [sys.executable, str(ROOT / "scripts" / args[0]), *args[1:]]
    print("+", " ".join(args), flush=True)
    subprocess.run(command, cwd=ROOT, env=env, check=True)


def committed_base(base):
    if run_git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("Commit or restore tracked changes before comparing the release to its base.")
    try:
        run_git("merge-base", "--is-ancestor", base, "HEAD")
    except subprocess.CalledProcessError:
        raise ValueError("The supplied main commit is not a local ancestor of HEAD; fetch or rebase first.") from None


# One-time, explicitly authorized CGC0526 artwork replacement (2026-12-30).
# The pre-approval main commit, exact regular-file mode, M status, path and
# both blob IDs are bound here. It cannot authorize any subsequent baseline,
# additional PNG, deletion, rename, type/mode change, or different image.
# All existing stable provenance, artwork and public-pin checks still run.
_CGC_BILIBILI_BLUE_BASE = "f3ba8953631556f7c06fe97b59394289cb61223a"
_CGC_BILIBILI_BLUE_RAW = (
    b":100644 100644 6ff79bc67e65f071917d1a20200db270010dae9f "
    b"d4dc2d451bffd20a79b81f2c0d1981abaf1260f6 M\0Stable/Icons/bilibili.png\0"
)


def approved_bilibili_blue_replacement(base, raw_png_diff):
    """Accept only the single, exact already-approved replacement."""
    return base == _CGC_BILIBILI_BLUE_BASE and raw_png_diff == _CGC_BILIBILI_BLUE_RAW


# A second one-time, explicitly authorized CGC0526 replacement (2026-12-30).
# Only the exact D-version source addition and corresponding Stable replacement
# are permitted; both are the same approved bytes. Earlier receipts retain
# their original, immutable base and cannot be reused for this publication.
_CGC_DOWNLOAD_D_BASE = "cdb67c3233a432ba6365b795762c796de9f27673"
_CGC_DOWNLOAD_D_RAW = (
    b":000000 100644 0000000000000000000000000000000000000000 "
    b"105bb87b7f7a7aa33f0ea9a249cfe6bd53e8b91e A\0IconSet/Qure-Color-Apps/Categories/Download-D.png\0"
    b":100644 100644 d1634f1c59fb252b0356bd6503ecd09c999b40c5 "
    b"105bb87b7f7a7aa33f0ea9a249cfe6bd53e8b91e M\0Stable/Icons/download.png\0"
)


def approved_download_d_replacement(base, raw_png_diff):
    """Accept only the exact source and Stable D-version approval receipt."""
    return base == _CGC_DOWNLOAD_D_BASE and raw_png_diff == _CGC_DOWNLOAD_D_RAW


# One-time CGC-approved visual scale revision (2026-12-31). The approved
# preview was normalized to the existing 512px Stable size; both paths must
# contain the same exact normalized bytes. No general PNG exception.
_CGC_DOWNLOAD_SCALE_BASE = "7fdc09da841f7c3ce778bb19540114d25e5da7f3"
_CGC_DOWNLOAD_SCALE_RAW = (
    b":000000 100644 0000000000000000000000000000000000000000 "
    b"95af9db7b5ca4f7105b072b7ef8dcd3ed066f32f A\0IconSet/Qure-Color-Apps/Categories/Download-D-Large.png\0"
    b":100644 100644 105bb87b7f7a7aa33f0ea9a249cfe6bd53e8b91e "
    b"95af9db7b5ca4f7105b072b7ef8dcd3ed066f32f M\0Stable/Icons/download.png\0"
)


def approved_download_scale_replacement(base, raw_png_diff):
    return base == _CGC_DOWNLOAD_SCALE_BASE and raw_png_diff == _CGC_DOWNLOAD_SCALE_RAW


def verify_existing_png_protection(base, *, root=ROOT):
    """Retain existing PNG protection except each exact immutable approval receipt."""
    modified = run_git("diff", "--no-renames", "--diff-filter=MDT",
                       "--name-only", base, "HEAD", "--", ":(icase)*.png", root=root)
    if not modified:
        return
    # Include all PNG changes, not just existing modifications, so the receipt
    # cannot be used to slip any other PNG into its publication.
    raw = run_git("diff", "--no-renames", "--raw", "--no-abbrev", "-z",
                  base, "HEAD", "--", ":(icase)*.png", root=root)
    if approved_bilibili_blue_replacement(base, raw):
        print("CGC0526 2026-12-30 one-time approval: exact Bilibili blue Stable PNG.", flush=True)
        return
    if approved_download_d_replacement(base, raw):
        print("CGC0526 2026-12-30 one-time approval: exact Download D source and Stable PNG.", flush=True)
        return
    if approved_download_scale_replacement(base, raw):
        print("CGC0526 2026-12-31 one-time approval: exact Download enlarged PNG.", flush=True)
        return
    raise ValueError("Existing PNG changed. Obtain owner approval before release: "
                     + modified.decode("utf-8", "replace")[:600])


def asset_paths(diff):
    parts = diff.split(b"\0")
    if parts[-1:] != [b""] or len(parts) % 2 != 1:
        raise ValueError("Unexpected Git name/status output for the asset commit.")
    paths = []
    for status, raw in zip(parts[:-1:2], parts[1::2]):
        name = raw.decode("utf-8")
        if status != b"A" or not name.startswith("IconSet/") or not name.lower().endswith(".png"):
            raise ValueError(f"Asset stage may only add new PNGs under IconSet/: {name!r}")
        paths.append(name)
    if not paths:
        raise ValueError("Asset stage is empty; skip it for a release without new PNGs.")
    return paths


def verify_asset_stage(base, ref, online=False, *, root=ROOT, download=fetch_png):
    """Verify the exact bytes in an asset-only commit; never push or publish."""
    parents = run_git("rev-list", "--parents", "-n", "1", ref, root=root).decode().split()
    if parents != [ref, base]:
        raise ValueError("The asset commit must have the selected main commit as its only parent.")
    paths = asset_paths(run_git("diff", "--name-status", "--no-renames", "-z", base, ref, "--", root=root))
    data = {}
    items = {}
    for path in paths:
        entry = run_git("ls-tree", "-z", ref, "--", path, root=root)
        header, sep, listed = entry.partition(b"\t")
        pieces = header.split()
        if (not sep or listed != path.encode() + b"\0" or len(pieces) != 3
                or pieces[0] != b"100644" or pieces[1] != b"blob"):
            raise ValueError(f"Asset is not a regular non-executable file: {path!r}")
        blob = pieces[2].decode("ascii")
        if int(run_git("cat-file", "-s", blob, root=root)) > MAX_BODY:
            raise ValueError(f"PNG exceeds the release size limit: {path!r}")
        url = f"{REPO}{ref}/{quote(path, safe='/')}"
        pinned_image_path(url)
        png = run_git("cat-file", "blob", blob, root=root)
        size = static_png_info(png)
        if (path.startswith("IconSet/Qure-Color-Area-Extended/") and size != regional_png_size(path)):
            edge = regional_png_size(path)[0]
            raise ValueError(f"Regional PNG must be {edge}×{edge}: {path!r}")
        data[path] = png
        items[path] = Candidate(path, url, path, size, blob)
    if online:
        def check(item):
            try:
                verify_candidate(item, data.__getitem__, download)
            except (LinkRejected, LinkUnverified) as exc:
                return f"{item.label!r}: {exc}"
            return None

        with ThreadPoolExecutor(max_workers=8) as pool:
            problems = [r for r in pool.map(check, items.values()) if r]
        if problems:
            raise ValueError("Asset pins not ready. Leave the catalog unchanged:\n" + "\n".join(problems))
    where = "identical public bytes" if online else "local Git tree only; not yet verified online"
    print(f"Asset stage: {len(paths)} PNG(s), {where}.")
    return len(paths)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="phase", required=True)
    modes.add_parser("prepare", help="regenerate derived files only; does not commit or publish")
    offline = modes.add_parser("local", help="verify generated files, source policy and tests without network")
    offline.add_argument("--base-ref", type=sha, help="exact prior main commit; required to check the change set")
    offline.add_argument("--preview", type=Path, help="optional before/after preview output (requires --base-ref)")
    online = modes.add_parser("links", help="verify new pins and Stable assets online, before merging")
    online.add_argument("--base-ref", type=sha, required=True)
    assets = modes.add_parser("assets", help="verify an asset-only commit, before changing the catalog")
    assets.add_argument("--base-ref", type=sha, required=True)
    assets.add_argument("--asset-ref", type=sha, required=True)
    assets.add_argument("--online", action="store_true", help="require exact public bytes after pushing the asset commit")
    args = parser.parse_args()
    try:
        check_python()
        if args.phase == "assets":
            verify_asset_stage(args.base_ref, args.asset_ref, args.online)
            return
        if args.phase == "prepare":
            for name in GENERATORS:
                call(name)
            return
        if args.phase == "local":
            if args.preview and not args.base_ref:
                parser.error("--preview requires --base-ref")
            if args.base_ref:
                committed_base(args.base_ref)
            for step in CHECKS:
                call(*step)
            if args.base_ref:
                verify_existing_png_protection(args.base_ref)
                flags = load(ROOT, FLAGS)["icons"]
                check_regional_transition(
                    json.loads(run_git("show", f"{args.base_ref}:{FLAGS}"))["icons"],
                    json.loads(run_git("show", f"{args.base_ref}:{POLICY}")),
                    flags, load(ROOT, POLICY),
                )
                print(f"Regional identity continuity verified for {len(flags)} entries.", flush=True)
                call("check_flag_editions.py", "--base-ref", args.base_ref)
                call("check_artwork_changes.py", "--base-ref", args.base_ref, "--offline")
                call("check_stable_release.py", "--base-ref", args.base_ref, "--offline")
                call("stable_provenance.py", "--base-ref", args.base_ref)
            else:
                call("check_flag_editions.py")
                call("stable_provenance.py")
            call("unittest", "discover", "-s", "tests", module=True)
            if args.preview:
                call("stable_visual_review.py", "--base-ref", args.base_ref, "--output", str(args.preview.resolve()))
            print("Local preflight passed. It does not verify public URLs.", flush=True)
            return
        committed_base(args.base_ref)
        call("check_release_links.py", "--base-ref", args.base_ref)
        call("check_stable_release.py", "--base-ref", args.base_ref)
        print("Published pins verified; the catalog check and approval remain required.", flush=True)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Release preflight stopped: {exc}\n")


if __name__ == "__main__":
    main()
