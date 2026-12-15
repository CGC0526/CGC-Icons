"""Measure independent point-size, scale and background combinations for all pins."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import numpy as np
from PIL import Image

from cgc.registry import digest

POINTS = (16, 20, 24, 28, 32, 40, 48, 64)
SCALES = (2, 3)
BACKGROUNDS = (0, 28, 248, 255)


def measure(path):
    if digest(path.read_bytes()) != path.stem:
        raise ValueError(f"Source digest mismatch: {path}")
    with Image.open(path) as original:
        icon = original.convert("RGBA")
    values = {}
    for edge in sorted({pt * scale for pt in POINTS for scale in SCALES}):
        sample = icon.resize((edge, edge), Image.Resampling.LANCZOS)
        alpha = sample.getchannel("A")
        if not alpha.getbbox():
            raise ValueError(f"Empty silhouette at {edge}px: {path}")
        scores = []
        for gray in BACKGROUNDS:
            canvas = Image.new("RGB", sample.size, (gray,) * 3)
            canvas.paste(sample, mask=alpha)
            delta = np.abs(np.asarray(canvas, dtype=np.int16) - gray)
            count = np.count_nonzero(np.max(delta, axis=2) >= 48)
            scores.append(round(count / (edge * edge), 5))
        values[edge] = scores
    return {
        f"{pt}@{scale}x": values[pt * scale] for pt in POINTS for scale in SCALES
    }


def run(folder, output):
    records = json.loads((folder / "registry.json").read_bytes())
    entries = {uid: r["sha256"] for uid, r in records.items() if "path" not in r}
    hashes = sorted(set(entries.values()))
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(zip(hashes, pool.map(measure, (
            folder / "objects" / (h + ".png") for h in hashes
        )), strict=True))
    report = {
        "backgrounds": BACKGROUNDS,
        "coverage": {uid: results[h] for uid, h in entries.items()},
    }
    output.write_text(json.dumps(report, separators=(",", ":")) + "\n")
    print(len(entries), "icons,", len(entries) * len(POINTS) * len(SCALES) * len(BACKGROUNDS), "combinations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.folder, args.output)
