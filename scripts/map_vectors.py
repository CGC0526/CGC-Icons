"""Build small-scale SVG masters from the existing Natural Earth projection."""
import hashlib
import json
from pathlib import Path
from sys import argv

from shapely import affinity
from shapely.geometry import Polygon

from build_region_maps import LAYERS, area, bounds, components, orient, radians
from build_regional_variants import MANIFEST, load

CODES = {"CL", "JP", "ID", "NZ", "PH", "NO"}
ROOT = Path(__file__).resolve().parents[1]


def outlines(feature, code):
    projected = orient(components(feature), code)
    main = max(projected, key=lambda rings: area(rings[0]))[0]
    left, top, right, bottom = bounds(main)
    distance = max(1.7 * max(right - left, bottom - top), radians(6.5))
    for outer, *holes in projected:
        x, y, u, v = bounds(outer)
        if max(left - u, x - right, top - v, y - bottom) > distance:
            continue
        if area(outer) >= area(main) * 0.00035:
            yield Polygon(outer, holes)


def svg(feature, code, stops):
    parts = list(outlines(feature, code))
    left, top, right, bottom = zip(*(p.bounds for p in parts))
    width, height = max(right) - min(left), max(bottom) - min(top)
    scale = 260 / max(width, height)
    dx = 144 - scale * (min(left) + max(right)) / 2
    dy = 144 - scale * (min(top) + max(bottom)) / 2
    paths = []
    for part in parts:
        fitted = affinity.affine_transform(part, [scale, 0, 0, scale, dx, dy])
        shape = fitted.simplify(0.48, preserve_topology=True)
        rings = []
        for ring in [shape.exterior, *shape.interiors]:
            points = " ".join(f"{x:.2f},{y:.2f}" for x, y in list(ring.coords)[:-1])
            rings.append(f"M{points}Z")
        paths.append('<path d="' + "".join(rings) + '"/>')
    colors = "".join(
        f'<stop offset="{i / 2}" stop-color="{c}"/>' for i, c in enumerate(stops)
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 288 288">\n'
        f'<defs><linearGradient id="tone" x2="0" y2="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(0 14) scale(260)">{colors}</linearGradient></defs>\n'
        '<g fill="url(#tone)" stroke="url(#tone)" stroke-width="2.4" '
        'stroke-linejoin="round" fill-rule="evenodd">\n'
        + "\n".join(paths) + "\n</g></svg>\n"
    )


def main(path):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != LAYERS["0_countries"]:
        raise ValueError("Unexpected Natural Earth release")
    features = {f["properties"]["ADM0_A3"]: f for f in json.loads(raw)["features"]}
    for row in load(MANIFEST)["icons"]:
        code = row.get("region_code")
        if code in CODES and row.get("style") == "regional-map-matched":
            key, = row["source_features"]
            master = svg(features[key], code, row["qure_unified_stops"])
            target = ROOT / "docs/artwork/retina" / f"flag-shape-{code.lower()}.svg"
            target.write_text(master, encoding="utf8")


if __name__ == "__main__":
    main(Path(argv[1]))
