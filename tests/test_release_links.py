import io
from pathlib import Path
import struct
import sys
import unittest
from urllib.error import HTTPError
from unittest.mock import Mock
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_release_links import (APP, Candidate, LinkRejected, LinkUnverified,
                                 NoRedirect, changed_candidates, fetch_png,
                                 pinned_image_path, static_png_info, verify_candidate)

ROOT = "https://raw.githubusercontent.com/CGC0526/CGC-Icons/"
PIN = ROOT + "a" * 40 + "/IconSet/Example.png"
OTHER = ROOT + "b" * 40 + "/IconSet/Example.png"


def png(width=1, height=1, channel=32, animated=False):
    def chunk(name, payload):
        return struct.pack(">I", len(payload)) + name + payload + struct.pack(">I", zlib.crc32(name + payload))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 6, 0, 0, 0))
            + (chunk(b"acTL", struct.pack(">II", 1, 0)) if animated else b"")
            + chunk(b"IDAT", zlib.compress((b"\0" + bytes([channel]) * (width * 4)) * height))
            + chunk(b"IEND", b""))


class Response(io.BytesIO):
    status = 200


class TestReleaseLinks(unittest.TestCase):
    def test_only_exact_pinned_first_party_urls(self):
        self.assertEqual(pinned_image_path(PIN), "IconSet/Example.png")
        for value in (PIN + "?", PIN + "#", PIN.replace("https:", "http:"),
                      PIN.replace("/CGC0526/", "/somebody/"), PIN.replace("raw.github", "evilraw.github"),
                      PIN.replace("raw.github", "user@raw.github"),
                      PIN.replace(".com/", ".com:443/"), PIN.replace("a" * 40, "main"),
                      PIN.replace("IconSet/", "IconSet/%2e%2e/"), PIN.replace("IconSet/", "IconSet/a%2Fb/")):
            with self.subTest(value=value), self.assertRaises(LinkRejected):
                pinned_image_path(value)

    def test_static_verified_content_and_dimensions(self):
        item = Candidate("例", PIN, "IconSet/Example.png", (1, 1))
        verify_candidate(item, lambda p: png(), lambda u: png())
        for remote in (lambda u: png(channel=45), lambda u: png(width=2), lambda u: b"an html page"):
            with self.assertRaises(LinkRejected):
                verify_candidate(item, lambda p: png(), remote)
        with self.assertRaisesRegex(LinkRejected, "animated PNG"):
            static_png_info(png(animated=True))

    def test_candidate_selection_does_not_download_unchanged(self):
        sources = {
            "old": {"icons": [{"name": "Name old", "icon_id": "x", "url": PIN},
                              {"name": "Name changed", "url": PIN}]},
            "new": {"icons": [{"name": "Name renamed", "icon_id": "x", "url": PIN},
                              {"name": "Name changed", "url": OTHER},
                              {"name": "Name new", "url": PIN}]},
        }
        def read(ref, path):
            return sources[ref] if path == APP else {"icons": []}
        found = list(changed_candidates(read, "old", "new"))
        self.assertEqual([x.label for x in found], ["应用 Name changed", "应用 Name new"])

    def test_404_rejected_without_retry(self):
        opener = Mock()
        opener.open.side_effect = HTTPError(PIN, 404, "missing", {}, None)
        sleeper = Mock()
        with self.assertRaisesRegex(LinkRejected, "404"):
            fetch_png(PIN, opener, sleeper)
        self.assertEqual(opener.open.call_count, 1)
        sleeper.assert_not_called()

    def test_retry_transient_then_success_or_unverified(self):
        opener = Mock()
        sleeper = Mock()
        opener.open.side_effect = [TimeoutError(), HTTPError(PIN, 503, "temporary", {}, None), Response(png())]
        self.assertEqual(fetch_png(PIN, opener, sleeper), png())
        self.assertEqual(opener.open.call_count, 3)
        self.assertEqual([c.args[0] for c in sleeper.call_args_list], [1, 2])
        opener.open.side_effect = TimeoutError
        with self.assertRaisesRegex(LinkUnverified, "3 attempts"):
            fetch_png(PIN, opener, sleeper)

    def test_reject_all_redirects(self):
        with self.assertRaisesRegex(LinkRejected, "not followed"):
            NoRedirect().redirect_request(None, None, 302, None, None, OTHER)


if __name__ == "__main__":
    unittest.main()
