import csv
import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_rights_register import public_source, provenance, render


class SourceRegisterTests(unittest.TestCase):
    def test_public_table_has_source_and_credit_but_no_status_field(self):
        result = list(csv.DictReader(io.StringIO(render([
            ("图标 A", "IconSet/A.png", "发行方素材", "https://example.org/a.png", "v1.2", "圆角适配", "原作者")
        ]))))
        self.assertEqual(result, [{
            "图标名称": "图标 A", "文件路径": "IconSet/A.png", "来源类型": "发行方素材",
            "出处": "https://example.org/a.png", "对应版本": "v1.2",
            "处理说明": "圆角适配", "署名": "原作者",
        }])

    def test_no_private_screenshot_reference_in_public_table(self):
        self.assertEqual(public_source("用户截图 /not/a/public/ref"), ("用户提供的参考图或截图", ""))

    def test_public_source_removes_query_and_fragment_but_keeps_url(self):
        self.assertEqual(public_source("https://example.org/a.png?secret=hidden#proof"),
                         ("https://example.org/a.png", ""))


    def test_comparison_page_does_not_override_asset_provenance(self):
        x=provenance({"source":"https://example.org/logo.svg", "source_page":"https://apps.apple.com/app/id1"})
        self.assertEqual(x["source_type"], "公开图源")
        self.assertEqual(x["version"], "")
        testflight=provenance({"source":"https://testflight.apple.com/join/AbCd", "source_version":"build 123"})
        self.assertEqual((testflight["source_type"],testflight["version"]),("TestFlight","build 123"))

    def test_app_store_and_pinned_references(self):
        x=provenance({"source":"https://apps.apple.com/us/app/id123", "source_version":"美区正式版 · 2026-12-14"})
        self.assertEqual(x["source_type"],"App Store")
        y=provenance({"source":"https://github.com/Koolson/Qure/blob/0123456789012345678901234567890123456789/a.png"})
        self.assertEqual((y["source_type"],y["version"]),("第三方图标库","固定提交 012345678901"))
