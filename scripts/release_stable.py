#!/usr/bin/env python3
"""Plan, apply, or roll back one Stable icon. Never commits, pushes, or reads configs."""
import argparse
from contextlib import ExitStack
import fcntl
from hashlib import sha1
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import tempfile
from urllib import error, parse, request
import zlib

from validate_catalog import GITHUB_RAW, HASH, MAX_BODY, REPO, pairs, png_info

BASE = f"https://{GITHUB_RAW}{REPO}"
INDEX = "Stable/Index.json"
INDEX_LIMIT = 1024 * 1024
ICON_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
TYPES = {"repository-pinned", "compatibility-original"}
UNSAFE_CHARS = re.compile(r"[\x00-\x1f\x7f\\%:?#@]")
PRIVATE_METADATA = {b"tEXt", b"iTXt", b"zTXt", b"eXIf"}


def check_pin(value, icon_id):
    """Accept only canonical immutable own-repository image links, with no credentials."""
    if not isinstance(value, str) or not value.startswith(BASE) or any(c.isspace() for c in value):
        raise ValueError("use an immutable raw CGC-Icons HTTPS link")
    commit, sep, encoded = value[len(BASE):].partition("/")
    if not sep or not HASH.fullmatch(commit):
        raise ValueError("source must use a full 40-character Git commit")
    decoded = parse.unquote(encoded, errors="strict")
    parts = decoded.split("/")
    if (
        parse.quote(decoded, safe="/") != encoded or UNSAFE_CHARS.search(decoded)
        or not all(part and not part.startswith(".") for part in parts)
        or not parts[-1].endswith(".png")
        or not ((parts[0] == "IconSet" and len(parts) >= 3)
                or decoded == f"Stable/Icons/{icon_id}.png")
    ):
        raise ValueError("source must be a canonical PNG in IconSet/ or this Stable icon")
    return decoded


def check_image(data, clean=False):
    if len(data) > MAX_BODY:
        raise ValueError("PNG exceeds size limit")
    width, height = png_info(data)
    if width != height or not 16 <= width <= 1024:
        raise ValueError(f"expect a square PNG between 16 and 1024 px; got {width}×{height}")
    # Ensure critical chunks are decodable, not merely checksummed. Don't allow an
    # animated icon or text/EXIF metadata as a new publication source.
    color, depth = data[25], data[24]
    offset, seen = 8, set()
    closed_idat = False
    while offset < len(data):
        length, kind = struct.unpack_from(">I4s", data, offset)
        if kind in {b"acTL", b"fcTL", b"fdAT"}:
            raise ValueError("animated PNG is not a Stable icon")
        if clean and kind in PRIVATE_METADATA:
            raise ValueError("new PNG contains text or EXIF metadata; sanitize and commit the source first")
        if kind == b"PLTE":
            if (kind in seen or b"IDAT" in seen or color in (0, 4)
                    or length % 3 or not 1 <= length // 3 <= (1 << depth if color == 3 else 256)):
                raise ValueError("invalid PNG palette")
        elif kind == b"IDAT":
            if closed_idat or (color == 3 and b"PLTE" not in seen):
                raise ValueError("invalid PNG data chunk ordering or missing palette")
        elif kind == b"IHDR":
            if seen:
                raise ValueError("duplicate PNG header")
        elif kind != b"IEND" and not (kind[0] & 32):
            raise ValueError("unsupported PNG critical chunk")
        if kind != b"IDAT" and b"IDAT" in seen:
            closed_idat = True
        seen.add(kind)
        offset += length + 12
    return width


def git_blob(data):
    return sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


class NoRedirects(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("refused source URL redirect")


def fetch(pin):
    req = request.Request(pin, headers={"User-Agent": "CGC-Icons-Stable-Release"})
    try:
        with request.build_opener(NoRedirects()).open(req, timeout=20) as response:
            return response.read(MAX_BODY + 1)
    except error.HTTPError as exc:
        raise ValueError(f"pinned source returned HTTP {exc.code}") from exc
    except error.URLError as exc:
        raise ValueError("could not reach the pinned source") from exc


def safe_file(root, rel):
    path = root
    components = Path(rel).parts
    for i, part in enumerate(components):
        path /= part
        mode = path.lstat().st_mode
        if not (stat.S_ISREG(mode) if i == len(components) - 1 else stat.S_ISDIR(mode)):
            raise ValueError(f"not a regular repository path: {rel}")
    return path


def read_limited(path, limit):
    with path.open("rb") as handle:
        value = handle.read(limit + 1)
    if len(value) > limit:
        raise ValueError(f"{path.name} exceeds size limit")
    return value


def encode_manifest(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def select_row(raw, icon_id):
    manifest = json.loads(raw.decode(), object_pairs_hook=pairs)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("icons"), list):
        raise ValueError("invalid Stable manifest")
    target = f"Stable/Icons/{icon_id}.png"
    url = BASE + "main/" + target
    rows = manifest["icons"]
    matches = [r for r in rows if isinstance(r, dict) and r.get("id") == icon_id]
    if len(matches) != 1:
        raise ValueError("Stable ID missing or duplicated")
    row = matches[0]
    if row.get("path") != target or row.get("url") != url or any(
        isinstance(r, dict) and r is not row and (r.get("path") == target or r.get("url") == url)
        for r in rows
    ):
        raise ValueError("Stable path/URL mismatch or duplicate alias")
    if (not isinstance(row.get("name"), str) or not row["name"].strip()
            or not isinstance(row.get("sha"), str) or not HASH.fullmatch(row["sha"])
            or not isinstance(row.get("source_type"), str) or row["source_type"] not in TYPES):
        raise ValueError("invalid Stable row")
    check_pin(row.get("pinned_url"), icon_id)
    return manifest, row


def git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), *args], stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, check=False, timeout=30,
    )
    if result.returncode:
        raise ValueError("Git history unavailable or commit is not an ancestor of the checkout")
    return result.stdout


