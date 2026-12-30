"""Save public women's college basketball pre-game lines (Action Network scoreboard), final scores, Torvik's public
women's projections and the time ESPN lists each referee crew, for a personal women's basketball sheet
(owner Dec 30 2026 "Yes you can build it. Only BetMGM for now"). Public data only; no credentials.

Usage: python3 scripts/wcbb_lines.py [RUN_SECONDS] [POLL_SECONDS]   (defaults 270, 300 = one poll)
Writes under wlines/:
  <YYYYMMDD>.jsonl   one row per game ONLY when something changed: t (UTC), id, d (board date), tip, st, away, home,
                     sc [away, home, away 1H, home 1H] once final, L {book: {G|H: [home spread, total, home ML, away ML,
                     home spread odds, away spread odds, over odds, under odds]}} with pre-game numbers only.
                     Books: 510 / 75 BetMGM, 15 consensus, 30 opener, 68 / 69 / 71 / 123 others.
  torvik.json        once a day: Torvik's projected points for games from today to three days out.
  crews.jsonl        first time ESPN shows a crew for a game with a line: t, espn id, tip, min_before, crew.
"""
import datetime, json, pathlib, re, sys, time, urllib.request

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
      'Accept': 'application/json'}
BOOKS = '15,30,68,69,71,75,123,510'
AN = 'https://api.actionnetwork.com/web/v2/scoreboard/ncaaw?bookIds={}&periods=event,firsthalf&date={}&division=D1'
TV = 'https://barttorvik.com/ncaaw/2027_super_sked.json'
EB = 'https://site.api.espn.com/apis/site/v2/sports/basketball/womens-college-basketball/scoreboard?dates={}&groups=50&limit=400'
ES = 'https://site.api.espn.com/apis/site/v2/sports/basketball/womens-college-basketball/summary?event={}'
OUT = pathlib.Path('wlines'); OUT.mkdir(exist_ok=True)
RUN = int(sys.argv[1]) if len(sys.argv) > 1 else 270
POLL = int(sys.argv[2]) if len(sys.argv) > 2 else 300
AZ = datetime.timezone(datetime.timedelta(hours=-7))
UTC = datetime.timezone.utc


def get(url, ua=UA, timeout=40):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=timeout) as r:
            return json.load(r)
    except Exception as e:
        print('FAILED', url.split('?')[0], str(e)[:100], flush=True)
        return None


def norm(s):
    return re.sub(r'[^a-z0-9]', '', (s or '').lower())


def side(arr, s, key):
    for o in arr or []:
        if o.get('side') == s and not o.get('is_live'):
            return o.get(key)
    return None


def lines(markets):
    L = {}
    for bk, m in (markets or {}).items():
        B = {}
        for per, k in (('event', 'G'), ('firsthalf', 'H')):
            p = (m or {}).get(per) or {}
            sp, to, ml = p.get('spread'), p.get('total'), p.get('moneyline')
            hs = side(sp, 'home', 'value')
            if hs is None and side(sp, 'away', 'value') is not None:
                hs = -side(sp, 'away', 'value')
            tv = side(to, 'over', 'value')
            if tv is None:
                tv = side(to, 'under', 'value')
            row = [hs, tv, side(ml, 'home', 'odds'), side(ml, 'away', 'odds'), side(sp, 'home', 'odds'),
                   side(sp, 'away', 'odds'), side(to, 'over', 'odds'), side(to, 'under', 'odds')]
            if any(v is not None for v in row[:4]):
                B[k] = row
        if B:
            L[bk] = B
    return L


def last_state():
    st = {}
    for f in sorted(OUT.glob('2*.jsonl'))[-4:]:
        for line in f.read_text().splitlines():
            try:
                r = json.loads(line)
            except Exception:
                continue
            st[r['id']] = json.dumps({k: r[k] for k in r if k != 't'}, sort_keys=True)
    return st


