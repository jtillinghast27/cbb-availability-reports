"""Save the referee crew (ESPN gameInfo.officials) of past men's D1 games for the CBB model's 2H LIVE study
(owner, Dec 24 2026: referee crews are listed once a game starts, so crew tendencies can feed live 2nd-half bets).
Public ESPN data only; no credentials.
Usage: python3 scripts/espn_officials.py SEASON [SEASON ...]
Reads data/officials_ids/<season>.txt (one ESPN game id per line) and appends to officials/<season>.tsv
(game_id, status, ref1|ref2|ref3 in ESPN's order). Game ids already in the file are skipped, so a cut-off run resumes."""
import concurrent.futures as cf, json, pathlib, sys, threading, time, urllib.request

UA = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}
SUM = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event={}'
OUT = pathlib.Path('officials'); OUT.mkdir(exist_ok=True)
lock = threading.Lock()


def one(gid):
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(SUM.format(gid), headers=UA), timeout=40) as r:
                s = json.load(r)
            offs = sorted((s.get('gameInfo') or {}).get('officials') or [], key=lambda o: o.get('order') or 9)
            names = [(o.get('displayName') or o.get('fullName') or '').replace('|', ' ').replace('\t', ' ').strip() for o in offs]
            return gid, 'ok', '|'.join(n for n in names if n)
        except Exception as e:
            if i == 3:
                return gid, 'err:' + str(e)[:60].replace('\t', ' '), ''
            time.sleep(3 * (i + 1))


for season in sys.argv[1:]:
    ids = [l.strip() for l in open(f'data/officials_ids/{season}.txt') if l.strip()]
    f = OUT / f'{season}.tsv'
    done = set()
    if f.exists():
        for l in f.read_text().splitlines():
            p = l.split('\t')
            if len(p) >= 2 and p[1] == 'ok': done.add(p[0])
    todo = [g for g in ids if g not in done]
    print(season, 'ids', len(ids), 'already', len(done), 'to fetch', len(todo), flush=True)
    t0 = time.time(); n = 0
    with open(f, 'a') as fh, cf.ThreadPoolExecutor(4) as ex:
        for gid, st, refs in ex.map(one, todo):
            with lock:
                fh.write(f'{gid}\t{st}\t{refs}\n'); n += 1
            if n % 500 == 0:
                fh.flush(); print(season, n, 'of', len(todo), f'{time.time()-t0:.0f}s', flush=True)
    print(season, 'done', n, f'{time.time()-t0:.0f}s', flush=True)
