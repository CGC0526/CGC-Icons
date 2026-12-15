import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_flag_editions import AREA, ORIGINAL, PREFIX, STYLED, check_editions, impact


class FlagEditionsTests(unittest.TestCase):
    def setUp(self):
        self.pin = PREFIX + "a"*40 + "/"
        self.us = ORIGINAL + "US.png"
        self.gu = STYLED + "Current/GU.png"
        self.reference = AREA + "Flags/Official/GU.png"
        self.cover = {"flag_catalog_mode": "qure-original-or-style",
                      "official_references": {"GU": {"image": self.reference}},
                      "qure_style_references": {"GU": {"image": self.gu}}}
        self.originals = {"variants": [{"code": "US"}]}
        self.live = [self.row(self.us, "qure-flag-original"), self.row(self.gu, "qure-style-flag")]

    def row(self, path, style):
        return {"name": path, "url": self.pin + path, "style": style}

    def check(self, rows, archive=None):
        return check_editions(rows, self.cover, self.originals, archive or {})

    def test_valid_editions_and_delta(self):
        result = self.check(self.live)
        self.assertEqual(set(result), {"US", "GU"})
        self.assertEqual(impact(result, result), [])
        self.assertEqual(impact(result, {"US": result["US"]})[0][0], "GU")

    def test_mislabeled_reference_never_active(self):
        with self.assertRaisesRegex(ValueError, "Reference or archived"):
            self.check([self.live[0], self.row(self.reference, "qure-style-flag")])

    def test_archived_fixed_link_never_active(self):
        with self.assertRaisesRegex(ValueError, "Reference or archived"):
            self.check(self.live, {self.gu: {"pinned_image": self.pin + self.gu}})

    def test_duplicate_or_missing_edition_fails(self):
        with self.assertRaises(ValueError):
            self.check(self.live + [self.live[1]])
        with self.assertRaises(ValueError):
            self.check(self.live[:1])

    def test_registration_cannot_switch_to_legacy(self):
        self.cover["flag_catalog_mode"] = "legacy"
        with self.assertRaises(ValueError):
            self.check(self.live)
