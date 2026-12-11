"""Station work modules (current SHO work, Tanjore East model) – one generic table + CSV/Excel import per module.

Modules: MCU tracker, Bond-over (126/129 BNSS) & LIR, District pending match, SP registers compliance, Daily task board,
Passport / verification / summons aging, Lok Adalat CSR closure, School children visit planner, Contact directory import.
(Dare officer visit schedule + check entry already exists: 'My Dare list' / 'Visit entry' / 'Dare officers'.)

DATA RULE: the GitHub repo is public. Only DUMMY template rows live in templates/work/. Real station files are uploaded in the
app (login or LOCAL_ONLY only – same rule as the HS list import) and stay in the app database."""
import csv, hashlib, io, json, re
from datetime import date, datetime, timedelta
from . import db
from .config import STATIONS, now_ist, demo_mode
from .importer import read_rows, station_key, allowed   # same file reader + same login/LOCAL_ONLY rule as the HS import

# ------------------------------------------------------------------ module definitions
# cols: (name, label, kind)  kind: t=text, d=date, n=number, c=choice (choices in CH)
MOD = {
    "mcu": dict(title="HS MCU tracker", ta="HS MCU நிலை", key="hs_no", req=["station", "hs_no", "mcu_status"],
                cols=[("station", "Station", "t"), ("hs_no", "HS No", "t"), ("name", "Name", "t"), ("hs_type", "Type", "c"), ("category", "Cat", "t"),
                      ("mcu_status", "MCU status", "c"), ("mcu_date", "MCU date", "d"), ("mcu_ref", "MCU ref", "t"), ("in_district_list", "In district pending list", "c"),
                      ("owner", "Responsible", "t"), ("remarks", "Remarks", "t")]),
    "bond": dict(title="Bond-over (126/129 BNSS) & LIR", ta="பிணைப் பத்திரம் / LIR", key="hs_no", req=["station", "hs_no", "bond_status"],
                 cols=[("station", "Station", "t"), ("hs_no", "HS No", "t"), ("name", "Name", "t"), ("section", "Section", "t"), ("bond_status", "Bond status", "c"),
                       ("proposed_on", "Proposed on", "d"), ("mc_no", "MC No", "t"), ("bond_from", "Bond from", "d"), ("bond_to", "Bond to (expiry)", "d"),
                       ("lir_status", "LIR status", "c"), ("lir_ref", "LIR ref", "t"), ("lir_date", "LIR date", "d"), ("owner", "Responsible", "t"), ("remarks", "Remarks", "t")]),
    "dist": dict(title="District pending list (yet-to-action)", ta="மாவட்ட நிலுவைப் பட்டியல்", key="ref_no", req=["station", "ref_no", "subject"],
                 cols=[("station", "Station", "t"), ("ref_no", "Ref No (HS / Cr / C.No)", "t"), ("item_type", "Item", "t"), ("subject", "Subject", "t"),
                       ("district_date", "District date", "d"), ("district_status", "District status", "t"), ("remarks", "Remarks", "t")]),
    "stsheet": dict(title="Station action sheet (for district match)", ta="நிலைய நடவடிக்கைப் பட்டியல்", key="ref_no", req=["station", "ref_no", "station_status"],
                    cols=[("station", "Station", "t"), ("ref_no", "Ref No (HS / Cr / C.No)", "t"), ("subject", "Subject", "t"), ("station_status", "Station status", "c"),
                          ("action_taken", "Action taken", "t"), ("action_date", "Action date", "d"), ("owner", "Responsible", "t")]),
    "reg": dict(title="SP order registers compliance", ta="பதிவேடுகள் நிலை", key="reg_no", req=["station", "reg_no", "register"],
                cols=[("station", "Station", "t"), ("reg_no", "No", "t"), ("register", "Register", "t"), ("status", "Status", "c"), ("owner", "Owner (staff)", "t"),
                      ("due", "Due date", "d"), ("last_updated", "Last updated", "d"), ("paper_only", "Paper only (no details in app)", "c"), ("remarks", "Remarks", "t")]),
    "task": dict(title="Daily task follow-up board", ta="தினசரி பணி கண்காணிப்பு", key="task_no", req=["station", "task_no", "task"],
                 cols=[("station", "Station", "t"), ("task_no", "No", "t"), ("task", "Task", "t"), ("owner", "Owner", "t"), ("assigned_on", "Given on", "d"),
                       ("due", "Due", "d"), ("status", "Status", "c"), ("done_on", "Done on", "d"), ("remarks", "Remarks", "t")]),
    "paper": dict(title="Passport / verification / summons", ta="பாஸ்போர்ட் / சம்மன்", key="ref_no", req=["station", "ref_no", "paper_type"],
                  cols=[("station", "Station", "t"), ("paper_type", "Type", "c"), ("ref_no", "Ref No", "t"), ("received_on", "Received", "d"), ("allotted_to", "Allotted to", "t"),
                        ("allotted_on", "Allotted on", "d"), ("due", "Due", "d"), ("status", "Status", "c"), ("disposed_on", "Disposed on", "d"), ("remarks", "Remarks", "t")]),
    "lok": dict(title="Lok Adalat CSR closure", ta="லோக் அதாலத் CSR முடிப்பு", key="csr_no", req=["station", "csr_no", "status"],
                cols=[("station", "Station", "t"), ("csr_no", "CSR / Cr No", "t"), ("category", "Category", "t"), ("staff", "Staff", "t"), ("assigned_on", "Assigned on", "d"),
                      ("status", "Status", "c"), ("closed_on", "Closed on", "d"), ("remarks", "Remarks", "t")]),
    "school": dict(title="School children police station visit", ta="பள்ளி மாணவர் காவல் நிலைய வருகை", key="visit_no", req=["station", "visit_no", "school", "visit_date"],
                   cols=[("station", "Station", "t"), ("visit_no", "No", "t"), ("school", "School", "t"), ("visit_date", "Visit date", "d"), ("time", "Time", "t"),
                         ("class_group", "Class", "t"), ("students", "Students", "n"), ("teacher_contact", "Teacher (name only)", "t"), ("officer", "Officer in charge", "t"),
                         ("topics", "Topics", "t"), ("status", "Status", "c"), ("remarks", "Remarks / feedback", "t")]),
}
CH = {
    "hs_type": ["Rowdy", "Suspect", "KD", "MOB", "DC", "HO"],
    "mcu_status": ["Taken", "Pending", "In jail", "Absent", "Staying outside", "Dead / closed"],
    "in_district_list": ["Y", "N"], "paper_only": ["Y", "N"],
    "bond_status": ["Proposed", "Before Executive Magistrate", "In force", "Expired", "Violated", "Rejected", "Not required"],
    "lir_status": ["Not due", "Pending", "Sent", "Accepted"],
    "station_status": ["Done", "In progress", "Pending", "Not ours"],
    "status": {"reg": ["Opened & updated", "Opened – not updated", "Not opened", "Not applicable"], "task": ["Pending", "Done", "Dropped"],
               "paper": ["Pending", "Enquired – report sent", "Returned", "Served", "Unserved – returned"], "lok": ["Pending", "Closed", "Referred to Lok Adalat", "Not eligible"],
               "school": ["Planned", "Confirmed", "Done", "Cancelled"]},
    "paper_type": ["Passport verification", "Police verification", "Summons", "Warrant"],
}
CLOSED = {"task": {"Done", "Dropped"}, "paper": {"Enquired – report sent", "Returned", "Served", "Unserved – returned"}, "lok": {"Closed", "Referred to Lok Adalat", "Not eligible"},
          "school": {"Done", "Cancelled"}}
