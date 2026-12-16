"""Package the gallery with lightweight, versioned previews of its published PNGs."""

import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile

from PIL import Image, features, __version__ as PIL_VERSION

if __package__:
    from .cgc.registry import ROOT, digest, registry, source
    from .cgc.derivative_cache import DerivativeCache
    from .gallery_release import bundle
else:
    from cgc.registry import ROOT, digest, registry, source
    from cgc.derivative_cache import DerivativeCache
    from gallery_release import bundle

MARKER = '<meta name="cgc-thumbnails" content="off">'
EDGE = 128


def thumbnail(raw):
    with Image.open(BytesIO(raw), formats=("PNG",)) as image:
        preview = image.convert("RGBA")
    preview.thumbnail((EDGE, EDGE), Image.Resampling.LANCZOS)
    output = BytesIO()
    preview.save(output, "WEBP", quality=88, alpha_quality=100, method=4)
    return output.getvalue()


def build(release, dist, cache_dir=None, commit=None):
    if dist.exists() or dist.is_relative_to(ROOT):
        raise ValueError("Use a new output directory outside the repository.")
    rows = json.loads((release / "registry.json").read_bytes())
    current = registry()
    if {uid: row["url"] for uid, row in rows.items()} != {
        uid: row["url"] for uid, row in current.items()
    }:
        raise ValueError("Rebuild the registry from the current catalog before packaging.")

    docs = ROOT / "docs"
    index = (docs / "index.html").read_text(encoding="utf8")
    if index.count(MARKER) != 1:
        raise ValueError("Missing or repeated gallery thumbnails marker.")

    cache = DerivativeCache(cache_dir, f"cgc-webp-v1:{EDGE}:lanczos:q88:alpha100:method4:{PIL_VERSION}:{features.version('webp')}")
    thumbs = {}
    written = set()
    total = source_total = 0
    with tempfile.TemporaryDirectory(dir=dist.parent) as temp:
        stage = Path(temp) / "dist"
        stage.mkdir()
        bundle(ROOT, stage, commit)
        for asset in ("gallery-release.js", "gallery-sw.js", "gallery.webmanifest", "gallery-icon-192.png", "gallery-icon-512.png"):
            (stage / asset).write_bytes((docs / asset).read_bytes())
        (stage / "index.html").write_text(
            index.replace(MARKER, MARKER.replace('"off"', '"on"')), encoding="utf8"
        )

        for uid, row in rows.items():
            if "stable" in row["views"]:
                continue
            ref, path = source(row["url"]).split(":", 1)
            relative = Path("previews") / ref / Path(path).with_suffix(".webp")
            if relative in written:
                continue
            h = row["sha256"]
            if h not in thumbs:
                raw = (release / "objects" / (h + ".png")).read_bytes()
                if digest(raw) != h:
                    raise ValueError(f"Published PNG checksum disagrees with registry: {uid}")
                thumbs[h] = (cache.get(h, lambda: thumbnail(raw)), len(raw))

            preview, original_size = thumbs[h]
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(preview)
            written.add(relative)
            total += len(preview)
            source_total += original_size

        stage.rename(dist)
    print(f"{len(written)} previews: {source_total:,} original bytes → {total:,} bytes; derivatives: {cache.hits} reused, {cache.misses} built")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path, help="existing cgc release build")
    parser.add_argument("dist", type=Path, help="new published site directory")
    parser.add_argument("--cache", type=Path, default=os.getenv("CGC_DERIVATIVE_CACHE"))
    parser.add_argument("--commit", help="fixed public commit for the fallback bundle")
    args = parser.parse_args()
    build(args.release.resolve(), args.dist.resolve(), args.cache, args.commit)
