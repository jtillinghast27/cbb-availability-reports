"""Sun Belt men's basketball availability reports (official PDFs) -> conference entry for availability.json.

The Sun Belt posts each report as a PDF ("Initial" the day before, "Gameday" on game day) on its
public news story, which always points at the newest report. The PDF lists each team's players
with a status but no game, so each team is matched to that day's ESPN game to give away / home /
start time. Reports already read stay in the output for 3 days (the story only shows the newest).
"""
import io
import json
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

STORY = "https://sunbeltsports.org/news/2026/12/4/2026-27-mens-basketball-availability-report.aspx"
S3 = "https://s3.amazonaws.com/sidearm.sites/sunbeltsports.sidearmsports.com/documents/{y}/{m}/{d}/BKB_Availability_{kind}_{mmdd}.pdf"
UA = "Mozilla/5.0 (compatible; cbb-availability-reports/1.0; public conference reports)"
CT = ZoneInfo("America/Chicago")

# PDF team name -> ESPN team id (the 14 Sun Belt schools in 2026-27, from the sheet's team registry)
TEAMS = {
    "app state": "2026", "appalachian state": "2026", "appalachian st": "2026",
    "arkansas state": "2032", "arkansas st": "2032", "a-state": "2032",
    "coastal carolina": "324", "coastal": "324",
    "georgia southern": "290", "georgia state": "2247", "georgia st": "2247",
    "james madison": "256", "jmu": "256",
    "louisiana": "309", "ul lafayette": "309", "louisiana-lafayette": "309",
    "ulm": "2433", "ul monroe": "2433", "louisiana-monroe": "2433", "louisiana monroe": "2433",
    "marshall": "276", "old dominion": "295", "odu": "295",
    "south alabama": "6", "usa": "6", "southern miss": "2572", "southern mississippi": "2572",
    "louisiana tech": "2348", "la tech": "2348", "troy": "2653",
}
STATUS = r"(Available|Not Available|Out(?: for Season)?|Doubtful|Questionable|Probable|Game[- ]Time Decision|GTD|Day[- ]to[- ]Day)"
PLAYER = re.compile(r"^\s*(?:#?\d{1,2}\s+)?([A-Z][A-Za-z'.\-]+(?:\s+[A-Z][A-Za-z'.\-]+){0,3})\s+" + STATUS + r"\b", re.I)


def get(url, binary=False, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        b = r.read(8_000_000)
        lm = r.headers.get("Last-Modified", "")
        return (b if binary else b.decode("utf-8", "replace")), r.geturl(), lm


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9& -]", "", (s or "").lower().replace("’", "'"))).strip()


def team_of(line):
    n = norm(re.sub(r"\(.*?\)", "", line))
    n = re.sub(r"\s*(men'?s basketball|basketball|availability report|report)$", "", n).strip()
    return TEAMS.get(n)


def parse_pdf(data):
    from pypdf import PdfReader
    text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
    teams, cur = {}, None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        tid = team_of(line)
        if tid:
            cur = tid
            teams.setdefault(cur, {"name": line, "players": []})
            continue
        if cur is None or re.match(r"^(player|name)\b", line, re.I):
            continue
        # one line can hold two players when the two team tables sit side by side
        for m in re.finditer(r"(?:#?\d{1,2}\s+)?([A-Z][A-Za-z'.\-]+(?:\s+[A-Z][A-Za-z'.\-]+){0,3})\s+" + STATUS + r"\b(?:\s+(?:G|F|C|G/F|F/C|PG|SG|SF|PF|W))?", line):
            name, status = m.group(1).strip(), m.group(2).strip()
            if norm(name) in ("player", "status", "position"):
                continue
            teams[cur]["players"].append({"player": name, "status": status.title() if status.upper() != "GTD" else "GTD"})
    return text, teams


def espn_games(day):
    url = ("https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard"
           "?groups=50&limit=400&dates=" + day.strftime("%Y%m%d"))
    data = json.loads(get(url)[0])
    out = []
    for ev in data.get("events") or []:
        comp = (ev.get("competitions") or [{}])[0]
        side = {c.get("homeAway"): c.get("team") or {} for c in comp.get("competitors") or []}
        if "home" in side and "away" in side:
            out.append({"start": ev.get("date", ""), "away": side["away"], "home": side["home"]})
    return out


