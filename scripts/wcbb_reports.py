"""Official women's basketball availability reports (SEC, ACC, Big Ten, Big 12, Big East), read around the times each
conference posts them and only while BetMGM lists a conference game (owner Dec 30 2026). Public pages; no credentials.

  python3 scripts/wcbb_reports.py due            prints the conferences that are due now (nothing = no page is opened)
  python3 scripts/wcbb_reports.py read SEC B10   opens each conference's public report viewer once and saves changes

Posting times: the evening before (all but the Big East, about 6:00-6:10 PM Arizona) and on game day a fixed time before tip;
a report still pending names its own time and is read again just after it.
Writes wlines/reports.jsonl (one row per game when its report changed) and wlines/reports_state.json (last look per conference)."""
import asyncio, datetime as dt, json, pathlib, re, sys
from zoneinfo import ZoneInfo

OUT = pathlib.Path('wlines'); LOG = OUT / 'reports.jsonl'; STATE = OUT / 'reports_state.json'
AZ = dt.timezone(dt.timedelta(hours=-7)); UTC = dt.timezone.utc
LEAD = {'ACC': 120, 'B10': 120, 'SEC': 90, 'B12': 90, 'BE': 180}      # game-day report: minutes before tip
VIEW = "https://app.hdintelligence.com/?source={0}&sport=Women%27s%20Basketball&conf={0}&type=report"
TZ = {'ET': 'America/New_York', 'CT': 'America/Chicago', 'MT': 'America/Denver', 'PT': 'America/Los_Angeles'}
norm = lambda s: re.sub(r'[^a-z0-9]', '', (s or '').lower())
ts = lambda s: dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
iso = lambda t: t.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def state():
    try: return json.loads(STATE.read_text())
    except Exception: return {}


def lined(now):
    """{conference: [tip, ...]} of conference games with a BetMGM line that have not tipped (next 36 hours)"""
    conf = json.loads(pathlib.Path('data/wcbb_confs.json').read_text()); last = {}
    for f in sorted(OUT.glob('2*.jsonl'))[-3:]:
        for x in f.read_text().splitlines():
            try: r = json.loads(x)
            except ValueError: continue
            last[r['id']] = r
    out = {}
    for r in last.values():
        c = conf.get(norm(r['home']))
        if c and c == conf.get(norm(r['away'])) and r['st'] == 'scheduled' and {'510', '75'} & set(r.get('L') or {}):
            tip = ts(r['tip'])
            if now < tip < now + dt.timedelta(hours=36): out.setdefault(c, []).append(tip)
    return out


def due(now):
    st = state(); out = []
    for c, tips in sorted(lined(now).items()):
        s = st.get(c) or {}; seen = ts(s['last']) if s.get('last') else dt.datetime(2026, 1, 1, tzinfo=UTC); pend = {ts(a): ts(b) for a, b in s.get('pending') or []}; want = False
        for tip in tips:
            eve = dt.datetime.combine(tip.astimezone(AZ).date() - dt.timedelta(days=1), dt.time(18, 15), AZ)
            at = tip - dt.timedelta(minutes=LEAD[c]); cps = ([] if c == 'BE' else [eve]) + [at + dt.timedelta(minutes=6)]
            if tip in pend: cps += [pend[tip] + dt.timedelta(minutes=m) for m in (6, 21, 45)]     # "pending" at the last look: the page itself says when to expect it
            want |= any(seen < p <= now for p in cps)
        if want: out.append(c)
    return out


def to_utc(day, clock, tz):
    try: return iso(dt.datetime.strptime(f'{day} {clock[:5]}', '%Y-%m-%d %H:%M').replace(tzinfo=ZoneInfo(TZ[tz])))
    except Exception: return ''


def games(data):
    out = []
    for gid, g in sorted((data or {}).items()):
        if not isinstance(g, dict): continue
        tz = g.get('conferenceTimeZone') or 'ET'; foot = g.get('footer') or {}; T = g.get('games') or []; pl = []
        names = [t.get('teamDisplayName') or t.get('teamName') or '' for t in T]
        for t, n in zip(T, names):
            for r in t.get('rows') or []:
                m = re.match(r'^\s*#?\s*(\d{1,3})\s+(.+?)\s*$', r.get('name') or '')
                pl.append([n, m.group(1) if m else '', m.group(2) if m else (r.get('name') or '').strip(), (r.get('status') or '').strip()])
        out.append({'g': str(gid), 'start': to_utc(foot.get('date', ''), foot.get('time', ''), tz), 'away': names[0] if names else '', 'home': names[1] if len(names) > 1 else '',
                    'type': g.get('ReportType', ''), 'posted': to_utc(g.get('publishDate', ''), g.get('postedTime', ''), tz), 'pl': pl})
    return out


async def read(confs):
    from playwright.async_api import async_playwright
    st = state(); last = {}
    if LOG.exists():
        for x in LOG.read_text().splitlines():
            r = json.loads(x); last[(r['c'], r['g'])] = {k: v for k, v in r.items() if k != 't'}
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for c in confs:
            page = await b.new_page(); got = {}
            async def keep(r):
                if r.url.split('?')[0].endswith('/api/get-publish-public') and r.status == 200:
                    try: got['d'] = json.loads(await r.text())
                    except Exception as e: got['e'] = str(e)[:80]
            page.on('response', lambda r: asyncio.ensure_future(keep(r)))
            try:
                await page.goto(VIEW.format(c), wait_until='domcontentloaded', timeout=45000)
                for _ in range(25):
                    if got: break
                    await page.wait_for_timeout(1000)
            except Exception as e: got.setdefault('e', str(e)[:120])
            await page.close(); now = iso(dt.datetime.now(UTC))
            if 'd' not in got: print(c, 'not read:', got.get('e') or 'no report data'); st.setdefault(c, {})['last'] = now; continue
            G = games(got['d']); new = []
            for g in G:
                r = {'c': c, **g}
                if last.get((c, g['g'])) != r: last[(c, g['g'])] = r; new.append({'t': now, **r})
            if new:
                with open(LOG, 'a') as f: f.writelines(json.dumps(r, separators=(',', ':')) + '\n' for r in new)
            st[c] = {'last': now, 'pending': [[g['start'], g['posted']] for g in G if 'pending' in g['type'].lower() and g['start'] and g['posted']]}
            print(c, len(G), 'games,', len(st[c]['pending']), 'pending,', len(new), 'changed,', sum(len(g['pl']) for g in G), 'players listed')
        await b.close()
    STATE.write_text(json.dumps(st, separators=(',', ':')))


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    if sys.argv[1] == 'due': print(' '.join(due(dt.datetime.now(UTC))))
    else: asyncio.run(read(sys.argv[2:]))
