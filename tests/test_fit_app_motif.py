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

    def test_near_perimeter_rgb_is_never_resampled(self):
        from apple_photo_corner import mask
        from fit_app_motif import adjust
        from PIL import ImageFilter
        box=(24,24,488,488)
        alpha=mask((512,512),box)
        icon=Image.new("RGBA",(512,512),"#407EE6")
        draw=ImageDraw.Draw(icon)
        draw.rounded_rectangle((82,111,430,407),radius=42,fill="#ECEFFF")
        arr=numpy.array(icon)
        arr[numpy.asarray(alpha)==0,:3]=0
        icon=Image.fromarray(arr)
        icon.putalpha(alpha)
        result=adjust(icon,box,(.125,.187,.875,.825),.962,2,0)
        a,b=numpy.array(icon),numpy.array(result)
        q=numpy.asarray(alpha.point(lambda px:255 if px==255 else 0).filter(ImageFilter.MinFilter(11)))<255
        self.assertTrue(numpy.array_equal(a[q],b[q]))
        self.assertFalse(numpy.array_equal(a,b))
