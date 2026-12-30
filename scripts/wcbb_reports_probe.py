"""One look (manual): what data do the official women's basketball availability report pages load?"""
import asyncio, json, re
from playwright.async_api import async_playwright
P = {'SEC': 'https://www.secsports.com/wbbreports', 'ACC': 'https://theacc.com/sports/2025/11/14/availability-reporting-wbb', 'Big12': 'https://big12sports.com/sports/2025/12/17/WBBreporting.aspx',
     'BigEast': 'https://www.bigeast.com/sports/2026/11/20/WBB_2627playeravail.aspx', 'BigTen': 'https://bigten.org/sports/2026/11/24/WBB_1124263807.aspx', 'NCAA': 'https://www.ncaa.com/di-womens-basketball-player-availability'}
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for n, u in P.items():
            c = await b.new_context(viewport={'width': 1280, 'height': 1600}); g = await c.new_page(); got = []; cnt = [0]
            async def keep(r):
                cnt[0] += 1
                if 'hdintelligence' in r.url and '/api/' in r.url:
                    try: got.append((r.status, r.url[:200], (await r.text())[:9000]))
                    except Exception as e: got.append((r.status, r.url[:200], str(e)[:80]))
            g.on('response', lambda r: asyncio.ensure_future(keep(r)))
            try:
                q = await g.goto(u, wait_until='domcontentloaded', timeout=45000); await g.wait_for_timeout(20000)
                print('\n=====', n, q.status, await g.title(), 'responses', cnt[0]); print('frames', [f.url[:200] for f in g.frames if 'hdint' in f.url or 'report' in f.url.lower() or 'avail' in f.url.lower()][:6])
                for x in got[:9]: print('api', *x)
                for f in g.frames:
                    if 'hdintelligence' in f.url: print('text', re.sub(r'\s+', ' ', await f.inner_text('body'))[:3000])
                if n in ('Big12', 'BigTen') and not got: print('page', re.sub(r'\s+', ' ', await g.inner_text('body'))[:3000]); print([f.url[:200] for f in g.frames])
            except Exception as e: print('\n=====', n, 'ERR', str(e)[:200])
            await c.close()
        await b.close()
asyncio.run(main())
