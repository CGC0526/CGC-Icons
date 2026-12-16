"""Read-only App Store catalogue comparison. Never replace a pin automatically."""

import argparse, json, re, time
from http.client import HTTPException
from collections import defaultdict, Counter
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def artwork(url):
    return urlsplit(url).path.rsplit("/", 1)[0]


def compare(ref, item):
    if not item:
        return "missing"
    if ref.get("bundle") and item.get("bundleId") != ref["bundle"]:
        return "identity"
    if not item.get("artworkUrl100") or not ref.get("url"):
        return "unknown"
    if artwork(item["artworkUrl100"]) != artwork(ref["url"]):
        return "artwork-path"
    return "same-path"


def run():
    groups = defaultdict(lambda: defaultdict(list))
    for r in json.loads((ROOT / "IconSet/Qure-Color-Apps/Sources.json").read_bytes())[
        "icons"
    ]:
        ref = r.get("store_reference")
        if ref and re.fullmatch("[a-z]{2}", ref["store"]):
            groups[ref["store"]][int(ref["id"])].append((r["icon_id"], ref))
    result = []
    last = 0
    for country, by_id in groups.items():
        ids = sorted(by_id)
        for start in range(0, len(ids), 60):
            batch = ids[start : start + 60]
            time.sleep(max(0, last + 3.2 - time.monotonic()))
            last = time.monotonic()
            url = (
                "https://itunes.apple.com/lookup?id="
                + ",".join(map(str, batch))
                + "&country="
                + country
            )
            try:
                with urlopen(url, timeout=18) as resp:
                    data = json.loads(resp.read(8_000_000))
                found = {i["trackId"]: i for i in data["results"] if "trackId" in i}
            except (HTTPException, OSError, ValueError, KeyError) as exc:
                print(country, type(exc).__name__, flush=True)
                found = None
            for num in batch:
                item = (found or {}).get(num)
                for uid, ref in by_id[num]:
                    state = "unavailable" if found is None else compare(ref, item)
                    result.append(
                        dict(
                            id=uid,
                            store=country,
                            track=num,
                            bundleRecorded=bool(ref.get("bundle")),
                            recordedBundle=ref.get("bundle"),
                            currentBundle=(item or {}).get("bundleId"),
                            recordedVersion=ref.get("version"),
                            currentVersion=(item or {}).get("version"),
                            status=state,
                            previous=ref.get("url"),
                            current=(item or {}).get("artworkUrl100"),
                        )
                    )
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    cli.add_argument("--pixels", action="store_true")
    args = cli.parse_args()
    rows = run()
    if args.pixels:
        if __package__:
            from .store_pixels import inspect
        else:
            from store_pixels import inspect

        inspect(rows)
    args.output.write_text(json.dumps(rows, indent=2) + "\n")
    print(Counter(x["status"] for x in rows))
    if not rows or all(x["status"] == "unavailable" for x in rows):
        raise SystemExit(1)
