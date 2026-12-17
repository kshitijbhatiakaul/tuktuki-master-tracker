# Refresh schedule

Everything except the admin panel is refreshed by the GitHub Action **"Daily workbook refresh"** (`.github/workflows/daily-refresh.yml`) — no Claude, no computer, no credits. It runs every hour from about 05:03 to 23:03 IST (GitHub may start a run late), whenever Claude pushes admin data, and on demand (Actions tab → Run workflow). Every run writes `data/_refresh_status.txt` (step results + last log lines), but a run commits only when some data actually changed.

Free-tier notes: the repo is public, so Actions minutes cost nothing; ~19 runs a day at ~5–10 min each, at most one commit and one Pages build per run (Pages allows ~10 builds an hour), and each commit adds only the changed lines.

| Data | How the Action gets it | Key (repo secret) |
|---|---|---|
| Business tracker, Influencer dashboard, Instagram workbook | OneDrive download (`tools/onedrive.py fetch`), Microsoft app "Tuktuki Tracker Sync", read-only Files.Read | `MS_REFRESH_TOKEN` (kept fresh with `GH_PAT`) |
| Daily Ads report (Meta, Google, ShareChat spend, recs, PM log) | Rebuilt daily from the Daily Ads Update's engine files on OneDrive with its own build.py (`tools/ads_rebuild.sh`); nothing is written back | same |
| Adjust: daily, events, cohorts, purchases, channels, MAU, OEM | Reports Service API (`tools/adjust_fetch.py`) | `ADJUST_API_TOKEN` |
| GA: daily, places/versions (BigQuery), monthly totals and breakdowns incl. age/gender/interests (GA Data API) | `tools/ga_fetch.py`, service account `tracker-read@claude-tuktuki.iam.gserviceaccount.com` | `GCP_SA_KEY` |
| YouTube (views, likes, comments, new videos) | YouTube Data API, channel @tuktuki_in (`tools/social_fetch.py`) | `YT_API_KEY` |
| Instagram (reach, views, interactions, new posts) | Instagram Graph API (`tools/social_fetch.py`) | `META_TOKEN` |
| Admin panel (viewing, subscriptions, series) | **Claude, every weekday** (~9:30 AM, or when the Mac comes online) — the behaviour routine pushes `data/behaviour/admin/` (Mondays also `source/behaviour.html`); the push starts the Action | — |

- If the OneDrive sign-in expires, run **Connect OneDrive** from the Actions tab. `GH_PAT` expires a year after it was created — make a new one the same way.
- Analysis columns of the Instagram / YouTube logs come from the Monday Instagram workbook; the API only refreshes the numbers and adds new posts.

# Weekdays (Claude — admin panel only)

The behaviour routine (Mac scheduled task, Mon–Fri; a hourly catch-up task restarts it if the Mac was off) refreshes the admin-panel data in `tuktuki-user-behaviour`, then here:
1. `cp ../tuktuki-user-behaviour/data/admin/* data/behaviour/admin/ && cp ../tuktuki-user-behaviour/source/dashboard.html source/behaviour.html`
2. Commit only those paths, `git pull --rebase`, push. Never commit `docs/` from Claude — the push starts the GitHub Action, which rebuilds and publishes.
3. Optionally republish the Claude artifact copy from a local `python3 build.py build` (not committed).

Building by hand: `python3 build.py build` (needs `openpyxl`, `beautifulsoup4`) writes `docs/index.html`.
`data/spend/pm_history.json` (Meta + Google spend Oct 2025 – Jun 2026) is fixed history. A new workbook sheet appears in `data/sheets/` automatically;
add it to `LAYOUT` in `build.py` to give it a tab.

## Influencer casting (how the Influencers pages read the sheets)

- The monthly casting sheets (Sep Casting Probables … January 2027) are the source of truth from September 2026.
  Their **Casting Status** column decides the section: "Casted" → **Cast**; "Not casted" / "Not Casted Yet" → **Approved, not cast**.
  A one-cell "Smaller Influencers" row switches the tier from Big Star to Influencer for the rows under it.
- Before September only the Casting sheet exists; its confirmed rows (a date, "Closed", "Shoot Done" or assets acquired) count as Cast.
- The Casting sheet also fills in character, coordinator, tier and trackable downloads for the same person within two months.
- Every count, cost and chart counts Cast people only; approved-not-cast quotes are shown but never added in.
- A new month's sheet needs one line in `ROSTER` in source/app.js (sheet id → month).

