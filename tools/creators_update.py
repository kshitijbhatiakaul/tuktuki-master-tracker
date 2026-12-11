"""Merge what the hourly Claude task read into data/creators/data.json (the Review Campaign creators page).

  python3 tools/creators_update.py --sheet sheet.txt          # Microsoft 365 connector text of the "Review Campaign" tab
  python3 tools/creators_update.py --ig reels.json            # {"<shortcode>": {"views":..,"likes":..,"comments":..,"reposts":..,"shares":..}}

- The sheet text is the connector's read of the workbook (a "## Sheet: Review Campaign" block of tab-separated rows).
  10-digit numbers (phone numbers) are blanked before publishing.
- Reels read in Chrome never overwrite a reel whose numbers came from Tuktuki's business account (via = "collab"):
  those are refreshed by the GitHub Action with full insights. A null in the input keeps the earlier value.
Prints what changed; writes nothing when nothing changed.
"""
import argparse, datetime, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "creators", "data.json")
NOW = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).isoformat(timespec="minutes")


def sheet_rows(text):
    i = re.search(r"## Sheet: Review Campaign", text, re.I)
    if not i:
        raise SystemExit("no 'Review Campaign' sheet in the text")
    lines = text[i.start():].split("\n")[1:]
    out = []
    for line in lines:
        if line.startswith("Formulas:") or line.startswith("## Sheet:"):
            break
        out.append([re.sub(r"(?<![\d/=_-])\d{10}(?![\d/&])", "", c) for c in line.split("\t")])
    while out and not any(c.strip() for c in out[-1]):
        out.pop()
    if len(out) < 2 or "influencer" not in out[0][0].lower():
        raise SystemExit("Review Campaign header not found - sheet layout changed?")
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--sheet")
    a.add_argument("--ig")
    args = a.parse_args()
    d = json.load(open(OUT)) if os.path.exists(OUT) else {}
    old = json.dumps(d, sort_keys=True)
    if args.sheet:
        rows = sheet_rows(open(args.sheet, encoding="utf-8").read())
        if rows != d.get("rows"):
            d["rows"], d["sheetAt"] = rows, NOW
            print(f"sheet: {len(rows) - 1} creators updated")
        else:
            print("sheet: no change")
    if args.ig:
        new = json.load(open(args.ig))
        ig = d.get("ig", {})
        n = 0
        for code, m in new.items():
            cur = ig.get(code, {})
            if cur.get("via") == "collab":
                continue
            merged = {**cur, **{k: v for k, v in m.items() if v is not None}, "via": "chrome", "at": NOW}
            if {k: v for k, v in merged.items() if k != "at"} != {k: v for k, v in cur.items() if k != "at"}:
                n += 1
            ig[code] = merged
        d["ig"] = ig
        if n:
            d["igAt"] = NOW
        print(f"reels: {n} changed")
    if json.dumps(d, sort_keys=True) != old:
        json.dump(d, open(OUT, "w"), ensure_ascii=False)
        print("data/creators/data.json written")


if __name__ == "__main__":
    main()
