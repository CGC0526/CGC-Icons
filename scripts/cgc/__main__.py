"""Build an immutable release in an external directory."""

import argparse
from io import BytesIO
from PIL import Image
from .display import simulate
from .optics import pair_review
from collections import defaultdict
from itertools import combinations
import json
from pathlib import Path
import sqlite3
import tempfile
from .registry import ROOT, LOCK, digest, read, protect, registry, blobs
from .vision import inspect
from .contrast import triage
from .proof import gallery
from .registry import source


def dump(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n",
        encoding="utf8",
    )


def groups(rows, key):
    by = defaultdict(list)
    for uid, r in rows.items():
        if not uid.startswith("stable/"):
            by[r[key]].append(uid)
    return [ids for ids in by.values() if len(ids) > 1]


def build(out, rows):
    objects = out / "objects"
    objects.mkdir()
    previews = out / "proof"
    previews.mkdir()
    linear = out / "linear"
    linear.mkdir()
    measures = {}
    changed = []
    for uid, raw in blobs(rows):
        h = digest(raw)
        if h not in measures:
            (objects / (h + ".png")).write_bytes(raw)
            m, strip = inspect(raw)
            strip.save(previews / (h + ".png"))
            with Image.open(BytesIO(raw)) as im:
                simulate(im).save(linear / (h + ".png"))
            measures[h] = m
        rows[uid].update(sha256=h, bytes=len(raw), **measures[h])
        if "path" not in rows[uid]:
            if (ROOT / source(rows[uid]["url"]).split(":", 1)[1]).read_bytes() != raw:
                changed.append(uid)
    near = []
    hashes = [
        (uid, int(r["dhash"], 16), r["pixels"])
        for uid, r in rows.items()
        if "path" not in r
    ]
    for (a, x, p), (b, y, q) in combinations(hashes, 2):
        if p != q and (x ^ y).bit_count() <= 3:
            near.append([a, b, (x ^ y).bit_count()])
    report = dict(
        triage=triage(rows),
        sameFiles=groups(rows, "sha256"),
        samePixels=groups(rows, "pixels"),
        similar=near,
        pairReview=pair_review(rows, near, previews),
        workingTreeDiffers=changed,
        review=[uid for uid, r in rows.items() if r["review"] and "path" not in r],
    )
    gallery(out, rows, report)
    dump(out / "review.json", report)
    dump(out / "registry.json", rows)
    with sqlite3.connect(out / "registry.db") as db:
        db.execute(
            "CREATE TABLE icons (id TEXT PRIMARY KEY, name TEXT, sha256 TEXT, metadata TEXT)"
        )
        db.executemany(
            "INSERT INTO icons VALUES (?,?,?,?)",
            [
                (
                    uid,
                    r["name"],
                    r["sha256"],
                    json.dumps(r, ensure_ascii=False, sort_keys=True),
                )
                for uid, r in rows.items()
            ],
        )
        db.execute("CREATE INDEX by_content ON icons(sha256)")
    db.close()
    for kind in ["flag", "code", "map"]:
        icons = [
            dict(name=r["name"], url=r["url"])
            for r in rows.values()
            if r.get("geography", {}).get("kind") == kind
        ]
        dump(out / (kind + ".json"), dict(name="CGC " + kind, icons=icons))
    dump(
        out / "manifest.json",
        {
            str(f.relative_to(out)): digest(f.read_bytes())
            for f in out.rglob("*")
            if f.is_file()
        },
    )
    print(
        len(rows),
        "records",
        len(measures),
        "objects",
        {k: len(v) for k, v in report.items()},
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rows = registry()
    protect(rows, read(LOCK))
    if not args.output:
        print("Protected identities verified:", len(rows))
        return
    out = args.output.resolve()
    if out.exists() or out.is_relative_to(ROOT):
        parser.error("Use a new directory outside this repository")
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        staging = Path(tmp) / "release"
        staging.mkdir()
        build(staging, rows)
        staging.rename(out)


if __name__ == "__main__":
    main()
