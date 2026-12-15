"""Keep the gallery projection complete without modifying the import contract."""
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    f = ROOT / path
    content = f.read_bytes() if f.exists() else subprocess.check_output(
        ["git", "show", f"HEAD:{path}"], cwd=ROOT)
    return json.loads(content)


class RegionalGallery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.geo = load("docs/regional-gallery.json")
        cls.flags = load("docs/catalog.json")["collections"]["flags"]

    def test_every_active_icon_has_exactly_one_group(self):
        self.assertEqual(set(self.geo["byId"]), {row[7] for row in self.flags})
        self.assertEqual(self.geo["byName"], {row[0]: row[7] for row in self.flags})
        self.assertEqual(set(self.geo["regions"]),
                         {item["regionKey"] for item in self.geo["byId"].values()})
        seen = set()
        for row in self.flags:
            item = self.geo["byId"][row[7]]
            group_kind = (item["regionKey"], item["kind"])
            self.assertNotIn(group_kind, seen)
            seen.add(group_kind)
            self.assertTrue(self.geo["regions"][item["regionKey"]]["zh"])
            self.assertTrue(self.geo["regions"][item["regionKey"]]["en"])
            self.assertEqual(item["kind"], "code" if row[4] == "regional-code"
                             else "map" if row[4].startswith("regional-map") else "flag")

    def test_ambiguous_la_and_qure_map_scopes(self):
        ids = self.geo["byId"]
        self.assertEqual(ids["flag-shape-la"]["regionKey"], "la")
        self.assertEqual(ids["flag-code-la"]["regionKey"], "la")
        self.assertNotIn("flag-code-qure-la", ids)
        self.assertNotIn("qure-la", self.geo["regions"])
        self.assertNotIn("flag-um", ids)
        self.assertNotIn("flag-code-um", ids)
        self.assertNotIn("um", self.geo["regions"])
        self.assertEqual(ids["flag-qure-original-us"]["regionKey"], "us")
        self.assertEqual(ids["flag-map-latin-america"]["regionKey"], "latin-america")
        self.assertEqual(ids["flag-map-united-states"]["regionKey"], "us")
        for identity in ("flag-map-united-states", "flag-map-world", "flag-map-europe"):
            self.assertTrue(ids[identity]["scope"])
        self.assertTrue({"奥兰", "Åland"}.issubset(self.geo["regions"]["ax"]["aliases"]))


if __name__ == "__main__":
    unittest.main()