CONTACT_COLS = ["station", "group", "name", "designation", "phone", "note"]
CONTACT_GROUPS = {"police": "police", "staff": "police", "legal": "legal", "court": "legal", "med": "med", "medical": "med", "hospital": "med",
                  "rev": "rev", "revenue": "rev", "media": "media", "press": "media", "other": "other", "public": "other"}
SECTIONS = ["Overview", "Task board", "MCU tracker", "Bond-over & LIR", "District pending match", "Registers", "Passport / summons", "Lok Adalat", "School visits", "Contacts import", "Dare visits"]


def choices(mod, col):
    c = CH.get(col); return c.get(mod) if isinstance(c, dict) else c


# ------------------------------------------------------------------ storage
SCHEMA = "create table if not exists work(id text primary key, mod text, st text, k text, data text, demo integer default 0, updated_at text, updated_by text)"
_READY = set()


def ensure():
    """Own table (no change to the core schema). Demo: dummy rows re-seeded daily for modules with no real import."""
    eng = db.engine()
    if id(eng) not in _READY:
        db.q(SCHEMA); _READY.add(id(eng))
    if demo_mode() and db.get_setting("work_seed_day") != _today():
        seed_demo()


def _today(): return now_ist().strftime("%Y-%m-%d")
def rid(mod, st, k): return "w" + hashlib.md5(f"{mod}|{st}|{k}".encode()).hexdigest()[:12]


def rows(mod, stations=None):
    ensure()
    out = []
    for r in db.q("select * from work where mod=:m order by st, id", m=mod):
        if stations is not None and r["st"] not in stations: continue
        d = json.loads(r["data"] or "{}"); d.update(_id=r["id"], station=r["st"], _demo=r["demo"], _by=r["updated_by"], _at=r["updated_at"]); out.append(d)
    return sorted(out, key=lambda d: _natkey(d.get(MOD[mod]["key"], "")))


def _natkey(s): return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", str(s))]


def upsert(mod, st, d, by, demo=0):
    k = str(d[MOD[mod]["key"]]).strip(); i = rid(mod, st, k); old = db.one("select data from work where id=:i", i=i)
    data = {**(json.loads(old["data"]) if old else {}), **{c: d.get(c, "") for c, _, _ in MOD[mod]["cols"] if c != "station" and c in d}}
    db.q("delete from work where id=:i", i=i)
    db.q("insert into work(id,mod,st,k,data,demo,updated_at,updated_by) values(:i,:m,:s,:k,:d,:demo,:at,:by)", i=i, m=mod, s=st, k=k, d=json.dumps(data, ensure_ascii=False),
         demo=demo, at=now_ist().strftime("%d.%m.%Y %H:%M IST"), by=by)
    return i


