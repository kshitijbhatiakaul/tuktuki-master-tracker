"""Refresh the tracker's Adjust data straight from Adjust's Reports Service API (used by the GitHub Action).

  ADJUST_API_TOKEN=... python3 tools/adjust_fetch.py

Each file keeps its own columns: the metric list is read from the file's header, so the output matches what the
tracker already expects (same metric slugs as the Adjust connector). Ranges run from each file's first date to yesterday (IST). A file is only replaced when
Adjust answers with the same columns; otherwise the old file is kept and the problem is printed.
"""
import csv, datetime, io, os, sys, urllib.error, urllib.parse, urllib.request

TOKEN = os.environ["ADJUST_API_TOKEN"]
APP = "92t2wuqhyrcw"  # Tuktuki Android
URL = "https://automate.adjust.com/reports-service/csv_report"
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
TODAY = datetime.datetime.now(IST).date()
YDAY = TODAY - datetime.timedelta(days=1)
# OEM + affiliate networks (Kshitij, 9 Dec 2026): any network whose name contains one of these (case-insensitive).
OEM_KEYS = ["xiaomi", "vivo", "oppo", "transsion", "samsung", "affiliate", "agami", "efra", "click2commission", "popbrain", "avow",
            "mintegral", "liftoff", "trafficstars", "advishwa", "admobs", "mediainfinity", "adsflicker", "performancelaunchpad",
            "appmonetize", "afflix", "subscription", "affinity"]  # affiliate subscription partners (Kshitij, 17 Dec 2026)
NORM = lambda x: "".join(ch for ch in x.lower() if ch not in " _-")  # match with spaces, _ and - removed

# file, dimension columns (in file order), extra filters
SETS = [
    ("behaviour/daily.csv", ["day"], {}),
    ("behaviour/events.csv", ["day"], {}),
    ("behaviour/cohorts.csv", ["day"], {}),
    ("behaviour/purchases.csv", ["day"], {}),
    ("behaviour/paycohort.csv", ["day"], {}),
    ("behaviour/channels.csv", ["month", "channel"], {}),
    ("behaviour/paychan.csv", ["month", "channel"], {}),
    ("behaviour/backcamp.csv", ["month", "campaign_network", "channel"], {}),
    ("behaviour/mau.csv", ["month"], {}),
    ("behaviour/chanday.csv", ["day", "channel"], {}),
    ("behaviour/funnel.csv", ["day"], {}),  # paywall funnel (events from 25 Nov 2026)
    ("behaviour/funnelchan.csv", ["day", "channel"], {}),
    ("oem/oem_monthly.csv", ["network", "month", "campaign_network"], {}),
    ("oem/oem_daily.csv", ["day", "network", "campaign_network"], {}),
]


def report(dims, metrics, start, end, extra):
    q = {"date_period": f"{start}:{end}", "dimensions": ",".join(dims), "metrics": ",".join(metrics),
         "app_token__in": APP, **extra}
    req = urllib.request.Request(URL + "?" + urllib.parse.urlencode(q), headers={"Authorization": "Bearer " + TOKEN})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read().decode("utf-8-sig")


def quality_only(got, head):
    """Retention and weighted quality metrics count only Performance, Influencer, Social Media and Organic installs
    (Kshitij, 21 Dec 2026): drop OEM, affiliate-install and affiliate-subscriber networks, then rebuild one row per day.
    Rates and per-user values are install-weighted; counts are summed."""
    h = got[0]
    if "network" not in h:
        return got
    ni, di = h.index("network"), h.index("day")
    idx = {c: h.index(c) for c in head}
    agg = {}
    for r in got[1:]:
        if not r or any(NORM(k) in NORM(r[ni]) for k in OEM_KEYS):
            continue
        a = agg.setdefault(r[di], {c: 0.0 for c in head if c != "day"})
        inst = float(r[idx["installs"]] or 0)
        for c in a:
            v = float(r[idx[c]] or 0)
            a[c] += v * inst if (c.startswith("retention_rate") or "per_user" in c) else v
    out = [head]
    for day in sorted(agg):
        a = agg[day]; inst = a["installs"]
        row = [day]
        for c in head[1:]:
            v = a[c]
            if c.startswith("retention_rate") or "per_user" in c:
                v = round(v / inst, 4) if inst else 0.0
            row.append(str(int(v)) if c != "installs" and v == int(v) and not (c.startswith("retention_rate") or "per_user" in c) else (str(int(v)) if c == "installs" else str(v)))
        out.append(row)
    return out


def main():
    bad = 0
    for rel, dims, extra in SETS:
        path = os.path.join(ROOT, rel)
        with open(path, newline="") as f:
            rows = list(csv.reader(f))
        head = rows[0]
        metrics = [c for c in head if c not in dims]
        tcol = "day" if "day" in dims else "month"
        ti = head.index(tcol)
        first = min(r[ti] for r in rows[1:] if r and r[ti])
        if rel == "oem/oem_daily.csv":  # current month only
            start, end = TODAY.replace(day=1) if TODAY.day > 1 else (YDAY.replace(day=1)), YDAY
        elif rel == "oem/oem_monthly.csv":  # full months up to the end of last month
            start, end = datetime.date.fromisoformat(first + "-01"), TODAY.replace(day=1) - datetime.timedelta(days=1)
        else:
            start = datetime.date.fromisoformat(first if tcol == "day" else first + "-01")
            end = YDAY
        qual = rel == "behaviour/cohorts.csv"  # quality cohort: Perf + Influencer + Social + Organic only (Kshitij, 21 Dec 2026)
        try:
            text = report(dims + ["network"] if qual else dims, metrics, start, end, extra)
        except urllib.error.HTTPError as e:
            print(f"!! {rel}: HTTP {e.code} {e.read()[:300]!r} - kept the old file"); bad += 1; continue
        except Exception as e:
            print(f"!! {rel}: {e} - kept the old file"); bad += 1; continue
        got = list(csv.reader(io.StringIO(text)))
        if qual and got:
            got = quality_only(got, head)
        if not got or got[0] != head:
            print(f"!! {rel}: unexpected columns {got[0][:6] if got else None} - kept the old file"); bad += 1; continue
        body = [r for r in got[1:] if r]
        if rel.startswith("oem/"):  # keep OEM and affiliate networks only
            ni = head.index("network")
            body = [r for r in body if any(NORM(k) in NORM(r[ni]) for k in OEM_KEYS)]
        if rel == "behaviour/backcamp.csv":  # keep the campaigns that actually brought users back
            i, j = head.index("reattributions"), head.index("reinstalls")
            body = [r for r in body if float(r[i] or 0) or float(r[j] or 0)]
        body.sort(key=lambda r: [r[head.index(d)] for d in dims])
        with open(path, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(head); w.writerows(body)
        print(f"{rel}: {len(body)} rows, {start} to {end}")
    sys.exit(1 if bad == len(SETS) else 0)


if __name__ == "__main__":
    main()
