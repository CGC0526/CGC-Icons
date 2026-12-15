"""Separate low luminance contrast from sparse silhouettes and asymmetric art."""

import numpy as np

SIZES = (24, 32, 48)
BACKGROUNDS = {"light": 248, "dark": 28}
CHANNELS = np.array([0.2126, 0.7152, 0.0722])


def luminance(rgb):
    value = rgb / 255.0
    return (
        np.where(value <= 0.04045, value / 12.92, ((value + 0.055) / 1.055) ** 2.4)
        @ CHANNELS
    )


def visibility(tile, bg):
    rgb = np.asarray(tile, dtype=float)
    ratio = (luminance(rgb) + 0.05) / (luminance(np.full(3, bg)) + 0.05)
    visible = np.maximum(ratio, 1 / ratio) >= 1.5
    # Saturated yellow and green can still be distinct at similar luminance.
    different = np.max(np.abs(rgb - bg), axis=2) >= 64
    return [float(visible.mean()), float(different.mean())]


def classify(samples):
    result = {}
    for label in BACKGROUNDS:
        values = [samples[label + str(n)] for n in SIZES]
        if max(v[0] for v in values) < 0.012:
            result[label] = "color" if max(v[1] for v in values) >= 0.012 else "weak"
    return result


def triage(rows):
    buckets = {key: [] for key in ("weak", "color", "map", "flag", "offset", "density")}
    for uid, row in rows.items():
        if "path" in row:
            continue
        signals = row["contrastRisk"].values()
        if "weak" in signals:
            key = "weak"
        elif "color" in signals:
            key = "color"
        elif not row["review"]:
            continue
        elif row.get("geography", {}).get("kind") in ("flag", "map"):
            key = row["geography"]["kind"]
        elif any(s.endswith("-low") for s in row["review"]):
            key = "density"
        else:
            key = "offset"
        buckets[key].append(uid)
    return buckets
