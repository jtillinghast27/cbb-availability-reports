"""Start the owner's private women's sheet update when a BetMGM women's number, a final score or an official report changed.
At most one start every 10 minutes. Needs the repository secret WCBB_SHEET_TOKEN (may only start that one repo's workflows);
without it this does nothing. The token is never printed."""
import glob, hashlib, json, os, time, urllib.error, urllib.request

F = '/tmp/wcbb_ping.json'; tok = os.environ.get('WCBB_SHEET_TOKEN'); last = {}
if not tok: raise SystemExit(0)
for f in sorted(glob.glob('wlines/2*.jsonl'))[-3:]:
    for x in open(f):
        try: r = json.loads(x)
        except ValueError: continue
        L = r.get('L') or {}; m = L.get('510') or L.get('75')
        if m or r.get('sc'): last[r['id']] = [r.get('sc'), {k: v[:4] for k, v in (m or {}).items()}]
sig = hashlib.sha1((json.dumps(last, sort_keys=True) + (open('wlines/reports.jsonl').read() if os.path.exists('wlines/reports.jsonl') else '')).encode()).hexdigest()
try: st = json.load(open(F))
except Exception: st = {}
if st.get('sig') == sig or time.time() - st.get('t', 0) < 590: raise SystemExit(0)
q = urllib.request.Request('https://api.github.com/repos/jtillinghast27/sgpn-cbb-automation/actions/workflows/cbb-sheets-auth-test.yml/dispatches', method='POST',
                           data=json.dumps({'ref': 'main', 'inputs': {'wcbb': 'true'}}).encode(), headers={'Authorization': 'Bearer ' + tok, 'Accept': 'application/vnd.github+json', 'User-Agent': 'wcbb-lines'})
try:
    with urllib.request.urlopen(q, timeout=30) as r: print('sheet update started', r.status); json.dump({'sig': sig, 't': time.time()}, open(F, 'w'))
except urllib.error.HTTPError as e: print('::warning::sheet update not started: HTTP', e.code); json.dump({'sig': st.get('sig'), 't': time.time()}, open(F, 'w'))
except Exception as e: print('::warning::sheet update not started:', type(e).__name__)
