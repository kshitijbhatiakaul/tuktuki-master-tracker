"""Review Campaign creators page (docs/creators/): refresh its data.json from Divya's REVIEW FOR ARTIST sheet and Adjust.

  python3 tools/creators_fetch.py     (needs MS_CLIENT_ID, MS_TENANT_ID, MS_REFRESH_TOKEN and the Adjust API key in the env)

- Sheet: the "Review Campaign" tab, read through Microsoft Graph. The file sits in Divya's OneDrive and is shared
  with Kshitij, so it needs the Files.Read.All permission: run "Connect OneDrive" once after this change. Until then
  the sheet part is skipped and the last rows are kept.
- Adjust: link clicks and installs for campaign Review_Campaign by ad group (series) and creative (creator), from
  1 Dec 2026 to today (IST).
Each part only replaces its own data when it succeeds; 10-digit numbers (phone numbers) are blanked before publishing.
"""
import datetime, io, json, os, re, urllib.error, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "creators", "data.json")
DRIVE = "b!kfFGft6xhECpoLt9ElaBjUDT33dNEEtMiGNys47OxxUBGmkEXLThQaEFjPO04qjZ"
ITEM = "01YBBHDBG55Q6HRRIJ55AIZHPDI57IBHFM"
TAB = "review campaign"
START = "2026-12-01"
APP = "92t2wuqhyrcw"
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
NOW = datetime.datetime.now(IST)


def cell(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.strftime("%-d %b")
    return re.sub(r"(?<![\d/=_-])\d{10}(?![\d/&])", "", str(v))


def sheet_rows():
    from openpyxl import load_workbook
    tenant, client = os.environ["MS_TENANT_ID"], os.environ["MS_CLIENT_ID"]
    form = urllib.parse.urlencode({"grant_type": "refresh_token", "client_id": client,
                                   "refresh_token": os.environ["MS_REFRESH_TOKEN"],
                                   "scope": "Files.Read.All offline_access"}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token", form)) as r:
            access = json.load(r)["access_token"]
    except urllib.error.HTTPError as e:
        raise SystemExit("sheet skipped: Files.Read.All not granted yet - run 'Connect OneDrive' once (" + json.load(e).get("error", "") + ")")
    req = urllib.request.Request(f"https://graph.microsoft.com/v1.0/drives/{DRIVE}/items/{ITEM}/content",
                                 headers={"Authorization": "Bearer " + access})
    with urllib.request.urlopen(req, timeout=120) as r:
        wb = load_workbook(io.BytesIO(r.read()), data_only=True, read_only=True)
    ws = next(w for w in wb.worksheets if w.title.strip().lower() == TAB)
    rows = [[cell(v) for v in row] for row in ws.iter_rows(values_only=True)]
    while rows and not any(rows[-1]):
        rows.pop()
    width = max((max((i for i, v in enumerate(r) if v), default=-1) for r in rows), default=-1) + 1
    return [r[:width] for r in rows]


def adjust_csv():
    q = {"date_period": f"{START}:{NOW.date()}", "dimensions": "campaign,adgroup,creative", "metrics": "installs,clicks",
         "app_token__in": APP, "utc_offset": "+05:30"}
    req = urllib.request.Request("https://automate.adjust.com/reports-service/csv_report?" + urllib.parse.urlencode(q),
                                 headers={"Authorization": "Bearer " + os.environ["ADJUST_API_TOKEN"]})
    with urllib.request.urlopen(req, timeout=300) as r:
        lines = r.read().decode("utf-8-sig").strip().splitlines()
    head = lines[0].split(",")
    order = ["campaign", "adgroup", "creative", "installs", "clicks"]
    out = [",".join(order)]
    for line in lines[1:]:
        c = dict(zip(head, line.split(",")))
        if "review" not in c.get("campaign", "").lower():
            continue
        out.append(",".join(c.get(k, "").split(".")[0] if k in ("installs", "clicks") else c.get(k, "") for k in order))
    return "\n".join(out) + "\n"


def main():
    d = json.load(open(OUT)) if os.path.exists(OUT) else {}
    old = json.dumps(d, sort_keys=True)
    try:
        rows = sheet_rows()
        if len(rows) > 1 and any("influencer" in str(h).lower() for h in rows[0]):
            if rows != d.get("rows"):
                d["rows"], d["sheetAt"] = rows, NOW.isoformat(timespec="minutes")
            print(f"sheet: {len(rows) - 1} rows")
        else:
            print("sheet: Review Campaign tab looks empty or changed - kept the last rows")
    except SystemExit as e:
        print(e)
    except Exception as e:
        print("sheet failed:", e)
    if os.environ.get("ADJUST_API_TOKEN"):
        try:
            a = adjust_csv()
            if a != d.get("adj"):
                d["adj"], d["adjAt"] = a, NOW.isoformat(timespec="minutes")
            print(f"adjust: {a.count(chr(10)) - 1} creatives")
        except Exception as e:
            print("adjust failed:", e)
    if json.dumps(d, sort_keys=True) != old:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        json.dump(d, open(OUT, "w"), ensure_ascii=False)
        print("data/creators/data.json updated")


if __name__ == "__main__":
    main()
