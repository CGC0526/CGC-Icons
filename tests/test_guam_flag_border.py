"""Guam's inset stripe follows the Qure mask without touching the emblem."""
import json
import unittest

from test_qure_flag_corner_profile import ROOT, load_rgba


class GuamParallelBorder(unittest.TestCase):
    def test_red_border_width_and_unaltered_emblem(self):
        flags = json.loads((ROOT / "Flags.json").read_text())["icons"]
        before = load_rgba({"url": "https://raw.githubusercontent.com/CGC0526/CGC-Icons/"
                            "2bdc6b0e6a4814f69b19a253fbdf7209924923ab/"
                            "IconSet/Qure-Color-Area-Extended/Flags/QureStyle/QureLight/GU.png"})
        after = load_rgba(next(row for row in flags if row["name"] == "Guam.png"))
        self.assertEqual(before.getchannel("A").tobytes(), after.getchannel("A").tobytes())
        rect = (80, 71, 208, 217)
        self.assertEqual(before.crop(rect).tobytes(), after.crop(rect).tobytes())
        def red(px):
            r, _, b, a = px
            return a >= 128 and r - b > 55
        widths = [sum(red(after.getpixel((x + dx*j, y + dy*j))) for j in range(25))
                  for x, y, dx, dy in ((144,43,0,1),(144,244,0,-1),(3,144,1,0),(284,144,-1,0))]
        self.assertLessEqual(max(widths) - min(widths), 1)
        self.assertGreaterEqual(min(widths), 8)
        self.assertLessEqual(max(widths), 10)
        # Diagonal sample at the rounded TL corner: red extends inward
        # after the outer curve and gives way to blue within the same band.
        samples = [after.getpixel((3+d,43+d)) for d in range(30)]
        first = next(i for i,p in enumerate(samples) if p[3] >= 128)
        self.assertTrue(all(red(p) for p in samples[first:first+5]))
        self.assertFalse(red(samples[first+9]))