def set_field(row_id, changes, by):
    r = db.one("select * from work where id=:i", i=row_id)
    d = json.loads(r["data"]); d.update(changes)
    cd = {"task": "done_on", "lok": "closed_on", "paper": "disposed_on"}.get(r["mod"])
    if cd and changes.get("status") in CLOSED[r["mod"]] and not d.get(cd): d[cd] = _today()
    if cd and changes.get("status") and changes["status"] not in CLOSED[r["mod"]]: d[cd] = ""
    db.q("update work set data=:d, updated_at=:at, updated_by=:by, demo=0 where id=:i", d=json.dumps(d, ensure_ascii=False), at=now_ist().strftime("%d.%m.%Y %H:%M IST"), by=by, i=row_id)
    db.audit(by, f"Station work {r['mod']} {r['k']} updated: {', '.join(f'{k}={v}' for k, v in changes.items())}")


# ------------------------------------------------------------------ dates
def pdate(v):
    """dd.mm.yyyy / dd-mm-yyyy / dd/mm/yyyy / yyyy-mm-dd / Excel datetime -> ISO, '' if blank, None if not a date."""
    s = str(v or "").strip()
    if not s: return ""
    s = s.split(" ")[0]
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s) or None
    try:
        if m: return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
        m = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})", s)
        if m: y = int(m[3]); return date(y + 2000 if y < 100 else y, int(m[2]), int(m[1])).isoformat()
    except ValueError: return None
    return None


def days_from_today(iso):
    return (date.fromisoformat(iso) - date.fromisoformat(_today())).days if iso else None


def fmtd(iso): return ".".join(reversed(iso.split("-"))) if iso else ""


# ------------------------------------------------------------------ import (CSV / Excel)
def _norm(r, mod):
    al = {"hsno": "hs_no", "hs_number": "hs_no", "csr": "csr_no", "cr_no": "csr_no", "type": "paper_type" if mod == "paper" else "hs_type", "mc": "mc_no", "mobile": "phone", "number": "phone",
          "status": {"mcu": "mcu_status", "bond": "bond_status", "stsheet": "station_status"}.get(mod, "status"), "no": MOD.get(mod, {}).get("key", "no"), "sl_no": MOD.get(mod, {}).get("key", "no")}
    return {al.get(k, k): v for k, v in r.items()}


def validate(mod, raw):
    """-> clean rows, errors, warnings. Station must be known; required columns present; dates readable; choices matched (case-insensitive)."""
    spec = MOD[mod]; cols = [c for c, _, _ in spec["cols"]]; kinds = {c: t for c, _, t in spec["cols"]}
    rs = [_norm(r, mod) for r in raw]; clean, err, warn, seen = [], [], [], {}
    if rs:
        miss = [c for c in spec["req"] if c not in rs[0]]
        if miss: return [], [f"Missing column(s): {', '.join(miss)} – use the template for '{spec['title']}'"], []
        extra = [c for c in rs[0] if c not in cols]
        if extra: warn.append(f"Ignored column(s): {', '.join(extra)}")
    for n, r in enumerate(rs, start=2):
        e = []; st = station_key(r.get("station")); out = {}
        if not st: e.append(f"station '{r.get('station')}' not known")
        for c in spec["req"]:
            if c != "station" and not str(r.get(c) or "").strip(): e.append(f"{c} blank")
        for c in cols:
            if c == "station": continue
            v = str(r.get(c) or "").strip()
            if kinds[c] == "d" and v:
                p = pdate(v)
                if p is None: e.append(f"{c} '{v}' is not a date (dd.mm.yyyy)")
                v = p or ""
            if kinds[c] == "c" and v:
                ch = choices(mod, c); hit = next((x for x in ch if x.lower() == v.lower()), None)
                if hit: v = hit
                elif c in ("in_district_list", "paper_only"): v = "Y" if v.lower() in ("yes", "y", "1", "true") else "N"
                else: warn.append(f"Row {n}: {c} '{v}' not one of {', '.join(ch)} – kept as typed")
            if kinds[c] == "n" and v and not re.fullmatch(r"\d+", v): e.append(f"{c} '{v}' not a number")
            out[c] = v
        if mod == "reg" and out.get("paper_only") == "Y" and any(re.search(r"\d{10}", out.get(x, "")) for x in ("remarks", "owner")):
            e.append("paper-only register (informer) – no names / phone numbers in the app")
        key = (st, out.get(spec["key"], ""))
        if key in seen: e.append(f"{spec['key']} {key[1]} repeated (also row {seen[key]})")
        if e: err.append(f"Row {n}: " + "; ".join(e)); continue
        seen[key] = n; clean.append({**out, "station": st})
    return clean, err, warn


def apply(mod, clean, by, replace=False):
    ensure(); n_new = n_upd = n_del = 0
    for st in sorted({r["station"] for r in clean}):
        rs = [r for r in clean if r["station"] == st]; keep = {rid(mod, st, r[MOD[mod]["key"]]) for r in rs}
        if replace:
            gone = [x["id"] for x in db.q("select id from work where mod=:m and st=:s", m=mod, s=st) if x["id"] not in keep]
            for i in gone: db.q("delete from work where id=:i", i=i)
            n_del += len(gone)
        else:   # dummy rows always go when a real file comes in
            n_del += db.q("delete from work where mod=:m and st=:s and demo=1", m=mod, s=st) or 0
        for r in rs:
            if db.one("select id from work where id=:i", i=rid(mod, st, r[MOD[mod]["key"]])): n_upd += 1
            else: n_new += 1
            upsert(mod, st, r, by)
    real = set(db.get_setting("work_real", [])) | {mod}; db.set_setting("work_real", sorted(real))
    db.audit(by, f"Station work import '{MOD[mod]['title']}': {n_new} new, {n_upd} updated, {n_del} removed (replace={replace})")
    return {"new": n_new, "updated": n_upd, "removed": n_del}


