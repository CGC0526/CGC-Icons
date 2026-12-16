#!/usr/bin/env python3
"""Build the public artwork source tables from versioned repository metadata."""
import argparse
import csv
import io
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/rights"
FLAG_DIR = "IconSet/Qure-Color-Area-Extended"
APP_DIR = "IconSet/Qure-Color-Apps"
COMPAT = "IconSet/Original-Compatibility"
FIELDS = ("图标名称", "文件路径", "来源类型", "出处", "对应版本", "处理说明", "署名")
SPRING_BLOB = "f78235737c63cb0f10b5ee02bec5aa2593b0b887"
SPRING_BASE = "https://github.com/shindgew/WHATSINStash/blob/20b815965050fa5f3c1f0ebabe92965915391fd6/icon/applespringloaded.png"
SPRING_ARTIFACT = "https://github.com/CGC0526/CGC-Icons/commit/3f0360adc95eb522ee180b05c6adaef6282a8023"


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def inventory():
    if (ROOT / ".git").exists():
        cmd = ["git", "ls-files", "-s", "-z", "--", "IconSet", "Stable", "Orz3-Clarity-Preview.jpg"]
        rows = [row.split("\t", 1) for row in subprocess.check_output(cmd, cwd=ROOT).decode().split("\0") if row]
        paths = {p: meta.split()[1] for meta,p in rows}
    else:
        candidates = [p for folder in ("IconSet", "Stable") for p in (ROOT / folder).rglob("*") if p.is_file()]
        if (ROOT / "Orz3-Clarity-Preview.jpg").is_file():
            candidates.append(ROOT / "Orz3-Clarity-Preview.jpg")
        paths = {p.relative_to(ROOT).as_posix(): None for p in candidates}
    return {p: sha for p,sha in paths.items() if PurePosixPath(p).suffix.lower()
            in {".png", ".svg", ".webp", ".ico", ".jpg", ".jpeg", ".gif", ".icns", ".avif"}}


def file_blob(path):
    data=(ROOT / path).read_bytes()
    return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()


def image_path(url):
    loc = urlsplit(url)
    parts = unquote(loc.path).lstrip("/").split("/", 3)
    if loc.hostname != "raw.githubusercontent.com" or parts[:2] != ["CGC0526", "CGC-Icons"] or len(parts) != 4:
        return ""
    return parts[3]


def public_source(source, method=""):
    if not isinstance(source, str) or not source.strip():
        return "暂无独立来源记录", ""
    normalized = source.strip()
    if normalized == "镜界图标":
        return normalized, "第三方图集"
    if normalized in {"暂无独立来源记录", "出处清单中的文字线索"}:
        return normalized, ""
    loc = urlsplit(normalized)
    if loc.scheme == "https" and loc.hostname and not loc.username and not loc.password:
        url = loc._replace(query="", fragment="").geturl()
        upstream = url.lower()
        if any(p in upstream for p in ("/koolson/qure", "/orz-3/mini", "/whatsinstash")):
            return url, "第三方图集"
        return url, ""
    if "截图" in normalized:
        return "用户提供的参考图或截图", ""
    if normalized.lower().startswith("independent") or method == "original-vector" or "自绘" in normalized or normalized.startswith("本库独立制作"):
        return "本库独立制作或重绘", ""
    # Do not leak raw notes or invent a link when the archive only has a nonpublic textual clue.
    return "出处清单中的文字线索", ""


def provenance(row, source=None, treatment=None, credit=None):
    """One display format; classify the actual asset source, never the comparison page."""
    raw = row.get("source") if source is None else source
    url, hint = public_source(raw, row.get("method", ""))
    host = urlsplit(url).hostname if url.startswith("https://") else ""
    host = host or ""
    as_text = str(raw or "")
    collection = row.get("source_collection")
    method = str(row.get("method") or "")
    if host == "testflight.apple.com" or row.get("source_kind") == "testflight":
        kind = "TestFlight"
    elif host in {"apps.apple.com", "itunes.apple.com", "mzstatic.com"} or host.endswith(".mzstatic.com"):
        kind = "App Store"
    elif collection or hint == "第三方图集" or any(t in url.lower() for t in ("/flag-icons/", "/simple-icons/", "/dashboard-icons/")):
        kind = "第三方图标库"
    elif "截图" in as_text or "用户提供" in as_text or "user-authorized" in method:
        kind = "用户提供"
    elif url == "本库独立制作或重绘":
        kind = "本库制作"
    elif url.startswith("https://"):
        kind = "发行方素材" if row.get("brand_source") or "publisher" in method else "公开图源"
    else:
        kind = "历史线索"
    asset = public_source(row.get("source_asset"))[0] if row.get("source_asset") else ""
    if not asset.startswith("https://"):
        asset = ""
    version = str(row.get("source_version") or "").strip()
    if not version:
        m = re.search(r"/([0-9a-f]{40})(?:/|$)", url)
        if m:
            version = "固定提交 " + m.group(1)[:12]
    note = str(treatment if treatment is not None else row.get("treatment") or "").strip()
    by = str(credit if credit is not None else row.get("artwork_credit") or "").strip().replace("，完整图仍待核", "")
    return {"source_type": kind, "source": url, "version": version,
            "treatment": note, "artwork_credit": by, "asset": asset}


