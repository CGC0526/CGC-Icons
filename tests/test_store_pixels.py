import unittest
from io import BytesIO
from http.client import IncompleteRead
from PIL import Image
from scripts.store_pixels import inspect, measure, thumbnail


def sample(value=0, size=100, level=6):
    buf = BytesIO()
    Image.new("RGB", (size, size), (value,) * 3).save(buf, "PNG", compress_level=level)
    return buf.getvalue()


class PixelTests(unittest.TestCase):
    def test_levels(self):
        for other, expected in [
            (sample(), "same-bytes"),
            (sample(level=0), "same-pixels"),
            (sample(1), "minor"),
            (sample(3), "review"),
        ]:
            self.assertEqual(measure(sample(), other)["result"], expected)
        with self.assertRaises(ValueError):
            measure(sample(), sample(size=99))

    def test_host(self):
        url = "https://is1-ssl.mzstatic.com/image/thumb/a/512.jpg"
        self.assertTrue(thumbnail(url).endswith("/a/100x100bb.jpg"))
        for bad in [url + "?x", url.replace(".com", ".com.example"), url[1:]]:
            with self.assertRaises(ValueError):
                thumbnail(bad)

    def test_dedup_and_failure(self):
        calls = []

        def download(url):
            calls.append(url)
            raise IncompleteRead(b"")

        rows = [dict(status="artwork-path", previous="a", current="b") for _ in range(2)]
        rows.append(dict(status="same"))
        inspect(rows, download)
        self.assertEqual(calls, ["a"])
        self.assertEqual(rows[1]["visual"]["result"], "unverified")
        self.assertNotIn("visual", rows[2])
