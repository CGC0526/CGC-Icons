"""Compare same-resolution store thumbnails only. No writes to the icon library."""

from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from hashlib import sha256
from io import BytesIO
from http.client import HTTPException
import re
import ssl
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
from PIL import Image, ImageChops

RETRY_HTTP = {408, 429, 500, 502, 503, 504}
RETRY_DELAYS = (1, 2)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def thumbnail(url):
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not re.fullmatch(r"is[0-9]+-ssl\.mzstatic\.com", parsed.netloc)
        or not parsed.path.startswith("/image/thumb/")
        or parsed.query
        or parsed.fragment
        or ".." in parsed.path.split("/")
    ):
        raise ValueError("unexpected artwork host or path")
    return url.rsplit("/", 1)[0] + "/100x100bb.jpg"


def fetch(url, *, opener=None, sleep=time.sleep):
    url = thumbnail(url)
    opener = opener or build_opener(NoRedirect())
    for attempt in range(len(RETRY_DELAYS) + 1):
        final = attempt == len(RETRY_DELAYS)
        try:
            with opener.open(url, timeout=8) as resp:
                raw = resp.read(512001)
            if len(raw) > 512000:
                raise ValueError("oversized thumbnail")
            return raw
        except HTTPError as exc:
            exc.close()
            if final or exc.code not in RETRY_HTTP:
                raise
        except URLError as exc:
            if final or isinstance(exc.reason, ssl.SSLError):
                raise
        except (TimeoutError, ConnectionError, HTTPException):
            if final:
                raise
        sleep(RETRY_DELAYS[attempt])


def rgb(raw):
    with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as im:
        if im.size != (100, 100):
            raise ValueError("wrong thumbnail size")
        return im.convert("RGB")


def measure(before, after):
    a, b = rgb(before), rgb(after)
    diff = ImageChops.difference(a, b)
    r, g, b = diff.split()
    changed = (
        sum(ImageChops.lighter(r, ImageChops.lighter(g, b)).histogram()[25:]) / 10000
    )
    error = sum((i % 256) * v for i, v in enumerate(diff.histogram())) / 30000
    if before == after:
        status = "same-bytes"
    elif not diff.getbbox():
        status = "same-pixels"
    elif error < 2 and changed < 0.01:
        status = "minor"
    else:
        status = "review"
    return dict(
        result=status,
        meanError=round(error, 4),
        changed=changed,
        beforeHash=sha256(before).hexdigest(),
        afterHash=sha256(after).hexdigest(),
    )


def inspect(rows, download=fetch):
    pairs = list(
        dict.fromkeys(
            (r["previous"], r["current"]) for r in rows if r["status"] == "artwork-path"
        )
    )

    def check(pair):
        try:
            return measure(download(pair[0]), download(pair[1]))
        except (HTTPException, OSError, ValueError, Image.DecompressionBombError) as e:
            return dict(result="unverified", reason=type(e).__name__)

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = dict(zip(pairs, pool.map(check, pairs)))
    for r in rows:
        if r["status"] == "artwork-path":
            r["visual"] = results[r["previous"], r["current"]]
    print("Distinct pairs:", Counter(x["result"] for x in results.values()))
