# -*- coding: utf-8 -*-
"""抖音收藏采集：等用户扫码登录 -> 抓收藏列表全部条目 -> 存 JSON。
只读采集，不改任何东西。窗口置屏幕中央，扫完自动继续。"""
import asyncio, json, sys, time
from pathlib import Path

PROFILE = Path.home() / ".cache" / "video-dl" / "dy-profile"
OUT = Path(__file__).resolve().parent
OUT.mkdir(parents=True, exist_ok=True)
COL_URL = "https://www.douyin.com/user/self?showTab=collection"
WAIT_LOGIN_S = 420


def log(m):
    print(m, file=sys.stderr, flush=True)


async def is_logged(page, ctx):
    try:
        cks = await ctx.cookies("https://www.douyin.com")
        names = {c["name"] for c in cks}
        if "sessionid" in names or "sessionid_ss" in names:
            return True
    except Exception:
        pass
    try:
        txt = await page.evaluate("() => document.body.innerText.slice(0,3000)")
    except Exception:
        return False
    if "扫码登录" in txt or "登录后即可观看" in txt:
        return False
    return "收藏" in txt and "扫码登录" not in txt


async def main():
    from playwright.async_api import async_playwright
    items, raw_files = {}, []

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

        def absorb(body):
            try:
                data = json.loads(body)
            except Exception:
                return 0
            lst = None
            for k in ("aweme_list", "data", "item_list"):
                v = data.get(k)
                if isinstance(v, list) and v:
                    lst = v
                    break
            if not lst:
                return 0
            n = 0
            for it in lst:
                if not isinstance(it, dict):
                    continue
                aid = it.get("aweme_id") or (it.get("aweme") or {}).get("aweme_id")
                if not aid:
                    continue
                if aid in items:
                    continue
                items[aid] = it
                n += 1
            return n

        async def on_resp(r):
            u = r.url
            if "douyin" not in u:
                return
            if not any(k in u for k in ("listcollection", "collection", "aweme/post", "mix")):
                return
            try:
                if "json" not in (r.headers.get("content-type") or ""):
                    return
                b = await r.text()
            except Exception:
                return
            if len(b) < 200:
                return
            got = absorb(b)
            if got:
                log(f"+{got} from {u[:110]}")

        page.on("response", lambda r: asyncio.create_task(on_resp(r)))

        try:
            await page.goto(COL_URL, wait_until="domcontentloaded", timeout=40000)
        except Exception as e:
            log(f"goto: {e}")
        await page.wait_for_timeout(3000)

        deadline = time.time() + WAIT_LOGIN_S
        logged = False
        while time.time() < deadline:
            if await is_logged(page, ctx):
                logged = True
                break
            await page.wait_for_timeout(2000)
        log(f"LOGGED={logged}")
        if not logged:
            await ctx.close()
            (OUT / "collect-result.json").write_text(json.dumps(
                {"ok": False, "reason": "login_timeout"}, ensure_ascii=False), encoding="utf-8")
            return

        # 登录后：确保在收藏页并开始滚动加载
        try:
            await page.goto(COL_URL, wait_until="domcontentloaded", timeout=40000)
        except Exception as e:
            log(f"goto2: {e}")
        await page.wait_for_timeout(4000)

        stall = 0
        for i in range(60):
            before = len(items)
            await page.evaluate("""() => {
                const el = document.scrollingElement || document.body;
                el.scrollTop = el.scrollHeight;
                window.scrollBy(0, 1200);
            }""")
            await page.wait_for_timeout(1400)
            after = len(items)
            if after == before:
                stall += 1
                if stall >= 5:
                    break
            else:
                stall = 0
            if i % 5 == 0:
                log(f"scroll {i}: items={len(items)}")

        # 也从 DOM 抓一份标题（接口字段可能缺 desc）
        dom = await page.evaluate("""() => {
            const out = [];
            document.querySelectorAll('a[href*="/video/"]').forEach(a => {
                const m = (a.getAttribute('href')||'').match(/\\/video\\/(\\d{15,25})/);
                if (!m) return;
                let card = a.closest('li') || a.parentElement;
                out.push({id: m[1], text: card ? (card.innerText||'').slice(0,240) : ''});
            });
            return out;
        }""")
        (OUT / "dom-cards.json").write_text(json.dumps(dom, ensure_ascii=False, indent=1), encoding="utf-8")
        (OUT / "raw-items.json").write_text(json.dumps(list(items.values()), ensure_ascii=False), encoding="utf-8")
        (OUT / "collect-result.json").write_text(json.dumps(
            {"ok": True, "count": len(items), "dom_cards": len(dom)}, ensure_ascii=False), encoding="utf-8")
        log(f"DONE count={len(items)} dom={len(dom)}")
        await ctx.close()


try:
    asyncio.run(asyncio.wait_for(main(), timeout=WAIT_LOGIN_S + 240))
except Exception as e:
    print("ERR", type(e).__name__, e, file=sys.stderr)
    try:
        (OUT / "collect-result.json").write_text(
            json.dumps({"ok": False, "reason": f"{type(e).__name__}: {e}"}, ensure_ascii=False),
            encoding="utf-8")
    except Exception:
        pass