def rollback_row(root, commit, icon_id):
    if not HASH.fullmatch(commit):
        raise ValueError("rollback requires the full commit SHA of a previous Stable manifest")
    if Path(os.fsdecode(git(root, "rev-parse", "--show-toplevel").rstrip())).resolve() != root:
        raise ValueError("rollback requires a Git checkout at the repository root")
    git(root, "merge-base", "--is-ancestor", commit, "HEAD")
    if git(root, "cat-file", "-t", commit).strip() != b"commit":
        raise ValueError("rollback reference is not a Git commit")
    ref = f"{commit}:{INDEX}"
    if int(git(root, "cat-file", "-s", ref)) > INDEX_LIMIT:
        raise ValueError("historical Stable manifest exceeds size limit")
    _, row = select_row(git(root, "show", ref), icon_id)
    if git(root, "rev-parse", f"{commit}:{row['path']}").decode().strip() != row["sha"]:
        raise ValueError("historical Stable manifest and image blob disagree")
    return row


def stage(path, data, stack):
    fd, name = tempfile.mkstemp(prefix=".stable-release-", dir=path.parent)
    temp = Path(name)
    stack.callback(temp.unlink, missing_ok=True)
    with os.fdopen(fd, "wb") as handle:
        os.fchmod(handle.fileno(), stat.S_IMODE(path.stat().st_mode))
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    return temp


def install(index, icon, old_manifest, old_icon, new_manifest, new_icon):
    # All writes are staged in the same filesystems before touching either public
    # worktree file. An ordinary failure restores the old pair; a process/power
    # kill between renames is not atomic, so commit both together after validation.
    if index.read_bytes() != old_manifest or icon.read_bytes() != old_icon:
        raise ValueError("Stable files changed during preflight; retry from the current checkout")
    with ExitStack() as stack:
        old_img_stage = stage(icon, old_icon, stack)
        old_idx_stage = stage(index, old_manifest, stack)
        idx_stage = stage(index, new_manifest, stack)
        img_stage = stage(icon, new_icon, stack) if old_icon != new_icon else None
        try:
            if img_stage:
                os.replace(img_stage, icon)
            os.replace(idx_stage, index)
        except BaseException:
            if not idx_stage.exists():
                os.replace(old_idx_stage, index)
            if img_stage and not img_stage.exists():
                os.replace(old_img_stage, icon)
            raise


