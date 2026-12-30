"""Read-only look at public women's prediction pages (owner Dec 30 2026: other sites like Torvik). Writes wprobe/."""
import concurrent.futures as cf, json, pathlib, re, sys, time, urllib.request
UA = {'User-Agent': 'cbb-availability-reports (GitHub Actions; personal, low volume)'}
OUT = pathlib.Path('wprobe'); OUT.mkdir(exist_ok=True)
def get(u):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40) as r: return r.status, r.read().decode('utf-8', 'replace')
        except Exception as e:
            c = getattr(e, 'code', 0)
            if c in (403, 404, 429): return c, ''
            time.sleep(3)
    return 0, ''
mode = sys.argv[1]
if mode == 'look':
    for n, u in {'wn_20261220.html': 'https://www.warrennolan.com/basketballw/2027/predict-winners?date=2026-12-20', 'wn_20260110.html': 'https://www.warrennolan.com/basketballw/2026/predict-winners?date=2026-01-10',
                 'wn_20270102.html': 'https://www.warrennolan.com/basketballw/2027/predict-winners?date=2027-01-02', 'vsin_index.xml': 'https://vsin.com/sitemap_index.xml'}.items():
        s, t = get(u); print(n, s, len(t)); (OUT / n).write_text(t); time.sleep(6)
if mode == 'vsin':
    s, t = get('https://vsin.com/sitemap_index.xml'); L = [u for u in re.findall(r'<loc>([^<]+)</loc>', t) if 'post-sitemap' in u]; print('sitemaps', len(L)); K = []
    for u in L:
        s, t = get(u); K += [x for x in re.findall(r'<loc>([^<]+)</loc>', t) if 'womens-college-basketball' in x and 'best-bets' in x]; time.sleep(3)
    (OUT / 'vsin_urls.txt').write_text('\n'.join(K)); print('articles', len(K))
if mode == 'bpi':
    ids = open('data/wcbb_bpi_ids.txt').read().split(); t0 = time.time(); bad = 0
    def one(g):
        s, t = get(f'https://sports.core.api.espn.com/v2/sports/basketball/leagues/womens-college-basketball/events/{g}/competitions/{g}/predictor')
        if s != 200: return g, s, '', '', ''
        j = json.loads(t); h = {x['name']: x.get('value') for x in (j.get('homeTeam') or {}).get('statistics') or []}
        return g, s, j.get('lastModified'), h.get('teampredmov'), h.get('teampredwinpct')
    with open(OUT / 'bpi.tsv', 'w') as f, cf.ThreadPoolExecutor(4) as ex:
        for k, r in enumerate(ex.map(one, ids)):
            f.write('\t'.join('' if v is None else str(v) for v in r) + '\n'); bad = bad + 1 if r[1] != 200 else 0
            if bad > 200: print('stopping: refused or missing', k); break
            if k % 1000 == 0: print(k, round(time.time() - t0), flush=True)
