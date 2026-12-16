from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from scripts import build_site
from scripts.cgc.registry import PREFIX, digest


class SitePreviewTests(unittest.TestCase):
    def test_keeps_alpha_at_preview_size(self):
        buffer = BytesIO()
        Image.new("RGBA", (512, 512), (220, 100, 50, 127)).save(buffer, "PNG")
        with Image.open(BytesIO(build_site.thumbnail(buffer.getvalue()))) as preview:
            self.assertEqual(preview.size, (128, 128))
            self.assertEqual(preview.getchannel("A").getextrema(), (127, 127))

    def test_never_shares_previews_across_different_pins(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            checkout, release, dist = (root / part for part in ("repo", "release", "dist"))
            docs, objects = checkout / "docs", release / "objects"
            docs.mkdir(parents=True)
            objects.mkdir(parents=True)
            (docs / "gallery-release.js").write_text("// loader")
            (docs / "index.html").write_text(build_site.MARKER)
            for asset in ("gallery-release.js", "gallery-sw.js", "gallery.webmanifest", "gallery-icon-192.png", "gallery-icon-512.png"):
                (docs / asset).write_bytes(asset.encode())

            rows = {}
            for letter, color in [("a", "red"), ("b", "blue")]:
                buffer = BytesIO()
                Image.new("RGB", (20, 20), color).save(buffer, "PNG")
                raw = buffer.getvalue()
                h = digest(raw)
                (objects / f"{h}.png").write_bytes(raw)
                rows[letter] = dict(
                    url=PREFIX + letter * 40 + "/IconSet/Same.png",
                    sha256=h,
                    views={"apps": 0},
                )
            (release / "registry.json").write_text(json.dumps(rows))
            with patch.object(build_site, "ROOT", checkout), patch.object(
                build_site, "registry", return_value=rows
            ) as latest, patch.object(build_site, "bundle"):
                cache = root / "derivatives"
                build_site.build(release, dist, cache)
                warm = root / "warm"
                with patch.object(build_site, "thumbnail", side_effect=AssertionError("warm cache rerendered")):
                    build_site.build(release, warm, cache)
                self.assertEqual(
                    sorted((p.relative_to(dist), p.read_bytes()) for p in dist.rglob("*.webp")),
                    sorted((p.relative_to(warm), p.read_bytes()) for p in warm.rglob("*.webp")),
                )
                a, b = (
                    (dist / "previews" / (letter * 40) / "IconSet/Same.webp").read_bytes()
                    for letter in ("a", "b")
                )
                self.assertNotEqual(a, b)
                self.assertEqual((dist / 'gallery-sw.js').read_bytes(), b'gallery-sw.js')
                self.assertIn('content="on"', (dist / "index.html").read_text())
                latest.return_value = {"b": rows["b"]}
                stale = root / "stale"
                with self.assertRaisesRegex(ValueError, "current catalog"):
                    build_site.build(release, stale)
                self.assertFalse(stale.exists())
