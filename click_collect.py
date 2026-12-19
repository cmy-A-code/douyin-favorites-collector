# -*- coding: utf-8 -*-
"""点开收藏 tab，识别接口，抓列表。"""
import asyncio, json, sys, time
from pathlib import Path

PROFILE = Path.home() / ".cache" / "video-dl" / "dy-profile"
OUT = Path(__file__).resolve().parent
(OUT).mkdir(parents=True, exist_ok=True)


def log(m):
    print(m, file=sys.stderr, flush=True)


async def main():
    from playwright.async_api import async_playwright
    api_urls, items = [], {}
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
            if "douyin.com/aweme/v1" not in u:
                return
            api_urls.append(f"{r.status} {u[:200]}")
            if not any(k in u for k in ("listcollection", "collection", "favorite")):
                return
            try:
                b = await r.text()
                d = json.loads(b)
            except Exception:
                return
            for k in ("aweme_list", "data", "item_list", "collections"):
                v = d.get(k)
                if isinstance(v, list) and v:
                    for it in v:
                        aid = it.get("aweme_id") or (it.get("aweme") or {}).get("aweme_id")
                        if aid and aid not in items:
                            items[aid] = it
                    log(f"hit {k} +{len(v)} total={len(items)}")
                    break

        page.on("response", lambda r: asyncio.create_task(on_resp(r)))

        await page.goto("https://www.douyin.com/user/self", wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(4000)
        # 关掉保存密码气泡
        try:
            await page.keyboard.press("Escape")
        except Exception:
            pass

        tabs = await page.evaluate("""() => Array.from(document.querySelectorAll('*'))
            .filter(e => ['作品','喜欢','收藏','观看历史','稍后再看','我的预约'].includes(e.innerText)
                         && e.children.length === 0)
            .map(e => e.innerText)""")
        log("tabs: " + json.dumps(tabs, ensure_ascii=False))

        clicked = await page.evaluate("""() => {
            const els = Array.from(document.querySelectorAll('*'))
              .filter(e => e.innerText === '收藏' && e.children.length === 0);
            for (const e of els) {
                let p = e;
                for (let i=0;i<4 && p;i++) {
                    if (p.onclick || p.getAttribute('role')==='tab' || p.tagName==='LI' || p.tagName==='A') { p.click(); return p.outerHTML.slice(0,120); }
                    p = p.parentElement;
                }
                e.click(); return 'leaf:'+e.tagName;
            }
            return 'none';
        }""")
        log("clicked=" + str(clicked))
        await page.wait_for_timeout(5000)
        log("url after click: " + page.url)

        stall = 0
        for i in range(50):
            before = len(items)
            await page.evaluate("""() => { const el = document.scrollingElement||document.body;
                el.scrollTop = el.scrollHeight; }""")
            await page.wait_for_timeout(1500)
            if len(items) == before:
                stall += 1
                if stall >= 4:
                    break
            else:
                stall = 0

        dom = await page.evaluate("""() => Array.from(document.querySelectorAll('a[href*="/video/"]')).map(a => {
            const m = (a.getAttribute('href')||'').match(/\\/video\\/(\\d{15,25})/);
            let card = a.closest('li') || a.parentElement;
            return {id: m ? m[1] : '', text: card ? (card.innerText||'').slice(0,300) : ''};
        })""")
        (OUT / "v2-api-urls.json").write_text(json.dumps(list(dict.fromkeys(api_urls))[:200], ensure_ascii=False, indent=1), encoding="utf-8")
        (OUT / "v2-dom.json").write_text(json.dumps(dom, ensure_ascii=False, indent=1), encoding="utf-8")
        (OUT / "v2-items.json").write_text(json.dumps(list(items.values()), ensure_ascii=False), encoding="utf-8")
        (OUT / "v2-result.json").write_text(json.dumps(
            {"items": len(items), "dom": len(dom), "url": page.url}, ensure_ascii=False), encoding="utf-8")
        log(f"DONE items={len(items)} dom={len(dom)}")
        await ctx.close()


try:
    asyncio.run(asyncio.wait_for(main(), timeout=240))
except Exception as e:
    print("ERR", type(e).__name__, e, file=sys.stderr)