def template_csv(mod) -> bytes:
    b = io.StringIO(); w = csv.writer(b)
    if mod == "contacts":
        w.writerow(CONTACT_COLS); w.writerow(["te", "police", "(Dummy) SI Demo", "Sub-Inspector", "90000 00000", "dummy row – delete"]); w.writerow(["te", "media", "(Dummy) Reporter", "Demo TV", "90000 00001", "dummy row – delete"])
        return b.getvalue().encode("utf-8-sig")
    cols = [c for c, _, _ in MOD[mod]["cols"]]; w.writerow(cols)
    for d in _demo_rows(_today())[mod][:3]: w.writerow(["te" if c == "station" else (fmtd(d.get(c, "")) if pdate(d.get(c, "")) and "-" in str(d.get(c, "")) else d.get(c, "")) for c in cols])
    return b.getvalue().encode("utf-8-sig")


# contact directory (184 entries incl. media in the station's Word file) -> existing contacts table
def validate_contacts(raw):
    clean, err, warn = [], [], []
    raw = [{("phone" if k == "mobile" else k): v for k, v in r.items()} for r in raw]       # importer reads 'phone' as 'mobile'
    if raw and not {"name", "phone"} <= set(raw[0]): return [], ["Missing column(s): name, phone – use the contacts template"], []
    for n, r in enumerate(raw, start=2):
        st = station_key(r.get("station") or "te"); g = CONTACT_GROUPS.get(str(r.get("group") or "other").strip().lower())
        if not st: err.append(f"Row {n}: station '{r.get('station')}' not known"); continue
        if not r.get("name"): err.append(f"Row {n}: name blank"); continue
        if not g: warn.append(f"Row {n}: group '{r.get('group')}' → other"); g = "other"
        nm = r["name"].strip() + (f" – {r['designation'].strip()}" if r.get("designation") else "")
        clean.append(dict(station=st, g=g, name=nm, num=str(r.get("phone") or "").strip(), note=str(r.get("note") or "").strip()))
    return clean, err, warn


def apply_contacts(clean, by):
    n_new = n_upd = 0
    for c in clean:
        i = "ci" + hashlib.md5((c["station"] + c["name"]).encode()).hexdigest()[:10]
        n_upd += 1 if db.one("select id from contacts where id=:i", i=i) else 0; n_new += 0 if db.one("select id from contacts where id=:i", i=i) else 1
        db.q("delete from contacts where id=:i", i=i)
        db.q("insert into contacts(id,g,name,num,scope,note,pub) values(:i,:g,:n,:u,:s,:t,0)", i=i, g=c["g"], n=c["name"], u=c["num"], s="st:" + c["station"], t=c["note"])
    db.audit(by, f"Contact directory import: {n_new} new, {n_upd} updated"); return {"new": n_new, "updated": n_upd}


# ------------------------------------------------------------------ business rules
def mcu_summary(R, district_pending=None):
    cnt = {s: sum(1 for r in R if r.get("mcu_status") == s) for s in CH["mcu_status"]}
    pend_rowdy = [r for r in R if r.get("mcu_status") == "Pending" and r.get("hs_type", "Rowdy") == "Rowdy"]
    pend_all = [r for r in R if r.get("mcu_status") == "Pending"]
    in_dist = [r for r in R if r.get("in_district_list") == "Y"]
    flags = []
    for r in R:
        if r.get("in_district_list") == "Y" and r.get("mcu_status") == "Taken": flags.append((r, "District list says pending, station says TAKEN – send MCU ref to district"))
        if r.get("in_district_list") == "N" and r.get("mcu_status") == "Pending": flags.append((r, "Station pending but NOT in district list – ask district / check HS No"))
        if r.get("mcu_status") == "Taken" and not r.get("mcu_date"): flags.append((r, "Taken but no MCU date"))
    dp = district_pending if district_pending not in (None, "") else None
    gap = (int(dp) - len(pend_all)) if dp is not None else None
    return dict(cnt=cnt, total=len(R), pend_rowdy=pend_rowdy, pend_all=pend_all, in_dist=in_dist, flags=flags, district=dp, gap=gap)


def bond_alerts(R, warn_days=30):
    out = []
    for r in R:
        s = r.get("bond_status"); d = days_from_today(r.get("bond_to"))
        if s == "In force" and d is not None and d < 0: out.append((r, "red", f"Bond period over {-d} days ago – mark Expired / propose fresh bond"))
        elif s == "In force" and d is not None and d <= warn_days: out.append((r, "orange", f"Bond expires in {d} days ({fmtd(r['bond_to'])})"))
        if s == "In force" and not r.get("mc_no"): out.append((r, "orange", "In force but MC No blank"))
        if s in ("Proposed", "Before Executive Magistrate") and r.get("proposed_on") and -days_from_today(r["proposed_on"]) > 30: out.append((r, "red", f"Proposed {-days_from_today(r['proposed_on'])} days ago – follow up with EM"))
        if r.get("mc_no") and r.get("lir_status") == "Pending": out.append((r, "orange", f"MC {r['mc_no']} received – LIR still pending (send LIR to district)"))
        if s == "Violated": out.append((r, "red", "Bond violated – 129/130 BNSS action / bond violation report"))
    return out


