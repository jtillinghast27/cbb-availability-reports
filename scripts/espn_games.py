"""Save ESPN's public game summaries (box score + play-by-play) for finished men's D1 games, so the
CBB model can update the same night instead of waiting for the ~5 AM SportsDataverse files.
Usage: python3 scripts/espn_games.py [YYYYMMDD ...]   (default: yesterday and today, Arizona time)
Writes games/<YYYYMMDD>/<game_id>.json.gz (only games that are final) and games/<YYYYMMDD>/_scoreboard.json.gz."""
import datetime, gzip, json, pathlib, sys, time, urllib.request

UA = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}
SB = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?groups=50&limit=500&dates={}'
SUM = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event={}'
OUT = pathlib.Path('games')

def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                return json.load(r)
        except Exception as e:
            if i == tries - 1: raise
            time.sleep(3 * (i + 1))

az = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-7)))
dates = sys.argv[1:] or [(az - datetime.timedelta(days=1)).strftime('%Y%m%d'), az.strftime('%Y%m%d')]
new = 0
# Dec 26 (owner, tournament pairings): also save the scoreboards (no game files) for the next 2 days, so the model sees next-round
# events with one team filled in as soon as ESPN fills the slot
ahead = [(az + datetime.timedelta(days=i)).strftime('%Y%m%d') for i in (1, 2)] if not sys.argv[1:] else []
for d in ahead:
    try:
        sb = get(SB.format(d)); dd = OUT / d; dd.mkdir(parents=True, exist_ok=True)
        (dd / '_scoreboard.json.gz').write_bytes(gzip.compress(json.dumps(sb, separators=(',', ':')).encode()))
        print(d, 'scoreboard only, events', len(sb.get('events', [])))
    except Exception as e:
        print(d, 'scoreboard failed', e)
for d in dates:
    sb = get(SB.format(d)); dd = OUT / d; dd.mkdir(parents=True, exist_ok=True)
    (dd / '_scoreboard.json.gz').write_bytes(gzip.compress(json.dumps(sb, separators=(',', ':')).encode()))
    for ev in sb.get('events', []):
        st = (ev.get('status') or {}).get('type') or {}
        if not st.get('completed') or st.get('name') not in ('STATUS_FINAL', 'STATUS_FINAL_OT'):
            continue
        f = dd / f"{ev['id']}.json.gz"
        def _final(x):
            try: return x['header']['competitions'][0]['status']['type']['name'] in ('STATUS_FINAL', 'STATUS_FINAL_OT')
            except Exception: return False
        if f.exists():
            try:
                if _final(json.loads(gzip.decompress(f.read_bytes()))): continue
            except Exception: pass   # unreadable file: fetch again
            # Dec 29: the scoreboard can say final while the game summary still says in progress (Cornell @ Washington Dec 28 was
            # saved mid-game and never refreshed); such a file is fetched again until its own status is final
        s = get(SUM.format(ev['id']))
        if not (s.get('boxscore') or {}).get('players'): continue   # box score not posted yet; try next run
        if not _final(s): continue   # summary not final yet; try next run
        f.write_bytes(gzip.compress(json.dumps(s, separators=(',', ':')).encode())); new += 1
        time.sleep(0.3)
    print(d, 'events', len(sb.get('events', [])), 'saved', len(list(dd.glob('4*.json.gz'))))
print('new games', new)