def public_row(name, path, r):
    return (name, path, r["source_type"], r["source"], r["version"], r["treatment"], r["artwork_credit"])


def render(rows):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(FIELDS)
    def safe(value):
        value = str(value)
        return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")) else value
    writer.writerows([safe(v) for v in row] for row in rows)
    return buffer.getvalue()


def create():
    apps = read(f"{APP_DIR}/Sources.json")["icons"]
    published_apps = read("Apps.json")["icons"]
    published_vpn = read("VPN.json")["icons"]
    key = lambda x: (x["name"], x["url"])
    if list(map(key, apps)) != list(map(key, published_apps)) or not set(map(key, published_vpn)) <= set(map(key, apps)):
        raise ValueError("App source rows must match Apps.json; VPN must remain a subset")
    app_rows, flag_rows, stable_rows, archive = [], [], [], []
    vpn = set(map(key, published_vpn))
    app_sources = []
    for x in apps:
        if not str(x.get("source") or "").strip():
            raise ValueError(f"Record a source or an explicit reason in Sources.json: {x['name']}")
        r=provenance(x)
        app_rows.append(public_row(x["name"],image_path(x["url"]),r))
        app_sources.append({"name":x["name"],"url":x["url"],**r})
    cov = read(f"{FLAG_DIR}/coverage.json")
    pin = cov["source_revision"]
    assert re.fullmatch(r"[0-9a-f]{40}",pin), "Flag upstream must be pinned"
    mit = {x["code"]: x["source"] for x in cov["flags"]}
    qure = {x["code"]: x["reference_filename"] for x in read(f"{FLAG_DIR}/refined-originals.json")["variants"]}
    from_flags, regional = {}, {}
    for x in read("Flags.json")["icons"]:
        p = image_path(x["url"])
        code = PurePosixPath(p).stem
        if p.startswith(FLAG_DIR + "/Regional/"):
            if p in regional:
                raise ValueError(f"Duplicate regional variant path: {p}")
            regional[p]=x
            continue
        if not p.startswith(FLAG_DIR + "/Flags/") or code in from_flags:
            raise ValueError(f"Noncanonical or duplicate flag path: {p}")
        from_flags[code] = x
    originals = {PurePosixPath(p).stem for p in regional if "/QureOriginal/" in p}
    qure_catalog = cov.get("flag_catalog_mode") == "qure-original-or-style"
    if qure_catalog and set(from_flags) & originals:
        raise ValueError("Only the upstream Qure original may be active for its region")
    covered = set(from_flags) | (originals if qure_catalog else set())
    if set(mit) & set(qure) or set(mit) | set(qure) != covered:
        raise ValueError("Flag evidence must cover every catalog entry exactly once")
    if not (ROOT / f"{FLAG_DIR}/LICENSE-flag-icons").read_text(encoding="utf-8").strip():
        raise ValueError("Upstream MIT notice is missing")
    official = cov.get("official_references", {})
    if not isinstance(official,dict) or set(official) - covered:
        raise ValueError("Official flag references do not match local region codes")
    styled = cov.get("qure_style_references", {})
    if not isinstance(styled,dict) or set(styled) - set(from_flags):
        raise ValueError("Qure style references do not match the active flag codes")
    for code, record in official.items():
        if code not in from_flags or image_path(from_flags[code]["url"]) != record.get("image"):
            if not qure_catalog or not record.get("source") or not record.get("image", "").startswith(FLAG_DIR + "/Flags/Official/"):
                raise ValueError(f"Invalid flag source archive: {code}")
            a = provenance(record, treatment="兼容存档，非现用入口；" + record["treatment"] + "；" + record["color_basis"])
            archive.append(public_row(PurePosixPath(record["image"]).name, record["image"], a))
    flag_sources = []
    for code,x in from_flags.items():
        p = image_path(x["url"])
        is_style = p.startswith(FLAG_DIR + "/Flags/QureStyle/")
        if is_style != (code in styled) or (is_style and x.get("style") != "qure-style-flag"):
            raise ValueError(f"Invalid Qure-style artwork or provenance: {code}")
        if code in styled or code in official and p == official[code].get("image"):
            r=styled.get(code, official.get(code))
            if r.get("image") != image_path(x["url"]) or not r.get("source") or not r.get("color_basis"):
                raise ValueError(f"Missing official flag reference or mismatched version: {code}")
            a=provenance(r,treatment=r["treatment"]+"；"+r["color_basis"])
            flag_rows.append(public_row(x["name"],image_path(x["url"]),a))
            flag_sources.append({"name":x["name"],"url":x["url"],**a})
            continue
        if code in mit:
            path = mit[code]
            if not re.fullmatch(r"flags/4x3/[a-z0-9-]+\.svg", path):
                raise ValueError(f"Unexpected flag-icons path: {path}")
            u,n=f"https://github.com/lipis/flag-icons/blob/{pin}/{path}", "底图：flag-icons；原署名与许可文本保留"
        else:
            u,n="https://github.com/Koolson/Qure/blob/master/Other/QureColor-Area.json", f"参考 Qure {qure[code]} 重绘"
        a=provenance({"source":u,"source_collection":"flag-icons" if code in mit else "Qure"},treatment=n)
        flag_rows.append(public_row(x["name"],image_path(x["url"]),a))
        flag_sources.append({"name":x["name"],"url":x["url"],**a})
    supplemental=ROOT / f"{FLAG_DIR}/Regional-Sources.json"
    if supplemental.is_file() or regional:
        records=read(f"{FLAG_DIR}/Regional-Sources.json")["icons"]
        by_path={x["path"]:x for x in records}
        codes=[x["code"] for x in records if x.get("code")]
        if len(by_path)!=len(records) or set(by_path)!=set(regional) or len(codes)!=len(covered) or set(codes)!=covered:
            raise ValueError("Regional artwork source metadata or flag abbreviation coverage differs")
        for p,x in regional.items():
            row=by_path[p]
            if row["name"]!=x["name"] or row["catalog_section"]!=x.get("catalog_section") or not row.get("source"):
                raise ValueError(f"Missing region source for {p}")
            data=provenance(row)
            flag_rows.append(public_row(x["name"],p,data))
            flag_sources.append({"name":x["name"],"url":x["url"],**data})
    stable = read("Stable/Index.json")["icons"]
    stable_log = read("Stable/Provenance.json")["icons"]
    if set(stable_log) != {x["id"] for x in stable}:
        raise ValueError("Index and stable provenance diverged")
    for x in stable:
        record=stable_log[x["id"]][-1]
        if record["artifact_sha"]!=x["sha"]:
            raise ValueError(f"Current stable image not recorded: {x['id']}")
        u,n=public_source(record.get("reference"))
        if x["id"]=="apple-spring-loaded" and x["sha"]==SPRING_BLOB:
            u,n=SPRING_BASE,f"对应缎面固定版 {SPRING_ARTIFACT}；并非后来的留白版"
        elif record["kind"]=="screenshot-reconstruction" and not u.startswith("https://"):
            u,n="用户提供的参考图或截图","由本库重建"
        elif record["kind"]=="repository-original" and not u.startswith("https://"):
            u,n="本库独立制作",""
        stable_rows.append(public_row(x["name"],x["path"],provenance({"source":u},treatment=n)))
    for x in read(f"{COMPAT}/Sources.json")["icons"]:
        u,n=public_source(x.get("source"))
        archive.append(public_row(PurePosixPath(x["file"]).name,f"{COMPAT}/{x['file']}",provenance({"source":u},treatment="兼容存档" + ("；"+n if n else ""))))
    known={x[1] for x in app_rows+flag_rows+stable_rows+archive}
    files=inventory()
    exact=read("archived-source-evidence.json")
    for p in sorted(files.keys()-known):
        proof=exact.get(p)
        if proof and image_path(proof["pinned_image"])==p and (files[p] or file_blob(p))==proof["blob"]:
            u,n=public_source(proof["source"])
            archive.append(public_row(PurePosixPath(p).name,p,provenance({"source":u},treatment="历史固定版本与现有存档字节一致" + ("；"+n if n else ""))))
        else:
            archive.append(public_row(PurePosixPath(p).name,p,provenance({},treatment="历史存档")))
    result = {f"apps-{i//250+1:02}.csv": render(app_rows[i:i+250]) for i in range(0,len(app_rows),250)}
    result.update({"flags.csv":render(flag_rows), "stable.csv":render(stable_rows), "archive.csv":render(archive)})
    result["flag-sources.json"] = json.dumps({"icons": flag_sources}, ensure_ascii=False, separators=(",", ":")) + "\n"
    result["app-sources.json"] = json.dumps({"icons": app_sources}, ensure_ascii=False, separators=(",", ":")) + "\n"
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true",help="verify generated reports without writing")
    a=parser.parse_args()
    result=create()
    present={x.name for x in OUT.glob("*.csv")}
    stale=[p for p,text in result.items() if not (OUT/p).is_file() or (OUT/p).read_bytes()!=text.encode("utf-8")]
    extra=present-set(result)
    if extra or (a.check and stale):
        raise SystemExit(f"Rights register differs; regenerate missing/stale files and review extra files: {sorted(set(stale)|extra)}")
    if not a.check:
        OUT.mkdir(parents=True,exist_ok=True)
        for p,text in result.items():
            (OUT/p).write_bytes(text.encode("utf-8"))
    print(f"Artwork source register: {len(result)} files are current.")


if __name__=="__main__":
    main()
