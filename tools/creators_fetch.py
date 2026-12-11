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


GRAPH = "https://graph.facebook.com/v21.0/"


def gget(url, params):
    with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(params), timeout=60) as r:
        return json.load(r)


def instagram(rows):
    """Views, likes and comments of each creator's reel, read from Instagram (business discovery).
    Works for creator/business accounts; shares and saves are never public, so they stay with the sheet."""
    tok = os.environ.get("META_TOKEN")
    if not tok:
        print("instagram skipped: META_TOKEN not set - reel numbers stay as in the sheet")
        return None
    uid = os.environ.get("IG_USER_ID")
    if not uid:
        pages = gget(GRAPH + "me/accounts", {"fields": "instagram_business_account", "access_token": tok}).get("data", [])
        uid = next((p["instagram_business_account"]["id"] for p in pages if p.get("instagram_business_account")), None)
        if not uid:
            print("instagram skipped: no Instagram business account on this token")
            return None
    head = [str(h).strip().lower() for h in rows[0]]
    hc = next(i for i, h in enumerate(head) if "channel" in h)
    vc = next(i for i, h in enumerate(head) if "video link" in h)
    want = {}
    for r in rows[1:]:
        m = re.search(r"instagram\.com/(?:reel|reels|p)/([A-Za-z0-9_-]+)", str(r[vc]) if vc < len(r) else "")
        u = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", str(r[hc]) if hc < len(r) else "")
        if m and u:
            want.setdefault(u.group(1), set()).add(m.group(1))
    out = {}
    # 1) Reels posted as a Collab with Tuktuki (or by Tuktuki) sit in Tuktuki's own media: full insights incl. shares + saves.
    allc = {c for cs in want.values() for c in cs}
    url, params = GRAPH + uid + "/media", {"fields": "id,permalink", "limit": 100, "access_token": tok}
    for _ in range(10):
        page = gget(url, params)
        for it in page.get("data", []):
            c = re.search(r"/(?:reel|p)/([A-Za-z0-9_-]+)", it.get("permalink", ""))
            if c and c.group(1) in allc:
                try:
                    ins = gget(GRAPH + it["id"] + "/insights", {"metric": "views,reach,likes,comments,shares,saved", "access_token": tok})
                    v = {m["name"]: (m.get("values") or [{}])[0].get("value") for m in ins.get("data", [])}
                    out[c.group(1)] = {"views": v.get("views"), "reach": v.get("reach"), "likes": v.get("likes"), "comments": v.get("comments"),
                                       "shares": v.get("shares"), "saves": v.get("saved"), "via": "collab"}
                except urllib.error.HTTPError as e:
                    print("instagram insights failed:", json.load(e).get("error", {}).get("message", "")[:80])
        nxt = page.get("paging", {}).get("next")
        if not nxt:
            break
        url, params = nxt, {}
    print(f"instagram collab reels with full insights: {len(out)}")
    # 2) Everything else: public numbers from the creator's account (likes, comments, views where Instagram gives them).
    for user, codes in want.items():
        codes = {c for c in codes if c not in out}
        if not codes:
            continue
        for fields in ("permalink,like_count,comments_count,view_count", "permalink,like_count,comments_count"):
            try:
                q = f"business_discovery.username({user}){{media.limit(60){{{fields}}}}}"
                media = gget(GRAPH + uid, {"fields": q, "access_token": tok})["business_discovery"]["media"]["data"]
                break
            except urllib.error.HTTPError as e:
                media, err = None, json.load(e).get("error", {}).get("message", "")
        if media is None:
            print(f"instagram @{user}: not readable ({err[:80]})")
            continue
        for it in media:
            c = re.search(r"/(?:reel|p)/([A-Za-z0-9_-]+)", it.get("permalink", ""))
            if c and c.group(1) in codes:
                out[c.group(1)] = {"likes": it.get("like_count"), "comments": it.get("comments_count"), "views": it.get("view_count"), "via": "public"}
        print(f"instagram @{user}: {sum(1 for c in codes if c in out)} of {len(codes)} reels read")
    return out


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
    if d.get("rows"):
        try:
            g = instagram(d["rows"])
            if g:
                ig = {**d.get("ig", {}), **g}
                if ig != d.get("ig"):
                    d["ig"], d["igAt"] = ig, NOW.isoformat(timespec="minutes")
        except Exception as e:
            print("instagram failed:", e)
    if json.dumps(d, sort_keys=True) != old:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        json.dump(d, open(OUT, "w"), ensure_ascii=False)
        print("data/creators/data.json updated")


if __name__ == "__main__":
    main()
