from pathlib import Path
import sys
import unittest
from PIL import Image, ImageDraw, ImageChops

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import numpy
except ModuleNotFoundError:
    numpy=None

@unittest.skipIf(numpy is None,"NumPy is needed for the optical renderer")
class TestOpticalFit(unittest.TestCase):
    def test_center_can_change_but_plate_and_far_field_are_exact(self):
        from apple_photo_corner import mask
        from fit_app_motif import adjust
        box=(24,24,488,488)
        icon=Image.new("RGBA",(512,512),"#204C92")
        ImageDraw.Draw(icon).ellipse((200,200,310,310),fill="white")
        icon.putalpha(mask(icon.size,box))
        out=adjust(icon,box,(.37,.37,.64,.64),1.06,4,0)
        self.assertEqual(icon.getchannel("A").tobytes(),out.getchannel("A").tobytes())
        diff=ImageChops.difference(icon.convert("RGB"),out.convert("RGB")).getbbox()
        self.assertIsNotNone(diff)
        self.assertGreater(diff[0],145)
        self.assertLess(diff[2],370)

    def test_rejects_expansion_near_edge_or_open_alpha(self):
        from fit_app_motif import adjust
        icon=Image.new("RGBA",(512,512),"#204C92")
        with self.assertRaisesRegex(ValueError,"plate edge"):
            adjust(icon,(24,24,488,488),(.02,.32,.41,.62),1.06,0,0)
        icon.putpixel((256,256),(0,0,0,0))
        with self.assertRaisesRegex(ValueError,"transparency"):
            adjust(icon,(24,24,488,488),(.37,.37,.64,.64),1.06,0,0)