def torvik(today):
    f = OUT / 'torvik.json'
    if f.exists():
        try:
            if json.loads(f.read_text()).get('day') == today:
                return
        except Exception:
            pass
    if datetime.datetime.now(AZ).hour < 4:
        return
    mark = OUT / 'torvik_try.txt'                      # at most one request every 2 h, whatever happens
    if mark.exists() and time.time() - float(mark.read_text() or 0) < 7200:
        return
    mark.write_text(str(time.time()))
    j = get(TV, {'User-Agent': 'cbb-availability-reports (GitHub Actions; one request per day)', 'Accept': 'application/json'}, 90)
    if not j or len(j) < 4000:
        print('::warning::Torvik women file not available'); return
    lo = datetime.datetime.now(AZ).date(); G = []
    for g in j:
        try:
            d = datetime.datetime.strptime(g[1], '%m/%d/%y').date()
            if lo <= d <= lo + datetime.timedelta(days=3) and 20 < float(g[13]) < 150 and 20 < float(g[19]) < 150:
                G.append([d.isoformat(), g[8], g[14], round(float(g[13]), 2), round(float(g[19]), 2)])
        except Exception:
            continue
    f.write_text(json.dumps({'day': today, 'fetched': datetime.datetime.now(UTC).isoformat(timespec='seconds'), 'games': G}))
    print('Torvik games', len(G))


crew_done = set()
cf = OUT / 'crews.jsonl'
if cf.exists():
    crew_done = {json.loads(x)['espn'] for x in cf.read_text().splitlines() if x.strip()}


def crews(now, lined):
    """ESPN crew of games with a BetMGM line that tip within 75 minutes (or tipped up to 5 minutes ago)."""
    if not any(-5 <= (tip - now).total_seconds() / 60 <= 75 for tip, _, _ in lined):
        return
    j = get(EB.format(now.astimezone(AZ).strftime('%Y%m%d'))) or {}
    want = {frozenset((a, h)) for _, a, h in lined}
    for e in j.get('events') or []:
        c = e['competitions'][0]['competitors']; names = frozenset(norm(x['team'].get('displayName')) for x in c)
        tip = datetime.datetime.fromisoformat(e['date'].replace('Z', '+00:00')); left = (tip - now).total_seconds() / 60
        if names not in want or e['id'] in crew_done or not -5 <= left <= 75:
            continue
        o = ((get(ES.format(e['id'])) or {}).get('gameInfo') or {}).get('officials') or []
        n = [x.get('displayName') or x.get('fullName') for x in o]
        if n:
            crew_done.add(e['id'])
            with open(cf, 'a') as fh:
                fh.write(json.dumps({'t': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'espn': e['id'], 'tip': e['date'],
                                     'min_before': round(left), 'crew': n}) + '\n')


state = last_state(); t_end = time.time() + RUN; polls = rows = 0
while True:
    now = datetime.datetime.now(UTC); az = now.astimezone(AZ); lined = []
    torvik(az.date().isoformat())
    days = [az.date() + datetime.timedelta(days=k) for k in ((-1, 0, 1) if az.hour < 4 else (0, 1))]
    for d in days:
        ds = d.strftime('%Y%m%d'); j = get(AN.format(BOOKS, ds)); out = []
        for g in (j or {}).get('games') or []:
            tm = {t.get('id'): t.get('full_name') for t in g.get('teams') or []}
            aw, hm = tm.get(g.get('away_team_id')), tm.get(g.get('home_team_id')); st = g.get('status')
            r = {'id': g.get('id'), 'd': ds, 'tip': g.get('start_time'), 'st': st, 'away': aw, 'home': hm}
            L = lines(g.get('markets')) if st == 'scheduled' else {}
            if '510' in L or '75' in L:
                lined.append((datetime.datetime.fromisoformat(r['tip'].replace('Z', '+00:00')), norm(aw), norm(hm)))
            seen = r['id'] in state
            if st == 'scheduled' and L:
                r['L'] = L
            elif st == 'complete' and seen:
                b = g.get('boxscore') or {}
                r['sc'] = [b.get('total_away_points'), b.get('total_home_points'), b.get('total_away_firsthalf_points'), b.get('total_home_firsthalf_points')]
            elif not seen or st not in ('inprogress', 'postponed', 'cancelled'):
                continue
            sig = json.dumps(r, sort_keys=True)
            if state.get(r['id']) != sig:
                state[r['id']] = sig; out.append({'t': now.strftime('%Y-%m-%dT%H:%M:%SZ'), **r})
        if out:
            with open(OUT / (ds + '.jsonl'), 'a') as f:
                f.writelines(json.dumps(r, separators=(',', ':')) + '\n' for r in out)
            rows += len(out)
    crews(now, lined)
    polls += 1
    if time.time() + POLL > t_end:
        break
    time.sleep(POLL)
print('polls', polls, 'rows written', rows)
