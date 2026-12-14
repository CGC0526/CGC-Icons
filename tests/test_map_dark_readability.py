import sys
import unittest
from colorsys import rgb_to_hsv
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from lift_dark_region_maps import adjustment, boost, metrics


class MapDarkReadabilityTests(unittest.TestCase):
    def tile(self, color):
        im=Image.new("RGBA",(288,288))
        d=ImageDraw.Draw(im)
        d.polygon([(53,66),(218,75),(201,205),(79,227)],fill=color+(255,))
        d.ellipse((85,101,131,135),fill=(0,0,0,0))
        d.point((234,109),fill=color+(128,))
        return im

    def test_dark_blue_improves_but_keeps_hue_and_alpha(self):
        base=(24,45,111)
        old=self.tile(base)
        result=adjustment(old)
        self.assertIsNotNone(result)
        out,_,before,after=result
        self.assertGreater(after[1],before[1])
        self.assertEqual(out.getchannel("A").tobytes(),old.getchannel("A").tobytes())
        angle=lambda p:rgb_to_hsv(*(v/255 for v in p[:3]))[0]
        self.assertLess(abs(angle(out.getpixel((142,140)))-angle(base)),1/180)

    def test_readable_maps_are_not_modified(self):
        self.assertIsNone(adjustment(self.tile((45,139,225))))


if __name__=="__main__":
    unittest.main()
