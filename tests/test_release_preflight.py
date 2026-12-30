from io import BytesIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from release_preflight import (asset_paths, verify_asset_stage,
                               approved_bilibili_blue_replacement,
                               approved_download_d_replacement,
                               approved_download_scale_replacement,
                               verify_existing_png_protection)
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

    def test_bilibili_approval_is_exact_one_time_receipt(self):
        base = "f3ba8953631556f7c06fe97b59394289cb61223a"
        old = b"6ff79bc67e65f071917d1a20200db270010dae9f"
        new = b"d4dc2d451bffd20a79b81f2c0d1981abaf1260f6"
        expected = b":100644 100644 " + old + b" " + new + b" M\0Stable/Icons/bilibili.png\0"
        self.assertTrue(approved_bilibili_blue_replacement(base, expected))
        self.assertFalse(approved_bilibili_blue_replacement("1"*40, expected))
        for raw in (
            b"", expected.replace(old, b"1"*40), expected.replace(new, b"2"*40),
            expected.replace(b"bilibili.png", b"openai.png"),
            expected.replace(b" M\0", b" D\0"), expected.replace(b" M\0", b" T\0"),
            expected.replace(b" M\0", b" R100\0"), expected.replace(b"100644 100644", b"100644 100755"),
            expected + b":000000 100644 " + b"0"*40 + b" " + new + b" A\0IconSet/other.png\0",
            expected + expected.replace(b"bilibili.png", b"other.png"),
        ):
            with self.subTest(raw=raw):
                self.assertFalse(approved_bilibili_blue_replacement(base, raw))

    def test_download_d_approval_binds_source_and_stable_to_one_base(self):
        base = "cdb67c3233a432ba6365b795762c796de9f27673"
        old = b"d1634f1c59fb252b0356bd6503ecd09c999b40c5"
        new = b"105bb87b7f7a7aa33f0ea9a249cfe6bd53e8b91e"
        added = (b":000000 100644 " + b"0"*40 + b" " + new +
                 b" A\0IconSet/Qure-Color-Apps/Categories/Download-D.png\0")
        modified = b":100644 100644 " + old + b" " + new + b" M\0Stable/Icons/download.png\0"
        expected = added + modified
        self.assertTrue(approved_download_d_replacement(base, expected))
        self.assertFalse(approved_download_d_replacement("1"*40, expected))
        self.assertFalse(approved_download_d_replacement("f3ba8953631556f7c06fe97b59394289cb61223a", expected))
        self.assertFalse(approved_bilibili_blue_replacement(base, expected))
        for raw in (
            b"", added, modified, modified + added,
            expected.replace(old, b"1"*40),
            expected.replace(new, b"2"*40, 1),
            added + modified.replace(new, b"3"*40),
            expected.replace(b"Download-D.png", b"Download-other.png"),
            expected.replace(b"Stable/Icons/download.png", b"Stable/Icons/bilibili.png"),
            expected.replace(b" A\0", b" M\0"), expected.replace(b" M\0", b" D\0"),
            expected.replace(b" M\0", b" T\0"), expected.replace(b" M\0", b" R100\0"),
            expected.replace(b"000000 100644", b"000000 100755"),
            expected.replace(b"100644 100644", b"100644 100755"),
            expected + added.replace(b"Download-D.png", b"extra.png"),
            expected + modified.replace(b"download.png", b"other.png"),
        ):
            with self.subTest(raw=raw):
                self.assertFalse(approved_download_d_replacement(base, raw))

    def test_download_scale_approval_is_exact(self):
        base = "7fdc09da841f7c3ce778bb19540114d25e5da7f3"
        old = b"105bb87b7f7a7aa33f0ea9a249cfe6bd53e8b91e"
        new = b"95af9db7b5ca4f7105b072b7ef8dcd3ed066f32f"
        added = (b":000000 100644 " + b"0"*40 + b" " + new +
                 b" A\0IconSet/Qure-Color-Apps/Categories/Download-D-Large.png\0")
        modified = b":100644 100644 " + old + b" " + new + b" M\0Stable/Icons/download.png\0"
        expected = added + modified
        self.assertTrue(approved_download_scale_replacement(base, expected))
        self.assertFalse(approved_download_scale_replacement("1"*40, expected))
        self.assertFalse(approved_download_d_replacement(base, expected))
        for raw in (b"", added, modified, modified + added,
                    expected.replace(old,b"1"*40), expected.replace(new,b"2"*40,1),
                    expected.replace(b"Download-D-Large.png",b"other.png"),
                    expected.replace(b"Stable/Icons/download.png",b"Stable/Icons/bilibili.png"),
                    expected.replace(b" M\0",b" D\0"), expected + added,
                    expected.replace(b"100644 100644",b"100644 100755")):
            self.assertFalse(approved_download_scale_replacement(base, raw))

    def test_existing_png_protection_still_allows_new_assets(self):
        self.add_file("IconSet/new.png", make_png())
        self.commit()
        verify_existing_png_protection(self.base, root=self.root)

    def test_existing_png_protection_still_rejects_unapproved_modify(self):
        self.add_file("Stable/Icons/bilibili.png", make_png())
        base = self.commit()
        self.add_file("Stable/Icons/bilibili.png", make_png(color="#123456"))
        self.commit()
        with self.assertRaisesRegex(ValueError, "Existing PNG changed"):
            verify_existing_png_protection(base, root=self.root)

    def test_existing_png_protection_still_rejects_unapproved_delete(self):
        self.add_file("Stable/Icons/bilibili.png", make_png())
        base = self.commit()
        (self.root / "Stable/Icons/bilibili.png").unlink()
        self.commit()
        with self.assertRaisesRegex(ValueError, "Existing PNG changed"):
            verify_existing_png_protection(base, root=self.root)

    def test_existing_png_protection_still_rejects_unapproved_type_change(self):
        self.add_file("Stable/Icons/bilibili.png", make_png())
        base = self.commit()
        p = self.root / "Stable/Icons/bilibili.png"
        p.unlink()
        p.symlink_to("../../Flags.json")
        self.commit()
        with self.assertRaisesRegex(ValueError, "Existing PNG changed"):
            verify_existing_png_protection(base, root=self.root)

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
