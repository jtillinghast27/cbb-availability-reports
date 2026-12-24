"""Save Action Network's public men's college basketball scoreboard lines (full game, 1st half, 2nd half; spread,
total, money line for every book listed, plus halftime and final scores) for the CBB model's 2H LIVE study
(owner, Dec 24 2026). Public data only; no credentials.
Usage: python3 scripts/an_2h.py START END   (YYYYMMDD, inclusive) or a list of dates; default = yesterday (Arizona).
Writes an2h/<YYYYMMDD>.json."""
import datetime, json, pathlib, sys, time, urllib.request

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
      'Accept': 'application/json'}
BOOKS = '15,30,68,69,71,75,79,123,247,510,972,973,974'
URL = 'https://api.actionnetwork.com/web/v2/scoreboard/ncaab?bookIds={}&date={}&periods=event,firsthalf,secondhalf'
OUT = pathlib.Path('an2h'); OUT.mkdir(exist_ok=True)


def get(d, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL.format(BOOKS, d), headers=UA), timeout=40) as r:
                return json.load(r)
        except Exception as e:
            if i == tries - 1:
                print(d, 'FAILED', str(e)[:100]); return None
            time.sleep(5 * (i + 1))


def side(arr, s):
    for o in arr or []:
        if o.get('side') == s:
            return [o.get('value'), o.get('odds'), 1 if o.get('is_live') else 0]
    return None


a = sys.argv[1:]
if len(a) == 2 and len(a[0]) == 8 and len(a[1]) == 8 and a[0] < a[1]:
    d0 = datetime.datetime.strptime(a[0], '%Y%m%d'); d1 = datetime.datetime.strptime(a[1], '%Y%m%d')
    dates = [(d0 + datetime.timedelta(days=i)).strftime('%Y%m%d') for i in range((d1 - d0).days + 1)]
elif a:
    dates = a
else:
    az = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-7)))
    dates = [(az - datetime.timedelta(days=1)).strftime('%Y%m%d')]
for d in dates:
    j = get(d)
    if j is None: continue
    games = []
    for g in j.get('games') or []:
        ls = (g.get('boxscore') or {}).get('linescore') or []
        tm = {t.get('id'): t.get('full_name') for t in g.get('teams') or []}
        row = {'id': g.get('id'), 'start': g.get('start_time'), 'status': g.get('status'),
               'away': tm.get(g.get('away_team_id')), 'home': tm.get(g.get('home_team_id')),
               'ls': [[x.get('id'), x.get('away_points'), x.get('home_points')] for x in ls], 'b': {}}
        for bk, m in (g.get('markets') or {}).items():
            B = {}
            for per, pm in (m or {}).items():
                B[per] = {'sp': side(pm.get('spread'), 'home'), 'spa': side(pm.get('spread'), 'away'),
                          'ov': side(pm.get('total'), 'over'), 'un': side(pm.get('total'), 'under'),
                          'mlh': side(pm.get('moneyline'), 'home'), 'mla': side(pm.get('moneyline'), 'away')}
            row['b'][bk] = B
        games.append(row)
    n2 = sum(1 for g in games if any('secondhalf' in B for B in g['b'].values()))
    print(d, 'games', len(games), 'with 2H lines', n2, flush=True)
    if games:
        (OUT / f'{d}.json').write_text(json.dumps({'date': d, 'games': games}, separators=(',', ':')))
    time.sleep(1.5)
