"""Business rules shared by the screens and the reports."""
import json
from datetime import date, datetime
from . import db
from .config import STATIONS, stname, sdof, now_ist, GRADES, OPEN_NOT

def today(): return now_ist().strftime("%Y-%m-%d")
def days(d): return (date.fromisoformat(today()) - date.fromisoformat(d)).days if d else None
def fmt(d): return ".".join(reversed(d.split("-"))) if d else "–"
def jl(s, default=None):
    try: return json.loads(s) if s else (default if default is not None else [])
    except Exception: return default if default is not None else []

def my_stations(u):
    if u["role"] == "sp": return list(STATIONS)
    if u["role"] == "dsp": return [k for k, v in STATIONS.items() if v[1] == u["sd"]]
    return [u["st"]]

def can_edit(u): return u["role"] in ("insp", "sho", "writer")
def can_field(u): return u["role"] in ("insp", "sho", "writer", "staff")     # field details + photo upload (beat staff only for HS in their scope)
def can_sign(u): return u["role"] in ("insp", "sho")
def can_export(u): return u["role"] != "staff"
def is_sup(u): return u["role"] in ("sp", "dsp", "insp", "sho", "writer")

def all_mine(u, st=None):
    S = my_stations(u); rows = db.q("select * from hs")
    return [h for h in rows if h["st"] in S and (not st or h["st"] == st) and (u["role"] != "staff" or (u["beat"] and h["beat"] == u["beat"]) or h["dare"] == u["id"])]

def freq(): return db.get_setting("freq")
def rnd(): return db.get_setting("round")
def last_check(hid):
    return db.one("select * from checks where hs=:h order by date desc, time desc limit 1", h=hid)
def overdue(h, lc=None):
    if h["status"] in ("In jail", "Closed"): return False, None
    lc = lc or last_check(h["id"]); d = days(lc["date"]) if lc else 999
    return d > freq()[h["grade"]], d

def deadline():
    r = rnd(); return datetime.fromisoformat(f"{r['deadline']}T{r['time']}:00+05:30")
def deadline_over(): return now_ist() > deadline()

def officer_name(oid):
    if oid == "insp": return "Inspector K. Manikandan (Demo)"
    u = db.one("select label from users where id=:i", i=oid); return u["label"] if u else (oid or "—")

def dare_label(h):
    """Dare officer: app user if linked, else the officer named in the imported HS list (text)."""
    if h.get("dare"): return officer_name(h["dare"])
    from .profile import get_extra
    ex = get_extra(h["id"]); return " ".join(x for x in [ex.get("dare_officer", ""), f"({ex['dare_officer_phone']})" if ex.get("dare_officer_phone") else ""] if x) or "—"

def round_visit(hid):
    r = rnd(); return db.one("select * from checks where hs=:h and dare=1 and date>=:s and date<=:e order by date desc, time desc limit 1", h=hid, s=r["start"], e=r["deadline"])

DS = {"none": ("No Dare officer", "🔴"), "jail": ("In jail – no house visit", "⚪"), "pending": ("Pending", "🟠"), "missed": ("MISSED", "🔴"), "visited": ("Visited", "🔵"), "nb": ("Notebook written", "🟡"), "seen": ("Inspector seen ✔", "🟢"), "ret": ("Returned by Inspector", "🔴")}
def dare_status(h):
    if not h["dare"]: return "none"
    if h["status"] == "In jail": return "jail"
    v = round_visit(h["id"])
    if not v: return "missed" if deadline_over() else "pending"
    if v["sign_status"] == "returned": return "ret"
    if v["sign_status"] == "seen": return "seen"
    return "nb" if v["notebook"] else "visited"
def dare_count(H):
    c = {k: 0 for k in DS}; c["hs"] = len(H)
    for h in H: c[dare_status(h)] += 1
    c["need"] = c["hs"] - c["jail"] - c["none"]; c["done"] = c["visited"] + c["nb"] + c["seen"] + c["ret"]; return c

def actions_for(ids): 
    return [a for a in db.q("select * from acts") if a["hs"] in ids]

def fin_count(h):
    f = jl(h["fin"], {}); return sum(1 for k in ["income", "it", "bank", "other", "property", "vehicle", "gold"] if f.get(k))
