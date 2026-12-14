#!/usr/bin/env python3
"""Verify changed public PNG links against the release tree (never writes files)."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from hashlib import sha1, sha256
import http.client
import json
from pathlib import Path
import re
import ssl
import struct
import subprocess
import time
from urllib import error, parse, request
import zlib

from catalog_identity import regional_png_size
from validate_catalog import GITHUB_RAW, HASH, MAX_BODY, PNG_SIG, REPO, png_info

APP = "IconSet/Qure-Color-Apps/Sources.json"
PINNED_CATALOGS = (
    (APP, "应用", "url"),
    ("Flags.json", "旗帜", "url"),
    ("Stable/Index.json", "稳定图标", "pinned_url"),
)
TRANSIENT_HTTP = {408, 429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3
TIMEOUT = 8


class LinkRejected(ValueError):
    """Invalid content, unsafe URL or an unavailable published version."""


class LinkUnverified(ValueError):
    """Transient network problem persisted; do not publish on a guess."""


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise LinkRejected(f"unexpected HTTP {code} redirect (not followed)")


@dataclass(frozen=True)
class Candidate:
    label: str
    url: str
    expected_path: str
    expected_size: tuple[int, int] | None
    expected_blob: str | None = None


def pinned_image_path(url):
    if (not isinstance(url, str) or "?" in url or "#" in url
            or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url)):
        raise LinkRejected("expected a clean commit-pinned first-party PNG URL")
    try:
        u = parse.urlsplit(url)
        if u.scheme != "https" or u.netloc != GITHUB_RAW or not u.path.startswith(REPO):
            raise LinkRejected("expected a clean commit-pinned first-party PNG URL")
        pin, encoded = u.path[len(REPO):].split("/", 1)
        path = parse.unquote(encoded, errors="strict")
    except (ValueError, UnicodeError):
        raise LinkRejected("expected a clean commit-pinned first-party PNG URL") from None
    if (not HASH.fullmatch(pin) or parse.quote(path, safe="/") != encoded
            or any(s in {"", ".", ".."} for s in path.split("/"))
            or any(c in "\\%:" or ord(c) < 32 or ord(c) == 127 for c in path)
            or not path.startswith(("IconSet/", "Stable/"))
            or not path.lower().endswith(".png")):
        raise LinkRejected("expected a clean commit-pinned first-party PNG URL")
    return path


def static_png_info(data, expected_size=None):
    if len(data) > MAX_BODY:
        raise LinkRejected(f"PNG exceeds {MAX_BODY} bytes")
    if len(data) < 24 or not data.startswith(PNG_SIG) or data[12:16] != b"IHDR":
        raise LinkRejected("invalid PNG header")
    advertised = struct.unpack_from(">2I", data, 16)
    if expected_size and advertised != expected_size:
        raise LinkRejected(f"PNG dimensions {advertised} != expected {expected_size}")
    if not all(1 <= n <= 2048 for n in advertised):
        raise LinkRejected(f"PNG dimensions exceed 2048 px release limit: {advertised}")
    try:
        result = png_info(data)
    except (ValueError, zlib.error, struct.error) as exc:
        raise LinkRejected(f"invalid PNG: {exc}") from None
    pos = 8
    while pos < len(data):
        size, kind = struct.unpack_from(">I4s", data, pos)
        if kind in {b"acTL", b"fcTL", b"fdAT"}:
            raise LinkRejected("animated PNG is not a static release artwork")
        pos += size + 12
    return result


def fetch_png(url, opener=None, sleep=time.sleep):
    pinned_image_path(url)
    opener = opener or request.build_opener(NoRedirect())
    req = request.Request(url, headers={"User-Agent": "CGC-Icons-ReleaseCheck",
                                        "Accept": "image/png,application/octet-stream",
                                        "Accept-Encoding": "identity"})
    last = ""
    for attempt in range(MAX_ATTEMPTS):
        try:
            deadline = time.monotonic() + TIMEOUT
            with opener.open(req, timeout=TIMEOUT) as response:
                if response.status != 200:
                    raise LinkRejected(f"unexpected HTTP {response.status}, expected 200")
                chunks = bytearray()
                while len(chunks) <= MAX_BODY:
                    if time.monotonic() > deadline:
                        raise TimeoutError("response body exceeded time budget")
                    block = response.read1(min(64 * 1024, MAX_BODY + 1 - len(chunks)))
                    if not block:
                        break
                    chunks.extend(block)
                if len(chunks) > MAX_BODY:
                    raise LinkRejected(f"PNG exceeds {MAX_BODY} bytes")
                return bytes(chunks)
        except error.HTTPError as exc:
            exc.close()
            if exc.code not in TRANSIENT_HTTP:
                raise LinkRejected(f"HTTP {exc.code}, published file could not be fetched") from None
            last = f"HTTP {exc.code}"
        except error.URLError as exc:
            if isinstance(exc.reason, ssl.SSLCertVerificationError):
                raise LinkRejected("TLS certificate verification failed") from None
            last = type(exc.reason).__name__
        except (OSError, http.client.HTTPException) as exc:
            last = type(exc).__name__
        if attempt + 1 < MAX_ATTEMPTS:
            sleep(attempt + 1)
    raise LinkUnverified(f"{last} after {MAX_ATTEMPTS} attempts")


def dimensions(row, title):
    if title == "旗帜":
        return regional_png_size(pinned_image_path(row["url"]))
    value = row.get("size")
    if value is None:
        return None
    if type(value) is int and value > 0:
        return (value, value)
    if isinstance(value, (list, tuple)) and len(value) == 2 and all(type(n) is int and n > 0 for n in value):
        return tuple(value)
    raise LinkRejected("invalid declared PNG dimensions")


def changed_candidates(read, base, head):
    for path, title, field in PINNED_CATALOGS:
        before = read(base, path)["icons"]
        after = read(head, path)["icons"]
        old_names = {row["name"]: row for row in before}
        old_ids = {row.get("icon_id") or row.get("id"): row for row in before
                   if row.get("icon_id") or row.get("id")}
        for row in after:
            key = row.get("icon_id") or row.get("id")
            old = (old_ids.get(key) if key else None) or old_names.get(row["name"])
            if old and row[field] == old[field] and (field == "url" or row["sha"] == old["sha"]):
                continue
            url = row[field]
            image = pinned_image_path(url)
            # A stable alias advertises a pin for the bytes at its actual HEAD path;
            # ordinary App and flag rows must match the pinned path in this release.
            stable = field == "pinned_url"
            expected_path = row["path"] if stable else image
            if stable and (not isinstance(expected_path, str)
                           or not expected_path.startswith("Stable/Icons/")
                           or not expected_path.endswith(".png")
                           or any(p in {"", ".", ".."} for p in expected_path.split("/"))):
                raise LinkRejected("invalid stable release tree path")
            yield Candidate(f"{title} {row['name']}", url, expected_path,
                            dimensions(row, title), row["sha"] if stable else None)


def verify_candidate(candidate, local, fetch):
    try:
        expected = local(candidate.expected_path)
    except (subprocess.CalledProcessError, OSError, KeyError):
        raise LinkRejected("expected PNG not found in the release tree") from None
    expected_size = static_png_info(expected, candidate.expected_size)
    if candidate.expected_blob:
        # Stable/Index.json uses the Git blob SHA-1, not a raw file SHA-1.
        blob = sha1(f"blob {len(expected)}\0".encode() + expected).hexdigest()
        if blob != candidate.expected_blob:
            raise LinkRejected("stable path bytes do not match declared Git blob")
    actual = fetch(candidate.url)
    static_png_info(actual, expected_size)
    if sha256(actual).digest() != sha256(expected).digest():
        raise LinkRejected("remote bytes do not match expected release PNG")


def verify_changed_links(root, base, head, fetch=fetch_png):
    def show(ref, path):
        return subprocess.check_output(["git", "show", f"{ref}:{path}"], cwd=root,
                                       stderr=subprocess.DEVNULL)
    def read(ref, path):
        return json.loads(show(ref, path))
    def local(path):
        size = int(subprocess.check_output(["git", "cat-file", "-s", f"{head}:{path}"],
                                           cwd=root, stderr=subprocess.DEVNULL))
        if size > MAX_BODY:
            raise LinkRejected(f"release tree PNG exceeds {MAX_BODY} bytes")
        return show(head, path)
    try:
        candidates = list(changed_candidates(read, base, head))
    except (LinkRejected, KeyError, subprocess.CalledProcessError, OSError) as exc:
        return 0, [f"RELEASE LINK rejected: {exc}"]

    # The same raw PNG may be used by several aliases. Retain each local
    # expectation, but fetch once per URL and consider all references.
    grouped = {}
    for item in candidates:
        grouped.setdefault(item.url, []).append(item)

    def check(items):
        data = None
        def once(url):
            nonlocal data
            if data is None:
                data = fetch(url)
            return data
        try:
            for item in items:
                verify_candidate(item, local, once)
        except LinkUnverified as exc:
            return f"RELEASE LINK temporarily unverified: {item.label}: {exc}; rerun the approved check before publishing."
        except LinkRejected as exc:
            return f"RELEASE LINK rejected: {item.label}: {exc}."
        return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        problems = [v for v in pool.map(check, grouped.values()) if v]
    return len(grouped), problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-ref", required=True)
    parser.add_argument("--head-ref", default="HEAD")
    args = parser.parse_args()
    if not HASH.fullmatch(args.base_ref) or (args.head_ref != "HEAD" and not HASH.fullmatch(args.head_ref)):
        parser.error("use complete commit hashes, or HEAD for --head-ref")
    count, failures = verify_changed_links(Path(__file__).resolve().parents[1], args.base_ref, args.head_ref)
    if failures:
        raise SystemExit("\n".join(failures))
    print(f"Release links: {count} new/changed pinned PNG(s) verified against release bytes.")


if __name__ == "__main__":
    main()
