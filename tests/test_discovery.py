import json
import subprocess
import unittest
from pathlib import Path
from scripts.store_watch import compare

ROOT = Path(__file__).resolve().parents[1]


class DiscoveryTests(unittest.TestCase):
    def test_graph(self):
        path = "docs/discovery.json"
        file = ROOT / path
        d = json.loads(
            file.read_bytes()
            if file.exists()
            else subprocess.check_output(["git", "show", "HEAD:" + path], cwd=ROOT)
        )
        n = len(d["ids"])
        self.assertEqual(len(set(d["ids"])), n)
        self.assertEqual(d["version"], 1)
        for i, (id_, pins, hints, near) in enumerate(
            zip(d["ids"], d["pins"], d["py"], d["near"], strict=True)
        ):
            self.assertRegex(pins, r"^[0-9a-f]{40}/IconSet/.+\.png$")
            self.assertTrue(id_)
            self.assertEqual(len(set(near)), len(near))
            self.assertTrue(all(0 <= j < n and j != i for j in near))
            if hints:
                self.assertEqual(len(hints), 2)

    def test_store(self):
        ref = dict(bundle="app", url="https://a.example/a/b/512.jpg")
        item = dict(bundleId="app", artworkUrl100="https://b.example/a/b/100.jpg")
        self.assertEqual(compare(ref, item), "same-path")
        self.assertEqual(
            compare(ref, dict(item, artworkUrl100="https://b.example/x/100.jpg")),
            "artwork-path",
        )
        self.assertEqual(compare(ref, dict(item, bundleId="other")), "identity")
        self.assertEqual(compare(ref, None), "missing")