def report_links(now_ct):
    """Newest report from the public story, plus the expected file names for today / tomorrow."""
    links, story_note = [], ""
    try:
        html, final, _ = get(STORY)
        links += re.findall(r"https?://[^\"'\s<>]+BKB_Availability_[A-Za-z]+_\d{4}\.pdf", html)
        links += [final] if final.lower().endswith(".pdf") else []
        story_note = final
    except Exception as e:  # noqa: BLE001
        story_note = "story: " + str(e)[:100]
    for back in (0, 1):
        up = now_ct - timedelta(days=back)
        for game_day in (now_ct, now_ct + timedelta(days=1)):
            for kind in ("Gameday", "Initial"):
                links.append(S3.format(y=up.year, m=up.month, d=up.day, kind=kind, mmdd=game_day.strftime("%m%d")))
    seen, out = set(), []
    for u in links:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out, story_note


def game_day_of(url, now_ct):
    m = re.search(r"_(\d{2})(\d{2})\.pdf", url)
    if not m:
        return None
    d = datetime(now_ct.year, int(m.group(1)), int(m.group(2)), tzinfo=CT)
    if (d - now_ct).days > 200:
        d = d.replace(year=d.year - 1)
    return d


def read(prev_entry=None, now=None, test_url=None):
    now = now or datetime.now(timezone.utc)
    now_ct = now.astimezone(CT)
    keep = {}
    for g in (prev_entry or {}).get("games") or []:
        try:
            if datetime.strptime(g.get("startUtc", ""), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) > now - timedelta(days=3):
                keep[g["gameId"]] = g
        except Exception:  # noqa: BLE001
            pass
    links, story = ([test_url], "test") if test_url else report_links(now_ct)
    log, sched = {"story": story, "pdfs": []}, {}
    for url in links:
        try:
            data, final, lm = get(url, binary=True)
        except Exception as e:  # noqa: BLE001
            if test_url:
                log["pdfs"].append({"url": url, "error": str(e)[:80]})
            continue
        if not data.startswith(b"%PDF"):
            continue
        day = game_day_of(url, now_ct)
        if day is not None and day.date() < (now_ct - timedelta(days=1)).date() and not test_url:
            log["pdfs"].append({"url": url, "skipped": "old report"})
            continue
        kind = "Gameday" if "gameday" in url.lower() else "Initial" if "initial" in url.lower() else "Report"
        text, teams = parse_pdf(data)
        entry = {"url": url, "kind": kind, "teams": {k: len(v["players"]) for k, v in teams.items()}, "chars": len(text)}
        if not teams:
            entry["text"] = text[:600]
        log["pdfs"].append(entry)
        if day is None:
            continue
        key = day.strftime("%Y%m%d")
        if key not in sched:
            try:
                sched[key] = espn_games(day)
            except Exception as e:  # noqa: BLE001
                log["espn_" + key] = str(e)[:80]
                sched[key] = []
        try:
            posted = datetime.strptime(lm, "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=timezone.utc)
        except Exception:  # noqa: BLE001
            posted = now
        for g in sched[key]:
            ids = {g["away"].get("id"), g["home"].get("id")}
            if not ids & set(teams):
                continue
            gid = "SBC-" + key + "-" + "-".join(sorted(i for i in ids if i))
            players = []
            for tid in ids & set(teams):
                tname = g["away"]["location"] if g["away"].get("id") == tid else g["home"]["location"]
                players += [{"team": tname, "number": "", "player": p["player"], "status": p["status"]} for p in teams[tid]["players"]]
            old = keep.get(gid)
            if old and old.get("reportType") == "Gameday" and kind == "Initial":
                continue  # never replace a game-day report with the earlier initial one
            keep[gid] = {
                "gameId": gid, "date": day.strftime("%Y-%m-%d"), "time": "", "tz": "CT",
                "startUtc": g["start"].replace(":00Z", ":00Z") if g["start"].count(":") == 2 else g["start"][:16] + ":00Z",
                "location": "", "neutral": False,
                "away": g["away"].get("location", ""), "home": g["home"].get("location", ""),
                "reportType": kind, "publishDate": posted.astimezone(CT).strftime("%Y-%m-%d"),
                "postedTime": posted.astimezone(CT).strftime("%H:%M:%S"),
                "postedUtc": posted.strftime("%Y-%m-%dT%H:%M:%SZ"), "players": players, "pdfUrl": url,
            }
    entry = {"sourceUrl": STORY, "games": sorted(keep.values(), key=lambda g: g["gameId"])}
    return entry, log


if __name__ == "__main__":
    import sys
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    e, lg = read(test_url=arg if arg.startswith("http") else None)  # "discover" = normal run, prints only
    print(json.dumps(lg, indent=1)[:4000])
    print(json.dumps(e, indent=1)[:4000])
