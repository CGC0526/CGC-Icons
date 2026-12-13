from pathlib import Path
import sys
import unittest
from PIL import Image,ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from fit_freeform_assets import fit, select


class FreeformFitTests(unittest.TestCase):
    def test_centered_shrink_preserves_alpha_canvas(self):
        icon=Image.new("RGBA",(144,144))
        ImageDraw.Draw(icon).rectangle((0,42,143,101),fill="#2277FF")
        result=fit(icon,.95,0,0)
        self.assertEqual(result.size,icon.size)
        self.assertEqual(result.getpixel((72,72)),icon.getpixel((72,72)))
        self.assertGreater(result.getchannel("A").getbbox()[0],0)

    def test_larger_fit_restricted_to_undersized_artwork(self):
        icon=Image.new("RGBA",(512,512))
        ImageDraw.Draw(icon).ellipse((32,32,480,480),fill="#FF3366")
        with self.assertRaisesRegex(ValueError,"undersized"):
            fit(icon,1.16,0,0)

    def test_flags_are_excluded_even_in_stable(self):
        data={"stable":{"flag-jp":{"pinned_url":"irrelevant"}}}
        with self.assertRaisesRegex(ValueError,"flags"):
            select(data,"stable:flag-jp",{"from":"irrelevant"})
