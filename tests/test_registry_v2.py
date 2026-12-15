import io
import unittest
from PIL import Image
from scripts.cgc.registry import registry, protect, read, LOCK, source
from scripts.cgc.vision import inspect


class Protection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = registry()
        cls.lock = read(LOCK)

    def test_protected_views(self):
        protect(self.rows, self.lock)
        for row in self.rows.values():
            source(row["url"])

    def test_removal_and_repin_are_rejected(self):
        uid = next(iter(self.lock))
        rows = self.rows.copy()
        rows.pop(uid)
        with self.assertRaises(ValueError):
            protect(rows, self.lock)
        for field, value in [("url", "other"), ("views", {})]:
            rows[uid] = {**self.rows[uid], field: value}
            with self.assertRaises(ValueError):
                protect(rows, self.lock)

    def test_rejects_foreign_or_traversal(self):
        url = next(iter(self.rows.values()))["url"]
        for bad in (
            url.replace("githubusercontent", "example"),
            url.replace("IconSet/", "IconSet/%2e%2e/"),
        ):
            with self.assertRaises(ValueError):
                source(bad)

    def test_proof_without_mutation(self):
        f = io.BytesIO()
        Image.new("RGBA", (40, 40), "white").save(f, "PNG")
        metrics, strip = inspect(f.getvalue())
        self.assertEqual(strip.size, (368, 64))
        self.assertEqual(metrics["dark32"][1:3], [0, 0])
        self.assertGreater(metrics["dark32"][0], metrics["light32"][0])


class ContrastReview(unittest.TestCase):
    @staticmethod
    def risk(color):
        stream = io.BytesIO()
        Image.new("RGB", (40, 40), color).save(stream, "PNG")
        return inspect(stream.getvalue())[0]["contrastRisk"]

    def test_dark_on_dark_and_bright_on_light(self):
        self.assertEqual(self.risk("black"), {"dark": "weak"})
        self.assertEqual(self.risk("white"), {"light": "weak"})

    def test_yellow_is_not_invisible(self):
        self.assertEqual(self.risk("#ffda00"), {"light": "color"})

    def test_single_scale_is_insufficient(self):
        from scripts.cgc.contrast import classify, SIZES, BACKGROUNDS

        samples = {key + str(n): [0.0, 0.0] for key in BACKGROUNDS for n in SIZES}
        samples["dark32"] = [0.03, 0.03]
        self.assertEqual(classify(samples), {"light": "weak"})

    def test_exclusive_buckets_preserve_geography(self):
        from scripts.cgc.contrast import triage

        base = dict(review=["dark-offset"], contrastRisk={})
        rows = {
            "map": dict(base, geography={"kind": "map"}),
            "other": base,
            "new": dict(review=[], contrastRisk={"light": "color"}),
            "stable/item": dict(base, path="a.png"),
        }
        t = triage(rows)
        self.assertEqual(t["map"], ["map"])
        self.assertEqual(t["color"], ["new"])
        self.assertCountEqual(sum(t.values(), []), ["map", "other", "new"])
