"""HS bulk import from CSV / Excel (real station HS list -> app database at runtime).

Real data NEVER goes into git: the station keeps its CSV/Excel on the office PC and uploads it in the app
(Settings -> 'Import HS list') or loads it with scripts/import_hs.py. Template with DUMMY rows: templates/hs_import_template.csv.

Matching key = station + HS No. An existing HS is updated (visits, photos and actions are kept); a new HS is added.
Optional 'replace' removes HS of that station that are NOT in the file (e.g. the dummy demo HS) with their checks/photos/actions."""
import csv, hashlib, io, json, re
from . import db
from .config import STATIONS, GRADES, secret, require_login, now_ist

COLUMNS = ["station", "hs_no", "hs_type", "category", "name", "alias", "father", "age", "name_tamil", "beat", "address", "status", "status_detail",
           "bond_status", "bond_ref", "bond_from", "bond_to", "mcu_status", "mcu_ref", "dare_officer", "dare_officer_phone", "dare_user_id",
           "mobile", "occupation", "district_list", "remarks"]
REQUIRED = ["station", "hs_no", "category", "name"]
HS_TYPES = ["Rowdy", "Suspect", "KD", "MOB", "DC", "HO"]
STATUSES = ["Active", "In jail", "Absconding", "Staying outside", "Closed"]
ALIASES = {"hsno": "hs_no", "hs_number": "hs_no", "cat": "category", "grade": "category", "type": "hs_type", "tamil_name": "name_tamil",
           "present_status": "status", "phone": "mobile", "mobiles": "mobile", "dare_officer_cell": "dare_officer_phone", "father_name": "father", "parentage": "father"}
EXTRA_KEYS = {"hs_type": "hs_type", "status_detail": "status_detail", "bond_status": "bond_status", "bond_ref": "bond_ref", "bond_from": "bond_from",
              "bond_to": "bond_to", "mcu_status": "mcu_status", "mcu_ref": "mcu_date", "dare_officer": "dare_officer", "dare_officer_phone": "dare_officer_phone",
              "mobile": "mobiles", "occupation": "workplace", "district_list": "district_list", "remarks": "remarks"}


def allowed() -> tuple[bool, str]:
    """Real HS data only behind a login (REQUIRE_LOGIN=1) or on the station's own PC (LOCAL_ONLY=1, app not on the internet)."""
    if require_login(): return True, ""
    if secret("LOCAL_ONLY", "0") == "1": return True, "LOCAL_ONLY=1 – this PC only. Do not put this app on the internet with real data."
    return False, ("Real HS list import is OFF: login is not switched on. Set REQUIRE_LOGIN=1 (cloud, after SP written permission) "
                   "or LOCAL_ONLY=1 (station PC only, `streamlit run app.py`).")


def _norm_key(k):
    k = re.sub(r"[^a-z0-9]+", "_", str(k or "").strip().lower()).strip("_")
    return ALIASES.get(k, k)


def station_key(v):
    v = str(v or "").strip()
    if v.lower() in STATIONS: return v.lower()
    for k, (name, _) in STATIONS.items():
        if v.lower().replace(" ps", "").strip() in (name.lower(), name.lower().replace("tanjore", "thanjavur")): return k
    return None


def _grade(v):
    v = str(v or "").strip().upper().replace(" ", "")
    v = {"A+LIST": "A+", "ALIST": "A", "BLIST": "B", "CLIST": "C"}.get(v, v)
    return v if v in GRADES else None


def _status(v):
    s = str(v or "").strip().lower()
    if not s or s == "present": return "Active"
    for x in STATUSES:
        if s == x.lower(): return x
    if "jail" in s: return "In jail"
    if "abscond" in s or "absent" in s: return "Absconding"
    if "staying" in s or "away" in s: return "Staying outside"
    return None


