#!/usr/bin/env python3
"""Build the public, conservative artwork-evidence register from repo metadata."""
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
FLAG_REUSE = "上游条款已核对"
SOURCE_ONLY = "仅确认来源"
PENDING = "待核实"
FIELDS = ("图标名称", "文件路径", "许可状态", "公开出处或线索", "说明")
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


def public_evidence(source, method=""):
    if not isinstance(source, str) or not source.strip():
        return PENDING, "", "清单缺少可核实的图源"
    if source.lower().startswith("independent") or method == "original-vector":
        return PENDING, "", "清单标为原创或独立制作；仍需核对权属和所含元素"
    loc = urlsplit(source)
    if loc.scheme == "https" and loc.hostname and not loc.username and not loc.password:
        url = loc._replace(query="", fragment="").geturl()
        upstream = url.lower()
        if any(p in upstream for p in ("/koolson/qure", "/orz-3/mini", "/whatsinstash")):
            return SOURCE_ONLY, url, "第三方图集；未确认本图可按用途再授权"
        return SOURCE_ONLY, url, "有公开图源；未核定此文件的再分发条款"
    if "截图" in source:
        return PENDING, "", "出处清单记有截图或重建；不发布截图，也不授予原图案权利"
    return PENDING, "", "存在文字线索；尚无单独核实的公开出处"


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
    for x in apps:
        if not str(x.get("source") or "").strip():
            raise ValueError(f"Record a source or an explicit reason in Sources.json: {x['name']}")
        st, u, n = public_evidence(x.get("source"), x.get("method"))
        if x.get("license_status") == "provisional":
            st, n = PENDING, x.get("license_note") or "先行收录；已核对应用身份，完整素材许可未确认；见五类扩展图源说明"
        elif x.get("license_status") == "verified" and x.get("license_evidence"):
            st, n = FLAG_REUSE, f"本批明确的上游素材条款，适用条件见图源说明：{x['license_evidence']}"
        app_rows.append((x["name"], image_path(x["url"]), st, u, n + ("；也在 VPN 索引" if key(x) in vpn else "")))
    cov = read(f"{FLAG_DIR}/coverage.json")
    pin = cov["source_revision"]
    assert re.fullmatch(r"[0-9a-f]{40}",pin), "Flag upstream must be pinned"
    mit = {x["code"]: x["source"] for x in cov["flags"]}
    qure = {x["code"]: x["reference_filename"] for x in read(f"{FLAG_DIR}/refined-originals.json")["variants"]}
    from_flags = {}
    for x in read("Flags.json")["icons"]:
        p = image_path(x["url"])
        code = PurePosixPath(p).stem
        if not p.startswith(FLAG_DIR + "/Flags/") or code in from_flags:
            raise ValueError(f"Noncanonical or duplicate flag path: {p}")
        from_flags[code] = x
    if set(mit) & set(qure) or set(mit) | set(qure) != set(from_flags):
        raise ValueError("Flag evidence must cover every catalog entry exactly once")
    if not (ROOT / f"{FLAG_DIR}/LICENSE-flag-icons").read_text(encoding="utf-8").strip():
        raise ValueError("Upstream MIT notice is missing")
    for code,x in from_flags.items():
        if code in mit:
            path = mit[code]
            if not re.fullmatch(r"flags/4x3/[a-z0-9-]+\.svg", path):
                raise ValueError(f"Unexpected flag-icons path: {path}")
            st,u,n=FLAG_REUSE, f"https://github.com/lipis/flag-icons/blob/{pin}/{path}", "只确认底图按 flag-icons MIT；保留原署名及声明，法定旗帜用途限制仍适用"
        else:
            st,u,n=SOURCE_ONLY, "https://github.com/Koolson/Qure/blob/master/Other/QureColor-Area.json", f"参考 Qure {qure[code]} 重绘；未确认成图可再授权"
        flag_rows.append((x["name"],image_path(x["url"]),st,u,n))
    stable = read("Stable/Index.json")["icons"]
    provenance = read("Stable/Provenance.json")["icons"]
    if set(provenance) != {x["id"] for x in stable}:
        raise ValueError("Index and stable provenance diverged")
    for x in stable:
        record=provenance[x["id"]][-1]
        if record["artifact_sha"]!=x["sha"]:
            raise ValueError(f"Current stable image not recorded: {x['id']}")
        st,u,n=public_evidence(record.get("reference"))
        if x["id"]=="apple-spring-loaded" and x["sha"]==SPRING_BLOB:
            st,u,n=SOURCE_ONLY,SPRING_BASE,f"对应缎面固定版 {SPRING_ARTIFACT}；并非后来的留白版；未确认再授权"
        elif record["kind"] in {"legacy-unverified","repository-original","screenshot-reconstruction"}:
            st=PENDING
            n="现存追溯记录不足以核定此文件再授权"
        stable_rows.append((x["name"],x["path"],st,u,n))
    for x in read(f"{COMPAT}/Sources.json")["icons"]:
        st,u,n=public_evidence(x.get("source"))
        archive.append((PurePosixPath(x["file"]).name,f"{COMPAT}/{x['file']}",st,u,"兼容存档；"+n))
    known={x[1] for x in app_rows+flag_rows+stable_rows+archive}
    files=inventory()
    exact=read("archived-source-evidence.json")
    for p in sorted(files.keys()-known):
        proof=exact.get(p)
        if proof and image_path(proof["pinned_image"])==p and (files[p] or file_blob(p))==proof["blob"]:
            st,u,n=public_evidence(proof["source"])
            archive.append((PurePosixPath(p).name,p,st,u,"历史固定版本与现有存档字节一致；"+n))
        else:
            archive.append((PurePosixPath(p).name,p,PENDING,"","未列入当前导入、稳定或兼容清单；不凭路径猜出处"))
    result = {f"apps-{i//250+1:02}.csv": render(app_rows[i:i+250]) for i in range(0,len(app_rows),250)}
    result.update({"flags.csv":render(flag_rows), "stable.csv":render(stable_rows), "archive.csv":render(archive)})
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
    print(f"Rights register: {len(result)} files are current.")


if __name__=="__main__":
    main()
