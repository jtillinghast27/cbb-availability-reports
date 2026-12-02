"""Read-only feasibility probe: open each conference's public availability-report page in a real
(headless) browser, the way a visitor would, and print what the embedded report shows."""
import asyncio, json, sys
from playwright.async_api import async_playwright

PAGES = {
    "MVC": "https://mvc-sports.com/sports/2025/12/27/MBB_1227251036.aspx",
    "MVC archive": "https://mvc-sports.com/sports/2025/12/27/MBB_1227250913.aspx",
    "Big East": "https://www.bigeast.com/sports/2025/11/26/2526_mbb_availability_reports.aspx",
    "Atlantic 10": "https://atlantic10.com/sports/2025/12/3/availability-reporting-mbb-current",
    "Atlantic 10 archive": "https://atlantic10.com/sports/2025/12/3/availability-reporting-mbb-archive.aspx",
}

async def probe(browser, name, url):
    ctx = await browser.new_context(viewport={"width": 1280, "height": 1600})
    page = await ctx.new_page()
    hosts = []
    apis = []
    page.on("request", lambda r: hosts.append(r.url.split("?")[0]) if "hdintelligence" in r.url else None)

    async def keep(resp):
        if "hdintelligence" in resp.url and "/api/" in resp.url:
            try:
                body = await resp.text()
            except Exception as e:  # noqa: BLE001
                body = "body error: " + str(e)[:80]
            try:  # drop embedded images (data: URLs) so the report fields are readable
                def strip(v):
                    if isinstance(v, dict):
                        return {k: strip(x) for k, x in v.items() if not (isinstance(x, str) and x.startswith("data:"))}
                    if isinstance(v, list):
                        return [strip(x) for x in v]
                    return v
                body = json.dumps(strip(json.loads(body)))
            except Exception:  # noqa: BLE001
                pass
            apis.append({"url": resp.url[:200], "method": resp.request.method,
                         "post": (resp.request.post_data or "")[:300], "status": resp.status, "body": body[:12000]})

    page.on("response", lambda r: asyncio.ensure_future(keep(r)))
    out = {"name": name, "url": url}
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(12000)
        frames = [f for f in page.frames if "hdintelligence" in (f.url or "")]
        out["frames"] = [f.url for f in frames]
        texts = []
        for f in frames:
            try:
                texts.append((await f.inner_text("body"))[:2500])
            except Exception as e:  # noqa: BLE001
                texts.append("frame text error: " + str(e)[:120])
        out["frame_text"] = texts
        out["hdi_requests"] = sorted(set(hosts))[:15]
        out["api"] = apis
        await page.screenshot(path=f"shots/{name.replace(' ', '_')}.png", full_page=True)
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)[:200]
    await ctx.close()
    return out

async def main():
    import os
    os.makedirs("shots", exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for name, url in PAGES.items():
            print(json.dumps(await probe(browser, name, url), indent=1)[:40000], flush=True)
        await browser.close()

asyncio.run(main())
