"""Referee crew timing collector (owner Dec 31 2026 9:41 AM "yes": run the crew tracker on GitHub so it works without the
laptop; earlier in-browser tracker c6crew Dec 28-30). For every men's D1 game today / tomorrow (Arizona) it polls ESPN's
public game summary until the officials are listed and records WHEN they first appear.

Polling (one loop step a minute): 180-75 min before tip every 10 min, 75 min before to 40 min after tip EVERY MINUTE
(the browser tracker used 2-10 min steps, so its minutes came in 10-min steps; owner Dec 31: crews seem to land 50-60 min
out, catch them as fast as possible). Stops once a crew is listed.

Usage: python3 scripts/crew_timing.py [RUN_SECONDS]   (default 270)
State + output: crewtime/<YYYYMMDD>.json (Arizona date of the tip): {id: {name, tip, conf, hc, ac, neutral, tv, polls,
firstPoll, offAt, minBeforeTip, atFirstPoll, crew, firstPlay, noCrew}}. Public data only; no credentials."""
import datetime, json, pathlib, sys, time, urllib.request

UA = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}
SB = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?groups=50&limit=500&dates={}'
SUM = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event={}'
OUT = pathlib.Path('crewtime'); OUT.mkdir(exist_ok=True)
RUN = int(sys.argv[1]) if len(sys.argv) > 1 else 270
AZ = datetime.timezone(datetime.timedelta(hours=-7))


def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
            return json.load(r)
    except Exception as e:
        print('FAILED', url[-40:], str(e)[:80]); return None


def iso(t): return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def load(d):
    f = OUT / (d + '.json')
    return json.loads(f.read_text()) if f.exists() else {}


def save(d, S): (OUT / (d + '.json')).write_text(json.dumps(S, separators=(',', ':'), sort_keys=True))


def schedule(days, ST):
    for d in days:
        sb = get(SB.format(d))
        if not sb: continue
        S = ST.setdefault(d, load(d))
        for e in sb.get('events', []):
            c = e['competitions'][0]; G = S.setdefault(e['id'], {'polls': 0})
            h = next((x for x in c['competitors'] if x.get('homeAway') == 'home'), {})
            a = next((x for x in c['competitors'] if x.get('homeAway') == 'away'), {})
            G.update(name=e.get('shortName'), tip=e.get('date'), conf=bool(c.get('conferenceCompetition')), neutral=bool(c.get('neutralSite')),
                     hc=(h.get('team') or {}).get('conferenceId'), ac=(a.get('team') or {}).get('conferenceId'),
                     tv=','.join('/'.join(b.get('names') or []) for b in c.get('broadcasts') or []))


def main():
    t0 = time.time(); ST = {}; last_sched = 0
    while time.time() - t0 < RUN:
        now = time.time(); az = datetime.datetime.now(AZ)
        days = [az.strftime('%Y%m%d'), (az + datetime.timedelta(days=1)).strftime('%Y%m%d')]
        if now - last_sched > 1800 or not ST: schedule(days, ST); last_sched = now
        for d, S in ST.items():
            for gid, G in S.items():
                if G.get('offAt') or G.get('noCrew') or not G.get('tip'): continue
                T = datetime.datetime.strptime(G['tip'], '%Y-%m-%dT%H:%MZ').replace(tzinfo=datetime.timezone.utc).timestamp()
                m = (T - now) / 60
                if m > 180 or m < -40: continue
                step = 10 if m > 75 else 1
                if G.get('lastPoll') and now - G['lastPoll'] < step * 60 - 15: continue
                j = get(SUM.format(gid)); G['lastPoll'] = now
                if j is None: continue
                G['polls'] += 1; G.setdefault('firstPoll', iso(now))
                off = (j.get('gameInfo') or {}).get('officials') or []
                if off:
                    G.update(offAt=iso(now), minBeforeTip=round(m, 1), atFirstPoll=G['polls'] == 1,
                             crew=[o.get('displayName') or o.get('fullName') for o in off])
                pl = j.get('plays') or []
                if pl and not G.get('firstPlay'): G['firstPlay'] = pl[0].get('wallclock')
                if m < -35 and not off: G['noCrew'] = 1
                time.sleep(0.5)
        for d, S in ST.items(): save(d, S)
        time.sleep(max(5, 60 - (time.time() - now)))
    for d, S in ST.items(): save(d, S)
    n = sum(1 for S in ST.values() for G in S.values() if G.get('offAt'))
    print('crews listed so far:', n)


if __name__ == '__main__':
    main()
