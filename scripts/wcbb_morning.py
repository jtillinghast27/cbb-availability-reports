"""Start the owner's women's morning model once a day from the line loop (GitHub never fired its 6:05 AM schedule on Dec 31 2026).
Runs from 6:05 AM to 2 PM Arizona: does nothing once a run today finished or is still going; tries again (at most 3 starts a day) if it failed.
Needs the secret WCBB_SHEET_TOKEN; without it this does nothing. The token is never printed."""
import datetime, json, os, urllib.request

AZ = datetime.timezone(datetime.timedelta(hours=-7)); BASE = 'https://api.github.com/repos/jtillinghast27/sgpn-cbb-automation/actions/workflows/wcbb-model.yml/'


def due(now, runs):
    """now: aware time; runs: today's runs (status, conclusion). True = start one."""
    az = now.astimezone(AZ); m = az.hour * 60 + az.minute
    if not 365 <= m < 840 or az.date() >= datetime.date(2027, 4, 8): return False
    if any(r['status'] != 'completed' or r['conclusion'] == 'success' for r in runs): return False
    return len(runs) < 3


def main():
    tok = os.environ.get('WCBB_SHEET_TOKEN'); now = datetime.datetime.now(datetime.timezone.utc); day = now.astimezone(AZ).strftime('%Y-%m-%d')
    done = '/tmp/wcbb_model_' + day
    if not tok or os.path.exists(done) or not due(now, []): return
    H = {'Authorization': 'Bearer ' + tok, 'Accept': 'application/vnd.github+json', 'User-Agent': 'wcbb-lines'}
    try:
        since = now.astimezone(AZ).replace(hour=5, minute=30, second=0, microsecond=0).astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        with urllib.request.urlopen(urllib.request.Request(BASE + 'runs?per_page=20&created=%3E%3D' + since, headers=H), timeout=30) as r:
            runs = json.load(r)['workflow_runs']
        if any(x['conclusion'] == 'success' for x in runs): open(done, 'w').close(); return
        if due(now, runs):
            with urllib.request.urlopen(urllib.request.Request(BASE + 'dispatches', method='POST', data=json.dumps({'ref': 'main'}).encode(), headers=H), timeout=30) as r:
                print('morning model started', r.status)
    except Exception as e: print('::warning::morning model not started:', type(e).__name__, getattr(e, 'code', ''))


if __name__ == '__main__': main()