def read_rows(data: bytes, filename: str) -> list[dict]:
    """CSV (UTF-8, Excel 'CSV UTF-8' too) or .xlsx – first sheet, first row = headers."""
    if filename.lower().endswith((".xlsx", ".xlsm")):
        import openpyxl
        ws = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True).worksheets[0]
        it = ws.iter_rows(values_only=True); head = [_norm_key(h) for h in next(it)]
        rows = [dict(zip(head, ["" if c is None else str(c).strip() for c in r])) for r in it]
    else:
        txt = data.decode("utf-8-sig", errors="replace")
        rows = [{_norm_key(k): (v or "").strip() for k, v in r.items() if k is not None} for r in csv.DictReader(io.StringIO(txt))]
    return [r for r in rows if any(r.values())]


def validate(rows: list[dict]) -> tuple[list[dict], list[str], list[str]]:
    """-> (clean rows, errors, warnings). Rows with errors are not imported."""
    clean, err, warn, seen = [], [], [], {}
    if rows:
        miss = [c for c in REQUIRED if c not in rows[0]]
        if miss: return [], [f"Missing column(s): {', '.join(miss)} – use templates/hs_import_template.csv"], []
        extra = [c for c in rows[0] if c not in COLUMNS]
        if extra: warn.append(f"Ignored column(s): {', '.join(extra)}")
    for n, r in enumerate(rows, start=2):
        e = []; st = station_key(r.get("station")); gr = _grade(r.get("category")); sts = _status(r.get("status"))
        if not st: e.append(f"station '{r.get('station')}' not known (use e.g. te / Tanjore East)")
        if not r.get("hs_no"): e.append("hs_no blank")
        if not r.get("name"): e.append("name blank")
        if not gr: e.append(f"category '{r.get('category')}' must be A+, A, B or C")
        if sts is None: e.append(f"status '{r.get('status')}' must be one of {', '.join(STATUSES)}")
        beat = re.sub(r"\D", "", str(r.get("beat") or "")); beat = int(beat) if beat else None
        if beat is not None and not 1 <= beat <= 9: e.append(f"beat '{r.get('beat')}' not a number 1–9")
        age = re.sub(r"\D", "", str(r.get("age") or "").split(".")[0]); age = int(age) if age else None
        ht = (r.get("hs_type") or "Rowdy").strip()
        if ht.upper() in ("KD", "MOB", "DC", "HO"): ht = ht.upper()
        else: ht = ht.capitalize()
        if ht not in HS_TYPES: warn.append(f"Row {n}: hs_type '{ht}' is not one of {', '.join(HS_TYPES)} – kept as typed")
        key = (st, (r.get("hs_no") or "").strip())
        if key in seen: e.append(f"HS No {key[1]} repeated (also row {seen[key]}) – give the second one a suffix, e.g. 482/2013")
        if e: err.append(f"Row {n} (HS {r.get('hs_no') or '?'}): " + "; ".join(e)); continue
        seen[key] = n
        if not beat: warn.append(f"Row {n} (HS {key[1]}): beat blank – set to 1, correct later")
        clean.append({**{c: (r.get(c) or "").strip() for c in COLUMNS}, "station": st, "category": gr, "status": sts, "beat": beat or 1, "age": age, "hs_type": ht})
    return clean, err, warn


def hs_id(st, hsno):
    return "h" + hashlib.md5((hsno + st).encode()).hexdigest()[:8]      # same rule as the 'Add HS' form


def preview(clean: list[dict]) -> dict:
    """What an import would do, per station: new / update / would be removed with 'replace'."""
    out = {}
    for st in sorted({r["station"] for r in clean}):
        have = {h["hsno"]: h["id"] for h in db.q("select id, hsno from hs where st=:s", s=st)}
        nos = [r["hs_no"] for r in clean if r["station"] == st]
        out[st] = {"in_file": len(nos), "new": sum(n not in have for n in nos), "update": sum(n in have for n in nos),
                   "not_in_file": sorted(n for n in have if n not in nos)}
    return out


def _delete_hs(ids):
    for t, col in (("media", None), ("checks", "hs"), ("acts", "hs"), ("hs_extra", "hs"), ("hs_photos", "hs"), ("hs", "id")):
        for i in ids:
            if t == "media": db.q("delete from media where check_id in (select id from checks where hs=:h)", h=i)
            else: db.q(f"delete from {t} where {col}=:h", h=i)


