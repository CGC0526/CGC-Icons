import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from classify_ci_scope import classify, scope


def record(path, old=b"100644", new=b"100644", status=b"M"):
    return b":" + old + b" " + new + b" abcdef1 abcdef2 " + status + b"\0" + path + b"\0"


class ScopeTest(TestCase):
    def test_notes_only(self):
        self.assertEqual(classify(record(b"CHANGELOG.md") + record(b"docs/HISTORY.md",
                                         old=b"000000", status=b"A")), "notes")

    def test_critical_and_unknown_paths(self):
        for path in (b"README.md", b"MAINTENANCE.md", b"LICENSE", b"docs/rights/README.md",
                     b"docs/catalog.json", b"docs/index.html", b"Apps.json", b"Stable/Index.json",
                     b"IconSet/Qure-Color-Apps/DESIGN-STANDARD.md", b"IconSet/photo.png",
                     b"scripts/classify_ci_scope.py", b"tests/test_scope.py",
                     b".github/workflows/validate-icons.yml", b"unknown.md"):
            self.assertEqual(classify(record(b"CHANGELOG.md") + record(path)), "full", path)

    def test_invalid_and_nonregular_changes(self):
        for raw in (b"", b"bad\0", record(b"CHANGELOG.md")[:-1], record(b"CHANGELOG.md", new=b"120000"),
                    record(b"CHANGELOG.md", status=b"D", new=b"000000"),
                    record(b"CHANGELOG.md", status=b"T"), record(b"CHANGELOG.md", new=b"100755")):
            self.assertEqual(classify(raw), "full")

    @patch("classify_ci_scope.subprocess.run")
    @patch("classify_ci_scope.subprocess.check_output")
    def test_event_and_failed_git(self, diff, ancestor):
        diff.return_value = record(b"CHANGELOG.md")
        self.assertEqual(scope("pull_request", "a"*40), "notes")
        self.assertEqual(scope("push", "a"*40), "notes")
        for event, base in (("schedule", "a"*40), ("workflow_dispatch", "a"*40),
                            ("push", "0"*40), ("push", "bad")):
            self.assertEqual(scope(event, base), "full")
        diff.side_effect = OSError("unavailable")
        self.assertEqual(scope("pull_request", "a"*40), "full")
