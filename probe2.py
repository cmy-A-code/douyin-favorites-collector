# -*- coding: utf-8 -*-
"""确认收藏总数、卡片是否带时间信息，并尽量多加载。"""
import asyncio, json, sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
PROFILE = Path.home() / ".cache" / "video-dl" / "dy-profile"
OUT = Path(__file__).resolve().parent
COL_URL = "https://www.douyin.com/user/self?showTab=favorite_collection"


def log(m):
    print(m, file=sys.stderr, flush=True)


async def main():
    from playwright.async_api import async_playwright
    hits = []
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            str(PROFILE), channel="msedge", headless=False,
            viewport={"width": 1200, "height": 760}, locale="zh-CN",
            args=["--disable-blink-features=AutomationControlled", "--mute-audio",
                  "--disable-features=Translate,MediaRouter", "--no-first-run",
                  "--window-position=120,60"],
        )
        await ctx.add_init_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined});")
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        async def on_resp(r):
            if "listcollection" in r.url:
                try:
                    d = json.loads(await r.text())
                    hits.append({"n": len(d.get("aweme_list") or []), "has_more": d.get("has_more"),
                                 "cursor": d.get("cursor"), "len": len(await r.text() if False else "")})
                except Exception:
                    pass
        page.on("response", lambda r: asyncio.create_task(on_resp(r)))

        await page.goto(COL_URL, wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(5000)

        for i in range(40):
            await page.evaluate("""() => {
                const el = document.scrollingElement||document.body;
                for (let k=0;k<3;k++){ window.scrollBy(0, 800); el.scrollTop = el.scrollHeight - 600 - k*300; }
                window.dispatchEvent(new WheelEvent('wheel', {deltaY: 1200, bubbles:true}));
            }""")
            await page.wait_for_timeout(1200)

        info = await page.evaluate("""() => {
            const tab = Array.from(document.querySelectorAll('[role=tab]')).map(e => e.innerText.replace(/\\s+/g,' ').trim());
            const cards = Array.from(document.querySelectorAll('a[href*="/video/"]')).slice(0,4).map(a => {
                const card = a.closest('li') || a.closest('div[class*=card]') || a.parentElement;
                return card ? (card.innerText||'').replace(/\\s+/g,' ').slice(0,300) : '';
            });
            const panel = document.querySelector('[role=tabpanel]');
            return {tab, cards, panelText: panel ? panel.innerText.slice(0,400) : '',
                    links: document.querySelectorAll('a[href*="/video/"]').length};
        }""")
        (OUT / "probe2.json").write_text(json.dumps({"info": info, "hits": hits}, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
        log(f"DONE links={info['links']} hits={len(hits)}")
        await ctx.close()


try:
    asyncio.run(asyncio.wait_for(main(), timeout=200))
except Exception as e:
    print("ERR", type(e).__name__, e, file=sys.stderr)
