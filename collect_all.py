# -*- coding: utf-8 -*-
"""抖音收藏全量采集（已登录 profile）：滚动到底，导出 UTF-8 清单。"""
import asyncio, json, sys, time, datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
PROFILE = Path.home() / ".cache" / "video-dl" / "dy-profile"
OUT = Path(__file__).resolve().parent
OUT.mkdir(parents=True, exist_ok=True)
COL_URL = "https://www.douyin.com/user/self?showTab=favorite_collection"


def log(m):
    print(m, file=sys.stderr, flush=True)


async def main():
    from playwright.async_api import async_playwright
    pages_meta, items, order = [], {}, []
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            str(PROFILE), channel="msedge", headless=False,
            viewport={"width": 1360, "height": 900}, locale="zh-CN",
            args=["--disable-blink-features=AutomationControlled", "--mute-audio",
                  "--disable-features=Translate,MediaRouter", "--no-first-run",
                  "--window-position=120,60"],
        )
        await ctx.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});")
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        async def on_resp(r):
            u = r.url
            if "listcollection" not in u:
                return
            try:
                b = await r.text()
                d = json.loads(b)
            except Exception:
                return
            pages_meta.append({"url": u[:300], "has_more": d.get("has_more"),
                               "cursor": d.get("cursor"), "n": len(d.get("aweme_list") or [])})
            for it in (d.get("aweme_list") or []):
                aid = it.get("aweme_id")
                if aid and aid not in items:
                    items[aid] = it
                    order.append(aid)
            log(f"page n={len(d.get('aweme_list') or [])} has_more={d.get('has_more')} total={len(items)}")

        page.on("response", lambda r: asyncio.create_task(on_resp(r)))
        await page.goto(COL_URL, wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(5000)

        stall = 0
        for i in range(80):
            before = len(items)
            await page.evaluate("""() => { const el = document.scrollingElement||document.body;
                el.scrollTop = el.scrollHeight; window.scrollBy(0, 1500); }""")
            await page.wait_for_timeout(1600)
            if len(items) == before:
                stall += 1
                if stall >= 6:
                    break
            else:
                stall = 0

        rows = []
        for aid in order:
            it = items[aid]
            ct = it.get("create_time")
            dt = datetime.datetime.fromtimestamp(ct).strftime("%Y-%m-%d %H:%M") if ct else "-"
            a = it.get("author") or {}
            st = it.get("statistics") or {}
            vid = it.get("video") or {}
            rows.append({
                "order": len(rows) + 1,
                "aweme_id": aid,
                "publish": dt,
                "author": a.get("nickname") or "",
                "desc": (it.get("desc") or "").replace("\n", " "),
                "digg": st.get("digg_count"),
                "collect": st.get("collect_count"),
                "duration_ms": vid.get("duration"),
                "tags": [t.get("hashtag_name") for t in (it.get("text_extra") or []) if t.get("hashtag_name")],
                "url": f"https://www.douyin.com/video/{aid}",
            })

        (OUT / "collection-full.json").write_text(json.dumps(
            {"count": len(rows), "pages": pages_meta, "rows": rows}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        lines = [f"# 抖音收藏 共 {len(rows)} 条，按收藏顺序 新→旧", ""]
        for r in rows:
            lines.append(f"{r['order']}. [{r['publish']}] {r['author']} | {r['desc'][:90]} | 赞{r['digg']} | {r['url']}")
        (OUT / "collection-full.txt").write_text("\n".join(lines), encoding="utf-8")
        log(f"DONE total={len(items)} pages={len(pages_meta)}")
        await ctx.close()


try:
    asyncio.run(asyncio.wait_for(main(), timeout=420))
    print("OK")
except Exception as e:
    print("ERR", type(e).__name__, e, file=sys.stderr)
