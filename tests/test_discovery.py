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

    def test_store_report_distinguishes_recorded_identity_from_lookup(self):
        from unittest.mock import patch
        from io import BytesIO
        from scripts import store_watch

        manifest = {"icons": [{"icon_id": "test", "store_reference": {
            "store": "us", "id": "42", "bundle": "com.example.test",
            "version": "1.0", "url": "https://old.example/path/100.png",
        }}]}
        response = {"results": [{"trackId": 42, "bundleId": "com.example.test",
                     "version": "1.1", "artworkUrl100": "https://new.example/path/100.png"}]}
        with patch.object(Path, "read_bytes", return_value=json.dumps(manifest).encode()), \
             patch.object(store_watch, "urlopen", return_value=BytesIO(json.dumps(response).encode())):
            [row] = store_watch.run()
        self.assertEqual((row["store"], row["track"], row["status"]), ("us", 42, "same-path"))
        self.assertEqual((row["recordedBundle"], row["currentBundle"]), ("com.example.test",)*2)
        self.assertEqual((row["recordedVersion"], row["currentVersion"]), ("1.0", "1.1"))
