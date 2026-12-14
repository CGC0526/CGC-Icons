import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from style_regional_qure import shared_stops, style_badge, style_map


class RegionalQureStyleTests(unittest.TestCase):
    def test_badge_keeps_letter_positions_and_plate_alpha(self):
        src = Image.new("RGBA", (288, 288))
        d = ImageDraw.Draw(src)
        d.rounded_rectangle((3, 43, 284, 244), 28, fill=(65, 105, 178, 255))
        d.rectangle((124, 99, 164, 187), fill=(255, 255, 255, 255))
        stops = shared_stops((65, 105, 178), np.array([60, 105, 190]))
        out, _ = style_badge(src, stops)
        self.assertEqual(src.getchannel("A").tobytes(), out.getchannel("A").tobytes())
        after = np.asarray(out)
        ink = (after[:, :, :3].min(2) > 207) & (after[:, :, 3] >= 245)
        old_ink = np.asarray(src)[:, :, :3].min(2) > 240
        self.assertTrue(np.array_equal(ink, old_ink))
        self.assertGreater(after[102, 140, 0], after[183, 140, 0])

    def test_map_keeps_all_ink_holes_and_transparent_pixels(self):
        src = Image.new("RGBA", (288, 288))
        d = ImageDraw.Draw(src)
        d.ellipse((57, 50, 215, 225), fill=(48, 125, 180, 255))
        d.ellipse((97, 90, 177, 177), fill=(0, 0, 0, 0))
        d.ellipse((238, 120, 249, 126), fill=(48, 125, 180, 236))
        out, _ = style_map(src, shared_stops((48, 125, 180)))
        self.assertEqual(src.getchannel("A").tobytes(), out.getchannel("A").tobytes())
        self.assertNotEqual(src.tobytes(), out.tobytes())


if __name__ == "__main__":
    unittest.main()
