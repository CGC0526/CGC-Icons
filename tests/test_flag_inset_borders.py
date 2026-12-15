"""The three precision-finished flags keep their original alpha and central motifs."""
import json
import unittest
from test_qure_flag_corner_profile import ROOT, load_rgba


class InsetFlagBorders(unittest.TestCase):
    def test_parallel_borders_keep_geometry_and_emblem(self):
        source = ROOT / "IconSet/Qure-Color-Area-Extended/coverage.json"
        marks = json.loads(source.read_text())["qure_style_references"]
        catalog = {r["name"]: r for r in json.loads((ROOT / "Flags.json").read_text())["icons"]}
        for code, name in (("LK", "Sri_Lanka.png"), ("ME", "Montenegro.png"), ("GU", "Guam.png")):
            with self.subTest(code=code):
                def is_ink(px):
                    r, g, b, a = px
                    return a >= 128 and (r - b > 55 if code == "GU" else g > .58 * r and g > 1.7 * b)
                before = load_rgba({"url": marks[code]["pre_border_refinement_image"]})
                after = load_rgba(catalog[name])
                self.assertEqual(before.getchannel("A").tobytes(), after.getchannel("A").tobytes())
                rect = (33, 73, 256, 216)
                self.assertEqual(before.crop(rect).tobytes(), after.crop(rect).tobytes())
                self.assertNotEqual(before.tobytes(), after.tobytes())
                for x, y, dx, dy in ((144,43,0,1), (144,244,0,-1), (3,144,1,0), (284,144,-1,0),
                                      (3,43,1,1), (284,43,-1,1), (3,244,1,-1), (284,244,-1,-1)):
                    ray = [after.getpixel((x + dx*j, y + dy*j)) for j in range(25)]
                    first = next(j for j,p in enumerate(ray) if p[3] >= 128)
                    width = next(j for j,p in enumerate(ray[first:]) if not is_ink(p))
                    # The diagonal samples advance sqrt(2) pixels each.
                    measured = width * (2**.5 if dx and dy else 1)
                    self.assertGreaterEqual(measured, 7.5)
                    self.assertLessEqual(measured, 12.8)