## Review Campaign creators page (`/creators/`)

Public page: https://kshitijbhatiakaul.github.io/tuktuki-master-tracker/creators/ — `source/creators/index.html` + `data/creators/data.json`, copied into `docs/creators/` by every Action run.
- `tools/creators_fetch.py` (hourly, in the same Action) reads the **Review Campaign** tab of Divya's *REVIEW FOR ARTIST* sheet through Graph and Adjust link clicks + installs for campaign `Review_Campaign` (ad group = series, creative = creator). 10-digit numbers are blanked before publishing.
- The sheet lives in Divya's OneDrive, so it needs **Files.Read.All**: run **Connect OneDrive** once (it now asks for that permission). Until then the Adjust half still refreshes and the sheet half keeps its last rows.
- Reel views, likes and comments come from Instagram itself (business discovery on each creator's account, using the same Meta key as the Instagram step). Until that key is added, the sheet's numbers are shown. Shares and saves are never public, so they stay with the sheet.
- Columns are matched by header name, so adding "Saves Received" or "Status" columns to the sheet is picked up automatically.
- **Hourly Claude task "Creators dashboard – hourly sheet + reels"** (~07:17–23:17 IST): reads the sheet through the Microsoft 365 connector (no OneDrive permission needed) and, when the Mac's Chrome is up, reads likes / comments / reposts / shares / views of reels that are *not* Collabs with @tuktuki_in; it merges them with `tools/creators_update.py` and pushes `data/creators/data.json` (the push starts this Action, which republishes the page). Collab reels are left to the Action (business-account insights, needs the Meta key).

## UA & Ads page (`/ua-ads/`)

Public page: https://kshitijbhatiakaul.github.io/tuktuki-master-tracker/ua-ads/ — the same page as the Claude dashboard "Tuktuki UA & Ads Command Center" (`source/uaads/page.html`), served by a small stand-in runtime (`source/uaads/shim.js`) that filters the data by the page's date pickers.
- **Every 15 minutes** the Action "UA & Ads refresh (15 min)" (`.github/workflows/ua-ads-refresh.yml`) pulls Adjust (`tools/uaads_fetch.py`: day × network since 1 Jul 2026, day × network × campaign for the last 120 days; only the last 10 days are asked for again each run), rebuilds `docs/ua-ads/` and pushes when the numbers changed. Uses `ADJUST_API_TOKEN`.
- **Razorpay per day** (for the Razorpay-adjusted amount) comes from the daily "TukTuki Revenue Report" emails, read by the hourly Action (`tools/rzp_fetch.py`, Mail.Read). It needs the OneDrive sign-in to include Mail.Read: run **Connect OneDrive** once. Until then that column shows —.
- Snapchat and ShareChat spend: see below.
- Partner rates: `data/uaads/partner_rates.json`. When the page changes in Claude, copy its `files/index.html` text to `source/uaads/page.html`.
- **ShareChat spend**: the hourly run copies the Daily Ads report's ShareChat file (`_engine/data/sc_camp.json`, one-day rows) to `data/uaads/sharechat.json`, so it is as fresh as the last Daily Ads report run.
- **Snapchat spend** (once connected): `tools/uaads_fetch.py` reads the Snapchat Marketing API every 15 minutes (ad account a12d4603…, time zone +05:00). Connect once:
  1. In Snapchat Business Manager → Business Details → OAuth Apps, create (or reuse) an app and add the redirect URI `https://kshitijbhatiakaul.github.io/tuktuki-master-tracker/snap-connect/`.
  2. Add repository secrets `SNAP_CLIENT_ID` and `SNAP_CLIENT_SECRET` (Settings → Secrets and variables → Actions).
  3. Open the snap-connect page, paste the Client ID, sign in and approve; copy the code it shows.
  4. Actions → **Connect Snapchat** → Run workflow → paste the code. It saves `SNAP_REFRESH_TOKEN`; each run keeps it fresh with `GH_PAT`.
- **Snapchat spend (current setup)**: a Claude scheduled task "Snapchat spend → UA & Ads page" reads the Snapchat ad account through the Snapchat connector every 3 hours (~6:47 AM – 9:47 PM IST, no Mac) and pushes `data/uaads/snap.csv`; the push reruns the 15-minute Action. The `SNAP_*` secrets route above stays available if a Snapchat API key is added later.
