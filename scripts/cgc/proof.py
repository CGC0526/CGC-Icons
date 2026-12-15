"""Generate a portable, network-free optical review page."""

from html import escape


def gallery(out, rows, report):
    def card(uid):
        r = rows[uid]
        name = escape(r["name"])
        h = r["sha256"]
        cues = " · ".join(r["review"]) or "—"
        return (
            f"<article><b>{name}</b><br><small>{escape(uid)}</small>"
            f'<a href="objects/{h}.png"><img width="368" height="64" loading="lazy" src="proof/{h}.png" alt="{name}"></a>'
            f"<small>{r['size'][0]} × {r['size'][1]} · {cues}</small></article>"
        )

    sections = [
        ("光学复核", report["review"]),
        ("工作树与固定版不同", report["workingTreeDiffers"]),
        ("相同文件", [i for group in report["sameFiles"] for i in group]),
        ("全部条目", list(rows)),
    ]
    page = """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; style-src 'unsafe-inline'">
<title>CGC · 图标校样</title><style>
body{font:16px system-ui;margin:4vw;background:#10141e;color:white}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr));gap:10px}
article{border-radius:16px;background:#1d2331;padding:16px;overflow-wrap:anywhere}
summary{cursor:pointer;padding:18px 0;font-weight:bold}
small{color:#adbddd}img{display:block;margin:12px 0;max-width:100%;height:auto}
</style><h1>CGC · 图标校样</h1>
<p>每对按浅底和深底排列，依次为 16、24、32、48、64 px。点击查看固定原图。检测提示仅供复核。</p>"""
    for label, ids in sections:
        page += f"<details><summary>{label} · {len(ids)}</summary><section>"
        page += "".join(card(i) for i in ids) + "</section></details>"
    page += "<details><summary>近似图案候选对</summary>"
    for a, b, d in report["similar"]:
        page += f"<p>dHash 距离 {d}</p><section>{card(a)}{card(b)}</section>"
    (out / "index.html").write_text(page + "</details></html>", encoding="utf8")
