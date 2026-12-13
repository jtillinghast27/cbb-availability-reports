"""Game-notes discovery (v2, Dec 13 2026). Used by cbb_game_notes.py and by the read-only probe.

Finds the newest men's basketball game-notes PDF for a school:
 1. schedule pages: the path taken from the school's news URL (only when it is a sport slug, not a year)
    plus the usual Sidearm slugs (/sports/mens-basketball, /sports/mbball, /sports/mbkb, /sports/mbb);
 2. a direct notes link on the schedule page (per game), preferring the one near the opponent's name;
 3. otherwise a season "Game Notes" page linked from the schedule page (e.g. goshockers.com
    /sports/2026/10/19/mens-basketball-game-notes-2026-27.aspx), newest dated PDF on it;
 4. a Sidearm document viewer page is followed to the PDF file itself (cloudfront / S3 copy).
"""
import datetime
import re
import urllib.error
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (compatible; CBB-Sheet-GameNotes/1.1)"
SLUGS = ("mens-basketball", "mbball", "mbkb", "mbb", "m-baskbl")


def fetch(url, limit=4_000_000, binary=False, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read(limit)
            return r.status, (b if binary else b.decode("utf-8", "replace")), r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, (b"" if binary else ""), url
    except Exception as e:  # noqa: BLE001
        return 0, (b"" if binary else str(e)[:120]), url


def schedule_urls(news):
    u = urllib.parse.urlparse(news)
    base = "%s://%s" % (u.scheme or "https", u.netloc)
    out = []
    m = re.match(r"(/sports/(?!\d{4}/)[a-z0-9-]+)", u.path, re.I)
    if m and not re.search(r"women|wbb|wbball|wbkb", m.group(1), re.I):
        out.append(base + m.group(1) + "/schedule")
    for s in SLUGS:
        x = base + "/sports/" + s + "/schedule"
        if x not in out:
            out.append(x)
    return out


def _date(url):
    dm = re.search(r"/(20\d\d)/(\d{1,2})/(\d{1,2})/", url)
    if not dm:
        return None
    try:
        return datetime.date(int(dm.group(1)), int(dm.group(2)), int(dm.group(3)))
    except ValueError:
        return None


def _anchors(html):
    for m in re.finditer(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.I | re.S):
        yield m, m.group(1).replace("&amp;", "&"), re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(2))).strip()


WOMEN = re.compile(r"women|wbb|wbball|wbkb|wbask|softball|volley|football|baseball|hockey", re.I)


def direct_links(url, html, opp_names):
    cands = []
    for m, href, text in _anchors(html):
        if not re.search(r"notes", text + " " + href, re.I) or WOMEN.search(href + " " + text):
            continue
        if not re.search(r"\.pdf|/documents?/|/files?/", href, re.I):
            continue
        full = urllib.parse.urljoin(url, href)
        ctx = html[max(0, m.start() - 4000): m.start()].lower()
        near = any(n and n.lower() in ctx for n in opp_names)
        cands.append((near, _date(full) or datetime.date(1900, 1, 1), full, "direct"))
    return cands


def season_page_links(url, html):
    """Links to a season 'game notes' page (not a PDF), e.g. 'Game Notes' in the sport menu."""
    out = []
    for m, href, text in _anchors(html):
        if re.search(r"game ?notes", text, re.I) and not re.search(r"\.pdf", href, re.I) and not WOMEN.search(href + " " + text):
            if re.search(r"yearbook|athletics-game-notes-20(1|20|21)", href, re.I):
                continue
            full = urllib.parse.urljoin(url, href)
            if full not in out:
                out.append(full)
    return out[:2]


def pdfs_on_page(url, html, opp_names):
    cands = []
    for m, href, text in _anchors(html):
        if not re.search(r"\.pdf", href, re.I) or WOMEN.search(href + " " + text):
            continue
        if re.search(r"manual|annual|guide|brochure|donor|form|policy|media_guide|mediaguide|roster", href, re.I):
            continue
        full = urllib.parse.urljoin(url, href)
        d = _date(full)
        if not d:
            continue
        name = (full.rsplit("/", 1)[-1] + " " + text).lower().replace("_", " ")
        near = any(n and n.lower() in name for n in opp_names)
        cands.append((near, d, full, "season page"))
    return cands


def find_notes(news, opp_names=(), today=None, max_age=5):
    """Return (pdf_or_document_url, how, schedule_url) or (None, reason, schedule_url)."""
    today = today or datetime.date.today()
    tried = []
    for sched in schedule_urls(news):
        code, html, final = fetch(sched)
        tried.append((sched, code))
        if code != 200 or not html or "schedule" not in final.lower():
            continue
        cands = direct_links(final, html, opp_names)
        if not cands:
            for page in season_page_links(final, html):
                c2, h2, f2 = fetch(page)
                if c2 == 200 and h2:
                    cands += pdfs_on_page(f2, h2, opp_names)
        if not cands:
            return None, "no notes link", final
        cands.sort(key=lambda c: (c[0], c[1]), reverse=True)
        near, d, full, how = cands[0]
        if not near and (d.year == 1900 or (today - d).days > max_age):
            newest = max(cands, key=lambda c: c[1])
            if newest[1].year != 1900 and (today - newest[1]).days <= max_age:
                return newest[2], newest[3], final
            return None, "newest notes %s" % (d if d.year != 1900 else "undated"), final
        return full, how, final
    return None, "no schedule page " + ",".join("%s" % c for _, c in tried), ""


def pdf_bytes(link):
    """Fetch the PDF; follow a Sidearm document viewer page to the file."""
    code, data, final = fetch(link, 15_000_000, binary=True)
    if code == 200 and data[:5] == b"%PDF-":
        return data, link
    if code != 200 or not data:
        return None, "HTTP %s" % code
    page = data.decode("utf-8", "replace").replace("\\u002F", "/").replace("\\/", "/")
    fname = urllib.parse.unquote(link.split("?")[0].rsplit("/", 1)[-1]).lower()
    alts = [u for u in re.findall(r"https?://[^\"'\s<>]+?\.pdf", page, re.I) if fname and fname in urllib.parse.unquote(u).lower()]
    u = urllib.parse.urlparse(link)
    host = u.netloc.replace("www.", "")
    path = u.path
    if "/documents/" in path:
        tail = path[path.index("/documents/"):]
        alts += ["https://dxbhsrqyrr690.cloudfront.net/sidearm.nextgen.sites/%s%s" % (host, tail),
                 "https://s3.amazonaws.com/sidearm.nextgen.sites/%s%s" % (host, tail),
                 "https://s3.amazonaws.com/sidearm.sites/%s%s" % (host, tail),
                 link.replace("/documents/", "/documents/download/", 1)]
    seen = set()
    for alt in alts:
        if alt in seen:
            continue
        seen.add(alt)
        code, data, _ = fetch(alt, 15_000_000, binary=True)
        if code == 200 and data[:5] == b"%PDF-":
            return data, alt
    return None, "viewer page only"
