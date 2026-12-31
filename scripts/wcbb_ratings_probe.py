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
if mode in ('wn', 'wnold'):
    import datetime
    f = open(OUT / 'wn.tsv', 'w'); n = 0
    for y, a, b in (((2024, '2023-11-12', '2024-04-07'), (2023, '2022-11-12', '2023-04-02')) if mode == 'wnold' else ((2027, '2026-11-12', '2026-12-29'), (2026, '2025-11-12', '2026-04-05'), (2025, '2024-11-12', '2025-04-06'))):
        d = datetime.date.fromisoformat(a)
        while d <= datetime.date.fromisoformat(b):
            s, t = get(f'https://www.warrennolan.com/basketballw/{y}/predict-winners?date={d}'); k = 0
            if s in (403, 429): print('refused, stopping', d, s); sys.exit(0)
            for x in t.split('class="predict-winner-box-x')[1:]:
                g = lambda p: (re.findall(p, x) or [''])[0]
                T = re.findall(r'schedule/([^"]+)"', x); p = re.findall(r'pred-col" style="font-weight:700;">([\d.]*)<', x); r = re.findall(r'class="rhe runs">(\d*)<', x); v = re.findall(r'pred-val">([^<]*)<', x); w = re.findall(r'lwp-val-1"> ?([\d.]+)%', x)
                if len(T) >= 2 and len(p) == 2: f.write('\t'.join([str(d), T[0], T[1], *p, *(r + ['', ''])[:2], *(v + ['', ''])[:2], *(w + [''])[:1]]) + '\n'); k += 1
            n += k; d += datetime.timedelta(days=1); time.sleep(4)
        print(y, n, flush=True)
if mode == 'tsi':
    import html
    f = open(OUT / 'tsi.tsv', 'w')
    for u in open('data/wcbb_vsin_urls.txt').read().split():
        s, t = get(u)
        if s in (403, 429): print('refused, stopping', s); break
        d = (re.findall(r'article:published_time" content="([^"]+)"', t) or [''])[0]; k = 0
        for i, tb in enumerate(re.findall(r'<table.*?</table>', t, re.S)):
            for tr in re.findall(r'<tr.*?</tr>', tb, re.S):
                c = [html.unescape(re.sub(r'<[^>]+>', '', x)).strip() for x in re.findall(r'<t[dh].*?</t[dh]>', tr, re.S)]
                if len(c) >= 4: f.write('\t'.join([d, u.rstrip('/').split('/')[-1], str(i), *c]) + '\n'); k += 1
        print(d[:10], k, flush=True); time.sleep(4)
if mode == 'inj':
    for n, u in {'espn_page.html': 'https://www.espn.com/womens-college-basketball/injuries', 'covers.html': 'https://www.covers.com/sport/basketball/wncaab/injuries',
                 'an.html': 'https://www.actionnetwork.com/ncaaw/injury-report', 'bigeast_news.html': 'https://www.bigeast.com/news/2025/12/12/general-big-east-to-provide-public-availability-reports-for-mens-and-womens-basketball.aspx',
                 'sec.html': 'https://www.secsports.com/reports', 'sec_w.html': 'https://www.secsports.com/wbbreports', 'bigten.html': 'https://bigten.org/wbb/article/blt6104802d73ee5b13/', 'big12.html': 'https://big12sports.com/sports/womens-basketball',
                 'tipoff.html': 'https://tipoffstatus.com/', 'rotowire.html': 'https://www.rotowire.com/wcbasketball/news.php?view=injuries'}.items():
        s, t = get(u); print(n, s, len(t), re.sub(r'\s+', ' ', (re.findall(r'<title[^>]*>(.*?)</title>', t, re.S) or [''])[0])[:120]); (OUT / n).write_text(t); time.sleep(3)
