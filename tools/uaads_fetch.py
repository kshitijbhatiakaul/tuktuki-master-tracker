"""Data for the UA & Ads page (docs/ua-ads/), refreshed every 15 minutes by .github/workflows/ua-ads-refresh.yml.

  ADJUST_API_TOKEN=... python3 tools/uaads_fetch.py

Two Adjust reports, IST days (utc_offset +05:30), same metric slugs as the Adjust connector:
  data/uaads/day_network.csv  day x network, from 1 Jul 2026 to today
  data/uaads/ads.csv          day x network x campaign, the last 120 days
  data/uaads/snap.csv         Snapchat ad account spend per day (only when the SNAP_* secrets are set)
Each run asks Adjust only for the last 10 days (retention and today's numbers are still moving) and keeps the older rows;
a missing file is fetched in full. A failed or odd answer keeps the old file.
"""
import csv, datetime, io, os, sys, urllib.error, urllib.parse, urllib.request

TOKEN = os.environ["ADJUST_API_TOKEN"]
APP = "92t2wuqhyrcw"  # Tuktuki Android
URL = "https://automate.adjust.com/reports-service/csv_report"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "uaads")
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
NOW = datetime.datetime.now(IST)
TODAY = NOW.date()
VV = ["first_video_view_events", "third_video_view_complete_events", "4th video view_events", "fifth_video_view_complete_events",
      "6th video view_events", "7th video view_events", "8th video view_events", "10th video view_events"]
BASE = ["installs", "cost", "purchase count_events", "purchase amount_revenue", "retention_rate_d1", "retention_rate_d7"]
SETS = [
    ("day_network.csv", ["day", "network"], BASE + VV, datetime.date(2026, 7, 1)),
    ("ads.csv", ["day", "network", "campaign_network"], BASE + VV, TODAY - datetime.timedelta(days=119)),
]
RECENT = 10


def report(dims, metrics, start, end):
    q = {"date_period": f"{start}:{end}", "dimensions": ",".join(dims), "metrics": ",".join(metrics),
         "app_token__in": APP, "utc_offset": "+05:30"}
    req = urllib.request.Request(URL + "?" + urllib.parse.urlencode(q), headers={"Authorization": "Bearer " + TOKEN})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read().decode("utf-8-sig")


SNAP_ACCOUNT = "a12d4603-ee5f-4406-8977-5efa3516bdf0"  # account time zone Asia/Yekaterinburg (+05:00)


def snap():
    """Snapchat spend per day (rupees) from the Marketing API, 31 days a call (Snapchat's limit)."""
    cid, sec, rt = (os.environ.get(k) for k in ("SNAP_CLIENT_ID", "SNAP_CLIENT_SECRET", "SNAP_REFRESH_TOKEN"))
    if not (cid and sec and rt):
        print("Snapchat: not connected yet (SNAP_CLIENT_ID / SNAP_CLIENT_SECRET / SNAP_REFRESH_TOKEN)"); return
    import json
    try:
        tok = json.load(urllib.request.urlopen(urllib.request.Request("https://accounts.snapchat.com/login/oauth2/access_token",
            urllib.parse.urlencode({"grant_type": "refresh_token", "client_id": cid, "client_secret": sec, "refresh_token": rt}).encode())))
    except urllib.error.HTTPError as e:
        print("!! Snapchat sign-in failed:", e.code, e.read()[:300]); return
    if tok.get("refresh_token") and tok["refresh_token"] != rt and os.environ.get("SNAP_RT_OUT"):
        open(os.environ["SNAP_RT_OUT"], "w").write(tok["refresh_token"])
    path = os.path.join(OUT, "snap.csv")
    old = {}
    if os.path.exists(path):
        with open(path, newline="") as f:
            old = {r[0]: r[1] for r in list(csv.reader(f))[1:] if r}
    first = datetime.date(2026, 7, 1)
    start = first if not old else TODAY - datetime.timedelta(days=RECENT - 1)
    got, d = {}, start
    try:
        while d <= TODAY:
            e = min(d + datetime.timedelta(days=31), TODAY + datetime.timedelta(days=1))
            q = urllib.parse.urlencode({"granularity": "DAY", "fields": "spend", "start_time": f"{d}T00:00:00+05:00", "end_time": f"{e}T00:00:00+05:00"})
            r = urllib.request.Request(f"https://adsapi.snapchat.com/v1/adaccounts/{SNAP_ACCOUNT}/stats?{q}", headers={"Authorization": "Bearer " + tok["access_token"]})
            a = json.load(urllib.request.urlopen(r, timeout=120))
            for t in a["timeseries_stats"][0]["timeseries_stat"]["timeseries"]:
                got[t["start_time"][:10]] = round((t["stats"].get("spend") or 0) / 1e6, 2)
            d = e
    except Exception as ex:
        print("!! Snapchat stats:", ex, "- kept the old file"); return
    rows = {**{k: v for k, v in old.items() if k < start.isoformat()}, **{k: str(v) for k, v in got.items()}}
    with open(path, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["day", "spend"]); w.writerows(sorted(rows.items()))
    print(f"snap.csv: {len(rows)} days ({len(got)} fetched)")


def main():
    os.makedirs(OUT, exist_ok=True)
    bad = 0
    for name, dims, metrics, first in SETS:
        path = os.path.join(OUT, name)
        head = dims + metrics
        old = []
        if os.path.exists(path):
            with open(path, newline="") as f:
                rows = list(csv.reader(f))
            if rows and rows[0] == head:
                old = rows[1:]
        start = first if not old else max(first, TODAY - datetime.timedelta(days=RECENT - 1))
        try:
            text = report(dims, metrics, start, TODAY)
        except urllib.error.HTTPError as e:
            print(f"!! {name}: HTTP {e.code} {e.read()[:300]!r} - kept the old file"); bad += 1; continue
        except Exception as e:
            print(f"!! {name}: {e} - kept the old file"); bad += 1; continue
        got = list(csv.reader(io.StringIO(text)))
        if not got or got[0] != head:
            print(f"!! {name}: unexpected columns {got[0][:6] if got else None} - kept the old file"); bad += 1; continue
        keep = [r for r in old if r and first.isoformat() <= r[0] < start.isoformat()]
        body = keep + [r for r in got[1:] if r]
        body.sort(key=lambda r: r[:len(dims)])
        with open(path, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(head); w.writerows(body)
        print(f"{name}: {len(body)} rows ({len(got) - 1} fetched for {start} to {TODAY})")
    snap()
    with open(os.path.join(OUT, "updated.txt"), "w") as f:
        f.write(NOW.strftime("%Y-%m-%dT%H:%M:%S+05:30") + "\n")
    sys.exit(1 if bad == len(SETS) else 0)


if __name__ == "__main__":
    main()
