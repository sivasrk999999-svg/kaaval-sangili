"""Station work modules (Model Police Station): UI pendency reduction, CCTV mapping, case property (seized vehicles) court disposal.
Business rules + DUMMY seed + report sections. Screens are in ui_station.py. Scope: same station rules as the HS screens (core.my_stations)."""
import json, math
from datetime import date, timedelta
from . import db
from .config import stname, now_ist
from .core import today, days, fmt, my_stations, jl
from .geo import GEO, dist_m

SCHEMA = [
    """create table if not exists ui_cases(id text primary key, st text, crno text, fir_date text, sections text, head text, io text, reason text, next_action text, due text,
       status text, closed_on text, disposal text, remarks text, updates text, last_upd text)""",
    """create table if not exists cctv(id text primary key, st text, beat integer, place text, lat double precision, lng double precision, owner_type text, owner text, phone text,
       cams integer, road integer, night integer, rec_days integer, status text, checked_on text, checked_by text, remarks text)""",
    """create table if not exists prop(id text primary key, st text, crno text, ptype text, regno text, make text, seized_on text, seized_under text, case_stage text, court text,
       owner text, owner_phone text, stage text, petition_on text, next_hearing text, order_ref text, disposed_on text, mode text, staff text, place text, remarks text, updates text)""",
]

# ------------------------------------------------------------------ UI (under investigation) pendency
UI_HEADS = ["Hurt / grievous hurt", "Theft", "House breaking", "Robbery / chain snatching", "Rioting", "Cheating", "Missing person", "Woman / child", "NDPS", "Prohibition", "COTPA", "Road accident", "Other"]
UI_REASONS = ["Wound certificate pending", "PM / FSL / chemical report pending", "Accused absconding / not traced", "Property not recovered", "CDR / CCTV / digital evidence pending",
              "Witness examination pending", "Sanction / prosecution opinion pending", "Investigation in progress", "Reason not written"]
UI_DISPOSAL = ["Charge sheet filed", "Final report – Mistake of fact", "Final report – Undetected", "Final report – Civil nature", "Transferred to other PS / unit"]
BANDS = [(0, 60, "< 60 days"), (60, 90, "60–90 days"), (90, 180, "3–6 months"), (180, 365, "6–12 months"), (365, 730, "1–2 years"), (730, 99999, "> 2 years")]
STALE_DAYS = 7   # no work-done entry in 7 days = RED (same rule as the CSR monitor)


def band(age):
    return next(b[2] for b in BANDS if b[0] <= (age or 0) < b[1])


def ui_mine(u, st=None):
    S = my_stations(u); rows = db.q("select * from ui_cases order by fir_date")
    return [c for c in rows if c["st"] in S and (not st or c["st"] == st) and (u["role"] != "staff" or c["io"] == u["id"])]


def ui_flags(c):
    """List of reasons a pending UI case is RED. Empty list = on track."""
    if c["status"] != "UI": return []
    f = []; t = today()
    if c["due"] and c["due"] < t: f.append(f"next action overdue since {fmt(c['due'])}")
    if not c["last_upd"]: f.append("no work-done entry yet")
    elif days(c["last_upd"]) > STALE_DAYS: f.append(f"no work-done entry for {days(c['last_upd'])} days")
    if c["reason"] in ("", None, "Reason not written"): f.append("UI reason not written")
    if not c["io"]: f.append("no IO")
    return f


def month_start(d=None):
    d = date.fromisoformat(d or today()); return d.replace(day=1).isoformat()


def ui_target():
    return db.get_setting("ui_target", {"pct": 25})


def ui_summary(C):
    """Month figures for the reduction tracker. opening = UI on the 1st of this month; target = pct of opening to be disposed this month."""
    m1 = month_start(); pend = [c for c in C if c["status"] == "UI"]
    opening = [c for c in C if c["fir_date"] < m1 and (c["status"] == "UI" or (c["closed_on"] or "") >= m1)]
    new = [c for c in C if c["fir_date"] >= m1]; closed = [c for c in C if c["status"] != "UI" and (c["closed_on"] or "") >= m1]
    tgt = math.ceil(len(opening) * ui_target()["pct"] / 100)
    return dict(pending=len(pend), opening=len(opening), new=len(new), closed=len(closed), cs=sum(1 for c in closed if c["disposal"] == "Charge sheet filed"),
                target=tgt, over90=sum(1 for c in pend if days(c["fir_date"]) > 90), over365=sum(1 for c in pend if days(c["fir_date"]) > 365),
                red=sum(1 for c in pend if ui_flags(c)), net=len(pend) - len(opening))


