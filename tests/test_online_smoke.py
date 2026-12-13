import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_online_smoke import INDEX_PATHS, REPO, blob_sha, get_verified, run


class OnlineSmokeTests(unittest.TestCase):
    def test_stale_bytes_are_retried(self):
        getter = Mock(side_effect=[b"previous", b"target"])
        sleep = Mock()
        self.assertEqual(get_verified("url", b"target", download=getter, sleep=sleep), b"target")
        sleep.assert_called_once_with(4)

    def test_404_retries_but_redirect_does_not(self):
        for status, count in [(404, 5), (302, 1)]:
            with self.subTest(status=status):
                getter = Mock(side_effect=HTTPError("url", status, "status", {}, None))
                with self.assertRaisesRegex(ValueError, str(status)):
                    get_verified("url", download=getter, sleep=Mock())
                self.assertEqual(getter.call_count, count)

    def test_online_checks_include_stable_alias_and_pin_only_if_changed(self):
        root = Path(__file__).resolve().parents[1]
        path = "Stable/Index.json"
        previous = json.loads((root / path).read_bytes())
        new_row = previous["icons"].pop()
        base_ref = "1" * 40
        calls = Mock(side_effect=lambda url, expected=None, cap=None:
                     json.dumps(previous).encode() if expected is None else expected)
        results = run(base_ref, root=root, get=calls)
        self.assertEqual({url for url, failure in results},
                         {REPO + "main/" + name for name in INDEX_PATHS}
                         | {new_row["url"], new_row["pinned_url"]})
        self.assertTrue(all(failure is None for _, failure in results))

    def test_replacement_checks_previous_immutable_bytes(self):
        root = Path(__file__).resolve().parents[1]
        previous = json.loads((root / "Stable/Index.json").read_bytes())
        row = previous["icons"][0]
        old_png = (root / row["path"]).read_bytes() + b"old test bytes"
        old_pin = REPO + "e" * 40 + "/Stable/Icons/older.png"
        row.update(pinned_url=old_pin, sha=blob_sha(old_png))

        def mock_get(url, expected=None, cap=None):
            if expected is not None:
                return expected
            if url == old_pin:
                return old_png
            return json.dumps(previous).encode()

        results = dict(run("a" * 40, root=root, get=mock_get))
        self.assertIn(old_pin, results)
        self.assertIsNone(results[old_pin])
        old_png = b"wrong bytes after indexing old file"
        results = dict(run("a" * 40, root=root, get=mock_get))
        self.assertIn("previous fixed image", results[old_pin])


if __name__ == "__main__":
    unittest.main()
