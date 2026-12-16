"""Derive the shared corner and lighting profiles from the registered Qure flags."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
from urllib.parse import unquote, urlsplit

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
AREA = "IconSet/Qure-Color-Area-Extended"
PROFILE_PATH = AREA + "/Qure-Flag-Profile.json"
UPSTREAM_REVISION = "b16b260625f873266f6a6a9b88710132774997b8"
UPSTREAM_INDEX = (
    f"https://github.com/Koolson/Qure/blob/{UPSTREAM_REVISION}/Other/QureColor-Area.json"
)
FACE_SIZE = (282, 202)
CANVAS_SIZE = (288, 288)
FACE_BOX = (3, 43, 285, 245)
HEIGHTS = np.linspace(0.05, 0.95, 9)
OPAQUE = 250


def read_repository(path, root=ROOT):
    file = root / path
    if file.is_file():
        return file.read_bytes()
    return subprocess.check_output(["git", "show", f"HEAD:{path}"], cwd=root)


def flag_sources(root):
    variants = json.loads(read_repository(AREA + "/refined-originals.json", root))["variants"]
    by_code = {r["code"]: r["reference_filename"] for r in variants}
    rows = json.loads(read_repository("Flags.json", root))["icons"]
    paths = {}
    for row in rows:
        if row.get("style") == "qure-flag-original":
            path = unquote(urlsplit(row["url"]).path.split("/", 4)[-1])
            code = Path(path).stem
            if path != f"{AREA}/Regional/QureOriginal/{code}.png" or code in paths:
                raise ValueError(f"Unexpected Qure original: {row['name']}")
            paths[code] = path
    if not paths or paths.keys() != by_code.keys():
        raise ValueError("Qure original flag list is incomplete")
    return [(code, by_code[code], paths[code]) for code in sorted(paths)]


def visible_bounds(alpha):
    y, x = np.nonzero(np.asarray(alpha) >= 128)
    return int(x.min()), int(y.min()), int(x.max()) + 1, int(y.max()) + 1


def symmetric_mask(alpha, box):
    normalized = np.asarray(
        alpha.resize(FACE_SIZE, Image.Resampling.LANCZOS, box=box), dtype=np.float64
    )
    return (normalized + normalized[:, ::-1] + normalized[::-1, :] +
            normalized[::-1, ::-1]) / 4


def neutral_samples(rgb, opaque):
    """Measure neutral white separately so white designs do not bias colored fields."""
    high = rgb.max(axis=2)
    low = rgb.min(axis=2)
    neutral = opaque & (high - low <= 8) & (low >= 160)
    samples = []
    for height in HEIGHTS:
        row = round(height * (rgb.shape[0] - 1))
        values = high[row, neutral[row]]
        samples.append(float(np.median(values)) if len(values) >= 12 else None)
    return samples


def chromatic_slopes(rgb, opaque):
    """Use intact opaque color runs rather than differences across flag bands."""
    high = rgb.max(axis=2)
    low = rgb.min(axis=2)
    color = opaque & (high >= 48) & (high - low >= 0.14 * high)
    step = np.abs(np.diff(rgb, axis=0)).max(axis=2)
    vertical = color[:-1] & color[1:] & (step <= 5)

    # Exclude the immediate margin of emblems and color boundaries.
    clean = np.zeros_like(color)
    clean[:, 1:-1] = (
        (np.abs(rgb[:, :-2] - rgb[:, 1:-1]).max(axis=2) <= 8)
        & (np.abs(rgb[:, 2:] - rgb[:, 1:-1]).max(axis=2) <= 8)
    )
    edge = rgb.shape[0] - 1
    result = []
    for height in HEIGHTS:
        center = round(height * edge)
        top, bottom = max(0, center - 4), min(edge, center + 4)
        candidates = vertical[top:bottom].all(axis=0) & clean[top:bottom + 1].all(axis=0)
        old, new = high[top, candidates], high[bottom, candidates]
        if len(old) < 12:
            result.append(None)
        else:
            result.append(float(np.median(np.log(new / old)) * edge / (bottom - top)))
    return result


def summarize(samples):
    per_height = [[row[i] for row in samples if row[i] is not None] for i in range(len(HEIGHTS))]
    if any(not points for points in per_height):
        raise ValueError("A lighting band has no comparable samples")
    values = np.array([np.median(points) for points in per_height], dtype=float)
    counts = [len(points) for points in per_height]
    return values, counts


def measure(root=ROOT):
    entries, masks = [], []
    neutral, chromatic = [], []
    for code, name, path in flag_sources(root):
        raw = read_repository(path, root)
        with Image.open(BytesIO(raw)) as src:
            if src.format != "PNG" or src.size != (144, 144):
                raise ValueError(f"Unexpected upstream canvas: {code}")
            image = src.convert("RGBA")
        alpha = image.getchannel("A")
        box = visible_bounds(alpha)
        cropped = np.asarray(image.crop(box), dtype=np.int16)
        visible = cropped[:, :, 3] >= OPAQUE
        rgb = cropped[:, :, :3]
        masks.append(symmetric_mask(alpha, box))
        white = neutral_samples(rgb, visible)
        color = chromatic_slopes(rgb, visible)
        neutral.append(white)
        chromatic.append(color)
        entries.append(
            {"code": code, "upstream_file": name, "sha256": sha256(raw).hexdigest(),
             "bounds_alpha128": list(box),
             "neutral_white_bands": sum(value is not None for value in white),
             "chromatic_bands": sum(value is not None for value in color)}
        )
    common_alpha = np.floor(np.median(masks, axis=0) + 0.5).astype(np.uint8)
    common = common_alpha >= 128
    for i, item in enumerate(entries):
        item["outline_difference_px"] = int(np.count_nonzero((masks[i] >= 127.5) != common))
    whites, white_n = summarize(neutral)
    slopes, chromatic_n = summarize(chromatic)
    # Integrate the gradient of log(max RGB) and anchor relative gain at mid-height.
    log_gain = np.r_[0.0, np.cumsum((slopes[:-1] + slopes[1:]) / 2 * np.diff(HEIGHTS))]
    gain = np.exp(log_gain - np.interp(0.5, HEIGHTS, log_gain))
    profile = {
        "version": 1,
        "upstream_revision": UPSTREAM_REVISION,
        "upstream_index": UPSTREAM_INDEX,
        "samples": entries,
        "canvas_px": list(CANVAS_SIZE),
        "visible_face_box_alpha128": list(FACE_BOX),
        "corner_outline_sha256": sha256(common.astype(np.uint8).tobytes()).hexdigest(),
        "lighting": {
            "positions": HEIGHTS.round(5).tolist(),
            "neutral_white_srgb": whites.round(2).tolist(),
            "neutral_sample_counts": white_n,
            "chromatic_gain": gain.round(5).tolist(),
            "chromatic_sample_counts": chromatic_n,
        },
    }
    return profile, common_alpha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--write", action="store_true", help="write measured profile JSON")
    modes.add_argument("--check", action="store_true", help="compare with the saved profile")
    modes.add_argument("--mask", type=Path, help="export the consensus alpha mask to a new path")
    args = parser.parse_args()
    profile, alpha = measure()
    text = json.dumps(profile, indent=2) + "\n"
    if args.write:
        (ROOT / PROFILE_PATH).write_text(text, encoding="utf8")
    elif args.mask:
        image = Image.new("L", CANVAS_SIZE)
        image.paste(Image.fromarray(alpha), FACE_BOX[:2])
        with args.mask.open("xb") as target:
            image.save(target, format="PNG")
    elif json.loads(read_repository(PROFILE_PATH)) != profile:
        parser.error("saved Qure profile and registered originals disagree")
    print(f"Measured {len(profile['samples'])} Qure originals.")
    print(json.dumps(profile["lighting"]))


if __name__ == "__main__":
    main()