def apply(clean: list[dict], by: str, replace: bool = False) -> dict:
    """Upsert into hs + hs_extra. Field details already filled in the app (photos, contacts, court, income …) are kept;
    only the columns present in the file overwrite. Marks the DB as holding real data so the daily demo re-seed stops."""
    n_new = n_upd = n_del = 0
    users = {u["id"] for u in db.q("select id from users")}
    for st in sorted({r["station"] for r in clean}):
        rows = [r for r in clean if r["station"] == st]
        if replace:
            keep = {hs_id(st, r["hs_no"]) for r in rows} | {h["id"] for h in db.q("select id, hsno from hs where st=:s", s=st) if h["hsno"] in {r["hs_no"] for r in rows}}
            gone = [h["id"] for h in db.q("select id from hs where st=:s", s=st) if h["id"] not in keep]
            _delete_hs(gone); n_del += len(gone)
        for r in rows:
            old = db.one("select * from hs where st=:s and hsno=:n", s=st, n=r["hs_no"])
            dare = r["dare_user_id"] if r["dare_user_id"] in users else (old["dare"] if old else "")
            v = dict(st=st, hsno=r["hs_no"], name=r["name"], ta=r["name_tamil"], alias=r["alias"], father=r["father"], age=r["age"], grade=r["category"],
                     beat=r["beat"], address=r["address"], phone=r["mobile"].split(",")[0].strip(), status=r["status"], occupation=r["occupation"], dare=dare)
            if old:
                db.q("""update hs set name=:name, ta=:ta, alias=:alias, father=:father, age=:age, grade=:grade, beat=:beat, address=:address, phone=:phone,
                        status=:status, occupation=:occupation, dare=:dare where id=:id""", id=old["id"], **{k: x for k, x in v.items() if k not in ("st", "hsno")})
                hid = old["id"]; n_upd += 1
            else:
                hid = hs_id(st, r["hs_no"])
                db.q("""insert into hs(id,st,hsno,name,ta,alias,father,age,grade,beat,address,phone,status,occupation,dare,cases,family,assoc,fin,opened_on)
                        values(:id,:st,:hsno,:name,:ta,:alias,:father,:age,:grade,:beat,:address,:phone,:status,:occupation,:dare,'[]','[]','[]','{}','')""", id=hid, **v)
                n_new += 1
            from .profile import get_extra, save_extra
            ex = get_extra(hid)
            for col, key in EXTRA_KEYS.items():
                if r.get(col): ex[key] = r[col]
            ex.setdefault("hs_type", r["hs_type"])
            save_extra(hid, ex, f"import ({by})")
    db.set_setting("real_data", {"at": now_ist().strftime("%d.%m.%Y %H:%M IST"), "by": by})
    db.audit(by, f"HS list imported: {n_new} new, {n_upd} updated, {n_del} removed (replace={replace})")
    return {"new": n_new, "updated": n_upd, "removed": n_del}


def template_csv() -> bytes:
    """Header + 2 DUMMY rows (also in templates/hs_import_template.csv)."""
    b = io.StringIO(); w = csv.writer(b); w.writerow(COLUMNS)
    w.writerow(["te", "D-901/26", "Rowdy", "C", "(Dummy) Kumar", "Kutti", "S/o (Dummy) Raman", "28", "குமார்", "2", "No.1, Demo Street, Keelavasal", "Present", "",
                "In force", "126 BNSS, MC 000/2026", "01.01.2026", "31.12.2026", "Taken", "", "SSI 0000 (Dummy)", "", "", "", "Daily wage", "", "dummy row – delete"])
    w.writerow(["te", "D-902/26", "Rowdy", "B", "(Dummy) Selvam", "", "S/o (Dummy) Muthu", "31", "", "3", "No.2, Demo Street, East Gate", "In jail", "Jail – Demo PS Cr 000/26",
                "Not executed", "", "", "", "Pending", "", "HC 0000 (Dummy)", "", "", "", "", "", "dummy row – delete"])
    return b.getvalue().encode("utf-8-sig")