def io_name(uid):
    if not uid: return "— no IO —"
    r = db.one("select label from users where id=:i", i=uid); return r["label"] if r else uid


def ui_update(cid, user, text, reason=None, next_action=None, due=None):
    c = db.one("select * from ui_cases where id=:i", i=cid); U = jl(c["updates"]); t = today()
    U.append([t, now_ist().strftime("%H:%M"), f"{user['rank']} {user['name']}", text])
    db.q("update ui_cases set updates=:u, last_upd=:t, reason=coalesce(:r,reason), next_action=coalesce(:n,next_action), due=coalesce(:d,due) where id=:i",
         u=json.dumps(U), t=t, r=reason, n=next_action, d=due, i=cid)


def ui_close(cid, user, disposal, note=""):
    c = db.one("select * from ui_cases where id=:i", i=cid); U = jl(c["updates"]); t = today()
    U.append([t, now_ist().strftime("%H:%M"), f"{user['rank']} {user['name']}", f"DISPOSED – {disposal}. {note}".strip()])
    db.q("update ui_cases set status=:s, disposal=:d, closed_on=:t, last_upd=:t, updates=:u where id=:i", s="Disposed", d=disposal, t=t, u=json.dumps(U), i=cid)


# ------------------------------------------------------------------ CCTV
OWNER_TYPES = ["Police", "Govt / Corporation / Smart City", "Bank / ATM", "Shop / commercial", "Temple / church / mosque", "School / college / hospital", "Petrol bunk", "Residence", "Other"]
CAM_STATUS = ["Working", "Partly working", "Not working"]
NEAR_M = 150   # a point is "covered" if a working road-facing camera is within this many metres


def cctv_mine(u, st=None):
    S = my_stations(u); return [c for c in db.q("select * from cctv order by beat, place") if c["st"] in S and (not st or c["st"] == st)]


def cctv_near(lat, lng, cams, radius=300, working_only=False):
    out = []
    for c in cams:
        if c["lat"] is None or (working_only and c["status"] == "Not working"): continue
        d = dist_m(lat, lng, c["lat"], c["lng"])
        if d <= radius: out.append({**c, "dist": d})
    return sorted(out, key=lambda x: x["dist"])


def cctv_gaps(st, cams, hs=()):
    """Fixed points and A+/A HS houses with no working road-facing camera within NEAR_M metres."""
    good = [c for c in cams if c["status"] == "Working" and c["road"]]; pts = [(p[0], p[1], p[2], p[3]) for p in GEO.get(st, {}).get("pts", [])]
    pts += [(f"HS {h['hsno']} {h['alias']} (house)", h["lat"], h["lng"], h["beat"]) for h in hs if h["lat"] is not None and h["grade"] in ("A+", "A") and h["status"] != "Closed"]
    gaps = []
    for name, la, ln, bt in pts:
        n = cctv_near(la, ln, good, NEAR_M)
        if not n: gaps.append(dict(place=name, lat=la, lng=ln, beat=bt, nearest=min((dist_m(la, ln, c["lat"], c["lng"]) for c in good), default=None)))
    return gaps


def cctv_check(cid, user, status, remarks=""):
    db.q("update cctv set status=:s, checked_on=:t, checked_by=:b, remarks=:r where id=:i", s=status, t=today(), b=f"{user['rank']} {user['name']}", r=remarks, i=cid)


# ------------------------------------------------------------------ case property (seized vehicles) – court disposal
PTYPES = ["Two-wheeler", "Three-wheeler / auto", "Car / jeep", "Lorry / tractor", "Cycle", "Other property"]
SEIZED_UNDER = ["Crime case (BNSS 106 seizure)", "TN Prohibition Act", "MV Act", "Unclaimed / abandoned (BNSS 503)", "NDPS"]
STAGES = ["1. Lying – no action", "2. Owner traced / notice sent", "3. Petition filed in court", "4. Court order received", "5. Disposed"]
MODES = ["Returned to owner (interim custody / final order)", "Auctioned (court / Collector order)", "Handed to RTO / other dept", "Destroyed / scrapped as ordered", "Sent to court property room"]


def prop_mine(u, st=None):
    S = my_stations(u); return [p for p in db.q("select * from prop order by seized_on") if p["st"] in S and (not st or p["st"] == st)]


