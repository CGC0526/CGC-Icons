"""Guard the active Qure rectangle geometry independently of the PNG canvas."""
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote
import json
import subprocess
import unittest

import numpy as np
from PIL import Image
from scripts.measure_qure_flag_style import PROFILE_PATH, measure, read_repository

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "https://raw.githubusercontent.com/CGC0526/CGC-Icons/"


def load_rgba(row):
    path = unquote(row["url"].removeprefix(PREFIX).split("/", 1)[1])
    f = ROOT / path
    if not f.is_file():  # The CI checkout excludes some PNG directories.
        f = BytesIO(subprocess.check_output(["git", "show", "HEAD:" + path], cwd=ROOT))
    return Image.open(f).convert("RGBA")


def bounds(a):
    y, x = np.nonzero(a >= 128)
    return int(x.min()), int(y.min()), int(x.max() + 1), int(y.max() + 1)


class RegionalFlagCorners(unittest.TestCase):
    def test_expanded_rectangles_match_qure_corner_profile(self):
        rows = json.loads((ROOT / "Flags.json").read_text())["icons"]
        profile, alpha = measure(ROOT)
        self.assertEqual(profile, json.loads(read_repository(PROFILE_PATH, ROOT)))
        self.assertTrue(all(sample["chromatic_bands"] for sample in profile["samples"]))
        ref = alpha >= 128
        for row in rows:
            if row.get("style") != "qure-style-flag" or row["name"] == "Nepal.png":
                continue
            alpha = np.asarray(load_rgba(row).getchannel("A"))
            with self.subTest(icon=row["name"]):
                self.assertEqual(bounds(alpha), (3, 43, 285, 245))
                cut = alpha[43:245, 3:285] >= 128
                for y in (slice(42), slice(-42, None)):
                    for x in (slice(42), slice(-42, None)):
                        # All active rectangular extensions use the same normalized mask.
                        self.assertEqual(int(np.count_nonzero(cut[y, x] != ref[y, x])), 0)
