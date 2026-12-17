"""Razorpay revenue per day for the UA & Ads page, from the daily "TukTuki Revenue Report" emails (tuktuki.epl@gmail.com).

  MS_REFRESH_TOKEN=... python3 tools/rzp_fetch.py

Reads Kshitij's mailbox through Microsoft Graph (Mail.Read, read-only) with the same sign-in as the OneDrive step.
Writes data/uaads/rzp.json: [{data_date, razorpay, received}], newest first, the latest email per data date.
Until the sign-in includes Mail.Read (run "Connect OneDrive" once), it prints why and keeps the old file.
"""
import datetime, html, json, os, re, sys, urllib.error, urllib.parse, urllib.request

TENANT = os.environ["MS_TENANT_ID"]; CLIENT = os.environ["MS_CLIENT_ID"]
AUTH = f"https://login.microsoftonline.com/{TENANT}/oauth2/v2.0"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "uaads", "rzp.json")
MONTHS = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}


def main():
    req = urllib.request.Request(f"{AUTH}/token", urllib.parse.urlencode({
        "grant_type": "refresh_token", "client_id": CLIENT, "refresh_token": os.environ["MS_REFRESH_TOKEN"],
        "scope": "Mail.Read offline_access"}).encode())
    try:
        tok = json.load(urllib.request.urlopen(req))
    except urllib.error.HTTPError as e:
        print("Mail sign-in not ready (run 'Connect OneDrive' once to add Mail.Read):", e.read()[:300]); return 0
    since = (datetime.datetime.utcnow() - datetime.timedelta(days=21)).strftime("%Y-%m-%dT00:00:00Z")
    q = {"$filter": f"receivedDateTime ge {since} and from/emailAddress/address eq 'tuktuki.epl@gmail.com'",
         "$orderby": "receivedDateTime desc", "$top": "40", "$select": "subject,receivedDateTime,body"}
    url = "https://graph.microsoft.com/v1.0/me/messages?" + urllib.parse.urlencode(q)
    r = urllib.request.Request(url, headers={"Authorization": "Bearer " + tok["access_token"]})
    msgs = json.load(urllib.request.urlopen(r)).get("value", [])
    by = {}
    for m in msgs:
        if "revenue report" not in (m.get("subject") or "").lower():
            continue
        txt = html.unescape(re.sub(r"<[^>]+>", " ", (m.get("body") or {}).get("content") or ""))
        txt = re.sub(r"\s+", " ", txt)
        d = re.search(r"Showing data for\s+([A-Z][a-z]{2})\s+(\d{1,2}),\s+(\d{4})", txt)
        v = re.search(r"Revenue \(Razorpay\)\s*₹\s*([\d,]+(?:\.\d+)?)", txt)
        if not d or not v:
            continue
        day = datetime.date(int(d[3]), MONTHS[d[1]], int(d[2])).isoformat()
        rec = {"data_date": day, "razorpay": float(v[1].replace(",", "")), "received": m["receivedDateTime"]}
        if day not in by or by[day]["received"] < rec["received"]:
            by[day] = rec
    if not by:
        print("No Razorpay figures found - kept the old file"); return 0
    rows = sorted(by.values(), key=lambda x: x["data_date"], reverse=True)
    json.dump(rows, open(OUT, "w"), indent=0)
    print(f"rzp.json: {len(rows)} days, latest {rows[0]['data_date']} = {rows[0]['razorpay']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
