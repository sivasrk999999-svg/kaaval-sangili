# காவல் சங்கிலி · Kaaval Sangili – HS Management (Thanjavur District Police)

Streamlit app for history-sheeter (HS) management: HS register with photo/address/cases, Dare officer nomination → visit → notebook → Inspector review,
visit entry with automatic IST date-time, photo / voice / video capture with Gemini text extraction, Tamil/English/Tanglish name search, map with
station limit and beats, official contacts (tap to call), reports in **PDF, Word and Excel**, and an audit log.

> ⚠ **This repository contains DUMMY data only.** Never commit real HS, CSR or station files, `.env` or `secrets.toml`.
> ⚠ **No login in the demo.** With `REQUIRE_LOGIN=0` anyone who has the link can read and edit everything and the audit log cannot prove who did what.
> Keep it on dummy data until `REQUIRE_LOGIN=1` (or the host's private-app sign-in plus an access passcode) is switched on. `DEMO_MODE=0` refuses to start without `REQUIRE_LOGIN=1`.

## Run locally
```bash
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # optional – keys; never commit
streamlit run app.py
python -m pytest -q tests
```
Demo: pick a role on the first screen (SP, DSP, Inspector, SHO, Writer, Dare officers, beat staff, Kumbakonam SHO). With `REQUIRE_LOGIN=1` the demo password is `demo123` for every dummy user (bcrypt-hashed in the DB).

## Configuration (Streamlit secrets or environment variables – never in code)
| Name | Meaning |
|---|---|
| `DEMO_MODE` | `1` dummy data re-seeded daily (default). `0` real deployment: no dummy data, needs `REQUIRE_LOGIN=1` |
| `REQUIRE_LOGIN` | `0` name/role picker (demo only). `1` user id + bcrypt password |
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_TIER` | Photo text / field extraction and voice/video transcript. No key = MOCK mode. Real-data mode only calls Gemini when `GEMINI_TIER=paid` |
| `GOOGLE_MAPS_API_KEY` | Live Google Maps (browser key, restrict by HTTP referrer + Maps JavaScript API). Blank = schematic map + Google Maps links (Navigate / map link need no key) |
| `DATABASE_URL` | Managed Postgres for the real version. Blank = local SQLite demo file (git-ignored) |

Create real users (hashed password, asked on the terminal): `python scripts/create_user.py sho1 "Name" "SHO" sho te`

## Features ↔ screens
Dashboard · HS register (Tanglish search, add/edit, cases, family, associates, financial tables, actions, house location) · Visit entry (auto date-time from the server,
GPS, photo/voice/video, AI text kept separate from the officer's correction, review tick before save) · Dare officers (tap officer → all their HS) · My Dare list ·
Dare nomination · Inspector review (sign / return) · Scan & extract · Map (beats, limit, fixed points, visit pins, distance from house, Navigate) · Contacts ·
Reports (12 types, filters, PDF/Word/Excel) · Settings · Audit log.

**Model Police Station modules** (`kaaval/station.py` rules, `kaaval/ui_station.py` screens):
* **UI pendency** – UI case list with IO, UI reason, next action + date, date-wise work done; RED = next action overdue, no work-done entry in 7 days, reason not written or no IO;
  age bands, reason-wise, IO-wise, monthly reduction target (% of UI on the 1st, set by SHO/Inspector), disposal (charge sheet / final report / transfer). Beat staff see only their own cases.
* **CCTV map** – camera points (owner, phone, cameras, road-facing, night vision, recording days, status, last check) on the beat map; *Nearest cameras* from a fixed point, HS house or phone GPS
  (for footage collection, short-retention cameras flagged); *Coverage gaps* = fixed points and A+/A HS houses with no working road-facing camera within 150 m; field check / add with GPS.
* **Case property** – seized bikes, cars etc. lying in the station: 5 stages (lying → owner traced → petition in court → order received → disposed), action list, hearing dates, staff, disposal mode.

## HS photos and full profile (11.12.2026)
HS detail → **📷 Photos**: camera or phone gallery (several at once), photo type Face front / side / Full body / House / Vehicle / Tattoo-mark / Other.
Each photo gets HS No, type, IST date-time, officer and GPS burned in; SHA-256 of the original is stored; the first face photo becomes the main photo (⭐ to change). Beat staff, Writer, SHO and Inspector can upload; only Writer/SHO/Inspector can delete (audit-logged). SP/DSP view only.
HS detail → **Full profile**: present address, landmark, GPS, mobile numbers, vehicles, income source, identification marks (Aadhaar last 4 digits only), MCU status, bond status/MC No/period,
associates, phone contacts (who he talks to), pending cases & court appearance, last 10 visits. A progress bar shows "Profile x/13" and what is missing; the register shows 📷 count and Profile x/13.
Reports: **HS Details Sheet with photos** (one HS, A–H, station layout with photo box + photo page) and **HS profile gaps** (station list of what is missing).
Photos are stored base64 in the database – fine for the demo; for real use move them to private India-region object storage.

## Camera, voice, video, Gemini
Menu → **Capture & AI** (or Visit entry / Scan & extract): photo (`st.camera_input` + file upload with phone camera), voice (`st.audio_input` + file upload), video (file upload, max 50 MB; Streamlit has no native video recorder – on a phone the file picker offers "Take video").
Top banner: orange **MOCK MODE** until `GEMINI_API_KEY` is in Secrets, green **Gemini connected** once it is (button *Test Gemini connection* makes one tiny real call). Errors from Google are shown in plain Tanglish.
Photos get date, time, GPS and HS burned in (not for document scans); every item stores SHA-256, IST time and GPS. Default model `gemini-3.8-flash` (change with `GEMINI_MODEL`).

## Reports
PDF: Noto Sans + Noto Sans Tamil embedded with HarfBuzz shaping (Tamil renders correctly), repeating table header, "Page X of Y".
Word: repeating header row, page fields, Tamil run font *Nirmala UI* (Windows font – not embedded in the .docx). Excel: clean tables, Station column, one sheet per section.
Every report carries *Generated by* and the automatic IST date-time; each generation and each download is written to the audit log.

## Known limits (honest list)
* Real Gemini calls, real Google Maps and a real Postgres database are **not tested** here (no keys / no DB). Code paths are unit-tested with fake clients and SQLite.
* Station limit / beats are dummy rectangles; the official map must be traced and loaded (see `geo/README.md`).
* Streamlit has no built-in phone GPS or video recorder: GPS uses `streamlit-js-eval` (browser permission), video is uploaded from the phone camera app. Manual coordinates are marked "manual".
* Check frequency A+/A 7, B 15, C 30 days is an assumption until the SP office confirms.
* Scope rules (station / sub-division / beat) are enforced in application code (`kaaval/core.py`), not by database row-level security.

## Hosting
Streamlit Community Cloud runs on servers outside India – use it **only for the dummy-data demo**. For real use, run the same app on a department / India-region server
(or a private app host) with `DEMO_MODE=0`, `REQUIRE_LOGIN=1`, India-region Postgres, https, and SP-office written permission. See `docs/Security_Note_Tanglish.md`.

## Load the real station HS list (CSV / Excel) – 11.12.2026
Real HS names/addresses/phones are **never committed** (this repository is public). They are loaded into the app database at runtime:
1. Fill the station list in the format of [`templates/hs_import_template.csv`](templates/hs_import_template.csv) (dummy rows – delete them). Excel `.xlsx` with the same header row also works.
   Columns: `station` (key `te` or name), `hs_no`, `hs_type` (Rowdy/Suspect/KD/MOB/DC/HO), `category` (A+/A/B/C), `name`, `alias`, `father`, `age`, `name_tamil`, `beat`, `address`,
   `status` (Present/Active, In jail, Absconding, Staying outside, Closed), `status_detail`, `bond_status`, `bond_ref`, `bond_from`, `bond_to`, `mcu_status`, `mcu_ref`,
   `dare_officer`, `dare_officer_phone`, `dare_user_id` (app user id, optional), `mobile`, `occupation`, `district_list`, `remarks`. Required: station, hs_no, category, name.
2. App → **Import HS list** (SP / SHO / Inspector) → upload → check the preview and errors → *Import*. Or on the PC: `python scripts/import_hs.py file.csv [--replace] [--dry-run]`.
3. Matching key = station + HS No: existing HS are updated (photos, visits, field details already entered are kept); new ones added. *Replace* removes HS of that station not in the file (e.g. the dummy demo HS).
4. Import works only with `REQUIRE_LOGIN=1`, or `LOCAL_ONLY=1` on the station's own PC (not on the internet). After an import the daily dummy re-seed stops; *Reset demo data* wipes it.

**Before real data goes on any cloud deploy:** SP's written permission, `REQUIRE_LOGIN=1` (better `DEMO_MODE=0` + real users via `scripts/create_user.py`), a private app / India-region database, and the file kept off GitHub (`.gitignore` blocks `*.csv`, `*.xlsx`, `*REAL*`).

## HS check only (SHO, 11.12.2026)
The app is only for HS checks. Menu: Dashboard · HS register (profile, photos, HS details PDF, MCU/bond per HS) · Visit entry (typed / voice / video notes) ·
Capture & AI (Gemini document/photo capture) · My Dare list · Dare officers · Dare nomination · Inspector review · Reports · Import HS list · Settings · Audit log.
Beat staff see only: Dashboard, HS register, Visit entry, Capture & AI, My Dare list.
Scan & extract, Map, Contacts, UI pendency, CCTV map and Case property are hidden. The code is kept; set `SHOW_EXTRA_MODULES=1` to show them again.
