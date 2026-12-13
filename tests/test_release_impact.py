import sys
import io
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import release_impact as ri


def snapshot(app="old", stable="old", links=None):
    return ({"app-nacy-policy": "nacy"} if links is None else links,
            {"app-nacy-policy": app, "app-nacy-unrelated": "unrelated"},
            {"nacy": (stable, "blob-" + stable, "keep-this-url")})


class TestReleaseImpact(TestCase):
    def test_canonical_pair(self):
        old = snapshot()
        for app, stable, outcome in (
            ("new", "old", "catalog-only"), ("old", "new", "stable-only"),
            ("new", "new", "both"), ("a", "b", "both-different-pins"),
        ):
            with self.subTest(scope=outcome):
                rows = ri.impact(old, snapshot(app, stable))
                self.assertEqual(list(rows), ["app-nacy-policy"])
                self.assertEqual(rows["app-nacy-policy"]["scope"], outcome)

    def test_unpaired_cannot_publish_both(self):
        old = snapshot(links={})
        new = snapshot("new", "new", links={})
        with mock.patch.object(ri, "read", side_effect=[old, new]):
            with self.assertRaisesRegex(ValueError, "actual catalog-only"):
                ri.report(Path("."), "old", "new", "app-nacy-policy", "both")

    def test_mapping_change_is_not_an_image_update(self):
        self.assertEqual(ri.impact(snapshot(links={}), snapshot())["app-nacy-policy"]["scope"],
                         "mapping-changed")

    def test_summary_calls_out_unmapped_stable_change(self):
        with mock.patch.object(ri, "read", side_effect=[snapshot(links={}), snapshot(stable="new", links={})]):
            with redirect_stdout(io.StringIO()) as report:
                ri.report(Path("."), "old", "new")
        self.assertIn("nacy: stable-only (no gallery mapping)", report.getvalue())

    def test_different_pins_cannot_pass_both(self):
        with mock.patch.object(ri, "read", side_effect=[snapshot(), snapshot("a", "b")]):
            with self.assertRaisesRegex(ValueError, "actual both-different-pins"):
                ri.report(Path("."), "old", "new", "app-nacy-policy", "both")
