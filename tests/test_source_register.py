import csv
import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_rights_register import public_source, render


class SourceRegisterTests(unittest.TestCase):
    def test_public_table_has_source_and_credit_but_no_status_field(self):
        result = list(csv.DictReader(io.StringIO(render([
            ("图标 A", "IconSet/A.png", "https://example.org/a.png", "原作者")
        ]))))
        self.assertEqual(result, [{
            "图标名称": "图标 A", "文件路径": "IconSet/A.png",
            "出处或来源": "https://example.org/a.png", "署名与来源说明": "原作者",
        }])

    def test_no_private_screenshot_reference_in_public_table(self):
        self.assertEqual(public_source("用户截图 /not/a/public/ref"), ("用户提供的参考图或截图", ""))

    def test_public_source_removes_query_and_fragment_but_keeps_url(self):
        self.assertEqual(public_source("https://example.org/a.png?secret=hidden#proof"),
                         ("https://example.org/a.png", ""))
