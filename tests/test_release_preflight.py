from io import BytesIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from release_preflight import asset_paths, verify_asset_stage
from check_release_links import LinkRejected


def make_png(size=(288, 288), color="#366489"):
    out = BytesIO()
    Image.new("RGBA", size, color).save(out, format="PNG")
    return out.getvalue()


class ReleasePreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        (self.root / "Flags.json").write_text("{}")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root).decode().strip()

    def add_file(self, path, data):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "asset candidate")
        return self.git("rev-parse", "HEAD")

    def test_asset_stage_is_offline_until_explicitly_verified(self):
        path = "IconSet/Qure-Color-Area-Extended/Regional/new-测试.png"
        data = make_png()
        self.add_file(path, data)
        ref = self.commit()
        network = Mock(return_value=data)
        self.assertEqual(verify_asset_stage(self.base, ref, root=self.root, download=network), 1)
        network.assert_not_called()
        self.assertEqual(verify_asset_stage(self.base, ref, True, root=self.root, download=network), 1)
        network.assert_called_once()
        self.assertIn(f"/{ref}/", network.call_args.args[0])
        self.assertIn("%E6%B5%8B%E8%AF%95.png", network.call_args.args[0])

    def test_rejects_catalog_changes_in_asset_only_stage(self):
        self.add_file("IconSet/new.png", make_png())
        self.add_file("Flags.json", b'{"new":1}')
        ref = self.commit()
        with self.assertRaisesRegex(ValueError, "Asset stage may only add"):
            verify_asset_stage(self.base, ref, root=self.root)

    def test_blocks_unpublished_asset_or_different_bytes(self):
        self.add_file("IconSet/new.png", make_png())
        ref = self.commit()
        for fail, expected in [
            (Mock(side_effect=LinkRejected("HTTP 404")), "HTTP 404"),
            (Mock(return_value=make_png(color="#224466")), "remote bytes do not match"),
        ]:
            with self.subTest(expected=expected):
                with self.assertRaisesRegex(ValueError, expected):
                    verify_asset_stage(self.base, ref, True, root=self.root, download=fail)

    def test_regional_asset_requires_288(self):
        self.add_file("IconSet/Qure-Color-Area-Extended/new.png", make_png((128, 128)))
        ref = self.commit()
        with self.assertRaisesRegex(ValueError, "288×288"):
            verify_asset_stage(self.base, ref, root=self.root)

    def test_rejects_bad_base_or_modify_delete_status(self):
        self.add_file("IconSet/new.png", make_png())
        ref = self.commit()
        with self.assertRaisesRegex(ValueError, "only parent"):
            verify_asset_stage("1" * 40, ref, root=self.root)
        for code in (b"M", b"D"):
            with self.assertRaisesRegex(ValueError, "may only add"):
                asset_paths(code + b"\0IconSet/icon.png\0")

    def test_asset_stage_rejects_symlinks(self):
        target = self.root / "IconSet" / "new.png"
        target.parent.mkdir()
        target.symlink_to("../Flags.json")
        ref = self.commit()
        with self.assertRaisesRegex(ValueError, "not a regular"):
            verify_asset_stage(self.base, ref, root=self.root)


if __name__ == "__main__":
    unittest.main()
