#!/usr/bin/env python3
"""Compare a staged Stable index with a published base and verify changed aliases."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import re
import subprocess
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://raw.githubusercontent.com/CGC0526/CGC-Icons/"
HEX = re.compile(r"[0-9a-f]{40}", re.ASCII)
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*", re.ASCII)
PNG = b"\x89PNG\r\n\x1a\n"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url, cap=12 * 1024 * 1024):
    opener = build_opener(NoRedirect)
    request = Request(url, headers={"User-Agent": "CGC-Icons release verifier"})
    with opener.open(request, timeout=20) as response:
        data = response.read(cap + 1)
    if len(data) > cap:
        raise ValueError("Remote asset exceeds size limit")
    return data


def pinned(url):
    if not isinstance(url, str) or not url.startswith(REPO):
        raise ValueError("Expected a fixed URL in CGC0526/CGC-Icons")
    u = urlsplit(url)
    if u.scheme != "https" or u.netloc != "raw.githubusercontent.com" or u.query or u.fragment:
        raise ValueError("The image URL must be a plain HTTPS URL")
    sha, _, path = url[len(REPO):].partition("/")
    parts = unquote(path).split("/")
    if (not HEX.fullmatch(sha) or not path.endswith(".png")
            or any(s in {"", ".", ".."} or "\\" in s or any(ord(c) < 32 for c in s) for s in parts)):
        raise ValueError("Only immutable repository PNG pins are allowed")
    return url


def keyed(data):
    items = data.get("icons") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ValueError("Invalid Stable index")
    out = {}
    for r in items:
        k = r.get("id", "")
        if not SLUG.fullmatch(k) or k in out:
            raise ValueError(f"Bad Stable ID: {k!r}")
        path = f"Stable/Icons/{k}.png"
        if r.get("path") != path or r.get("url") != REPO + "main/" + path:
            raise ValueError(f"Stable URL or path is not canonical: {k}")
        if not HEX.fullmatch(r.get("sha", "")):
            raise ValueError(f"Missing exact Git blob hash: {k}")
        pinned(r.get("pinned_url"))
        out[k] = r
    return out


def release_diff(previous, current):
    old, new = keyed(previous), keyed(current)
    removed = old.keys() - new.keys()
    if removed:
        raise ValueError("Published stable paths cannot be removed: " + ", ".join(sorted(removed)))
    changed = []
    for k, a in new.items():
        b = old.get(k)
        if b is None or (a["pinned_url"], a["sha"]) != (b["pinned_url"], b["sha"]):
            if b is not None and a["sha"] != b["sha"] and a["pinned_url"] == b["pinned_url"]:
                raise ValueError(f"{k}: new PNG needs a new immutable source")
            changed.append(a)
    return changed


def verify_local(row, root=ROOT):
    p = root / row["path"]
    if p.is_symlink() or not p.resolve().is_relative_to(root.resolve() / "Stable" / "Icons"):
        raise ValueError(f"{row['id']}: unexpected asset path")
    local = p.read_bytes()
    saved = hashlib.sha1(b"blob " + str(len(local)).encode("ascii") + b"\0" + local).hexdigest()
    if not local.startswith(PNG) or saved != row["sha"]:
        raise ValueError(f"{row['id']}: wrong staged PNG or SHA")
    return local


def verify(row, root=ROOT, download=fetch):
    local = verify_local(row, root)
    if download(pinned(row["pinned_url"])) != local:
        raise ValueError(f"{row['id']}: immutable source and stable PNG differ")
    return row["id"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-ref", required=True, help="published commit containing the previous Stable manifest")
    p.add_argument("--offline", action="store_true", help="verify staged Stable PNGs and aliases from Git without fetching")
    opt = p.parse_args()
    if not HEX.fullmatch(opt.base_ref) or not opt.base_ref.strip("0"):
        p.error("--base-ref must be a published, nonzero commit SHA")
    if opt.offline:
        previous = json.loads(subprocess.check_output(["git", "show", f"{opt.base_ref}:Stable/Index.json"], cwd=ROOT))
    else:
        previous = json.loads(fetch(f"{REPO}{opt.base_ref}/Stable/Index.json", 2 * 1024 * 1024))
    current = json.loads((ROOT / "Stable" / "Index.json").read_text(encoding="utf-8"))
    changed = release_diff(previous, current)
    if opt.offline:
        for row in changed:
            verify_local(row)
        print(f"Stable local check: {len(changed)} changed aliases verified; no network used.")
        return
    with ThreadPoolExecutor(max_workers=6) as pool:
        checked = list(pool.map(verify, changed))
    print(f"Stable update check: {len(checked)} changed aliases verified" + (": " + ", ".join(checked) if checked else "."))


if __name__ == "__main__":
    main()