def dist_match(D, S):
    sm = {(r["station"], _rk(r["ref_no"])): r for r in S}; dm = {(r["station"], _rk(r["ref_no"])): r for r in D}; out = []
    for k, r in dm.items():
        s = sm.get(k)
        if not s: out.append(("red", "Missing in station sheet", r, None))
        elif s.get("station_status") == "Done": out.append(("orange", "Station DONE – district still shows pending: send ATR / proof", r, s))
        elif s.get("station_status") == "Not ours": out.append(("orange", "Station says not ours – write to district for deletion", r, s))
        else: out.append(("gray", f"Both pending ({s.get('station_status')})", r, s))
    for k, s in sm.items():
        if k not in dm and s.get("station_status") != "Done": out.append(("blue", "Station pending, NOT in district list – check / tell district", None, s))
    order = {"red": 0, "orange": 1, "blue": 2, "gray": 3}; return sorted(out, key=lambda x: order[x[0]])


def _rk(s): return re.sub(r"[^0-9a-z/]", "", str(s).lower())


def task_summary(R):
    T = [r for r in R if r.get("status") != "Dropped"]; done = [r for r in T if r.get("status") == "Done"]; pend = [r for r in T if r.get("status") != "Done"]
    over = [r for r in pend if r.get("due") and days_from_today(r["due"]) < 0]; today_ = [r for r in pend if r.get("due") == _today()]
    done_today = [r for r in done if r.get("done_on") == _today()]
    by = {}
    for r in pend: by.setdefault(r.get("owner") or "—", [0, 0]); by[r.get("owner") or "—"][0] += 1; by[r.get("owner") or "—"][1] += int(r in over)
    return dict(total=len(T), done=len(done), pending=len(pend), overdue=over, due_today=today_, done_today=done_today, by_owner=sorted(by.items(), key=lambda x: (-x[1][1], -x[1][0])))


SLOTS = {"11 AM": "Morning check", "5 PM": "Evening check", "8 PM": "Night summary"}


def follow_up_text(stations, slot="5 PM"):
    """WhatsApp-ready summary for the 11 AM / 5 PM / 8 PM follow-up (Tamil/English mix like the station's tracker)."""
    S = task_summary(rows("task", stations)); n = now_ist()
    m = mcu_summary(rows("mcu", stations), db.get_setting("mcu_district_pending")); b = bond_alerts(rows("bond", stations))
    P = [r for r in rows("paper", stations) if r.get("status") not in CLOSED["paper"]]; L = rows("lok", stations); lc = sum(r.get("status") in ("Closed", "Referred to Lok Adalat") for r in L)
    sch = [r for r in rows("school", stations) if r.get("status") in ("Planned", "Confirmed") and r.get("visit_date") and 0 <= days_from_today(r["visit_date"]) <= 7]
    L1 = [f"*{SLOTS[slot]} – {n:%d.%m.%Y} {slot}*", f"Tasks: {S['done']} done / {S['pending']} pending / {len(S['overdue'])} overdue (today done {len(S['done_today'])}, due today {len(S['due_today'])})"]
    if S["overdue"]:
        L1.append("Overdue:")
        L1 += [f"{i}. {r.get('task_no')} {r.get('task')} – {r.get('owner') or 'owner?'} (due {fmtd(r.get('due'))})" for i, r in enumerate(sorted(S["overdue"], key=lambda r: r.get("due"))[:10], 1)]
    L1.append(f"MCU: taken {m['cnt']['Taken']}, pending {len(m['pend_all'])} (rowdy {len(m['pend_rowdy'])})" + (f", district says {m['district']} – gap {m['gap']}" if m["district"] is not None else ""))
    L1.append(f"Bond/LIR alerts: {len(b)} · Passport/summons pending: {len(P)} (over 15 days {sum(1 for r in P if age(r) > 15)})")
    L1.append(f"Lok Adalat CSR closed: {lc}/{len(L)}" + (f" · sitting {fmtd(db.get_setting('lok_sitting'))}" if db.get_setting("lok_sitting") else ""))
    if sch: L1.append("School visit this week: " + ", ".join(f"{r['school']} {fmtd(r['visit_date'])}" for r in sch))
    L1.append("SHO i/c, Tanjore East PS" if any(s == "te" for s in stations) else "SHO i/c")
    return "\n".join(L1)


AGE_BANDS = [("0–7 days", 0, 7), ("8–15 days", 8, 15), ("16–30 days", 16, 30), ("Over 30 days", 31, 10 ** 6)]


def age(r):
    d = r.get("received_on") or r.get("allotted_on"); return -days_from_today(d) if d else 0


