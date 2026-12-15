"""Join client views, identity records and historical blobs without rewriting art."""

import hashlib
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "https://raw.githubusercontent.com/CGC0526/CGC-Icons/"
LOCK = ROOT / "scripts/cgc/protected.json"


def read(path):
    file = ROOT / path
    if not file.exists() and path == "docs/regional-gallery.json":
        return json.loads(
            subprocess.check_output(["git", "show", "HEAD:" + path], cwd=ROOT)
        )
    return json.loads(file.read_text(encoding="utf8"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source(url):
    rev, sep, path = url.removeprefix(PREFIX).partition("/")
    path = unquote(path)
    if (
        not url.startswith(PREFIX)
        or not re.fullmatch("[0-9a-f]{40}", rev)
        or not sep
        or not path.startswith("IconSet/")
        or not path.endswith(".png")
        or set(path.split("/")) & {"", ".", ".."}
        or any(ord(c) < 32 for c in path)
    ):
        raise ValueError(f"Invalid pin {url}")
    return f"{rev}:{path}"


def registry():
    data = read("docs/catalog.json")
    geo = read("docs/regional-gallery.json")
    urls = [
        PREFIX + data["prefixes"][x[0]] + "/" + x[1] if isinstance(x, list) else x
        for x in data["urls"]
    ]
    records = {}
    for key, filename in [("apps", "Apps"), ("flags", "Flags"), ("vpn", "VPN")]:
        rows = data["collections"][key]
        for pos, (row, icon) in enumerate(
            zip(rows, read(filename + ".json")["icons"], strict=True)
        ):
            name, ix, app, category, style, area, aliases, uid = row
            if (name, urls[ix]) != (icon["name"], icon["url"]):
                raise ValueError(f"Projection mismatch {key}/{uid}")
            if key == "vpn":
                rec = records[uid]
                if rec["url"] != urls[ix] or key in rec["views"]:
                    raise ValueError(f"VPN mismatch {uid}")
                rec["views"][key] = pos
                continue
            if not uid or uid in records:
                raise ValueError(f"Invalid identity {uid}")
            extra = {}
            if key == "flags":
                item = geo["byId"][uid]
                if geo["byName"][name] != uid:
                    raise ValueError(uid)
                extra = {**item, **geo["regions"][item["regionKey"]]}
            records[uid] = dict(
                name=name,
                url=urls[ix],
                app=app,
                category=category,
                style=style,
                area=area,
                aliases=aliases,
                geography=extra,
                views={key: pos},
                stable=data["stable_links"].get(uid),
            )
    for row in read("Stable/Index.json")["icons"]:
        uid = "stable/" + row["id"]
        if uid in records:
            raise ValueError(uid)
        records[uid] = dict(
            name=row["name"],
            url=row["pinned_url"],
            path=row["path"],
            follow=row["url"],
            views={"stable": len(records)},
        )
    return records


def protect(records, baseline):
    for uid, fingerprint in baseline.items():
        if uid not in records or identity(records[uid]) != fingerprint:
            raise ValueError(
                f"Protected artwork changed or removed: {uid}. Obtain owner approval."
            )


def identity(row):
    return digest(
        json.dumps([row["url"], row.get("follow"), sorted(row["views"])]).encode()
    )


def blobs(records):
    # One process for all pins, including paths shared by multiple revisions.
    with subprocess.Popen(
        ["git", "cat-file", "--batch"],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as git:
        try:
            for uid, row in records.items():
                ref = source(row["url"])
                git.stdin.write((ref + "\n").encode())
                git.stdin.flush()
                fields = git.stdout.readline().split()
                if len(fields) != 3 or fields[1] != b"blob":
                    raise ValueError(f"Fetch all asset branches before building: {ref}")
                raw = git.stdout.read(int(fields[2]))
                if git.stdout.read(1) != b"\n":
                    raise ValueError(ref)
                if "path" in row and (ROOT / row["path"]).read_bytes() != raw:
                    raise ValueError(f"Stable drift {uid}")
                yield uid, raw
        finally:
            git.stdin.close()