def release(root, args):
    if not ICON_ID.fullmatch(args.icon_id) or len(args.icon_id) > 100:
        raise ValueError("invalid Stable ID")
    icon_id = args.icon_id
    prospective_path = check_pin(args.pin, icon_id) if args.mode == "update" else None
    if args.mode == "rollback" and not HASH.fullmatch(args.from_commit):
        raise ValueError("rollback requires the full commit SHA of a previous Stable manifest")
    index = safe_file(root, INDEX)
    # Lock the directory, not a worktree file that may be atomically replaced.
    # Use a shared lock for dry runs; this creates no file.
    fd = os.open(index.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if args.apply else fcntl.LOCK_SH)
        old_manifest = read_limited(index, INDEX_LIMIT)
        manifest, row = select_row(old_manifest, icon_id)
        if encode_manifest(manifest) != old_manifest:
            raise ValueError("manifest is not canonically formatted; refusing unrelated edits")
        icon = safe_file(root, row["path"])
        old_icon = read_limited(icon, MAX_BODY)
        previous = {key: row[key] for key in ("pinned_url", "sha", "source_type")}
        current_width = check_image(old_icon)
        if git_blob(old_icon) != previous["sha"] or fetch(previous["pinned_url"]) != old_icon:
            raise ValueError("existing Stable PNG, declared hash, and immutable pin must agree")
        if args.mode == "rollback":
            historic = rollback_row(root, args.from_commit, icon_id)
            pin, source_type = historic["pinned_url"], historic["source_type"]
        else:
            pin = args.pin
            source_type = ("compatibility-original" if prospective_path.startswith("IconSet/Original-Compatibility/")
                           else "repository-pinned")
        new_icon = old_icon if pin == previous["pinned_url"] else fetch(pin)
        width = check_image(new_icon, clean=args.mode == "update" and new_icon != old_icon)
        if width != current_width and not args.allow_resize:
            raise ValueError("PNG dimensions would change; use --allow-resize after visual review")
        new_sha = git_blob(new_icon)
        if args.mode == "rollback" and historic["sha"] != new_sha:
            raise ValueError("rollback source does not match historical Git blob")
        target = {"pinned_url": pin, "sha": new_sha, "source_type": source_type}
        print(f"{args.mode}: {icon_id}  ({row['path']})")
        print(f"  stable URL: {row['url']}")
        print(f"  previous:   {previous['pinned_url']}  [{previous['sha']}; {current_width}px]")
        print(f"  target:     {pin}  [{new_sha}; {width}px]")
        if previous == target:
            print("No change; current pin and local PNG agree.")
            return
        if not args.apply:
            print("Preflight passed; no files changed. Use --apply to write the local pair.")
            return
        row.update(target)
        install(index, icon, old_manifest, old_icon, encode_manifest(manifest), new_icon)
        print("Local Stable files updated; no commit or push performed.")
    finally:
        os.close(fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    for mode in ("update", "rollback"):
        sub = commands.add_parser(mode)
        sub.add_argument("icon_id", metavar="ID")
        sub.add_argument("--apply", action="store_true", help="write worktree files (default: preflight only)")
        sub.add_argument("--allow-resize", action="store_true", help="accept a square PNG of a different pixel size")
        if mode == "update":
            sub.add_argument("--pin", required=True, help="immutable raw CGC-Icons PNG URL")
        else:
            sub.add_argument("--from-commit", required=True, help="full historical commit SHA containing the old Stable pair")
    args = parser.parse_args(argv)
    try:
        release(Path(__file__).resolve().parents[1], args)
    except (OSError, ValueError, zlib.error, subprocess.TimeoutExpired) as exc:
        print(f"Stable release stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
