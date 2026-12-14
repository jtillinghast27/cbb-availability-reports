"""Read the public men's basketball availability reports of the Missouri Valley, Atlantic 10,
Big East and Sun Belt (scripts/sunbelt.py) conferences and save them as data/availability.json.

Each conference page is opened in a headless browser the way a visitor opens it. MVC and A-10
embed an HD Intelligence report whose page loads its data as JSON; that JSON is kept as-is
(team, jersey number, player, status). The Big East report is read from its rendered table.
If a page cannot be read, that conference's previous data is kept unchanged. The file is only
rewritten when the report content changes.
"""
import asyncio
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from playwright.async_api import async_playwright

import sunbelt

OUT = "data/availability.json"
PAGES = {
    "MVC": {"url": "https://mvc-sports.com/sports/2025/12/27/MBB_1227251036.aspx", "kind": "hdi", "conf": "MVC"},
    "A10": {"url": "https://atlantic10.com/sports/2025/12/3/availability-reporting-mbb-current", "kind": "hdi", "conf": "A10"},
    "BigEast": {"url": "https://www.bigeast.com/sports/2025/11/26/2526_mbb_availability_reports.aspx", "kind": "table"},
}
TZ = {"ET": "America/New_York", "CT": "America/Chicago", "MT": "America/Denver", "PT": "America/Los_Angeles"}


