from io import BytesIO
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from PIL import Image, ImageChops, ImageDraw
from apple_photo_corner import PROFILE, STENCIL_PROFILE, CANONICAL_BOX, mask
from stable_visual_review import verify_app_layout, verify_new_app_layout


class TestContinuousCorners(unittest.TestCase):
    def test_curve_is_centered_and_different_from_simple_radius(self):
        box = CANONICAL_BOX
        new = mask((512, 512), box)
        self.assertEqual(new.getbbox(), box)
        self.assertEqual(new.getpixel((256,256)), 255)
        self.assertEqual(new.getpixel((24,24)), 0)
        self.assertEqual(new.getpixel((24,256)), 255)
        old = Image.new("L",(512,512))
        ImageDraw.Draw(old).rounded_rectangle((24,24,487,487), radius=104, fill=255)
        self.assertIsNotNone(ImageChops.difference(old,new).getbbox())

    def test_outline_gate_handles_both_profiles_and_checks_corner_pixel(self):
        box = (24,24,488,488)
        canvas = Image.new("RGBA",(512,512),"#FF5522")
        alpha = mask(canvas.size, box)
        def validate(profile):
            canvas.putalpha(alpha)
            out = BytesIO()
            canvas.save(out,"PNG")
            return verify_app_layout([{
                "name":"A", "size":512, "corner_box":list(box), "layout_profile":profile,
                "url":"https://raw.githubusercontent.com/CGC0526/CGC-Icons/" + "a"*40 + "/IconSet/Continuous/test.png"
            }],lambda path:out.getvalue())
        self.assertEqual(validate(PROFILE),1)
        alpha.putpixel((256,256),0)
        self.assertEqual(validate(STENCIL_PROFILE),1)
        with self.assertRaisesRegex(ValueError,"wrong"):
            validate(PROFILE)
        alpha.putpixel((24,24),255)
        with self.assertRaisesRegex(ValueError,"wrong"):
            validate(STENCIL_PROFILE)


    def test_new_marked_tile_cannot_reuse_legacy_bounds(self):
        row = {"icon_id": "app-a", "name": "A", "layout_profile": PROFILE, "size": 512,
               "corner_box": [16, 16, 496, 496]}
        with self.assertRaisesRegex(ValueError, "canonical 464px"):
            verify_new_app_layout([row], [])
        verify_new_app_layout([row], [row])
        row["corner_box"] = list(CANONICAL_BOX)
        verify_new_app_layout([row], [])
        row["layout_profile"] = "CGC-Round-464-R104"
        with self.assertRaisesRegex(ValueError, "canonical 464px"):
            verify_new_app_layout([row], [])
