#!/usr/bin/env bash
# Rebuild the Daily Ads report workbook from the engine files the Daily Ads Update saves to OneDrive every weekday
# (data/, history/, judgement/ ...), using the report's own build.py. Read-only on OneDrive: nothing is written back.
# Usage: tools/ads_rebuild.sh <staged folder>   (the staged folder holds the downloaded top-level workbooks)
set -euo pipefail
S="$1"; E=/tmp/eng; REPO="$(cd "$(dirname "$0")/.." && pwd)"
rm -rf "$E"; mkdir -p "$E"
python3 "$REPO/tools/onedrive.py" engine "$E"
cp "$S/Updated Tuktuki Meta Daily Report.xlsx" "$E/prev.xlsx"
cd "$E"
python3 - <<'PY'
import json
c = json.load(open("config.json")); s = json.load(open("state.json"))
c["output_path"] = "/tmp/eng/out.xlsx"
c["end_date"] = s["last_end_date"]
c.setdefault("latest_days", [s["last_end_date"]])
if c["latest_days"][-1] != s["last_end_date"]:
    c["latest_days"] = [s["last_end_date"]]
json.dump(c, open("config.json", "w"))
print("Daily Ads data up to", s["last_end_date"], "(last run", s.get("last_run_label"), ")")
PY
mkdir -p raw raw_adj raw_adj_all raw_plat
python3 pm.py extract prev.xlsx history/pm_store.json
python3 build.py
test -s out.xlsx
cp out.xlsx "$S/Updated Tuktuki Meta Daily Report.xlsx"
cp data/adset_meta.json data/ads_hist.json "$S/engine/" 2>/dev/null || true
# ShareChat spend per day and campaign for the UA & Ads page (the report saves it each run)
python3 - "$REPO/data/uaads/sharechat.json" <<'PY' || echo "!! ShareChat spend not saved"
import json, sys
rows = [{"day": r["frm"], "campaign": r["camp"], "spend": r.get("spend") or 0}
        for r in json.load(open("/tmp/eng/data/sc_camp.json")) if r.get("frm") and r["frm"] == r.get("to")]
rows.sort(key=lambda r: (r["day"], r["campaign"]))
json.dump(rows, open(sys.argv[1], "w"), separators=(",", ":"))
print("ShareChat spend days:", len({r["day"] for r in rows}), "latest", max(r["day"] for r in rows))
PY
echo "Daily Ads workbook rebuilt from the engine files"
