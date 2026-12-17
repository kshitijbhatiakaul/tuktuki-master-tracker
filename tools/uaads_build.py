"""Build the public UA & Ads page: docs/ua-ads/index.html (the same page as the Claude dashboard) + docs/ua-ads/data.json.

  python3 tools/uaads_build.py

source/uaads/page.html is the Claude dashboard's page, unchanged. A small stand-in for the dashboard runtime
(window.dash) serves it the data from data/uaads/ and filters it by the page's date pickers in the browser.
"""
import csv, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data", "uaads")
OUTD = os.path.join(ROOT, "docs", "ua-ads")
exec(open(os.path.join(ROOT, "tools", "_theme_shim.py"), encoding="utf-8").read())  # THEME
REN = {"campaign_network": "campaign", "purchase count_events": "purchases", "purchase amount_revenue": "amount",
       "retention_rate_d1": "d1", "retention_rate_d7": "d7", "first_video_view_events": "v1",
       "third_video_view_complete_events": "v3", "4th video view_events": "v4", "fifth_video_view_complete_events": "v5",
       "6th video view_events": "v6", "7th video view_events": "v7", "8th video view_events": "v8", "10th video view_events": "v10"}
TEXT = {"day", "network", "campaign_network"}


def table(name):
    with open(os.path.join(D, name), newline="") as f:
        rows = list(csv.reader(f))
    head = rows[0]
    out = []
    for r in rows[1:]:
        out.append([v if h in TEXT else (round(float(v), 4) if v else 0) for h, v in zip(head, r)])
    for r in out:  # whole numbers without .0
        for i, v in enumerate(r):
            if isinstance(v, float) and v.is_integer():
                r[i] = int(v)
    return {"cols": [REN.get(h, h) for h in head], "rows": out}


def main():
    data = {"updated": open(os.path.join(D, "updated.txt")).read().strip(),
            "day_network": table("day_network.csv"), "ads": table("ads.csv"),
            "rates": json.load(open(os.path.join(D, "partner_rates.json"))),
            "rzp": json.load(open(os.path.join(D, "rzp.json"))) if os.path.exists(os.path.join(D, "rzp.json")) else None,
            "sc": json.load(open(os.path.join(D, "sharechat.json"))) if os.path.exists(os.path.join(D, "sharechat.json")) else None,
            "snap": table("snap.csv")["rows"] if os.path.exists(os.path.join(D, "snap.csv")) else None}
    os.makedirs(OUTD, exist_ok=True)
    with open(os.path.join(OUTD, "data.json"), "w") as f:
        json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
    page = open(os.path.join(ROOT, "source", "uaads", "page.html"), encoding="utf-8").read()
    shim = open(os.path.join(ROOT, "source", "uaads", "shim.js"), encoding="utf-8").read()
    html = f"""<!DOCTYPE html>
<html lang="en-IN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tuktuki UA &amp; Ads Command Center</title>
<style>{THEME}
.gh-bar{{font:12.5px var(--font-anthropic-sans);color:var(--color-fg-muted);max-width:1200px;margin:0 auto;padding:12px 16px 0;box-sizing:border-box;display:flex;flex-wrap:wrap;gap:8px 16px;justify-content:space-between}}
.gh-bar a{{color:inherit}}</style>
<script src="https://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js"></script>
<script>{shim}</script>
</head><body>
<div class="gh-bar"><span>Refreshed by GitHub about every 15 minutes · data as of <b id="gh-updated">…</b></span><span><a href="../">Master Tracker</a></span></div>
<div id="dash-root">
{page}
</div>
</body></html>"""
    with open(os.path.join(OUTD, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    os.makedirs(os.path.join(ROOT, "docs", "snap-connect"), exist_ok=True)
    open(os.path.join(ROOT, "docs", "snap-connect", "index.html"), "w").write(open(os.path.join(ROOT, "source", "snap-connect", "index.html")).read())
    print(f"built docs/ua-ads/ (data.json {os.path.getsize(os.path.join(OUTD, 'data.json')) // 1024} KB, data as of {data['updated']})")


if __name__ == "__main__":
    main()