def prop_flags(p):
    if p["stage"].startswith("5"): return []
    f = []
    if p["stage"].startswith("1") and days(p["seized_on"]) > 30: f.append("no action after 30 days")
    if p["stage"].startswith("4"): f.append("order received – execute and clear")
    if p["next_hearing"] and p["next_hearing"] < today(): f.append(f"hearing {fmt(p['next_hearing'])} passed – update")
    if not p["staff"]: f.append("no staff allotted")
    return f


def prop_move(pid, user, stage, text="", **kw):
    p = db.one("select * from prop where id=:i", i=pid); U = jl(p["updates"])
    U.append([today(), now_ist().strftime("%H:%M"), f"{user['rank']} {user['name']}", f"{stage}. {text}".strip()])
    sets = {"stage": stage, "updates": json.dumps(U), **{k: v for k, v in kw.items() if v not in (None, "")}}
    if stage.startswith("5"): sets.setdefault("disposed_on", today())
    db.q("update prop set " + ", ".join(f"{k}=:{k}" for k in sets) + " where id=:id", id=pid, **sets)


# ------------------------------------------------------------------ report sections (used by reports.build)
def report(kind, user, st=None):
    if kind == "ui":
        C = ui_mine(user, st); P = [c for c in C if c["status"] == "UI"]; s = ui_summary(C)
        lines = [f"UI pending: {s['pending']} (opening this month {s['opening']}, new {s['new']}, disposed {s['closed']} – charge sheets {s['cs']})",
                 f"Target this month: dispose {s['target']} ({ui_target()['pct']}% of opening) – done {s['closed']}", f"Over 90 days: {s['over90']} · over 1 year: {s['over365']} · RED: {s['red']}"]
        bands = [[b[2], sum(1 for c in P if band(days(c["fir_date"])) == b[2])] for b in BANDS]
        reasons = [[r, sum(1 for c in P if (c["reason"] or "Reason not written") == r)] for r in UI_REASONS]
        ios = sorted({c["io"] for c in C}, key=lambda x: io_name(x))
        iow = [[io_name(i), sum(1 for c in P if c["io"] == i), sum(1 for c in P if c["io"] == i and days(c["fir_date"]) > 90), sum(1 for c in P if c["io"] == i and ui_flags(c)),
                sum(1 for c in C if c["io"] == i and c["status"] != "UI" and (c["closed_on"] or "") >= month_start())] for i in ios]
        rows = [[stname(c["st"]), c["crno"], fmt(c["fir_date"]), days(c["fir_date"]), c["sections"], c["head"], io_name(c["io"]), c["reason"], c["next_action"], fmt(c["due"]), "; ".join(ui_flags(c)) or "OK"] for c in P]
        return dict(title="UI pendency reduction report", ta="புலன் விசாரணை நிலுவை குறைப்பு அறிக்கை", sections=[
            dict(title="Summary", lines=lines), dict(title="Age-wise", cols=["Age", "UI cases"], rows=bands), dict(title="Reason-wise", cols=["UI reason", "Cases"], rows=reasons),
            dict(title="IO-wise", cols=["IO", "UI", "> 90 days", "RED", "Disposed this month"], rows=iow),
            dict(title=f"Pending UI list ({len(rows)})", cols=["Station", "Cr. No", "FIR date", "Days", "Sections", "Head", "IO", "UI reason", "Next action", "Due", "Flag"], rows=rows)])
    if kind == "cctv":
        C = cctv_mine(user, st); stns = sorted({c["st"] for c in C}) or ([st] if st else [])
        rows = [[stname(c["st"]), c["beat"], c["place"], c["owner_type"], c["owner"], c["phone"], c["cams"], "Yes" if c["road"] else "No", "Yes" if c["night"] else "No", c["rec_days"], c["status"], fmt(c["checked_on"]), f"{c['lat']:.5f}, {c['lng']:.5f}"] for c in C]
        hs = db.q("select * from hs"); gaps = [g for s_ in stns for g in cctv_gaps(s_, [c for c in C if c["st"] == s_], [h for h in hs if h["st"] == s_])]
        beat = [[f"Beat {b}", sum(1 for c in C if c["beat"] == b), sum(c["cams"] for c in C if c["beat"] == b), sum(1 for c in C if c["beat"] == b and c["status"] == "Working"), sum(1 for c in C if c["beat"] == b and c["status"] != "Working")] for b in sorted({c["beat"] for c in C})]
        return dict(title="CCTV mapping register", ta="CCTV வரைபட பதிவேடு", sections=[
            dict(title="Beat-wise", cols=["Beat", "Points", "Cameras", "Working points", "Not / partly working"], rows=beat),
            dict(title=f"CCTV points ({len(rows)})", cols=["Station", "Beat", "Place", "Owner type", "Owner", "Phone", "Cams", "Road-facing", "Night", "Rec. days", "Status", "Checked", "Lat, Lng"], rows=rows),
            dict(title=f"Coverage gaps – no working road-facing camera within {NEAR_M} m ({len(gaps)})", cols=["Place", "Beat", "Nearest working camera (m)"], rows=[[g["place"], g["beat"], g["nearest"] if g["nearest"] is not None else "none"] for g in gaps])])
    if kind == "prop":
        Pr = prop_mine(user, st); L = [p for p in Pr if not p["stage"].startswith("5")]
        stg = [[s_, sum(1 for p in Pr if p["stage"] == s_), sum(1 for p in Pr if p["stage"] == s_ and days(p["seized_on"]) > 365)] for s_ in STAGES]
        typ = [[t, sum(1 for p in L if p["ptype"] == t)] for t in PTYPES]
        rows = [[stname(p["st"]), p["crno"], p["ptype"], p["regno"], p["make"], fmt(p["seized_on"]), days(p["seized_on"]), p["seized_under"], p["case_stage"], p["court"], p["stage"], fmt(p["next_hearing"]), p["staff"], "; ".join(prop_flags(p)) or "OK"] for p in L]
        return dict(title="Case property (seized vehicles) disposal report", ta="வழக்கு சொத்து (பறிமுதல் வாகனங்கள்) ஒப்படைப்பு அறிக்கை", sections=[
            dict(title="Stage-wise", cols=["Stage", "Items", "> 1 year in station"], rows=stg), dict(title="Type-wise (not yet cleared)", cols=["Type", "Items"], rows=typ),
            dict(title=f"Not yet cleared ({len(rows)})", cols=["Station", "Cr. No", "Type", "Reg. No", "Make", "Seized", "Days", "Seized under", "Case stage", "Court", "Stage", "Next hearing", "Staff", "Flag"], rows=rows)])
    raise KeyError(kind)


