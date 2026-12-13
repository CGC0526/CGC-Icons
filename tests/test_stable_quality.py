import copy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import sys

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import stable_provenance as provenance
import stable_visual_review as visual


def icon(bbox=(8, 8, 119, 119), color="#387EEE"):
    result = Image.new("RGBA", (128, 128))
    ImageDraw.Draw(result).rounded_rectangle(bbox, radius=16, fill=color)
    return result


def png(image):
    out = BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def record(sha="a"*40, previous=None, kind="official", reference="https://example.com/brand"):
    return dict(artifact_sha=sha, kind=kind, reference=reference, previous_sha=previous,
                date="2026-12-08", note="Use the source artwork and preserve its proportions.")


class VisualTest(unittest.TestCase):
    def test_rounded_app_profile_checks_exact_alpha_but_not_motif_colors(self):
        image = Image.new("RGBA", (512, 512), "#2875CC")
        image.putalpha(Image.frombytes("L", (512, 512), visual.round_profile_alpha()))
        row = {"name": "Profile", "url": "https://raw.githubusercontent.com/CGC0526/CGC-Icons/"
               + "a" * 40 + "/IconSet/Profile.png", "layout_profile": visual.ROUND_PROFILE}
        self.assertEqual(visual.verify_app_layout([row, {"name": "Legacy"}], lambda path: png(image)), 1)
        image.putpixel((0, 0), (255, 255, 255, 12))
        with self.assertRaisesRegex(ValueError, "canonical"):
            visual.verify_app_layout([row], lambda path: png(image))

    def test_shrink_move_cutout(self):
        note = visual.warnings(icon(), icon((30,27,124,105)))
        self.assertTrue(any("缩小" in x for x in note))
        self.assertTrue(any("中心" in x for x in note))
        self.assertTrue(any("贴边" in x for x in visual.warnings(icon(), icon((0,0,119,119)))))
        self.assertTrue(any("不透明" in x for x in visual.warnings(icon(), Image.new("RGBA",(128,128)))))

    def test_white_visibility_blur_and_distinct(self):
        self.assertTrue(any("浅底" in x for x in visual.warnings(icon(), icon(color="white"))))
        detail = icon()
        d = ImageDraw.Draw(detail)
        for x in range(16, 115, 10):
            d.line((x, 20, x, 107), fill="white", width=4)
        blurred = detail.filter(ImageFilter.GaussianBlur(4))
        self.assertTrue(any("边缘" in x for x in visual.warnings(detail, blurred)))
        self.assertTrue(visual.is_near(visual.fingerprints(icon()), visual.fingerprints(icon(color="#387EF0"))))
        self.assertFalse(visual.is_near(visual.fingerprints(icon()), visual.fingerprints(icon(color="red"))))

    def test_only_changed_report_with_embedded_assets(self):
        with TemporaryDirectory() as temp:
            one = Path(temp) / "1.png"
            two = Path(temp) / "2.png"
            one.write_bytes(png(icon((40,35,111,96))))
            two.write_bytes(png(icon(color="red")))
            rows = {"first": dict(name="<test>", path=str(one), sha="b"*40),
                    "second": dict(name="second", path=str(two), sha="c"*40)}
            old = copy.deepcopy(rows)
            old["first"]["sha"] = "a"*40
            with patch.object(visual, "from_git", return_value=png(icon())) as read:
                html, count, flags = visual.report(rows, old, "0"*40, False)
                read.assert_called_once()
            self.assertEqual((count, flags), (1,1))
            self.assertIn("&lt;test&gt;", html)
            self.assertNotIn("second", html)
            self.assertEqual(html.count("data:image/png;base64,"), 12)
            self.assertEqual(visual.report(rows, rows, "0"*40, False), ("", 0, 0))


class ProvenanceTest(unittest.TestCase):
    def test_reject_pending_update_and_raw_screenshot(self):
        with self.assertRaisesRegex(ValueError, "current image"):
            provenance.validate({"demo": [record()]}, {"demo": {"sha": "b"*40}})
        with self.assertRaisesRegex(ValueError, "screenshot"):
            provenance.validate({"demo": [record(kind="screenshot-reconstruction")]},
                                {"demo": {"sha":"a"*40}})
        with self.assertRaisesRegex(ValueError, "credentials"):
            provenance.validate({"demo": [record(reference="https://example.com/img?token=demo")]},
                                {"demo": {"sha":"a"*40}})

    def test_append_only_and_historical_rollback(self):
        start = record(kind="legacy-unverified",reference=None)
        old = {"demo":[start]}
        old_idx = {"demo":{"sha":"a"*40}}
        new = record("b"*40,"a"*40)
        new_log = {"demo":[start,new]}
        new_idx = {"demo":{"sha":"b"*40}}
        provenance.validate(new_log,new_idx)
        provenance.validate_base("f"*40,new_log,new_idx,old,old_idx)
        revert = dict(start, previous_sha="b"*40)
        reverted_log = {"demo":[start,new,revert]}
        provenance.validate(reverted_log,old_idx)
        provenance.validate_base("f"*40,reverted_log,old_idx,new_log,new_idx)
        with self.assertRaisesRegex(ValueError, "append-only"):
            provenance.validate_base("f"*40,{"demo":[new]},new_idx,old,old_idx)
        suspect = record("b"*40,"a"*40,"legacy-unverified",None)
        with self.assertRaisesRegex(ValueError, "known source"):
            provenance.validate_base("f"*40,{"demo":[start,suspect]},new_idx,old,old_idx)

    def test_baseline_cannot_modify_image(self):
        with self.assertRaisesRegex(ValueError, "must not change icons"):
            provenance.validate_base("f"*40, {"demo":[record()]}, {"demo":{"sha":"a"*40}},
                                     None, {"demo":{"sha":"b"*40}})


if __name__=="__main__":
    unittest.main()
