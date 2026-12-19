# -*- coding: utf-8 -*-
"""抖音收藏页探测：登录态、tab、收藏接口是否出现。只读，不改任何东西。"""
import asyncio, json, sys, time
from pathlib import Path

PROFILE = Path.home() / ".cache" / "video-dl" / "dy-profile"
OUT = Path(__file__).resolve().parent / "probe-out"
OUT.mkdir(parents=True, exist_ok=True)

URLS = [
    "https://www.douyin.com/user/self?showTab=collection",
]


def log(m):
    print(m, file=sys.stderr, flush=True)


async def main():
    from playwright.async_api import async_playwright
    seen = []
    bodies = []
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            str(PROFILE), channel="msedge", headless=False,
            viewport={"width": 1280, "height": 860}, locale="zh-CN",
            args=["--disable-blink-features=AutomationControlled", "--mute-audio",
                  "--disable-features=Translate,MediaRouter", "--no-first-run",
                  "--window-position=-32000,-32000"],
        )
        await ctx.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});")
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        async def on_resp(r):
            u = r.url
            if "douyin.com" in u and any(k in u for k in ("aweme", "collection", "user/detail")):
                seen.append(f"{r.status} {u[:180]}")
                if "collection" in u or "listcollection" in u:
                    try:
                        b = await r.text()
                        bodies.append({"url": u, "len": len(b), "body": b[:200000]})
                    except Exception:
                        pass

        page.on("response", lambda r: asyncio.create_task(on_resp(r)))
        try:
            await page.goto(URLS[0], wait_until="domcontentloaded", timeout=40000)
        except Exception as e:
            log(f"goto: {e}")
        await page.wait_for_timeout(6000)
        info = await page.evaluate("""() => ({
            url: location.href,
            title: document.title,
            text: (document.body.innerText||'').slice(0,1200),
            tabTexts: Array.from(document.querySelectorAll('a,span,div[role=tab]')).map(e=>e.innerText).filter(t=>t && t.length<8).slice(0,80)
        })""")
        await page.wait_for_timeout(1500)
        for b in bodies:
            (OUT / ("coll-%d.json" % (len(list(OUT.glob('coll-*.json'))) + 1))).write_text(
                json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
        (OUT / "probe.json").write_text(json.dumps(
            {"info": info, "seen": list(dict.fromkeys(seen))[:60], "bodies": len(bodies)},
            ensure_ascii=False, indent=1), encoding="utf-8")
        await ctx.close()


try:
    asyncio.run(asyncio.wait_for(main(), timeout=120))
    print("DONE")
except Exception as e:
    print("ERR", type(e).__name__, e, file=sys.stderr)