# ------------------------------------------------------------------ DUMMY seed
def seed(today_s, users):
    td = date.fromisoformat(today_s); ago = lambda n: (td - timedelta(days=n)).isoformat()
    ios = [u[0] for u in users if u[4] == "te" and u[3] in ("staff", "insp") and u[2].startswith(("SI", "SSI", "Inspector"))] or ["insp"]
    for t in ("ui_cases", "cctv", "prop"): db.q(f"delete from {t}")
    secs = ["BNS 115(2), 118(1)", "BNS 303(2)", "BNS 331(4), 305", "BNS 309(4)", "BNS 189(2), 191(2)", "BNS 318(4)", "Man missing", "BNS 74", "NDPS 8(c) r/w 20(b)(ii)(A)", "TNP Act 4(1)(a)", "COTPA 4, 6", "BNS 281, 125(a)", "BNS 296(b)"]
    ages = [15, 28, 41, 55, 66, 74, 88, 95, 120, 150, 175, 200, 240, 280, 320, 370, 410, 480, 560, 640, 700, 760, 820, 900, 1000, 35, 47, 62, 130, 260, 390, 610]
    for i, a in enumerate(ages):
        h = i % len(UI_HEADS); rsn = UI_REASONS[(i * 3) % len(UI_REASONS)] if i % 7 else "Reason not written"; fd = ago(a)
        closed = i in (25, 26, 27, 28, 29, 30, 31); upd = None if i % 5 == 4 else ago([1, 2, 3, 9, 12, 20][i % 6])
        U = [[upd, "11:00", "SSI (Demo)", "(demo) witness examined, statement recorded"]] if upd else []
        db.q("""insert into ui_cases(id,st,crno,fir_date,sections,head,io,reason,next_action,due,status,closed_on,disposal,remarks,updates,last_upd)
                values(:id,'te',:cr,:fd,:s,:h,:io,:r,:na,:due,:st,:co,:di,'',:u,:lu)""",
             id=f"ui{i+1}", cr=f"D{100+i*9}/{fd[2:4]} (demo)", fd=fd, s=secs[h], h=UI_HEADS[h], io="" if i == 13 else ios[i % len(ios)], r=rsn,
             na=["Get W/C from GH", "Send FSL reminder", "Trace accused – CDR", "Examine 2 witnesses", "Prepare final report draft"][i % 5], due=ago([-3, 2, -6, 10, -1][i % 5]),
             st="Disposed" if closed else "UI", co=ago(i % 6) if closed else None, di=UI_DISPOSAL[0] if closed and i % 3 else (UI_DISPOSAL[1] if closed else None), u=json.dumps(U), lu=upd)
    g = GEO["te"]; places = ["Keelavasal market", "Palliagraharam bus stop", "Karanthai junction", "East Gate signal", "Town Karambai street", "T-Square, Pattukottai Rd", "Delta Cop point", "M.Chavadi",
                             "Old bus stand road", "NH 36 service road", "Railway gate (Santhapillai)", "Nagai Rd petrol bunk", "SBI ATM, East Gate", "Big Temple east road", "Govt school, Karanthai", "Thamarai school"]
    for i, pl in enumerate(places):
        if i < len(g["pts"]): la, ln, bt = g["pts"][i][1] + 0.0003, g["pts"][i][2] + 0.0002, g["pts"][i][3]
        else:
            bt = (i % 4) + 1; P = g["beats"][bt]; la = min(p[0] for p in P) + 0.002 + (i * 0.0011) % 0.008; ln = min(p[1] for p in P) + 0.002 + (i * 0.0017) % 0.010
        if i in (6, 9): continue   # leave Delta Cop point / NH service road without a camera so the gap list has entries
        db.q("""insert into cctv(id,st,beat,place,lat,lng,owner_type,owner,phone,cams,road,night,rec_days,status,checked_on,checked_by,remarks)
                values(:id,'te',:b,:p,:la,:ln,:ot,:o,:ph,:c,:r,:n,:rd,:s,:co,'Gr I PC 1101','(demo)')""",
             id=f"cc{i+1}", b=bt, p=pl + " (demo)", la=round(la, 6), ln=round(ln, 6), ot=OWNER_TYPES[i % len(OWNER_TYPES)], o=f"(Demo) Owner {i+1}", ph=f"90000 0{1000+i}",
             c=1 + i % 4, r=int(i % 5 != 3), n=int(i % 3 != 1), rd=[7, 15, 30, 3][i % 4], s=CAM_STATUS[0] if i % 4 else CAM_STATUS[2 if i % 8 == 0 else 1], co=ago(i * 4))
    makes = ["Hero Splendor", "TVS XL", "Honda Activa", "Bajaj Pulsar", "Bajaj RE auto", "Maruti Omni", "Tata Ace", "Cycle"]
    for i in range(22):
        t = [0, 0, 0, 0, 1, 2, 3, 4][i % 8]; sz = ago([20, 45, 90, 160, 240, 400, 520, 700, 900, 1200][i % 10] + i); stg = STAGES[[0, 0, 0, 1, 2, 3, 4, 0, 1, 2, 0][i % 11]]
        db.q("""insert into prop(id,st,crno,ptype,regno,make,seized_on,seized_under,case_stage,court,owner,owner_phone,stage,petition_on,next_hearing,order_ref,disposed_on,mode,staff,place,remarks,updates)
                values(:id,'te',:cr,:pt,:rg,:mk,:sz,:su,:cs,:ct,:ow,'',:stg,:pe,:nh,'',:do,:mo,:sf,:pl,'','[]')""",
             id=f"pr{i+1}", cr=f"D{300+i*7}/{sz[2:4]} (demo)", pt=PTYPES[t], rg=f"TN 49 X{i:02d} {1000+i*37} (demo)" if t != 4 else "", mk=makes[i % len(makes)], sz=sz,
             su=SEIZED_UNDER[i % len(SEIZED_UNDER)], cs=["UI", "PT", "Disposed"][i % 3], ct=["JM-I Thanjavur", "JM-II Thanjavur", "CJM Thanjavur"][i % 3], ow=f"(Demo) Owner {i+1}" if i % 4 else "not traced",
             stg=stg, pe=ago(30) if stg[0] in "345" else None, nh=ago([-5, 3, -12][i % 3]) if stg[0] == "3" else None, do=ago(4) if stg[0] == "5" else None,
             mo=MODES[0] if stg[0] == "5" else None, sf="" if i % 9 == 8 else ["Gr I PC 1101", "HC (Demo) 2517", "SSI 848"][i % 3], pl="Station yard" if i % 5 else "Station backyard shed")
    db.set_setting("ui_target", {"pct": 25})
