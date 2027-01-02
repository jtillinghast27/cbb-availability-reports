"""C7 halftime check for short-chat runs (same rule as the model chat's live_c7.py, Dec 30 2026).
Projections come from a Google Sheets read of '_CBB Model Projections'!A1:L300 (header row 1: ESPN GAME ID ... MM ... HM1)
instead of the morning archive file.
Usage: python3 live_c7_sheet.py <projections read .json> < <LIVE2H result .json>
ht_num = (MM - HM1) - 0.21*(h1m - HM1), h1m = home 1H margin; h2 = -sp2 (home expected 2H margin); play if |ht_num - h2| >= 5."""
import json, sys


def load_values(path):
    raw = open(path).read()
    i = raw.find('{')
    j = raw.find('[')
    starts = [k for k in (i, j) if k >= 0]
    obj, _ = json.JSONDecoder().raw_decode(raw[min(starts):])
    if isinstance(obj, dict):
        for k in ('values', 'valueRanges'):
            if k in obj:
                v = obj[k]
                if k == 'valueRanges':
                    v = v[0]['values']
                return v
        raise SystemExit('no values in ' + path)
    return obj


V = load_values(sys.argv[1])
h = [str(x).strip() for x in V[0]]
ix = {k: i for i, k in enumerate(h)}
for need in ('ESPN GAME ID', 'MM', 'HM1'):
    if need not in ix:
        raise SystemExit('missing column ' + need)
proj = {str(r[ix['ESPN GAME ID']]).strip(): r for r in V[1:] if r}
out = []
for r in json.load(sys.stdin).get('ht', []):
    gid, aw, hm, h1a, h1h, sp2 = str(r[0]), r[1], r[2], r[3], r[4], r[5]
    p = proj.get(gid)
    if not p or sp2 is None:
        continue
    try:
        mm = float(p[ix['MM']]); hm1 = float(p[ix['HM1']])
    except Exception:
        continue
    h1m = h1h - h1a; num = (mm - hm1) - 0.21 * (h1m - hm1); h2 = -float(sp2); d = num - h2
    if abs(d) >= 5:
        side = (hm if d > 0 else aw); line = (sp2 if d > 0 else -sp2)
        out.append(dict(code='C7', id=gid, game=f'{aw} @ {hm}', half=f'{aw} {h1a} - {hm} {h1h}', play=f'{side} {line:+g} (2H)',
                        why=f'model 2H number {num:+.1f} home vs line {h2:+.1f} (gap {abs(d):.1f})'))
print(json.dumps(out))
