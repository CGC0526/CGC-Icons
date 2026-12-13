import contextlib
import io
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import restore_app_icon as app


class CatalogRestoreTest(unittest.TestCase):
    # A real PNG; keep this fixture independent of third party packages.
    @staticmethod
    def png(channel):
        import struct
        import zlib
        def chunk(name, body):
            return (struct.pack("!I", len(body)) + name + body
                    + struct.pack("!I", zlib.crc32(name + body)))
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack("!IIBBBBB", 16, 16, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress((b"\0" + bytes([channel, 0, 0, 255]) * 16) * 16))
                + chunk(b"IEND", b""))

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Catalog Test")
        self.old_path = "IconSet/Qure-Color-Apps/Icons/Example-Old.png"
        self.new_path = "IconSet/Qure-Color-Apps/Icons/Example-New.png"
        self.old_png, self.new_png = self.png(23), self.png(137)
        self.write(self.old_path, self.old_png)
        asset = self.commit("publish first asset")
        self.old_url = app.BASE + asset + "/" + self.old_path
        self.old = {"app": "example", "name": "Example", "style": "original",
                    "catalog_section": "Old group", "source": "https://example.org/original.png",
                    "treatment": "historical treatment", "size": 16, "url": self.old_url}
        self.write(app.APP, app.encode({"icons": [self.old]}))
        self.snapshot_indexes(self.old_url)
        self.old_ref = self.commit("first released catalog")
        self.write(self.new_path, self.new_png)
        asset2 = self.commit("publish second asset")
        self.new_url = app.BASE + asset2 + "/" + self.new_path
        current = {**self.old, "icon_id": "app:example.original", "catalog_section": "Current group",
                   "source": "https://example.org/revision.png",
                   "layout_profile": "CGC-Round-464-R104", "url": self.new_url}
        self.write(app.APP, app.encode({"icons": [current]}))
        self.write(app.EVIDENCE, app.encode({"schema_version": 1, "reviews": {}, "removals": {}}))
        self.write(app.SNAPSHOTS, app.encode({"version": 1, "snapshots": []}))
        self.snapshot_indexes(self.new_url)
        self.commit("second catalog with durable ID")
        self.capturer = contextlib.redirect_stdout(io.StringIO())
        self.capturer.__enter__()
        self.addCleanup(self.capturer.__exit__, None, None, None)

    def write(self, path, data):
        d = self.root / path
        d.parent.mkdir(parents=True, exist_ok=True)
        d.write_bytes(data)

    def read(self, path):
        return (self.root / path).read_bytes()

    def git(self, *argv):
        return subprocess.check_output(["git", "-C", str(self.root), *argv], text=True).strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def snapshot_indexes(self, url):
        for path in app.INDEXES.values():
            self.write(path, app.encode({"name": path, "icons": [{"name": "Example", "url": url}]}))

    @patch.object(app, "fetch_exact")
    def test_only_requested_artwork_and_evidence_change(self, fetch):
        fetch.return_value = self.old_png
        untouched_index = self.read("Apps.json")
        app.restore(self.root, "app:example.original", self.old_ref, "Example")
        self.assertEqual(self.git("status", "--porcelain"), "")
        app.restore(self.root, "app:example.original", self.old_ref, "Example", apply=True)
        row = json.loads(self.read(app.APP))["icons"][0]
        self.assertEqual(row["source"], self.old["source"])
        self.assertEqual(row["catalog_section"], "Current group")
        self.assertEqual(row["icon_id"], "app:example.original")
        self.assertNotIn("layout_profile", row)
        self.assertEqual(row["url"], self.old_url)
        self.assertEqual(self.read("Apps.json"), untouched_index)
        self.assertEqual(self.read(self.old_path), self.old_png)
        self.assertEqual(self.read(self.new_path), self.new_png)
        reviewed = json.loads(self.read(app.EVIDENCE))["reviews"]["app:Example"]
        self.assertEqual(reviewed["fingerprint"], app.slug([self.old_url, self.old_path, app.git_blob(self.old_png)]))
        self.assertEqual(reviewed["source"], self.old_url)

    @patch.object(app, "fetch_exact")
    def test_unverified_binary_and_head_conflict_never_apply(self, fetch):
        fetch.return_value = self.new_png
        with self.assertRaisesRegex(ValueError, "pinned PNG differs"):
            app.restore(self.root, "app:example.original", self.old_ref, "Example", apply=True)
        self.assertEqual(self.git("status", "--porcelain"), "")
        fetch.reset_mock()
        self.write(self.old_path, self.new_png)
        self.commit("misleading current old path")
        with self.assertRaisesRegex(ValueError, "same bytes at HEAD"):
            app.restore(self.root, "app:example.original", self.old_ref, "Example", apply=True)
        fetch.assert_not_called()

    @patch.object(app, "fetch_exact")
    def test_legacy_requires_exact_and_immutable(self, fetch):
        for name in (None, "example", "Example "):
            with self.assertRaisesRegex(ValueError, "pre-ID snapshot"):
                app.restore(self.root, "app:example.original", self.old_ref, name)
        with self.assertRaisesRegex(ValueError, "full 40"):
            app.restore(self.root, "app:example.original", "main", "Example")
        fetch.assert_not_called()
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            app.historical([self.old, self.old], {**self.old, "icon_id": "id"}, "Example")
        with self.assertRaisesRegex(ValueError, "variant"):
            app.historical([self.old], {**self.old, "icon_id": "id", "style": "transparent"}, "Example")

    @patch.object(app, "fetch_exact")
    def test_snapshot_compares_every_pinned_catalog_before_registering(self, fetch):
        fetch.side_effect = lambda url, _limit: app.git_doc(self.root, self.old_ref, url.rsplit("/", 1)[-1])
        app.register_snapshot(self.root, self.old_ref, "First approved")
        self.assertEqual(self.git("status", "--porcelain"), "")
        app.register_snapshot(self.root, self.old_ref, "First approved", apply=True)
        record, = json.loads(self.read(app.SNAPSHOTS))["snapshots"]
        self.assertEqual(record["apps"], app.BASE + self.old_ref + "/Apps.json")
        self.assertEqual(len(fetch.call_args_list), 6)
        self.assertEqual(self.git("status", "--porcelain"), "M docs/catalog-snapshots.json")
        fetch.side_effect = None
        fetch.return_value = b"unexpected"
        before = self.read(app.SNAPSHOTS)
        with self.assertRaisesRegex(ValueError, "does not match Git"):
            app.register_snapshot(self.root, self.old_ref, "Do not replace", apply=True)
        self.assertEqual(self.read(app.SNAPSHOTS), before)

    def test_noncanonical_snapshot_link_is_refused(self):
        row = app.snapshot_record(self.old_ref, "Valid")
        app.validate_snapshot_manifest({"version": 1, "snapshots": [row]})
        row["apps"] = app.BASE + "main/Apps.json"
        with self.assertRaisesRegex(ValueError, "noncanonical"):
            app.validate_snapshot_manifest({"version": 1, "snapshots": [row]})


if __name__ == "__main__":
    unittest.main()