def to_utc(day, clock, tz):
    """'2026-12-02', '18:00:00', 'CT' -> '2026-12-02T00:00:00Z' (UTC), or '' when unreadable."""
    try:
        local = datetime.strptime(f"{day} {clock[:5]}", "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(TZ[tz]))
        return local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:  # noqa: BLE001
        return ""


def split_name(raw):
    """' #10 Justin Curry' -> ('10', 'Justin Curry')."""
    m = re.match(r"^\s*#?\s*(\d{1,3})\s+(.+?)\s*$", raw or "")
    return (m.group(1), m.group(2)) if m else ("", (raw or "").strip())


def hdi_games(data, tz_default="CT"):
    games = []
    for gid, g in sorted((data or {}).items()):
        if not isinstance(g, dict):
            continue
        tz = g.get("conferenceTimeZone") or tz_default
        foot = g.get("footer") or {}
        teams = g.get("games") or []
        names = [t.get("teamDisplayName") or t.get("teamName") or "" for t in teams]
        players = []
        for t, team in zip(teams, names):
            for r in t.get("rows") or []:
                num, player = split_name(r.get("name"))
                players.append({"team": team, "number": num, "player": player, "status": (r.get("status") or "").strip()})
        games.append({
            "gameId": str(gid),
            "date": foot.get("date", ""), "time": foot.get("time", ""), "tz": tz,
            "startUtc": to_utc(foot.get("date", ""), foot.get("time", ""), tz),
            "location": foot.get("location", ""), "neutral": bool(g.get("gameNeutral")),
            "away": names[0] if len(names) > 0 else "", "home": names[1] if len(names) > 1 else "",
            "reportType": g.get("ReportType", ""),
            "publishDate": g.get("publishDate", ""), "postedTime": g.get("postedTime", ""),
            "postedUtc": to_utc(g.get("publishDate", ""), g.get("postedTime", ""), tz),
            "players": players,
        })
    return games


async def read_hdi(browser, name, cfg):
    ctx = await browser.new_context(viewport={"width": 1280, "height": 1600})
    page = await ctx.new_page()
    got = {}

    async def keep(resp):
        if "hdintelligence" in resp.url and resp.url.split("?")[0].endswith("/api/get-publish-public") and resp.status == 200:
            try:
                got["data"] = json.loads(await resp.text())
            except Exception as e:  # noqa: BLE001
                got["error"] = "bad JSON: " + str(e)[:80]

    page.on("response", lambda r: asyncio.ensure_future(keep(r)))
    try:
        await page.goto(cfg["url"], wait_until="domcontentloaded", timeout=45000)
        for _ in range(30):
            if "data" in got or "error" in got:
                break
            await page.wait_for_timeout(1000)
    finally:
        await ctx.close()
    if "data" not in got:
        raise RuntimeError(got.get("error") or "report data not received")
    return {"sourceUrl": cfg["url"], "games": hdi_games(got["data"])}


async def read_table(browser, name, cfg):
    ctx = await browser.new_context(viewport={"width": 1280, "height": 1600})
    page = await ctx.new_page()
    try:
        await page.goto(cfg["url"], wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(12000)
        frames = [f for f in page.frames if "hdintelligence" in (f.url or "") and "report" in (f.url or "").lower()]
        if not frames:
            raise RuntimeError("report frame not found")
        f = frames[0]
        text = (await f.inner_text("body")).strip()
        tables = await f.evaluate("""() => [...document.querySelectorAll('table')].map(t => ({
            head: [...t.querySelectorAll('thead th, tr:first-child th')].map(c => c.innerText.trim()),
            rows: [...t.querySelectorAll('tbody tr')].map(r => [...r.querySelectorAll('td')].map(c => c.innerText.trim()))}))""")
    finally:
        await ctx.close()
    players = []
    for t in tables:
        head = [h.lower() for h in t["head"]]
        col = lambda *keys: next((i for i, h in enumerate(head) if any(k in h for k in keys)), None)  # noqa: E731
        ti, pi, ni, oi, di = col("team"), col("player", "name"), col("number", "#"), col("opponent"), col("date")
        si = [i for i, h in enumerate(head) if any(k in h for k in ("status", "update", "report"))]
        if ti is None or pi is None or not si:
            continue
        for r in t["rows"]:
            if len(r) < len(head):
                continue
            num, player = split_name((r[ni] + " " + r[pi]) if ni is not None else r[pi])
            players.append({"team": r[ti], "number": num, "player": player, "status": r[si[-1]],
                            "opponent": r[oi] if oi is not None else "", "date": r[di] if di is not None else ""})
    out = {"sourceUrl": cfg["url"], "games": [], "players": players, "text": text[:4000]}
    if not players and not re.search(r"no .*games today|no reports today", text, re.I):
        out["note"] = "report shown but its table was not recognised; raw text kept for review"
    return out


async def main():
    prev = {}
    if os.path.exists(OUT):
        try:
            prev = json.load(open(OUT))
        except Exception:  # noqa: BLE001
            prev = {}
    conferences, problems = {}, []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for name, cfg in PAGES.items():
            try:
                reader = read_hdi if cfg["kind"] == "hdi" else read_table
                conferences[name] = await reader(browser, name, cfg)
            except Exception as e:  # noqa: BLE001
                problems.append(f"{name}: {str(e)[:160]}")
                if name in (prev.get("conferences") or {}):
                    conferences[name] = prev["conferences"][name]
        await browser.close()
    # Sun Belt: official PDFs (no browser needed); games older than 3 days drop out
    if os.environ.get("SUNBELT_ON") != "1":
        pass
    else:
      try:
        sb, sb_log = sunbelt.read((prev.get("conferences") or {}).get("SunBelt"))
        print("SunBelt", json.dumps(sb_log)[:1500])
        conferences["SunBelt"] = sb
      except Exception as e:  # noqa: BLE001
        problems.append(f"SunBelt: {str(e)[:160]}")
        if "SunBelt" in (prev.get("conferences") or {}):
            conferences["SunBelt"] = prev["conferences"]["SunBelt"]
    for msg in problems:
        print("::warning::" + msg)
    digest = hashlib.sha256(json.dumps(conferences, sort_keys=True).encode()).hexdigest()[:16]
    summary = {k: [(g["away"], g["home"], g["reportType"], sum(1 for x in g["players"] if x["status"] != "Available"))
                   for g in v.get("games", [])] for k, v in conferences.items()}
    print(json.dumps(summary))
    if digest == prev.get("contentHash"):
        print("No change in report content.")
        return
    os.makedirs("data", exist_ok=True)
    data = {"fetchedUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "contentHash": digest,
            "note": "Public conference availability reports; see each sourceUrl for the official report.",
            "conferences": conferences}
    with open(OUT, "w") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print("Wrote", OUT, digest)
    if len(problems) >= len(PAGES) + 1:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
