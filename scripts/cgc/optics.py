"""Measure alpha geometry and rank candidates without changing published artwork."""

import numpy as np
from PIL import Image
from collections import Counter


def silhouette(im):
    alpha = np.asarray(im.getchannel("A"))
    y, x = np.nonzero(alpha >= 128)
    if not len(x):
        return {"coverage": 0, "weakAlpha": True}
    h, w = alpha.shape
    x0, x1, y0, y1 = int(x.min()), int(x.max() + 1), int(y.min()), int(y.max() + 1)
    cx = (x0 + x1) / w / 2 - 0.5
    cy = (y0 + y1) / h / 2 - 0.5
    mass = alpha.sum(dtype=np.float64)
    center = [
        float(alpha.sum(axis=i) @ (np.arange(n) + 0.5) / mass / n - 0.5)
        for i, n in enumerate((w, h))
    ]
    # Detached faint pixels are only a review signal. Do not strip them.
    margin = max(1, round(0.018 * min(h, w)))
    faint = (alpha > 0) & (alpha < 32)
    faint[max(0, y0 - margin) : y1 + margin, max(0, x0 - margin) : x1 + margin] = False
    return dict(
        coverage=round(float(mass / (255 * w * h)), 5),
        box=[x0, y0, x1, y1],
        offset=[round(cx, 5), round(cy, 5)],
        centroid=[round(c, 5) for c in center],
        faintOutside=int(faint.sum()),
        touchesEdge=x0 == 0 or x1 == w or y0 == 0 or y1 == h,
    )


def pair_score(a, b):
    """Compare both backgrounds to retain white and transparent details."""
    diff = np.abs(a.astype(np.int16) - b.astype(np.int16))
    return round(float(diff.mean() / 255), 6), round(
        float((diff.max(axis=2) > 24).mean()), 6
    )


def pair_review(rows, pairs, previews):
    cache = {}

    def samples(key):
        h = rows[key]["sha256"]
        if h not in cache:
            with Image.open(previews / (h + ".png")) as im:
                cache[h] = np.array(im.crop((80, 16, 144, 48)))
        return cache[h]

    result = []
    for a, b, d in pairs:
        left, right = rows[a], rows[b]
        region_count = sum("flags" in x["views"] for x in (left, right))
        kind = ("apps", "mixed", "regions")[region_count]
        if not region_count:

            def family(r):
                return r["app"] or r["name"].partition(" · ")[0]

            if family(left) == family(right):
                kind = "variants"
        mae, area = pair_score(samples(a), samples(b))
        result.append(
            dict(ids=[a, b], kind=kind, distance=d, error=mae, changedArea=area)
        )
    result.sort(key=lambda v: (v["error"], v["changedArea"], v["ids"]))
    return {"counts": dict(Counter(p["kind"] for p in result)), "ranked": result}
