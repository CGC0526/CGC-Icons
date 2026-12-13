#!/usr/bin/env python3
"""Verify the public Raw import files, gallery data and changed Stable image URLs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import time
from urllib.error import HTTPError, URLError

from check_stable_release import HEX, PNG, REPO, ROOT, fetch, keyed, release_diff

INDEX_PATHS = ("Apps.json", "VPN.json", "Flags.json", "docs/catalog.json",
               "docs/catalog-snapshots.json", "Stable/Index.json")
RETRY_HTTP = {404, 408, 429, 500, 502, 503, 504}
RETRY_DELAYS = (4, 12, 24, 48)
INDEX_CAP = 4 * 1024 * 1024


class StaleContent(ValueError):
    """GitHub Raw may serve the previous content for a mutable path."""


def get_verified(url, expected=None, *, cap=INDEX_CAP, download=fetch, sleep=time.sleep):
    for attempt in range(len(RETRY_DELAYS) + 1):
        try:
            body = download(url, cap)
            if expected is not None and body != expected:
                raise StaleContent("served bytes differ from the checked-out commit")
            return body
        except HTTPError as exc:
            retry = exc.code in RETRY_HTTP
            reason = f"HTTP {exc.code}"
            exc.close()
        except (URLError, OSError, StaleContent) as exc:
            retry = True
            reason = str(exc)
        except ValueError as exc:
            retry = False
            reason = str(exc)
        if not retry or attempt == len(RETRY_DELAYS):
            raise ValueError(f"{url}: {reason}")
        sleep(RETRY_DELAYS[attempt])


def blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def run(base_ref, *, root=ROOT, get=get_verified):
    jobs = [
        (REPO + "main/" + path, (root / path).read_bytes(), INDEX_CAP)
        for path in INDEX_PATHS
    ]
    previous = json.loads(get(f"{REPO}{base_ref}/Stable/Index.json", cap=INDEX_CAP))
    current = json.loads((root / "Stable/Index.json").read_bytes())
    changed = release_diff(previous, current)
    old = keyed(previous)
    old_jobs = {}
    for row in changed:
        local = (root / row["path"]).read_bytes()
        saved = blob_sha(local)
        if not local.startswith(PNG) or saved != row["sha"]:
            raise ValueError(f"{row['id']}: wrong checked-out PNG or Git hash")
        jobs.extend((row[field], local, 8 * 1024 * 1024) for field in ("url", "pinned_url"))
        before = old.get(row["id"])
        if before and before["pinned_url"] != row["pinned_url"]:
            old_jobs[before["pinned_url"]] = before["sha"]
    jobs.extend((url, old_sha, 8 * 1024 * 1024) for url, old_sha in old_jobs.items())

    def verify_job(job):
        url, local, cap = job
        try:
            if isinstance(local, str):
                previous_png = get(url, cap=cap)
                if not previous_png.startswith(PNG) or blob_sha(previous_png) != local:
                    raise ValueError(f"{url}: previous fixed image no longer matches its old Git blob")
            else:
                get(url, local, cap=cap)
            return url, None
        except ValueError as exc:
            return url, str(exc)

    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(verify_job, jobs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-ref", required=True, help="published SHA from immediately before the push")
    opt = parser.parse_args()
    if not HEX.fullmatch(opt.base_ref) or not opt.base_ref.strip("0"):
        parser.error("--base-ref must be a published, nonzero commit SHA")
    try:
        results = run(opt.base_ref)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"ONLINE SMOKE: could not prepare verification: {exc}\n")
    for url, error in results:
        print(f"FAIL {error}" if error else f"OK {url}")
    passed = sum(error is None for _, error in results)
    print(f"Live Raw smoke: {passed}/{len(results)} URLs matched the checked-out bytes. No client or device test.")
    return int(passed != len(results))


if __name__ == "__main__":
    raise SystemExit(main())