def paper_aging(R):
    P = [r for r in R if r.get("status") not in CLOSED["paper"]]; types = CH["paper_type"]
    tbl = [[t] + [sum(1 for r in P if r.get("paper_type") == t and lo <= age(r) <= hi) for _, lo, hi in AGE_BANDS] + [sum(1 for r in P if r.get("paper_type") == t)] for t in types]
    staff = {}
    for r in P:
        s = staff.setdefault(r.get("allotted_to") or "Not allotted", [0] * len(AGE_BANDS))
        for i, (_, lo, hi) in enumerate(AGE_BANDS):
            if lo <= age(r) <= hi: s[i] += 1
    return dict(pending=P, by_type=tbl, by_staff=sorted(([k] + v + [sum(v)] for k, v in staff.items()), key=lambda x: -x[-1]))


def lok_counter(R):
    closed = [r for r in R if r.get("status") in ("Closed", "Referred to Lok Adalat")]; by = {}
    for r in R:
        x = by.setdefault(r.get("staff") or "—", [0, 0]); x[0] += 1; x[1] += int(r in closed)
    return dict(total=len(R), closed=len(closed), pending=sum(1 for r in R if r.get("status") == "Pending"),
                by_staff=sorted(([k, v[0], v[1], v[0] - v[1], f"{round(100 * v[1] / v[0])}%" if v[0] else "–"] for k, v in by.items()), key=lambda x: -x[3]))


def reg_flags(R):
    out = []
    for r in R:
        if r.get("status") in ("Not opened", "Opened – not updated"): out.append((r, "red" if r.get("due") and days_from_today(r["due"]) < 0 else "orange", r["status"] + (f" · due {fmtd(r['due'])}" if r.get("due") else "")))
        if not r.get("owner") and r.get("status") != "Not applicable": out.append((r, "orange", "Owner not fixed"))
    return out


