import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import release_stable as stable


def chunk(kind, value):
    return (struct.pack(">I", len(value)) + kind + value
            + struct.pack(">I", zlib.crc32(kind + value)))


def png(red=0, side=32, meta=b""):
    header = struct.pack(">2I5B", side, side, 8, 6, 0, 0, 0)
    pixels = (b"\0" + bytes([red, 0, 0, 255]) * side) * side
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + meta + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))


class StableReleaseTest(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(temp)
        self.old_pin = stable.BASE + "a" * 40 + "/IconSet/Original-Compatibility/old.png"
        self.new_pin = stable.BASE + "b" * 40 + "/IconSet/Apps/new.png"
        self.icon = self.root / "Stable/Icons/example.png"
        self.index = self.root / stable.INDEX
        self.icon.parent.mkdir(parents=True)
        self.old = png()
        self.new = png(255)
        self.row = {
            "id": "example", "name": "保留名字", "path": "Stable/Icons/example.png",
            "url": stable.BASE + "main/Stable/Icons/example.png", "pinned_url": self.old_pin,
            "sha": stable.git_blob(self.old), "source_type": "compatibility-original",
            "custom": ["must", "survive"],
        }
        self.manifest = {"version": 1, "icons": [self.row, {"id": "other"}]}
        self.original_index = stable.encode_manifest(self.manifest)
        self.index.write_bytes(self.original_index)
        self.icon.write_bytes(self.old)
        self.mock_fetch = self.enterContext(patch.object(stable, "fetch", side_effect=self.fetch))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))

    def fetch(self, pin):
        return {self.old_pin: self.old, self.new_pin: self.new}[pin]

    def run_release(self, apply=False, mode="update", allow_resize=False, commit=None):
        stable.release(self.root, argparse.Namespace(
            mode=mode, pin=self.new_pin, icon_id="example", allow_resize=allow_resize,
            apply=apply, from_commit=commit,
        ))

    def test_dry_run(self):
        self.run_release()
        self.assertEqual(self.index.read_bytes(), self.original_index)
        self.assertEqual(self.icon.read_bytes(), self.old)
        self.assertIn("no files changed", self.output.getvalue())
        self.assertEqual(len(list(self.root.rglob(".stable-release-*"))), 0)

    def test_apply_keeps_stable_url_name_other_data(self):
        self.run_release(apply=True)
        expected = dict(self.row, pinned_url=self.new_pin, sha=stable.git_blob(self.new),
                        source_type="repository-pinned")
        self.assertEqual(json.loads(self.index.read_bytes())["icons"], [expected, {"id": "other"}])
        self.assertEqual(self.icon.read_bytes(), self.new)

    def test_pin_constraints(self):
        for bad in (self.new_pin.replace("https:", "http:"), self.new_pin + "?token=hidden",
                    self.new_pin + "#frag", self.new_pin.replace("b" * 40, "main"),
                    self.new_pin.replace("Apps", "%2e%2e"), self.new_pin.replace("Apps", "%252e"),
                    self.new_pin.replace("Apps", "Apps%2FExample"),
                    self.new_pin.replace("IconSet/Apps", "Conf"), self.new_pin[:-3] + "conf",
                    stable.BASE + "b" * 40 + "/Stable/Icons/another.png",
                    self.new_pin.replace("raw.githubusercontent.com", "raw.githubusercontent.com@other.com")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                stable.check_pin(bad, "example")

    def test_corrupt_png_and_metadata_and_resize(self):
        for invalid in (b"not PNG", png()[:-12], png(12, meta=chunk(b"eXIf", b"sensitive")),
                        png(12, meta=chunk(b"acTL", b"animated")), png(12, side=64)):
            with self.subTest(invalid=invalid[:20]), self.assertRaises(ValueError):
                self.new = invalid
                self.run_release(apply=True)
        self.assertEqual(self.index.read_bytes(), self.original_index)
        self.assertEqual(self.icon.read_bytes(), self.old)
        self.run_release(apply=True, allow_resize=True)
        self.assertEqual(self.icon.read_bytes(), png(12, side=64))

    def test_existing_mismatch_and_symlink(self):
        self.icon.write_bytes(png(23))
        with self.assertRaisesRegex(ValueError, "must agree"):
            self.run_release(apply=True)
        self.assertEqual(self.index.read_bytes(), self.original_index)
        self.icon.unlink()
        self.icon.symlink_to(self.index)
        with self.assertRaisesRegex(ValueError, "not a regular"):
            self.run_release(apply=True)
        self.assertEqual(self.index.read_bytes(), self.original_index)

    def test_restore_on_second_replace_failure(self):
        original_replace = stable.os.replace

        def failure(source, destination):
            if destination == self.index:
                raise OSError("injected manifest replace issue")
            return original_replace(source, destination)

        with patch.object(stable.os, "replace", side_effect=failure):
            with self.assertRaisesRegex(OSError, "injected"):
                self.run_release(apply=True)
        self.assertEqual(self.icon.read_bytes(), self.old)
        self.assertEqual(self.index.read_bytes(), self.original_index)
        self.assertEqual(len(list(self.root.rglob(".stable-release-*"))), 0)

    def test_rollback_historical_git_manifest(self):
        def git(*args):
            return subprocess.check_output(["git", "-C", str(self.root), *args],
                                           stderr=subprocess.DEVNULL).decode().strip()
        git("init", "-q")
        git("config", "user.email", "fixture@example.com")
        git("config", "user.name", "Fixture")
        git("add", "Stable")
        git("commit", "-qm", "old Stable version")
        commit = git("rev-parse", "HEAD")
        self.run_release(apply=True)
        git("add", "Stable")
        git("commit", "-qm", "new Stable version")
        self.run_release(mode="rollback", commit=commit)
        self.assertEqual(self.icon.read_bytes(), self.new)
        self.run_release(apply=True, mode="rollback", commit=commit)
        self.assertEqual(self.icon.read_bytes(), self.old)
        self.assertEqual(self.index.read_bytes(), self.original_index)


if __name__ == "__main__":
    unittest.main()
