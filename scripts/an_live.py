"""Save Action Network's public LIVE (in-game) men's college basketball lines with the game clock and score, for the
CBB model's live-betting study (owner Dec 28 2026 4:28 PM "build it"): minute-5/10/15 and media-timeout ideas can then
be graded on real in-game numbers. Public data only; no credentials.

One run polls the scoreboard every POLL seconds for RUN seconds (a GitHub run starts every 5 minutes, so each run covers
its own 5-minute slot at 1-minute resolution). For every game that is in progress or at halftime it writes a row ONLY when
something changed since the last row for that game (score, clock, period, status, or any book's live number).

Usage: python3 scripts/an_live.py [RUN_SECONDS] [POLL_SECONDS]   (defaults 270, 60)
Appends to anlive/<YYYYMMDD>.jsonl (Arizona date of the poll). Row: t (UTC ISO), id (AN game id), away, home (AN abbr),
st (status), rs (real_status), per, clk, sc [away, home], L {book: {period: {sp: [home spread, odds], ov: [total, odds],
mlh, mla}}} with only is_live entries (pre-game numbers are not stored; the model's line history has those).
Book ids: 15 consensus, 68/69/71/79/123 other books, 75/510 BetMGM (BetMGM is often missing in-game)."""
import datetime, json, pathlib, sys, time, urllib.request

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
      'Accept': 'application/json'}
BOOKS = '15,30,68,69,71,75,79,123,247,510,972,973,974'
URL = 'https://api.actionnetwork.com/web/v2/scoreboard/ncaab?bookIds={}&date={}&periods=event,firsthalf,secondhalf'
OUT = pathlib.Path('anlive'); OUT.mkdir(exist_ok=True)
RUN = int(sys.argv[1]) if len(sys.argv) > 1 else 270
POLL = int(sys.argv[2]) if len(sys.argv) > 2 else 60
AZ = datetime.timezone(datetime.timedelta(hours=-7))


def get(d):
    try:
        with urllib.request.urlopen(urllib.request.Request(URL.format(BOOKS, d), headers=UA), timeout=30) as r:
            return json.load(r)
    except Exception as e:
        print(d, 'FAILED', str(e)[:100]); return None


def live(arr, s):
    for o in arr or []:
        if o.get('side') == s and o.get('is_live'):
            return [o.get('value'), o.get('odds')]
    return None


def last_state():
    """Last row per game from today's file, so a new run does not repeat an unchanged row."""
    st = {}
    for f in sorted(OUT.glob('*.jsonl'))[-2:]:
        for line in f.read_text().splitlines():
            try:
                r = json.loads(line)
            except Exception:
                continue
            st[r['id']] = json.dumps({k: r[k] for k in r if k != 't'}, sort_keys=True)
    return st


state = last_state()
t_end = time.time() + RUN
polls = rows = 0
while True:
    now = datetime.datetime.now(datetime.timezone.utc)
    az = now.astimezone(AZ)
    # AN's date parameter is a US calendar date; late games (after 9 PM AZ = after midnight ET) stay on the earlier date,
    # so read today's and, before 4 AM AZ, yesterday's board
    days = [az.strftime('%Y%m%d')] + ([(az - datetime.timedelta(days=1)).strftime('%Y%m%d')] if az.hour < 4 else [])
    out = []
    for d in days:
        j = get(d)
        if not j:
            continue
        for g in j.get('games') or []:
            rs = g.get('real_status') or g.get('status')
            if g.get('status') != 'inprogress' and rs != 'halftime':
                continue
            tm = {t.get('id'): t.get('abbr') or t.get('full_name') for t in g.get('teams') or []}
            bs = g.get('boxscore') or {}
            L = {}
            for bk, m in (g.get('markets') or {}).items():
                B = {}
                for per, pm in (m or {}).items():
                    x = {'sp': live(pm.get('spread'), 'home'), 'ov': live(pm.get('total'), 'over'),
                         'mlh': live(pm.get('moneyline'), 'home'), 'mla': live(pm.get('moneyline'), 'away')}
                    x = {k: v for k, v in x.items() if v}
                    if x:
                        B[per] = x
                if B:
                    L[bk] = B
            r = {'id': g.get('id'), 'away': tm.get(g.get('away_team_id')), 'home': tm.get(g.get('home_team_id')),
                 'st': g.get('status'), 'rs': rs, 'per': bs.get('period'), 'clk': bs.get('clock'),
                 'sc': [bs.get('total_away_points'), bs.get('total_home_points')], 'L': L}
            sig = json.dumps(r, sort_keys=True)
            if state.get(r['id']) == sig:
                continue
            state[r['id']] = sig
            r = {'t': now.strftime('%Y-%m-%dT%H:%M:%SZ'), **r}
            out.append(r)
    if out:
        with open(OUT / (az.strftime('%Y%m%d') + '.jsonl'), 'a') as f:
            for r in out:
                f.write(json.dumps(r, separators=(',', ':')) + '\n')
        rows += len(out)
    polls += 1
    if time.time() + POLL > t_end:
        break
    time.sleep(POLL)
print('polls', polls, 'rows written', rows)
