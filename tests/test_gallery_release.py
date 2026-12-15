"""Run the exact browser loader against deterministic, mixed-release fixtures."""
from pathlib import Path
import shutil
import subprocess
import unittest


class GalleryReleaseTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node is required for gallery loader checks")
    def test_remote_candidate_is_never_combined_with_fallback_or_failed_cache(self):
        root = Path(__file__).resolve().parents[1]
        subprocess.run(["node", root / "tests/gallery_release_check.cjs"], cwd=root, check=True)
