"""Save Torvik's public 2027 team ratings as one line per team: name|record|adjoe|adjde|adjt."""
import datetime, json, pathlib, urllib.request

URL = 'https://barttorvik.com/2027_team_results.json'
out = pathlib.Path('data'); out.mkdir(exist_ok=True)
req = urllib.request.Request(URL, headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'})
with urllib.request.urlopen(req, timeout=40) as r:
    rows = json.load(r)
if len(rows) != 365:
    raise SystemExit(f'expected 365 teams, got {len(rows)}')
lines = []
for x in rows:
    name, rec, oe, de, t = x[1], x[3], float(x[4]), float(x[6]), float(x[44])
    if not (70 < oe < 150 and 70 < de < 150 and 50 < t < 90):
        raise SystemExit(f'implausible values for {name}')
    lines.append(f'{name}|{rec}|{oe:.3f}|{de:.3f}|{t:.3f}')
(out / 'torvik_team_2027.txt').write_text(';'.join(lines))
games = sum(int(a) + int(b) for a, b in (x[3].split('-') for x in rows)) // 2
(out / 'torvik_team_status.json').write_text(json.dumps({'fetched_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'), 'teams': len(lines), 'games': games}, indent=1))
print(len(lines), 'teams,', games, 'games')
