"""Read-only look at public women's prediction pages (owner Dec 30 2026: other sites like Torvik). Writes wprobe/."""
import json, pathlib, sys, time, urllib.request
UA = {'User-Agent': 'cbb-availability-reports (GitHub Actions; personal, low volume)'}
OUT = pathlib.Path('wprobe'); OUT.mkdir(exist_ok=True)
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40) as r: return r.status, r.read().decode('utf-8', 'replace')
    except Exception as e: return getattr(e, 'code', 0), str(e)[:200]
for n, u in {'wn_robots.txt': 'https://www.warrennolan.com/robots.txt', 'vsin_robots.txt': 'https://vsin.com/robots.txt', 'sm_robots.txt': 'https://sonnymoorepowerratings.com/robots.txt',
             'wn_20261220.html': 'https://www.warrennolan.com/basketballw/2027/predict/winners/d1/2026-12-20'}.items():
    s, t = get(u); print(n, s, len(t)); (OUT / n).write_text(f'{s}\n{t}'); time.sleep(6)
for g in ('401918269', '401918839', '401746074', '401746075'):
    s, t = get(f'https://sports.core.api.espn.com/v2/sports/basketball/leagues/womens-college-basketball/events/{g}/competitions/{g}/predictor'); print('bpi', g, s, len(t)); (OUT / f'bpi_{g}.json').write_text(f'{s}\n{t}'); time.sleep(1)
