"""Run with Playwright and a loopback static server; see docs/ENGINE.md."""

import json
import os
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parents[1]
geo = json.loads((root / "docs/regional-gallery.json").read_text(encoding="utf8"))
counts = Counter(r["kind"] for r in geo["byId"].values())
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.getenv("CGC_BROWSER"))
    for w in [390, 1024, 1440]:
        page = b.new_page(viewport={"width": w, "height": 850})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("https://**", lambda route: route.abort())
        page.goto("http://127.0.0.1:8844/docs/")
        page.wait_for_function("available.size>0")
        print(
            w,
            errors,
            page.locator("#pin-count").inner_text(),
            page.evaluate(
                '[available.size,recommendations("Apple").length,recommendations("日本").length]'
            ),
        )
        page.wait_for_function("neighbours.size===available.size")
        for query, uid in [("weixin", "app-we-chat"), ("zfb", "app-alipay")]:
            page.locator("#search").fill(query)
            page.wait_for_function("q=>state.query===q", arg=query)
            assert page.evaluate(
                "([q,id])=>grouped(state.data.apps,q,'','').some(g=>g.rows.some(r=>r.icon_id===id))",
                [query, uid],
            )
        page.locator("#search").fill("")
        page.wait_for_function("state.query===''")
        page.set_default_timeout(3000)
        page.locator("#grid .card").first.click()
        preview = page.locator(".scale-proof").first
        preview.locator("summary").click()
        page.wait_for_function(
            "document.querySelectorAll('.scale-proof img').length===32"
        )
        assert preview.locator("img").evaluate_all(
            "images => images.map(i => i.width)"
        ) == [n for n in (16, 20, 24, 28, 32, 40, 48, 64) for _ in range(4)]
        assert page.evaluate(
            "document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth+1"
        )
        related = page.locator(".similar-panel").first
        related.locator("summary").click()
        page.wait_for_selector(".similar-choice")
        assert related.locator(".similar-choice").count() == 6
        assert page.evaluate(
            "document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth+1"
        )
        related.locator("summary").click()
        page.get_by_text("加入自选", exact=True).first.click()
        page.keyboard.press("Escape")
        page.reload()
        page.wait_for_function("pins.length===1")
        page.locator("#pin-count").click()
        page.get_by_text("从 Surge / Loon 配置匹配策略组").click()
        page.locator("#match-file").set_input_files(
            {
                "name": "a.conf",
                "mimeType": "text/plain",
                "buffer": b"[Proxy Group]\nTelegram = select, secret\nJapan = select, secret\n[General]\nproxy=secret",
            }
        )
        page.wait_for_selector("#matches select")
        assert "secret" not in page.locator("#matches").inner_text()
        page.locator("#matches button").first.click()
        with page.expect_download() as dl:
            page.locator("#save-set").click()
        a = json.load(open(dl.value.path()))
        assert len(a["icons"]) == 2 and "secret" not in str(a)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors, errors
        page.locator("#compare summary").click()
        page.locator("#compare-size").select_option(label="64")
        assert page.locator("#compare-grid img").count() == 4
        assert page.locator("#compare-grid img").first.get_attribute("width") == "64"
        page.get_by_text("下载分包", exact=True).click()
        for key, n in [*counts.items(), ("transparent", None), ("reviewed", 15)]:
            with page.expect_download() as dl:
                page.locator("[data-pack=" + key + "]").click()
            icons = json.load(open(dl.value.path()))["icons"]
            print(key, len(icons))
            assert icons and (n is None or len(icons) == n)
            assert len({item["url"] for item in icons}) == len(icons)
        assert not errors and page.evaluate(
            "document.documentElement.scrollWidth<=innerWidth"
        )
        assert page.evaluate("""[...preferredIds].every(key=>byIdentity.has(key))""")
        assert page.evaluate("""!byIdentity.has('app-chat-gpt-original')""")
        assert page.evaluate(
            """grouped(state.data.apps,'ChatGPT','','').some(g=>g.primary.icon_id==='app-chat-gpt-tile')"""
        )
        assert page.evaluate(
            """recommendations('ChatGPT').some(r=>r.icon_id==='app-chat-gpt-tile')"""
        )
        assert not errors
        page.close()
