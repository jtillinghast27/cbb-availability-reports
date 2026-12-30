# cbb-availability-reports

Reads the public men's basketball player availability reports that the Big East, Atlantic 10 and
Missouri Valley conferences publish on their own websites, and saves the listed statuses
(player, team, game, Out/Questionable/etc.) as plain data for a personal college basketball sheet.

- Public data only; every entry links back to the conference's official report.
- No credentials, keys or private data are stored here.

## How it works
- `scripts/read_reports.py` opens each conference's report page in a headless browser (as a visitor would)
  and saves the listed players and statuses to `data/availability.json` (game, teams, report type, posted
  time, player, jersey number, status, and the page it came from).
- `.github/workflows/read.yml` runs it every 15 minutes from 11 AM to 10:45 PM Arizona time and commits
  the file only when a report changes.

## Torvik team ratings
- `scripts/torvik_team.py` saves Torvik's public 2027 team ratings (`barttorvik.com/2027_team_results.json`) as
  `data/torvik_team_2027.txt` (one `team|record|adjoe|adjde|tempo` entry per team) for the sheet's morning model run.
- `.github/workflows/torvik.yml` runs it at 4:40 AM Arizona and on request, and commits only when the ratings change.

## Women's pre-game lines
- `scripts/wcbb_lines.py` saves public women's Division I pre-game lines, finals, Torvik's public women's projections
  (one request a day) and the time referee crews are first listed.
- `.github/workflows/wcbb-lines.yml` polls every 5 minutes from 4 AM to midnight Arizona and publishes to branch `wcbb-lines`
  only when something changed.
