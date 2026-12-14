#!/usr/bin/env python3
"""Validate CGC Icons' public catalogs and optional live PNGs; standard library only."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1, sha256
from pathlib import Path, PurePosixPath
import re
import struct
import sys
import unicodedata
from urllib import error, parse, request
import json
import zlib

from catalog_identity import FLAG_ROOT, regional_asset, regional_png_size, verify_policy

SOURCES = "IconSet/Qure-Color-Apps/Sources.json"
INDEXES = ("Apps.json", "VPN.json", "Flags.json")
REPO = "/CGC0526/CGC-Icons/"
GITHUB_RAW = "raw.githubusercontent.com"
STABLE = "Stable/Index.json"
NETWORK_HOSTS = {GITHUB_RAW, "cdn.jsdelivr.net"}
MAX_BODY = 8 * 1024 * 1024
HASH = re.compile(r"^[0-9a-f]{40}$")
PNG_SIG = b"\x89PNG\r\n\x1a\n"


def pairs(items):
    out = {}
    for key, value in items:
        if key in out:
            raise ValueError(f"duplicate JSON key {key!r}")
        out[key] = value
    return out


def json_from(root, path):
    with (root / path).open(encoding="utf-8") as f:
        return json.load(f, object_pairs_hook=pairs)


def name_key(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def safe_parts(path):
    decoded = parse.unquote(path)
    steps = decoded.split("/")
    return (
        decoded and not decoded.startswith("/") and not any(c in decoded for c in "\\\0")
        and all(v not in ("", ".", "..") for v in steps)
        and not any(ord(c) < 32 for c in decoded)
    )


def safe_image_url(value, pin=False):
    if not isinstance(value, str) or any(c.isspace() for c in value):
        return False
    try:
        u = parse.urlsplit(value)
        if (
            u.scheme != "https" or not u.hostname or u.username is not None
            or u.password is not None or u.port is not None or u.fragment
            or not safe_parts(u.path[1:]) or not u.path.startswith("/")
            or not parse.unquote(u.path).lower().endswith(".png")
            or "." not in u.hostname or u.hostname.endswith((".local", ".internal"))
        ):
            return False
        if u.hostname == GITHUB_RAW and u.path.startswith(REPO):
            v = u.path[len(REPO):].split("/", 1)
            if len(v) != 2 or (pin and not HASH.fullmatch(v[0])) or u.query:
                return False
        return True
    except (UnicodeError, ValueError):
        return False


def png_info(data):
    """Check chunk integrity, complete IDAT stream, and dimensions without third-party packages."""
    if len(data) < 57 or not data.startswith(PNG_SIG):
        raise ValueError("not a PNG")
    pos, w, h = 8, 0, 0
    chunk_data = []
    iend = False
    while pos + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + 8 + length
        if end + 4 > len(data):
            raise ValueError("truncated PNG chunk")
        part = data[pos + 8:end]
        if zlib.crc32(kind + part) != struct.unpack_from(">I", data, end)[0]:
            raise ValueError(f"PNG checksum error in {kind!r}")
        if pos == 8:
            if kind != b"IHDR" or length != 13:
                raise ValueError("missing IHDR")
            w, h, depth, color, comp, filt, inter = struct.unpack(">2I5B", part)
            if not (1 <= w <= 4096 and 1 <= h <= 4096):
                raise ValueError(f"invalid PNG dimensions {w}×{h}")
            channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color)
            depths = {0: {1, 2, 4, 8, 16}, 2: {8, 16}, 3: {1, 2, 4, 8}, 4: {8, 16}, 6: {8, 16}}
            if not channels or depth not in depths[color] or comp or filt or inter not in (0, 1):
                raise ValueError("invalid IHDR color, depth, or method")
        elif kind == b"IDAT":
            chunk_data.append(part)
        elif kind == b"IEND":
            if length or end + 4 != len(data):
                raise ValueError("invalid IEND")
            iend = True
            break
        pos = end + 4
    if not iend or not chunk_data:
        raise ValueError("incomplete PNG")
    # Check the exact expected scanline byte count, including Adam7 interlace passes.
    sizes = []
    passes = ((0, 0, 1, 1),) if not inter else (
        (0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
        (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2),
    )
    for x, y, dx, dy in passes:
        ww, hh = (w - x + dx - 1) // dx, (h - y + dy - 1) // dy
        if ww > 0 and hh > 0:
            sizes.append(((ww * channels * depth + 7) // 8 + 1, hh))
    need = sum(stride * rows for stride, rows in sizes)
    obj = zlib.decompressobj()
    raw = obj.decompress(b"".join(chunk_data), need + 1)
    if not obj.eof or obj.unused_data or len(raw) != need:
        raise ValueError("incorrect PNG scanline length or corrupt data")
    offset = 0
    for stride, rows in sizes:
        stop = offset + stride * rows
        if any(n > 4 for n in raw[offset:stop:stride]):
            raise ValueError("invalid PNG scanline filter")
        offset = stop
    return w, h


class ApprovedRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if (
            not safe_image_url(newurl)
            or parse.urlsplit(newurl).hostname not in NETWORK_HOSTS
        ):
            raise ValueError("redirect left approved image CDN")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def inspect_remote(url, timeout):
    if parse.urlsplit(url).hostname not in NETWORK_HOSTS:
        return None, None, "external host not on network-check allowlist"
    for attempt in range(2):
        try:
            opener = request.build_opener(ApprovedRedirect())
            req = request.Request(url, headers={"User-Agent": "CGC-Icons-CatalogCheck"})
            with opener.open(req, timeout=timeout) as r:
                data = r.read(MAX_BODY + 1)
            if len(data) > MAX_BODY:
                return None, None, "PNG exceeds network size limit"
            return png_info(data), sha256(data).hexdigest(), None
        except (OSError, ValueError, zlib.error) as e:
            if not attempt and (
                not isinstance(e, error.HTTPError) or e.code in (408, 429, 500, 502, 503, 504)
            ):
                continue
            return None, None, str(e)


class Check:
    def __init__(self, root):
        self.root = root
        self.errors = []
        self.notes = []
        self.remotes = defaultdict(list)
        self.stable_digests = defaultdict(list)

    def require(self, ok, message):
        if not ok:
            self.errors.append(message)
        return ok

    def read_indexes(self):
        return {k: self.read_index(k) for k in INDEXES}

    def read_index(self, path):
        book = json_from(self.root, path)
        if not self.require(isinstance(book, dict) and isinstance(book.get("icons"), list), f"{path}: missing icons list"):
            return []
        for key in ("name", "description"):
            self.require(isinstance(book.get(key), str) and bool(book[key].strip()), f"{path}: invalid {key}")
        entries, names = [], set()
        urls = Counter()
        for i, e in enumerate(book["icons"], 1):
            where = f"{path}:{i}"
            if not self.require(isinstance(e, dict) and isinstance(e.get("name"), str) and bool(e["name"].strip()), f"{where}: invalid name"):
                continue
            name, url = e["name"], e.get("url")
            nk = name_key(name)
            self.require(nk not in names, f"{where}: duplicate name {name!r}")
            names.add(nk)
            if not self.require(safe_image_url(url, pin=True), f"{where}: invalid or unpinned first-party PNG URL ({name})"):
                continue
            urls[url] += 1
            entries.append((name, url))
            self.remotes[url].append((path, name, regional_png_size(FLAG_ROOT + regional_asset(e)) if path == "Flags.json" else (512, 512)))
        repeated = sum(n - 1 for n in urls.values() if n > 1)
        if repeated:
            self.notes.append(f"{path}: {repeated} repeated-URL entries (review aliases rather than automatically deleting).")
        return entries

    def match_sources(self, indexes):
        source = json_from(self.root, SOURCES)
        rows = source.get("icons")
        sections = source.get("catalog_sections")
        if not self.require(isinstance(rows, list) and all(isinstance(v, dict) for v in rows), f"{SOURCES}: invalid icons list"):
            return []
        self.require(
            [(v.get("name"), v.get("url")) for v in rows] == indexes["Apps.json"],
            "Apps.json and Sources.json differ in name, URL, order, or length.",
        )
        app_positions = defaultdict(list)
        for n, row in enumerate(rows, 1):
            for field in ("app", "style", "method", "source", "catalog_section"):
                value = row.get(field)
                self.require(
                    isinstance(value, str) and bool(value.strip()),
                    f"{SOURCES}:{n}: missing {field}",
                )
            if isinstance(row.get("app"), str) and row["app"].strip():
                app_positions[row["app"]].append(n)
        for app, pos in app_positions.items():
            self.require(pos[-1] - pos[0] + 1 == len(pos), f"Variants of {app!r} are not adjacent")
        if not self.require(isinstance(sections, list) and bool(sections), f"{SOURCES}: missing catalog_sections"):
            return rows
        cursor, seen = 1, set()
        for s in sections:
            if not self.require(isinstance(s, dict), "Invalid section object"):
                continue
            title, start, end = s.get("section"), s.get("start"), s.get("end")
            if not self.require(isinstance(title, str) and title not in seen, f"Invalid or repeated section {title!r}"):
                continue
            seen.add(title)
            if not self.require(type(start) is int and type(end) is int and start == cursor and start <= end <= len(rows), f"Section {title!r} has non-contiguous or invalid bounds"):
                continue
            items = rows[start - 1:end]
            self.require(all(i.get("catalog_section") == title for i in items), f"Section {title!r} disagrees with row category")
            self.require(s.get("icons") == len(items), f"Section {title!r} count mismatch")
            self.require(s.get("apps") == len({i.get("app") for i in items}), f"Section {title!r} app count mismatch")
            self.require(s.get("first") == items[0].get("name") and s.get("last") == items[-1].get("name"), f"Section {title!r} first/last labels mismatch")
            cursor = end + 1
        self.require(cursor == len(rows) + 1, "Catalog sections do not cover every icon exactly once")
        self.require([s.get("section") for s in sections[:3]] == ["Apple", "Google", "Microsoft"], "Expected Apple → Google → Microsoft at the beginning")
        return rows

    def validate_vpn(self, indexes, rows, policy):
        apps, vpn = set(indexes["Apps.json"]), set(indexes["VPN.json"])
        self.require(vpn <= apps, "VPN.json contains names/URLs not present as a matching pair in Apps.json")
        vcat = {(r.get("name"), r.get("url")) for r in rows if r.get("catalog_section") == "VPN 与网络代理"}
        self.require(bool(vcat), "Missing VPN 与网络代理 section")
        self.require(vpn <= vcat, "VPN.json contains icons outside the VPN 与网络代理 section")
        exclusions = policy.get("vpn_category_exclusions")
        if not self.require(isinstance(exclusions, list), "catalog-policy.json: vpn_category_exclusions must be a list"):
            return
        allowed = set()
        eligible_ids = {r.get("icon_id"): r["name"] for r in rows if r.get("catalog_section") == "VPN 与网络代理"}
        for e in exclusions:
            if self.require(isinstance(e, dict) and e.get("icon_id") in eligible_ids and isinstance(e.get("reason"), str) and bool(e["reason"].strip()), "VPN exclusions must have a name and a reason"):
                name = eligible_ids[e["icon_id"]]
                self.require(name not in allowed, f"Duplicate VPN exception {name}")
                allowed.add(name)
        diff = {name for name, _ in vcat - vpn}
        self.require(allowed == diff, f"VPN exception list mismatch: undeclared {sorted(diff - allowed)}, stale {sorted(allowed - diff)}")

    def validate_stable(self, policy):
        raw = json_from(self.root, STABLE)
        if not self.require(isinstance(raw, dict) and isinstance(raw.get("icons"), list) and bool(raw["icons"]), f"{STABLE}: missing icons"):
            return 0
        names, paths = set(), set()
        for i, r in enumerate(raw["icons"], 1):
            where = f"{STABLE}:{i}"
            if not self.require(isinstance(r, dict) and isinstance(r.get("name"), str) and bool(r["name"].strip()), f"{where}: invalid row name"):
                continue
            name, url, path, pin = r["name"], r.get("url"), r.get("path"), r.get("pinned_url")
            key = name_key(name)
            self.require(key not in names, f"{where}: duplicate alias {name!r}")
            names.add(key)
            if not self.require(
                isinstance(path, str) and path.startswith("Stable/") and path.lower().endswith(".png")
                and safe_parts(path) and parse.unquote(path) == path and str(PurePosixPath(path)) == path,
                f"{where}: invalid stable asset path",
            ):
                continue
            self.require(path not in paths, f"{where}: repeated stable path {path}")
            paths.add(path)
            expected = f"https://{GITHUB_RAW}{REPO}main/" + parse.quote(path, safe="/")
            self.require(url == expected, f"{where}: url does not match the canonical path")
            pin_ok = (
                safe_image_url(pin, pin=True)
                and pin.startswith(f"https://{GITHUB_RAW}{REPO}")
            )
            self.require(pin_ok, f"{where}: pinned_url must be a CGC-Icons commit URL")
            target = self.root / path
            try:
                if not target.resolve(strict=True).is_relative_to(self.root) or any(
                    p.is_symlink() for p in (target, *target.parents) if p != self.root and p.is_relative_to(self.root)
                ):
                    raise ValueError("symlink or path outside repository")
                if target.stat().st_size > MAX_BODY:
                    raise ValueError("PNG exceeds local size limit")
                data = target.read_bytes()
                png_info(data)
                git_hash = r.get("sha")
                if git_hash is not None:
                    expected_hash = sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()
                    self.require(git_hash == expected_hash, f"{where}: local asset does not match declared Git blob SHA")
                if pin_ok:
                    self.stable_digests[pin].append((path, sha256(data).hexdigest()))
                    self.remotes[pin].append((STABLE, name, None))
                self.remotes[expected].append((STABLE, name, None))
                self.stable_digests[expected].append((path, sha256(data).hexdigest()))
            except (OSError, ValueError, zlib.error) as e:
                self.errors.append(f"{where} {path}: {e}")
        if "minimum_stable_icons" in policy:
            minimum = policy["minimum_stable_icons"]
            self.require(type(minimum) is int and minimum > 0 and len(paths) >= minimum, "Stable index has fewer entries than the policy minimum")
        return len(raw["icons"])

    def network(self, workers, timeout, limit, strict_sizes):
        all_urls = sorted(self.remotes)
        if limit:
            stable = set(self.stable_digests)
            urls = list(dict.fromkeys(all_urls[:limit] + sorted(stable)))
        else:
            urls = all_urls
        png_hashes = defaultdict(list)
        dimension_notes = []
        skipped = set()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for url, (size, digest, problem) in zip(urls, pool.map(lambda u: inspect_remote(u, timeout), urls)):
                if problem:
                    if problem == "external host not on network-check allowlist":
                        skipped.add(parse.urlsplit(url).hostname)
                    else:
                        self.errors.append(f"{url}: {problem}")
                    continue
                for source, name, wanted in self.remotes[url]:
                    if wanted and size != wanted:
                        msg = f"{source} / {name}: got {size[0]}×{size[1]}, expected {wanted[0]}×{wanted[1]} ({url})"
                        if strict_sizes or source == "Flags.json":
                            self.errors.append(msg)
                        else:
                            dimension_notes.append(msg)
                    if source == "Apps.json":
                        png_hashes[digest].append(name)
                for path, expected in self.stable_digests.get(url, ()):
                    self.require(digest == expected, f"{path}: bytes do not match {url}")
        for m in dimension_notes:
            self.notes.append(f"Legacy/non-standard app size: {m}")
        for items in png_hashes.values():
            if len(items) > 1:
                self.notes.append("Exact duplicate App PNG (verify intended variants): " + ", ".join(items))
        if skipped:
            self.notes.append("Unprobed third-party host(s): " + ", ".join(sorted(skipped)))
        return len(urls)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--network", action="store_true", help="fetch/decompress each published PNG and verify stable-byte equality")
    parser.add_argument("--strict-sizes", action="store_true", help="treat non-512px App/VPN legs as errors (legacy assets otherwise warn)")
    parser.add_argument("--limit", type=int, default=0, help="only fetch the first N non-stable URLs for a smoke check")
    parser.add_argument("--workers", type=int, choices=range(1, 25), default=12, metavar="1–24")
    parser.add_argument("--timeout", type=float, default=18)
    cfg = parser.parse_args(argv)
    check = Check(cfg.root.resolve())
    try:
        policy = json_from(check.root, "catalog-policy.json")
        if not isinstance(policy, dict):
            raise ValueError("catalog-policy.json must contain an object")
        indexes = check.read_indexes()
        rows = check.match_sources(indexes)
        verify_policy(rows, policy, json_from(check.root, "Flags.json")["icons"],
                      json_from(check.root, STABLE)["icons"])
        check.validate_vpn(indexes, rows, policy)
        count = check.validate_stable(policy)
        fetched = check.network(cfg.workers, cfg.timeout, max(0, cfg.limit), cfg.strict_sizes) if cfg.network and not check.errors else 0
        print(
            "Catalog checks: "
            + ", ".join(f"{name} {len(items)}" for name, items in indexes.items())
            + f", stable {count}, live URLs attempted {fetched}."
        )
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        check.errors.append(str(e))
    for n in check.notes:
        print(f"NOTE: {n}")
    for e in check.errors:
        print(f"ERROR: {e}", file=sys.stderr)
    if check.errors:
        return 1
    print("Passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