# ------------------------------------------------------------------ DUMMY seed (demo only)
def _demo_rows(today):
    td = date.fromisoformat(today); D = lambda n: (td + timedelta(days=n)).isoformat()
    mcu = []
    for i in range(20):
        ht = "Rowdy" if i < 14 else ["Suspect", "Suspect", "KD", "MOB", "Suspect", "KD"][i - 14]
        s = ["Taken", "Pending", "Taken", "In jail", "Pending", "Absent", "Taken", "Pending", "Staying outside", "Taken"][i % 10]
        mcu.append(dict(hs_no=f"D-{101+i}/{15+i%10}", name=f"(Demo) HS {i+1}", hs_type=ht, category=["A", "B", "C", "C"][i % 4], mcu_status=s, mcu_date=D(-20 - i) if s == "Taken" and i != 6 else "",
                        mcu_ref=f"MCU (demo) {200+i}" if s == "Taken" else "", in_district_list="Y" if s in ("Pending", "Absent", "Staying outside") or i in (2, 19) else ("N" if i != 7 else "N"), owner=["SSI Demo-3", "HC Demo-4", "Gr I PC 1101 (Demo)"][i % 3], remarks=""))
    bond = []
    for i, (s, frm, to, mc, lir) in enumerate([("In force", -340, 25, "MC (demo) 375/26", "Pending"), ("In force", -200, 165, "MC (demo) 112/26", "Sent"), ("Proposed", None, None, "", "Not due"),
                                               ("Before Executive Magistrate", None, None, "", "Not due"), ("In force", -380, -15, "MC (demo) 41/25", "Accepted"), ("Violated", -100, 265, "MC (demo) 210/26", "Sent"),
                                               ("In force", -12, 353, "", "Pending"), ("Expired", -420, -55, "MC (demo) 19/25", "Accepted")]):
        bond.append(dict(hs_no=f"D-{101+i*2}/{15+i}", name=f"(Demo) HS {i*2+1}", section="126 BNSS" if i % 3 else "129 BNSS", bond_status=s, proposed_on=D(-45 + i * 3) if s in ("Proposed", "Before Executive Magistrate") else D((frm or 0) - 20),
                         mc_no=mc, bond_from=D(frm) if frm is not None else "", bond_to=D(to) if to is not None else "", lir_status=lir, lir_ref=f"LIR (demo) {i+1}" if lir in ("Sent", "Accepted") else "",
                         lir_date=D(-30) if lir in ("Sent", "Accepted") else "", owner=["SSI Demo-3", "SI Demo-1"][i % 2], remarks=""))
    dist = [dict(ref_no=r, item_type=t, subject=s, district_date=D(-dd), district_status="Yet to action", remarks="") for r, t, s, dd in
            [("D-103/17", "HS", "MCU pending (demo)", 3), ("D-107/21", "HS", "Bond-over proposal (demo)", 3), ("Cr (demo) 142/26", "Case", "UI – charge sheet (demo)", 9), ("C.No (demo) 6677", "OCIU", "ATR overdue (demo)", 29),
             ("D-111/15", "HS", "LIR pending (demo)", 3), ("Cr (demo) 270/26", "Case", "Final report (demo)", 9), ("D-120/24", "HS", "Photo update (demo)", 3)]]
    stsheet = [dict(ref_no=r, subject=s, station_status=st_, action_taken=a, action_date=D(-dd) if dd is not None else "", owner=o) for r, s, st_, a, dd, o in
               [("D-103/17", "MCU (demo)", "Pending", "", None, "HC Demo-4"), ("D-107/21", "Bond (demo)", "In progress", "Proposal sent to EM (demo)", 2, "SSI Demo-3"),
                ("Cr (demo) 142/26", "UI (demo)", "Done", "Disposed UN (demo)", 27, "SI Demo-1"), ("D-111/15", "LIR (demo)", "Done", "LIR sent (demo)", 1, "SSI Demo-3"),
                ("D-125/20", "MCU (demo)", "Pending", "", None, "HC Demo-5"), ("Cr (demo) 270/26", "FR (demo)", "Not ours", "Transferred (demo)", 5, "SI Demo-2")]]
    REG = [("1", "Victim Assistance Fund register"), ("2", "SSF activities register (open when SSF starts)"), ("3", "CCTV database + location map"), ("4", "Private security agencies / guards register"),
           ("5", "Village informant register"), ("6", "Revolver / weapon inspection register"), ("7", "Grievance Day register"), ("8", "e-CSR register"), ("9", "Senior citizens register"),
           ("10", "School children Open House (monthly)"), ("11", "Open Day (every 3 months)")]
    reg = [dict(reg_no=n, register=t, status=["Opened & updated", "Not applicable", "Opened – not updated", "Not opened", "Opened & updated", "Not opened", "Opened & updated", "Opened & updated", "Opened – not updated", "Not opened", "Not opened"][i],
                owner="" if i in (3, 9) else ["WHC Demo-6", "—", "HC Demo-4", "", "SHO (Demo)", "SSI Demo-3", "Writer A (Demo)", "Writer A (Demo)", "SI Demo-2", "", "SI Demo-1"][i],
                due=D([0, 0, 5, -1, 0, 3, 0, 0, 2, 4, 20][i]) if i not in (0, 1, 4, 6, 7) else "", last_updated=D(-1) if i in (0, 4, 6, 7) else "",
                paper_only="Y" if n == "5" else "N", remarks="Names / phones only in paper register (SHO order)" if n == "5" else "(demo)") for i, (n, t) in enumerate(REG)]
    T = ["Lok Adalat CSR closure – 5 per staff", "MCU pending rowdies – produce before EM", "Bond-over proposals – 3 HS", "e-Sakshya SID link – 14 cases", "Charge sheet 2 cases", "CCTV register – map update",
         "Passport verification backlog", "Private security agency list", "Night rounds – crime beat", "District pending ATR – OCIU", "School visit – letter to HM", "Victim assistance – 2 cases",
         "Summons – court return", "HS photo update – Beat 2"]
    task = []
    for i in range(52):
        dd = (i * 3) % 11 - 6; st_ = "Done" if i % 4 == 0 else "Pending"
        task.append(dict(task_no=str(i + 1), task=f"{T[i % len(T)]} (demo)", owner=["SI Demo-1", "SI Demo-2", "SSI Demo-3", "HC Demo-4", "HC Demo-5", "WHC Demo-6", "Gr I PC Demo-7"][i % 7],
                         assigned_on=D(dd - 5), due=D(dd), status=st_, done_on=D(min(dd, 0)) if st_ == "Done" else "", remarks=""))
    paper = []
    for i in range(24):
        t = CH["paper_type"][[0, 0, 1, 2, 2, 3][i % 6]]; rec = -[2, 5, 9, 12, 18, 22, 35, 41][i % 8] - i // 8
        s = "Pending" if i % 5 else CH["status"]["paper"][1 + i % 4]
        paper.append(dict(paper_type=t, ref_no=f"{['PV', 'PV', 'VR', 'SUM', 'SUM', 'W'][i % 6]}-(demo)-{500+i}", received_on=D(rec), allotted_to=["HC 2741 (Demo)", "Gr I PC 1101 (Demo)", "HC 2517 (Demo)", ""][i % 4],
                          allotted_on=D(rec + 1) if i % 4 != 3 else "", due=D(rec + 15), status=s, disposed_on=D(-1) if s != "Pending" else "", remarks=""))
    lok = [dict(csr_no=f"CSR (demo) {700+i}/26", category=["Petty dispute", "Money transaction", "Neighbour quarrel", "Family"][i % 4], staff=["SI Demo-1", "SSI Demo-3", "HC Demo-4", "HC Demo-5", "WHC Demo-6"][i % 5],
                assigned_on=D(-12), status="Closed" if i % 3 == 0 else ("Referred to Lok Adalat" if i % 7 == 1 else "Pending"), closed_on=D(-(i % 6)) if i % 3 == 0 else "", remarks="") for i in range(30)]
    school = [dict(visit_no=str(i + 1), school=f"(Demo) Govt Hr Sec School {i+1}", visit_date=D(d), time="10:30", class_group=["IX", "XI", "VIII", "X"][i % 4], students=str([40, 35, 60, 45][i % 4]),
                   teacher_contact=f"(Demo) HM {i+1}", officer=["SI Demo-1", "WHC Demo-6"][i % 2], topics="Station working, Dial 100/112, POCSO, cyber safety, road safety",
                   status=s, remarks="Feedback good (demo)" if s == "Done" else "") for i, (d, s) in enumerate([(-20, "Done"), (4, "Confirmed"), (11, "Planned"), (32, "Planned")])]
    return dict(mcu=mcu, bond=bond, dist=dist, stsheet=stsheet, reg=reg, task=task, paper=paper, lok=lok, school=school)


