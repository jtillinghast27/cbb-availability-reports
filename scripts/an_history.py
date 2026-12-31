"""BetMGM line history snapshot from Action Network (owner Dec 31 2026 9:41 AM: the daily opener log must not wait for the
laptop). Action Network deletes a game's BetMGM history once the game is over, so this saves it while the game is still
upcoming. Same content as the browser script rr13/an_snapshot.js: per game, every BetMGM history entry for the full game and
first half (spread / total / moneyline, each side: [value, odds, updated_at]).

Usage: python3 scripts/an_history.py [YYYYMMDD ...]   (default: today and tomorrow, Arizona time)
Writes anhist/<YYYYMMDD>.json: {game_id: {away, home, start, '<period>.<market>.<side>': [[value, odds, updated_at], ...]}}.
Re-runs MERGE: entries already saved are kept (a game that has started and lost its history keeps the saved copy) and
new entries are added. Public data only; no credentials."""
import datetime, json, pathlib, sys, time, urllib.request

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
      'Accept': 'application/json'}
SB = 'https://api.actionnetwork.com/web/v2/scoreboard/ncaab?periods=event,firsthalf&bookIds=510&date={}'
HI = 'https://api.actionnetwork.com/web/v2/markets/event/{}/history?bookIds=510&periods=event,firsthalf'
OUT = pathlib.Path('anhist'); OUT.mkdir(exist_ok=True)
AZ = datetime.timezone(datetime.timedelta(hours=-7))


def get(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return json.load(r)
        except Exception as e:
            err = str(e)[:100]; time.sleep(3 * (i + 1))
    print('FAILED', url[-60:], err); return None


def snap(d):
    f = OUT / (d + '.json'); old = json.loads(f.read_text()) if f.exists() else {}
    sb = get(SB.format(d))
    if sb is None: return None
    n = add = 0
    for g in sb.get('games') or []:
        tm = {t['id']: t.get('full_name') for t in g.get('teams') or []}
        gid = str(g['id']); rec = old.setdefault(gid, {})
        rec.update(away=tm.get(g.get('away_team_id')), home=tm.get(g.get('home_team_id')), start=g.get('start_time'))
        h = get(HI.format(gid)); n += 1
        if not h: continue
        b = h.get('510') or {}
        for per in ('event', 'firsthalf'):
            for mk in ('spread', 'total', 'moneyline'):
                for o in (b.get(per) or {}).get(mk) or []:
                    k = per + '.' + mk + '.' + str(o.get('side'))
                    have = {x[2] for x in rec.get(k, [])}
                    for x in o.get('history') or []:
                        e = [x.get('value'), x.get('odds'), x.get('updated_at')]
                        if e[2] not in have: rec.setdefault(k, []).append(e); have.add(e[2]); add += 1
                    rec[k].sort(key=lambda e: e[2] or '') if k in rec else None
        time.sleep(0.4)
    f.write_text(json.dumps(old, separators=(',', ':'), sort_keys=True))
    print(d, 'games', n, 'new entries', add, 'stored games', len(old))
    return n


if __name__ == '__main__':
    az = datetime.datetime.now(AZ)
    days = sys.argv[1:] or [az.strftime('%Y%m%d'), (az + datetime.timedelta(days=1)).strftime('%Y%m%d')]
    for d in days: snap(d)
