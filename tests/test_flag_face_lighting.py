"""Flag finish is a color-only transformation; archived silhouettes stay exact."""
import json
import unittest

from test_qure_flag_corner_profile import ROOT, load_rgba


class FlagSurfaceLight(unittest.TestCase):
    def test_published_finish_preserves_all_alpha_and_has_exact_scope(self):
        active = json.loads((ROOT / "Flags.json").read_text())["icons"]
        refs = json.loads((ROOT / "IconSet/Qure-Color-Area-Extended/coverage.json").read_text())
        styles = refs["qure_style_references"]
        painted = [r for r in active if r.get("style") == "qure-style-flag"]
        original = [r for r in active if r.get("style") == "qure-flag-original"]
        assert painted and original
        for r in original:
            self.assertIn("/QureOriginal/", r["url"])
            self.assertNotIn("/QureLight/", r["url"])
        for r in painted:
            with self.subTest(flag=r["name"]):
                code = r["url"].rsplit("/", 1)[-1].removesuffix(".png")
                if "/QureCommonLight/" in r["url"]:
                    self.assertTrue(styles[code]["lighting_reference"].endswith("/Qure-Flag-Profile.json"))
                else:
                    self.assertIn("/QureLight/", r["url"])
                    # Keep historical provenance for the already-published version.
                    self.assertIn("/QureOriginal/CA.png", styles[code]["lighting_reference"])
                old = load_rgba({"url": styles[code]["pre_lighting_image"]})
                new = load_rgba(r)
                self.assertEqual(old.size, new.size)
                self.assertEqual(old.getchannel("A").tobytes(), new.getchannel("A").tobytes())
                self.assertNotEqual(old.tobytes(), new.tobytes())
        self.assertTrue(any(r["name"] == "Nepal.png" for r in painted))
