"""Save Sportsbook Review's public men's college basketball 2nd-half odds pages (spread, total,
money line; opening and latest line for every book shown) so the CBB model has a history of real
2nd-half lines (owner, Dec 24 2026: 2H LIVE study). Sportsbook Review keeps only about a week of
these pages, so this runs daily. Public data only; no credentials.
Usage: python3 scripts/sbr_2h.py [YYYY-MM-DD ...]   (default: the last 3 days, Arizona time)
Writes sbr2h/<YYYY-MM-DD>.json (one file per date; rewritten only when the page has rows)."""
import datetime, json, pathlib, re, sys, time, urllib.request

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
                    'Chrome/131.0 Safari/537.36', 'Accept': 'text/html'}
URL = 'https://www.sportsbookreview.com/betting-odds/ncaa-basketball/{}/2nd-half/?date={}'
OUT = pathlib.Path('sbr2h')
ND = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def page(mk, d, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL.format(mk, d), headers=UA), timeout=40) as r:
                html = r.read().decode('utf-8', 'replace')
            m = ND.search(html)
            if not m:
                raise ValueError('no page data')
            pp = (json.loads(m.group(1)).get('props') or {}).get('pageProps') or {}
            return pp.get('oddsTables') or []
        except Exception as e:
            if i == tries - 1:
                print('  ', mk, d, 'FAILED', str(e)[:120]); return None
            time.sleep(4 * (i + 1))


def line(l):
    if not l: return None
    return {k: l.get(k) for k in ('homeSpread', 'awaySpread', 'total', 'homeOdds', 'awayOdds', 'overOdds', 'underOdds')}


az = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-7)))
dates = sys.argv[1:] or [(az - datetime.timedelta(days=i)).strftime('%Y-%m-%d') for i in (2, 1, 0)]
OUT.mkdir(exist_ok=True)
for d in dates:
    games = {}
    ok = True
    for mk in ('pointspread', 'totals', 'money-line'):
        t = page(mk, d)
        if t is None: ok = False; continue
        for tab in t:
            for g in (tab.get('oddsTableModel') or {}).get('gameRows') or []:
                v = g.get('gameView') or {}
                gid = str(v.get('gameId'))
                G = games.setdefault(gid, {'start': v.get('startDate'),
                                          'away': (v.get('awayTeam') or {}).get('fullName') or (v.get('awayTeam') or {}).get('name'),
                                          'home': (v.get('homeTeam') or {}).get('fullName') or (v.get('homeTeam') or {}).get('name'),
                                          'awayScore': v.get('awayTeamScore'), 'homeScore': v.get('homeTeamScore'),
                                          'status': v.get('gameStatusText'), 'books': {}})
                for o in g.get('oddsViews') or []:
                    if not o: continue
                    G['books'].setdefault(o.get('sportsbook'), {})[mk] = {'open': line(o.get('openingLine')), 'cur': line(o.get('currentLine'))}
        time.sleep(2)
    withb = sum(1 for g in games.values() if g['books'])
    print(d, 'games', len(games), 'with 2H lines', withb, '' if ok else '(a page failed)')
    f = OUT / f'{d}.json'
    if withb and (ok or not f.exists()):
        f.write_text(json.dumps({'date': d, 'saved': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
                                 'games': games}, separators=(',', ':'), sort_keys=True))
    time.sleep(2)
