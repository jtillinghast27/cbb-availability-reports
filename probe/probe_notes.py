"""Read-only probe: how many D1 schools' newest game notes can the v2 finder reach? Prints a summary only."""
import collections
import concurrent.futures
import datetime
import json
import sys

from notes_find import find_notes, pdf_bytes

reg = json.load(open(sys.argv[1]))
today = datetime.date.today()


def one(r):
    team, tid, conf, news = r[:4]
    if not news.startswith("http"):
        return {"team": team, "res": "no site"}
    link, how, sched = find_notes(news, (), today, max_age=10)
    out = {"team": team, "conf": conf, "sched": sched[-70:], "how": how}
    if link:
        data, src = pdf_bytes(link)
        out["link"] = link[-90:]
        out["pdf"] = "ok %dKB" % (len(data) // 1024) if data else src
    return out


with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
    res = list(ex.map(one, reg))
c = collections.Counter()
for x in res:
    if x.get("pdf", "").startswith("ok"):
        c["notes PDF read (" + x["how"] + ")"] += 1
    elif x.get("link"):
        c["link found, PDF not read: " + x["pdf"]] += 1
    else:
        c[(x.get("how") or x.get("res", "?"))[:40]] += 1
for k, v in c.most_common():
    print("%4d  %s" % (v, k))
print(json.dumps({"by_conf_ok": collections.Counter(x["conf"] for x in res if x.get("pdf", "").startswith("ok"))}))
for x in res:
    print(json.dumps(x))