def seed_demo():
    """DUMMY rows for Tanjore East (te) only. Modules that got a real import (setting work_real) are never touched."""
    real = set(db.get_setting("work_real", [])); today = _today(); R = _demo_rows(today); full = db.get_setting("work_seed_day") is None   # None = 'Reset demo data' wiped settings
    for mod, L in R.items():
        if mod in real: continue
        db.q("delete from work where mod=:m" + ("" if full else " and demo=1"), m=mod)
        for d in L: upsert(mod, "te", d, "demo", demo=1)
    if db.get_setting("mcu_district_pending") is None and "mcu" not in real: db.set_setting("mcu_district_pending", 9)
    if db.get_setting("lok_sitting") is None: db.set_setting("lok_sitting", (date.fromisoformat(today) + timedelta(days=(5 - date.fromisoformat(today).weekday()) % 7 or 7)).isoformat())
    if db.get_setting("lok_target") is None: db.set_setting("lok_target", 25)
    db.set_setting("work_seed_day", today)


# ------------------------------------------------------------------ report (PDF / Word / Excel through kaaval.reports)
def report(sec, user, stations):
    from .reports import _meta
    from .config import stname
    S = []; title = sec
    if sec in ("Overview", "Task board"):
        title = "Station work – daily follow-up"; t = task_summary(rows("task", stations))
        S.append(dict(title="Follow-up text", lines=follow_up_text(stations, "8 PM").split("\n")))
        S.append(dict(title=f"Overdue tasks ({len(t['overdue'])})", cols=["No", "Task", "Owner", "Due", "Days over"], rows=[[r["task_no"], r["task"], r.get("owner", ""), fmtd(r["due"]), -days_from_today(r["due"])] for r in t["overdue"]]))
        S.append(dict(title="Owner-wise pending", cols=["Owner", "Pending", "Overdue"], rows=[[k, v[0], v[1]] for k, v in t["by_owner"]]))
    else:
        mod = {"MCU tracker": "mcu", "Bond-over & LIR": "bond", "Registers": "reg", "Passport / summons": "paper", "Lok Adalat": "lok", "School visits": "school", "District pending match": "dist"}[sec]
        if mod == "dist":
            M = dist_match(rows("dist", stations), rows("stsheet", stations)); title = "District pending list vs station sheet"
            S.append(dict(title=f"Match ({len(M)})", cols=["Flag", "Ref No", "Subject", "District date", "Station status", "Action taken", "Responsible"],
                          rows=[[f, (d or s)["ref_no"], (d or s).get("subject", ""), fmtd((d or {}).get("district_date", "")), (s or {}).get("station_status", "—"), (s or {}).get("action_taken", ""), (s or {}).get("owner", "")] for _, f, d, s in M]))
        else:
            R = rows(mod, stations); cols = [(c, l) for c, l, _ in MOD[mod]["cols"]]; title = MOD[mod]["title"]
            if mod == "mcu":
                m = mcu_summary(R, db.get_setting("mcu_district_pending"))
                S.append(dict(title="Summary", lines=[f"{k}: {v}" for k, v in m["cnt"].items()] + [f"Pending rowdy: {len(m['pend_rowdy'])} · pending all types: {len(m['pend_all'])}",
                              f"District figure: {m['district'] if m['district'] is not None else 'not entered'}" + (f" · gap {m['gap']}" if m["gap"] else "")]))
                S.append(dict(title="Mismatch flags", cols=["HS No", "Name", "Flag"], rows=[[r["hs_no"], r.get("name", ""), f] for r, f in m["flags"]]))
            if mod == "bond": S.append(dict(title="Alerts", cols=["HS No", "Name", "Level", "Alert"], rows=[[r["hs_no"], r.get("name", ""), lv, a] for r, lv, a in bond_alerts(R)]))
            if mod == "paper":
                a = paper_aging(R); S.append(dict(title="Pending – type x age", cols=["Type"] + [b for b, _, _ in AGE_BANDS] + ["Total"], rows=a["by_type"]))
                S.append(dict(title="Pending – staff x age", cols=["Staff"] + [b for b, _, _ in AGE_BANDS] + ["Total"], rows=a["by_staff"]))
            if mod == "lok":
                c = lok_counter(R); S.append(dict(title="Counter", lines=[f"Closed / referred: {c['closed']} of {c['total']} (target {db.get_setting('lok_target')})", f"Sitting: {fmtd(db.get_setting('lok_sitting') or '')} (confirm with DLSA)"]))
                S.append(dict(title="Staff-wise", cols=["Staff", "Allotted", "Closed", "Pending", "%"], rows=c["by_staff"]))
            S.append(dict(title=f"{title} ({len(R)})", cols=[l for _, l in cols], rows=[[stname(r["station"]) if c == "station" else (fmtd(r.get(c, "")) if dict((x, k) for x, _, k in MOD[mod]["cols"])[c] == "d" else r.get(c, "")) for c, _ in cols] for r in R]))
    return dict(kind="work", title=title, ta="", sections=S, meta=_meta(user, [("Stations", ", ".join(stname(s) for s in stations))]), filename="work_" + re.sub(r"\W+", "_", title.lower())[:30] + now_ist().strftime("_%d%m%Y_%H%M"))
