"""Streamlit screens. Every screen checks the logged-in user's role/scope through core.* helpers."""
import base64, hashlib, html, io, json
import pandas as pd
import streamlit as st
import bcrypt
from . import db, core, reports
from .config import *
from . import profile as prof
from .core import can_field
from .core import fmt, jl, days, today, my_stations, can_edit, can_sign, can_export, is_sup, all_mine, overdue, last_check, dare_status, dare_count, officer_name, DS
from .geo import GEO, BCOL, dist_m, loc_tag, loc_txt, gm_dir, gm_pin, google_map_html
from .search import hs_matches
from .ai import AI, AIError, LABEL
from .media import stamp_image, mime_for
from .contacts import GROUPS
from .theme import chip_html, DARE_TONE, GRADE_TONE


def t(ta, en): return ta if st.session_state.get("lang", "ta") == "ta" else en      # Tamil is the default language
def U(): return st.session_state["user"]
def log(a): db.audit((f"{U()['rank']} {U()['name']} ({U()['id']})" + ("" if require_login() else " [unverified]")) if "user" in st.session_state else "anon", a)
def ai() -> AI:
    return AI(audit_cb=lambda kind, sha, n, ms, status, model: log(f"AI call {kind} · {model} · sha256 {sha[:16]}… · {n} bytes · {ms} ms · {status}"))
def img(b64, w=70):
    if b64: st.image(base64.b64decode(b64), width=w)
GCOL = {"A+": "red", "A": "orange", "B": "blue", "C": "gray"}
def dare_lbl(h): return officer_name(h["dare"]) if h["dare"] else "not assigned"     # label = "<rank> <name>"
def chip(t, c="gray"): return f":{c}-background[{t}]"
def scope_lbl(u): return ("Thanjavur District" if len(STATIONS) > 1 else stname(next(iter(STATIONS))) + " PS (pilot)") if u["role"] == "sp" else f"{u['sd']} Sub-Division" if u["role"] == "dsp" else stname(u["st"]) + " PS" + (f" – Beat {u['beat']}" if u["role"] == "staff" and u["beat"] else "")


# ------------------------------------------------------------------ login
def role_picker():
    """No-login demo entry: pick a name / role. NOT secure – dummy data only (see README / security note)."""
    st.markdown(f"<h1 style='text-align:center;margin-bottom:0'>{APP_NAME_TA}</h1><p style='text-align:center'><b>{APP_NAME}</b> – HS Management<br>{DISTRICT.title()}</p>", unsafe_allow_html=True)
    st.warning("DEMO – dummy data only. No login is needed, so anyone with this link can read and edit everything and the audit log cannot prove who did what. Never put real HS data in this version.")
    rows = db.q("select * from users where active=1 order by case role when 'sp' then 0 when 'dsp' then 1 when 'insp' then 2 when 'sho' then 3 when 'writer' then 4 else 5 end, id")
    lab = lambda u: f"{ROLE_LBL[u['role']]} – {u['rank']} {u['name']}" + (f" · {stname(u['st'])}" if u["st"] else "") + (" · Dare officer" if u["dare"] and u["role"] == "staff" else "")
    pick = st.selectbox("Who are you? / நீங்கள் யார்?", rows, format_func=lab)
    if st.button("Continue / தொடரவும்", type="primary"):
        st.session_state["user"] = pick; db.audit("unverified", f"Entered as {pick['rank']} {pick['name']} ({pick['id']}) – role picker, identity NOT verified"); st.rerun()


def login():
    if not require_login(): return role_picker()
    st.markdown(f"<h1 style='text-align:center;margin-bottom:0'>{APP_NAME_TA}</h1><p style='text-align:center'><b>{APP_NAME}</b> – HS Management<br>{DISTRICT.title()}</p>", unsafe_allow_html=True)
    if demo_mode(): st.warning("DEMO – dummy data only. Logins: sp, dsp, insp, sho, 2860, 1101, 848, d1–d8, kesho · password demo123")
    with st.form("login"):
        uid = st.text_input("User ID"); pw = st.text_input("Password", type="password"); ok = st.form_submit_button("Login", type="primary")
    if ok:
        if st.session_state.get("fails", 0) >= 5: st.error("Too many wrong attempts – reload the page / ask SP office to reset."); return
        u = db.one("select * from users where id=:i and active=1", i=uid.strip())
        if u and bcrypt.checkpw(pw.encode(), u["pw_hash"].encode()):
            st.session_state["user"] = u; st.session_state["fails"] = 0; log("Login"); st.rerun()
        else: st.session_state["fails"] = st.session_state.get("fails", 0) + 1; db.audit(uid.strip() or "?", "Failed login"); st.error("User ID / password wrong")


# ------------------------------------------------------------------ dashboard
def dashboard():
    u = U(); H = [h for h in all_mine(u) if h["status"] != "Closed"]; ids = {h["id"] for h in H}
    st.subheader("முகப்பு / Dashboard"); r = core.rnd(); dl = core.deadline(); over = core.deadline_over()
    st.info(f"🛡 {r['label']} – visit + notebook by **{fmt(r['deadline'])} {r['time']} IST** · " + ("**deadline over**" if over else f"{int((dl - now_ist()).total_seconds() // 60) // 60} h {int((dl - now_ist()).total_seconds() // 60) % 60} min left"))
    od = [h for h in H if overdue(h)[0]]; c = dare_count([h for h in H if h["dare"]]); wk = {x["hs"] for x in db.q("select hs from checks where date>=:d", d=(date_ago(6))) if x["hs"] in ids}
    a, b, c2, d = st.columns(4); a.metric("HS", len(H)); b.metric("Checked 7 d", len(wk)); c2.metric("Overdue", len(od)); d.metric("Dare visited", f"{c['done']}/{c['need']}")
    if od: st.error(f"⏰ {len(od)} HS check overdue"); st.dataframe(pd.DataFrame([[stname(h["st"]), h["hsno"], h["alias"], h["grade"], h["beat"], dare_lbl(h), overdue(h)[1]] for h in od[:15]], columns=["Station", "HS No", "Alias", "Gr", "Beat", "Dare officer", "Days"]), hide_index=True, width="stretch")
    if c["missed"] or c["ret"]: st.warning(f"Dare round: {c['missed']} missed, {c['ret']} returned by Inspector")
    A = [a for a in core.actions_for(ids) if a["status"] not in OPEN_NOT]
    st.caption(f"Open actions: {len(A)} (NBW {sum(a['type']=='nbw' for a in A)}, Goondas {sum(a['type']=='goondas' for a in A)}, Bond/Violation {sum(a['type'] in ('bond','bondviol') for a in A)})")
    from . import station as S
    us = S.ui_summary(S.ui_mine(u)); cams = S.cctv_mine(u); pl = [p for p in S.prop_mine(u) if not p["stage"].startswith("5")]
    st.caption(f"Model station: UI pending {us['pending']} ({us['red']} RED, disposed {us['closed']}/{us['target']} this month) · CCTV {sum(c['status']=='Working' for c in cams)}/{len(cams)} working"
               + ("" if u["role"] == "staff" else f" · case property lying {len(pl)}"))

def date_ago(n):
    from datetime import date, timedelta
    return (date.fromisoformat(today()) - timedelta(days=n)).isoformat()


# ------------------------------------------------------------------ HS register / detail
def st_filter(key="stf"):
    S = my_stations(U())
    if len(S) < 2: return S[0] if S else None
    v = st.selectbox("Station", ["All stations"] + [f"{stname(k)} ({sdof(k)})" for k in S], key=key)
    return None if v == "All stations" else S[[f"{stname(k)} ({sdof(k)})" for k in S].index(v)]

def hs_list():
    st.subheader("HS பதிவேடு / Register"); u = U(); stf = st_filter()
    q = st.text_input(t("🔍 தேடுக – பெயர் / பட்டப்பெயர் / HS எண் / தந்தை பெயர்", "🔍 Search – name / alias / HS No / father"), placeholder=t("தமிழ் அல்லது English: குட்டி, kutty, D-105", "Tamil or English: kutty, D-105"))
    c1, c2, c3 = st.columns(3); gr = c1.multiselect("Grade", GRADES); bt = c2.selectbox("Beat", ["All", 1, 2, 3, 4]); sts = c3.selectbox("Status", ["All", "Active", "In jail", "Absconding", "Staying outside"])
    H = all_mine(u, stf)
    if q: H = [h for h in H if hs_matches(h, q)]
    if gr: H = [h for h in H if h["grade"] in gr]
    if bt != "All": H = [h for h in H if h["beat"] == bt]
    if sts != "All": H = [h for h in H if h["status"] == sts]
    st.caption(f"{len(H)} HS")
    for h in H[:60]:
        o, d = overdue(h)
        with st.container(border=True):
            c = st.columns([1, 6, 2]); fa, fb, _ = prof.completeness(h); npho = prof.photo_count(h["id"])
            with c[0]: img(h["photo"], 56)
            c[1].markdown(f"**{h['name'].replace('(Demo) ','')}** {h['ta'] or ''} @ {h['alias']}  \n{chip(h['grade'], GCOL.get(h['grade'], 'gray'))} HS {h['hsno']} · {stname(h['st'])} · Beat {h['beat']} · {h['status']}" + (f" · :red[check overdue {d} d]" if o else "") + f"  \n👮 Dare officer: **{dare_lbl(h)}**" + f"  \n📷 {npho} · Profile {fa}/{fb}" + (" ✅" if fa == fb else ""))
            if c[2].button("Open", key="o" + h["id"], width="stretch"): st.session_state["hs"] = h["id"]; st.session_state["page"] = "HS detail"; st.rerun()
    if can_edit(u): 
        with st.expander("➕ Add HS"): hs_form(None)

def hs_form(h):
    u = U(); S = my_stations(u)
    with st.form("hsform" + (h["id"] if h else "new")):
        c1, c2 = st.columns(2); name = c1.text_input("Name (English)", h["name"] if h else ""); ta = c2.text_input("Name (Tamil)", h["ta"] if h else ""); alias = c1.text_input("Alias", h["alias"] if h else ""); father = c2.text_input("Father", h["father"] if h else "")
        hsno = c1.text_input("HS No", h["hsno"] if h else ""); gr = c2.selectbox("Grade", GRADES, GRADES.index(h["grade"]) if h else 2); beat = c1.selectbox("Beat", [1, 2, 3, 4], (h["beat"] - 1) if h else 0)
        stn = c2.selectbox("Station", S, S.index(h["st"]) if h and h["st"] in S else 0, format_func=stname); addr = st.text_input("Address", h["address"] if h else ""); ph = c1.text_input("Phone", h["phone"] if h else ""); age = c2.number_input("Age", 10, 99, h["age"] if h else 30)
        if st.form_submit_button("Save", type="primary"):
            if not (name and hsno): st.error("Name and HS No required"); return
            hid = h["id"] if h else "h" + hashlib.md5((hsno + stn).encode()).hexdigest()[:8]
            if h: db.q("update hs set name=:n,ta=:t,alias=:a,father=:f,hsno=:no,grade=:g,beat=:b,st=:s,address=:ad,phone=:p,age=:ag where id=:i", n=name, t=ta, a=alias, f=father, no=hsno, g=gr, b=beat, s=stn, ad=addr, p=ph, ag=age, i=hid)
            else: db.q("insert into hs(id,st,hsno,name,ta,alias,father,age,grade,beat,address,phone,status,cases,family,assoc,fin) values(:i,:s,:no,:n,:t,:a,:f,:ag,:g,:b,:ad,:p,'Active','[]','[]','[]','{}')", i=hid, s=stn, no=hsno, n=name, t=ta, a=alias, f=father, ag=age, g=gr, b=beat, ad=addr, p=ph)
            log(("Edited" if h else "Added") + f" HS {hsno}"); st.success("Saved"); st.rerun()

def hs_detail():
    u = U(); h = db.one("select * from hs where id=:i", i=st.session_state.get("hs"))
    if not h or h["st"] not in my_stations(u) or (u["role"] == "staff" and not (u["beat"] and h["beat"] == u["beat"]) and h["dare"] != u["id"]): st.warning("Not found / no access"); return
    o, d = overdue(h); c = st.columns([1, 4]); 
    with c[0]: img(h["photo"], 110)
    c[1].markdown(f"### {h['name']} @ {h['alias']}\n{h['ta'] or ''}  \nHS **{h['hsno']}** · `{h['grade']}` · Beat {h['beat']} · {stname(h['st'])} PS · {sdof(h['st'])} S/D  \n{h['status']}" + (f" · :red[check overdue {d} d]" if o else "") + f"  \nDare officer: {core.dare_label(h)}")
    fa, fb, miss = prof.completeness(h)
    st.progress(fa / fb, text=f"Profile {fa}/{fb} filled" + (" – missing: " + ", ".join(miss) if miss else " ✅"))
    ftab, ptab, *tabs = st.tabs(["Full profile", "📷 Photos", "Particulars", "Visits / checks", "Actions", "Map / location", "Formats & reports", "Edit"])
    with ftab: full_profile(h)
    with ptab: photo_tab(h)
    with tabs[0]:
        st.write(f"**Address:** {h['address']}  \n**Phone:** {h['phone']} · **Father:** {h['father']} · **Age:** {h['age']} · **Occupation:** {h['occupation']}")
        for k in ["cases", "family", "assoc"]:
            T = reports.TBL[k]; rows = jl(h[k]); st.markdown(f"**{T[0]}**"); st.dataframe(pd.DataFrame(rows, columns=T[1]) if rows else pd.DataFrame(columns=T[1]), hide_index=True, width="stretch")
        fin = jl(h["fin"], {})
        if can_edit(u) or u["role"] in ("sp", "dsp"):
            for k in ["income", "it", "bank", "other", "property", "vehicle", "gold"]:
                T = reports.TBL[k]
                if fin.get(k): st.markdown(f"**{T[0]}**"); st.dataframe(pd.DataFrame(fin[k], columns=T[1]), hide_index=True, width="stretch")
            if can_edit(u):
                with st.expander("➕ Add row to a table"):
                    keys = {**{k: reports.TBL[k][0] for k in reports.TBL}}; k = st.selectbox("Table", list(keys), format_func=lambda x: keys[x]); cols = reports.TBL[k][1]
                    vals = [st.text_input(cc, key=f"nr_{k}_{i}") for i, cc in enumerate(cols)]
                    if st.button("Add row"):
                        if k in ("cases", "family", "assoc"): rows = jl(h[k]); rows.append(vals); db.q(f"update hs set {k}=:v where id=:i", v=json.dumps(rows), i=h["id"])
                        else: fin.setdefault(k, []).append(vals); db.q("update hs set fin=:v where id=:i", v=json.dumps(fin), i=h["id"])
                        log(f"Added {k} row – HS {h['hsno']}"); st.rerun()
    with tabs[1]:
        if u["role"] not in ("sp", "dsp") and h["status"] != "In jail":
            if st.button("📝 New visit / check entry", type="primary"): st.session_state["visit_hs"] = h["id"]; st.session_state["page"] = "Visit entry"; st.rerun()
        C = db.q("select * from checks where hs=:h order by date desc, time desc limit 15", h=h["id"])
        for c in C:
            with st.container(border=True):
                st.markdown(f"**{fmt(c['date'])} {c['time']} IST** · {c['by_name']} · {'Present' if c['present'] else 'Absent'}" + (" · Dare visit" if c["dare"] else "") + (f" · {chip('Inspector seen','green')}" if c["sign_status"] == "seen" else f" · {chip('Returned','red')}" if c["sign_status"] == "returned" else ""))
                st.caption(c["remarks"] or ""); 
                if c["loc"]: st.caption(loc_txt(jl(c["loc"], {})))
                for m in db.q("select * from media where check_id=:c", c=c["id"]): media_card(m)
    with tabs[2]:
        A = db.q("select * from acts where hs=:h order by date desc", h=h["id"]); st.dataframe(pd.DataFrame([[ACT_TYPES.get(a["type"], a["type"]), fmt(a["date"]), a["status"], a["ref"], fmt(a["due"]), a["note"]] for a in A], columns=["Action", "Date", "Status", "Reference", "Due", "Note"]), hide_index=True, width="stretch")
        if can_edit(u) or u["role"] == "dsp":
            with st.expander("➕ Add / update action"):
                t = st.selectbox("Type", list(ACT_TYPES), format_func=lambda x: ACT_TYPES[x]); s = st.selectbox("Status", ACT_STATUS); ref = st.text_input("Reference"); due = st.date_input("Due"); note = st.text_input("Note")
                if st.button("Save action"): db.q("insert into acts(id,hs,type,date,status,ref,due,note) values(:i,:h,:t,:d,:s,:r,:du,:n)", i="a" + hashlib.md5(str(now_ist()).encode()).hexdigest()[:8], h=h["id"], t=t, d=today(), s=s, r=ref, du=str(due), n=note); log(f"Action {t} – HS {h['hsno']}"); st.rerun()
    with tabs[3]: hs_location(h)
    with tabs[4]:
        if can_export(u): report_downloads(["hs_sheet", "hs_profile", "fin", "offender"], hsid=h["id"], filt={})
        else: st.info("Export not allowed for beat staff")
    with tabs[5]:
        if can_edit(u): hs_form(h)
        else: st.info("View only")

def full_profile(h):
    """Detailed HS profile: view by section + edit form (field staff can fill it from the phone)."""
    u = U(); ex = prof.get_extra(h["id"]); m = prof.extra_meta(h["id"])
    st.caption(f"Last updated: {m['updated_at']} by {m['updated_by']}" if m else "Not filled yet.")
    for sec, F in prof.FIELDS.items():
        st.markdown(f"**{sec}**")
        st.dataframe(pd.DataFrame([[l, ex.get(k, "")] for k, l, *_ in F], columns=["Item", "Details"]), hide_index=True, width="stretch")
        if sec.startswith("B."): st.caption("House GPS: " + (f"{h['lat']:.5f}, {h['lng']:.5f} ({h['geo_src'] or '–'})" if h["lat"] is not None else "not set – Map / location tab-la save pannunga"))
    st.markdown("**D. Associates**"); A = jl(h["assoc"]); st.dataframe(pd.DataFrame(A, columns=reports.TBL["assoc"][1]) if A else pd.DataFrame(columns=reports.TBL["assoc"][1]), hide_index=True, width="stretch")
    for k, (t, cols) in prof.LISTS.items():
        st.markdown(f"**{t}**"); R = ex.get(k, []); st.dataframe(pd.DataFrame(R, columns=cols) if R else pd.DataFrame(columns=cols), hide_index=True, width="stretch")
    st.markdown("**G. Last visit / check log**")
    C = db.q("select * from checks where hs=:h order by date desc, time desc limit 10", h=h["id"])
    st.dataframe(pd.DataFrame([[f"{fmt(c['date'])} {c['time']}", c["by_name"], "Yes" if c["present"] else "No", "GPS" if c["lat"] is not None else "–", c["remarks"]] for c in C], columns=["Date & time", "By", "Seen?", "GPS", "Findings"]), hide_index=True, width="stretch")
    if not can_field(u): return
    with st.expander("✏ Fill / update field details", expanded=not ex):
        with st.form("prof" + h["id"]):
            new = {}
            for sec, F in prof.FIELDS.items():
                st.markdown(f"**{sec}**"); cols = st.columns(2)
                for i, (k, l, kind, opts) in enumerate(F):
                    c = cols[i % 2]
                    if kind == "select": new[k] = c.selectbox(l, opts, opts.index(ex.get(k, "")) if ex.get(k, "") in opts else 0, key=f"pf_{k}")
                    else: new[k] = c.text_input(l, ex.get(k, ""), key=f"pf_{k}")
            st.caption("Aadhaar: last 4 digits mattum. Full number save aagaadhu.")
            for k, (t, cols) in prof.LISTS.items():
                st.markdown(f"**{t}** – row add panna keezha '+' click pannunga")
                new[k] = st.data_editor(pd.DataFrame(ex.get(k, []), columns=cols) if ex.get(k) else pd.DataFrame(columns=cols, dtype=str), num_rows="dynamic", key=f"pe_{k}", width="stretch").fillna("").values.tolist()
            if st.form_submit_button("Save field details", type="primary"):
                old = {k: v for k, v in ex.items()}; d = prof.save_extra(h["id"], new, f"{u['rank']} {u['name']}")
                ch = sorted(k for k in set(old) | set(d) if old.get(k) != d.get(k))
                log(f"HS field details saved – HS {h['hsno']} (changed: {', '.join(ch) or 'none'})"); st.success("Saved"); st.rerun()

def photo_tab(h):
    """Upload / camera photos per HS (face, house, vehicle …). Date, time, GPS and HS are burned into each photo; SHA-256 of the original is kept."""
    u = U(); P = prof.photos(h["id"])
    if P:
        cols = st.columns(3)
        for i, p in enumerate(P):
            with cols[i % 3]:
                st.image(base64.b64decode(p["data"]), width="stretch")
                st.caption(f"{'⭐ ' if p['main'] else ''}{prof.PHOTO_KINDS.get(p['kind'], p['kind'])} · {p['at']} · {p['by_name']}" + (f" · {p['note']}" if p["note"] else ""))
                if can_field(u) and not p["main"] and p["kind"] in ("face", "face_side", "full") and st.button("⭐ Main photo", key="mp" + p["id"]):
                    prof.set_main(h["id"], p["id"]); log(f"Main photo set – HS {h['hsno']}"); st.rerun()
                if can_edit(u) and st.button("🗑 Delete", key="dp" + p["id"]):
                    prof.delete_photo(h["id"], p["id"]); log(f"HS photo deleted – HS {h['hsno']} ({p['kind']}, {p['at']}, sha {p['hash'][:12]})"); st.rerun()
    else: st.info("Photo illa. Face, house, vehicle photo edunga.")
    if not can_field(u): return
    st.markdown("**➕ Photo add pannunga**")
    kind = st.selectbox("Photo type", list(prof.PHOTO_KINDS), format_func=lambda k: prof.PHOTO_KINDS[k], key="phk" + h["id"])
    cam = st.camera_input("Camera (browser camera permission → Allow)", key="phc" + h["id"])
    ups = st.file_uploader("…allathu phone camera / gallery – oru thadavai pala photo select pannalam", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True, key="phu" + h["id"])
    note = st.text_input("Note (optional – e.g. 'new bike', 'house back side')", key="phn" + h["id"]); gps = get_gps("phgps" + h["id"])
    st.caption(("📍 " + loc_txt(loc_tag(gps[0], gps[1], gps[2]))) if gps else "GPS varala – stamp-la 'GPS not available' nu varum.")
    if st.button("Save photo(s)", type="primary", key="phs" + h["id"]):
        files = ([cam] if cam else []) + list(ups or [])
        if not files: st.error("Mudhalla photo edunga / select pannunga."); return
        n = now_ist(); at = f"{n:%d.%m.%Y %H:%M:%S} IST"; saved = 0
        for f in files:
            raw = f.getvalue()
            if len(raw) > 15 * 1024 * 1024: st.error(f"{getattr(f, 'name', 'photo')} – 15 MB-ku mela, skip."); continue
            gtxt = f"GPS {gps[0]:.5f}, {gps[1]:.5f} ±{round(gps[2])} m" if gps else "GPS not available"
            try: stored = stamp_image(raw, [f"HS {h['hsno']} · {h['alias']} · {prof.PHOTO_KINDS[kind]}", f"{at} · {u['rank']} {u['name']}", gtxt])
            except Exception: st.error(f"{getattr(f, 'name', 'photo')} – image open aagala, skip."); continue
            prof.add_photo(h, kind, raw, stored, u["id"], f"{u['rank']} {u['name']}", gps=gps, note=note, at=at); saved += 1
        log(f"HS photo uploaded – HS {h['hsno']} ({saved} × {kind})"); st.success(f"{saved} photo saved"); st.rerun()

def media_card(m):
    icon = {"photo": "📷", "video": "🎥", "audio": "🎙"}[m["kind"]]; st.markdown(f"{icon} **{m['kind'].title()}** {m['dur'] or ''} · {m['at']} · SHA-256 `{(m['hash'] or '')[:16]}…`")
    if m["kind"] == "photo" and m["data"]: st.image(base64.b64decode(m["data"]), width=200)
    if m["lat"] is not None: st.caption(loc_txt(jl(m["loc"], {}) or loc_tag(m["lat"], m["lng"])))
    if m["tr_text"]: st.markdown(f"{chip(LABEL + ' · ' + (str(round((m['conf'] or 0)*100)) + '%'), 'orange')} {m['tr_text']}"); 
    if m["tr_en"]: st.caption("English gist: " + m["tr_en"])
    if m["tr_roman"]: st.caption("Tanglish: " + m["tr_roman"])
    for r in db.q("select * from media_corr where media_id=:i order by id desc", i=m["id"]): st.markdown(f"**Officer's correction** ({r['at']}, {r['by_user']}): {r['body']}")

def hs_location(h):
    u = U(); has = h["lat"] is not None
    if has: st.write(f"House: **{h['lat']:.5f}, {h['lng']:.5f}** · source: {h['geo_src'] or '–'}"); b1, b2 = st.columns(2); b1.link_button("🧭 Navigate (Google Maps)", gm_dir(h["lat"], h["lng"])); b2.link_button("🔗 Map link", gm_pin(h["lat"], h["lng"]))
    else: st.warning("House location not set")
    bn = GEO.get(h["st"], {}).get("beat_names", {}).get(h["beat"]); 
    if bn: st.caption(f"Beat {h['beat']} – {bn}")
    if can_edit(u) or h["dare"] == u["id"]:
        loc = get_gps("hsgps" + h["id"])
        c1, c2 = st.columns(2); la = c1.number_input("Latitude", value=float(loc[0]) if loc else float(h["lat"] or 0), format="%.6f"); ln = c2.number_input("Longitude", value=float(loc[1]) if loc else float(h["lng"] or 0), format="%.6f")
        st.caption("Stand at the house; use the phone's GPS (allow location in the browser). Typing manually is recorded as 'manual'.")
        if st.button("Save house location"): 
            db.q("update hs set lat=:a,lng=:b,geo_src=:s where id=:i", a=la, b=ln, s=("officer GPS" if loc else "manual") + f" · {U()['rank']} {now_ist():%d.%m.%Y %H:%M}", i=h["id"]); log(f"House location set – HS {h['hsno']} (was {h['lat']},{h['lng']})"); st.rerun()

def get_gps(key):
    """Browser GPS through streamlit-js-eval (optional dependency). Returns (lat,lng,acc) or None."""
    try:
        from streamlit_js_eval import get_geolocation
        g = get_geolocation(component_key=key)
        if g and "coords" in g: return g["coords"]["latitude"], g["coords"]["longitude"], g["coords"].get("accuracy", 0)
    except Exception: pass
    return None


# ------------------------------------------------------------------ visit entry
QA = [("work", "1. தற்போது என்ன வேலை செய்கிறீர்கள்? வருமானம் எப்படி?", "1. What work do you do now? How do you earn?"), ("fam", "2. வீட்டில் யார் யார் இருக்கிறார்கள்?", "2. Who is at home?"),
      ("assoc", "3. யார் யார் உங்களைப் பார்க்க வருகிறார்கள்? நண்பர்கள் யார்?", "3. Who visits you? Who are your friends?"), ("phone", "4. இப்போதைய போன் எண்கள் என்ன?", "4. What are your current phone numbers?"),
      ("veh", "5. புதிய வாகனம் ஏதும் வாங்கினீர்களா?", "5. Did you buy any new vehicle?"), ("bank", "6. புதிய வங்கிக் கணக்கு ஏதும் உள்ளதா?", "6. Any new bank account?"),
      ("prop", "7. புதிய சொத்து / நிலம் ஏதும் வாங்கினீர்களா?", "7. Any new property / land?"), ("neigh", "8. பக்கத்து வீட்டினர் ஏதேனும் புகார் சொன்னார்களா? (அவர்களிடம் கேட்டு எழுதவும்)", "8. Any complaint from neighbours? (ask them and write)")]
V_KEYS = [k for k, _, _ in QA]


def interview_helper(h):
    """Guided interview: question checklist + officer speaks the answers (or records the talk) -> AI fills the form below. Officer must check; AI text is a suggestion."""
    with st.expander(t("🎙 விசாரணை உதவி – பேசினால் படிவம் தானாக நிரம்பும்", "🎙 Interview helper – speak and the form fills itself"), expanded=True):
        st.caption(t("கீழே உள்ள 8 கேள்விகளைக் கேளுங்கள். பதில்களை மைக்கில் பதிவு செய்தால் (அல்லது விசாரணைக்குப் பின் சுருக்கமாகப் பேசினால்) ஒவ்வொரு கேள்விக்கும் நேராக பதில் நிரம்பும். நீங்கள் சரிபார்த்துத் திருத்தவும்.", "Ask the 8 questions below. Record the answers (or speak a short summary afterwards) and each answer fills straight into its question. Check and correct."))
        n_ = st.session_state.setdefault("ivn", 0); A = ai()
        vo = st.audio_input(t("🎙 பதிவு செய்யவும்", "🎙 Record"), key=f"iv{n_}")
        vf = st.file_uploader(t("…அல்லது ஆடியோ கோப்பு", "…or an audio file"), type=["m4a", "mp3", "wav", "ogg", "aac"], key=f"ivf{n_}")
        src = (vo.getvalue(), "audio/wav") if vo else ((vf.getvalue(), mime_for(vf.name, "audio/mpeg")) if vf else None)
        if src:
            sha = hashlib.sha256(src[0]).hexdigest()
            if st.session_state.get("iv_sha") != sha:
                try:
                    with st.spinner(t("AI படிக்கிறது…", "AI is reading…")): r = A.visit_fields(src[0], src[1])
                    for k in V_KEYS: st.session_state["v_" + k] = r["fields"][k]
                    st.session_state["v_rem"] = r["fields"]["remarks"]; st.session_state["iv_sha"] = sha; st.session_state["iv_mock"] = r["mock"]; log(f"AI interview fill – HS {h['hsno']} · sha256 {sha[:16]}…"); st.rerun()
                except AIError as e: st.error(f"AI fail: {e}")
        if st.session_state.get("iv_sha"):
            st.success(t("✅ படிவம் நிரப்பப்பட்டது ↓ தவறு இருந்தால் திருத்தவும்.", "✅ Form filled ↓ correct anything that is wrong.") + (" (MOCK)" if st.session_state.get("iv_mock") else "")); st.markdown(f"{chip(LABEL, 'orange')}")


def visit_entry():
    u = U(); h = db.one("select * from hs where id=:i", i=st.session_state.get("visit_hs"))
    if not h:
        H = [x for x in all_mine(u) if x["status"] not in ("Closed", "In jail")]
        if not H: st.info("HS illa."); return
        pick = st.selectbox("Entha HS-ku visit entry?", H, format_func=lambda x: f"{x['hsno']} · {x['alias']} · Beat {x['beat']}")
        if st.button("Continue", type="primary"): st.session_state["visit_hs"] = pick["id"]; st.rerun()
        return
    st.subheader(f"Visit entry – {h['alias']} (HS {h['hsno']})"); n = now_ist()
    st.info(f"🕒 Date & time (automatic, IST, not editable): **{n:%d.%m.%Y %H:%M:%S}**  ·  Officer: {u['rank']} {u['name']}")
    gps = get_gps("visitgps"); 
    if gps: st.success(f"📍 GPS ±{round(gps[2])} m · {loc_txt(loc_tag(gps[0], gps[1], gps[2]))}")
    else:
        st.warning("GPS not received yet – allow location in the browser. Fallback: type the coordinates (marked 'manual – not verified').")
        c1, c2 = st.columns(2); ml = c1.number_input("Latitude (manual)", value=float(h["lat"] or 0), format="%.6f"); mg = c2.number_input("Longitude (manual)", value=float(h["lng"] or 0), format="%.6f"); gps = (ml, mg, 0, "manual") if ml else None
    present = st.radio(t("HS வீட்டில் இருந்தாரா?", "HS present?"), ["Present", "Absent"], format_func=lambda x: t("இருந்தார்", "Present") if x == "Present" else t("இல்லை", "Absent"), horizontal=True) == "Present"
    interview_helper(h)
    st.markdown(t("### 📋 விசாரணைக் கேள்விகள்", "### 📋 Interview questions"))
    f = {k: st.text_area(t(ta, en), key="v_" + k, height=80) for k, ta, en in QA}
    remarks = st.text_area(t("📝 குறிப்பு (கட்டாயம்) – சுருக்கம்", "📝 Remarks (mandatory) – summary"), key="v_rem")
    media = capture_block(h, gps)
    reviewed = True
    if media: reviewed = st.checkbox("I have read the AI text and corrected it where wrong. I understand it is NOT a statement under BNSS.", key="airev")
    if st.button("Save visit", type="primary"):
        if not remarks.strip(): st.error("Remarks mandatory"); return
        if not reviewed: st.error("Confirm the AI review checkbox"); return
        n = now_ist(); cid = "v" + hashlib.md5((h["id"] + n.isoformat()).encode()).hexdigest()[:10]; g = gps
        db.q("""insert into checks(id,hs,date,time,ts,by_user,by_name,dare,present,lat,lng,loc,work,fam,assoc,phone,veh,bank,prop,neigh,remarks,notebook)
                values(:id,:hs,:d,:t,:ts,:bu,:bn,:dare,:p,:la,:ln,:loc,:work,:fam,:assoc,:phone,:veh,:bank,:prop,:neigh,:rem,0)""", id=cid, hs=h["id"], d=n.strftime("%Y-%m-%d"), t=n.strftime("%H:%M"), ts=n.isoformat(), bu=u["id"], bn=f"{u['rank']} {u['name']}",
             dare=int(h["dare"] == u["id"]), p=int(present), la=g[0] if g else None, ln=g[1] if g else None, loc=json.dumps({**loc_tag(g[0], g[1], g[2]), "src": g[3] if len(g) > 3 else "gps"}) if g else "", work=f["work"], fam=f["fam"], assoc=f["assoc"], phone=f["phone"], veh=f["veh"], bank=f["bank"], prop=f["prop"], neigh=f["neigh"], rem=remarks)
        for i, m in enumerate(media):
            mid = f"{cid}m{i}"; mg = m["gps"]
            db.q("insert into media(id,check_id,kind,at,hash,size,lat,lng,loc,data,tr_text,tr_en,tr_roman,lang,conf,model) values(:id,:c,:k,:at,:h,:s,:la,:ln,:loc,:d,:t,:e,:r,:l,:cf,:m)", id=mid, c=cid, k=m["kind"], at=m["at"], h=m["hash"], s=m["size"], la=mg[0] if mg else None, ln=mg[1] if mg else None,
                 loc=json.dumps(loc_tag(mg[0], mg[1], mg[2])) if mg else "", d=m["data"] if m["kind"] == "photo" else "", t=m["tr_text"], e=m["tr_en"], r=m["tr_roman"], l=m["lang"], cf=m["conf"], m=m["model"])
            if m.get("corr", "").strip(): db.q("insert into media_corr(media_id,at,by_user,body) values(:m,:a,:u,:b)", m=mid, a=f"{n:%d.%m.%Y %H:%M} IST", u=u["name"], b=m["corr"].strip())
        log(f"Visit saved – HS {h['hsno']} ({len(media)} media)"); st.session_state["pm"] = []; st.session_state["ivn"] = st.session_state.get("ivn", 0) + 1; st.session_state.pop("iv_sha", None); [st.session_state.pop(k, None) for k in ["v_" + x for x in V_KEYS] + ["v_rem"]]; st.success(t("✅ சேமிக்கப்பட்டது. தேதி/நேரம் சர்வரால் பதிவானது.", "✅ Saved. Date/time was stamped by the server.")); st.session_state.pop("visit_hs")



MAX_VIDEO_MB = 50
def ai_banner(key="x"):
    A = ai(); mode, msg = A.status()
    (st.success if mode == "live" else st.error if mode == "blocked" else st.warning)(("🟢 " if mode == "live" else "🟠 " if mode == "mock" else "🔴 ") + msg)
    if mode == "live" and st.button("Test Gemini connection", key="tg" + key):
        ok, m = A.test_connection(); (st.success if ok else st.error)(m)
    return A

def capture_block(h, gps):
    """Photo (camera), voice (microphone), video + audio/photo file upload. Runs Gemini when a key is set. Items live in st.session_state['pm']."""
    media = st.session_state.setdefault("pm", []); A = ai_banner("cap")
    st.caption(t("தேதி, நேரம், இடம் (GPS) தானாகவே பதிவாகும். AI எழுதியது ஒரு பரிந்துரை மட்டுமே – சரிபார்க்கவும்.", "Date, time and GPS are stamped automatically. AI text is only a suggestion – please verify."))
    n_ = st.session_state.setdefault("capn", 0); seen = st.session_state.setdefault("pm_seen", set())   # key suffix rotates after each capture so widgets reset for the next one
    t1, t2, t3 = st.tabs([t("📷 படம்", "📷 Photo"), t("🎙 குரல்", "🎙 Voice"), t("🎥 வீடியோ", "🎥 Video")])
    items = []
    with t1:
        doc = st.checkbox(t("இது ஆவணம் / அட்டை (படத்தின் மேல் முத்திரை வேண்டாம்)", "This is a document / card (no stamp over the photo)"), key="isdoc")
        st.caption(t("📱 போனில்: **Browse files → Take photo** அழுத்தினால் பின் கேமரா திறக்கும். படம் எடுத்ததும் தானாகவே சேமிக்கப்படும் – வேறு பட்டன் தேவையில்லை.", "📱 On phone: tap **Browse files → Take photo** to open the back camera. The photo saves by itself – no other button needed."))
        ups = st.file_uploader(t("📸 படம் எடுக்கவும் / கேலரியில் இருந்து தேர்வு", "📸 Take / choose a photo"), type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True, key=f"phup{n_}")
        with st.expander("Live camera (laptop / front camera)"):
            cam = st.camera_input("Take photo", key=f"cam{n_}", label_visibility="collapsed")
        for f in ups: items.append(("photo", f.getvalue(), mime_for(f.name, "image/jpeg"), doc))
        if cam: items.append(("photo", cam.getvalue(), "image/jpeg", doc))
    with t2:
        vo = st.audio_input(t("🎙 குரல் பதிவு – மைக் பட்டனை அழுத்திப் பேசுங்கள்", "🎙 Voice note – press the mic and speak"), key=f"vo{n_}")
        vf = st.file_uploader("…allathu audio file (m4a, mp3, wav)", type=["m4a", "mp3", "wav", "ogg", "aac"], key=f"vaup{n_}")
        if vo: items.append(("audio", vo.getvalue(), "audio/wav", False))
        if vf: items.append(("audio", vf.getvalue(), mime_for(vf.name, "audio/mpeg"), False))
    with t3:
        st.caption(t(f"போனில் 'Browse files' → 'Take video' அழுத்தவும். வீடியோ எடுத்ததும் தானாகச் சேமிக்கப்படும் (அதிகபட்சம் {MAX_VIDEO_MB} MB).", f"On phone tap 'Browse files' → 'Take video'. It saves by itself (max {MAX_VIDEO_MB} MB)."))
        vid = st.file_uploader("Video", type=["mp4", "mov", "webm", "3gp"], key=f"vidup{n_}")
        if vid:
            if vid.size > MAX_VIDEO_MB * 1024 * 1024: st.error(t(f"வீடியோ {vid.size // 1048576} MB உள்ளது. {MAX_VIDEO_MB} MB-க்கு மிகாமல் சிறிய வீடியோ எடுக்கவும்.", f"Video is {vid.size // 1048576} MB. Please record a shorter one (max {MAX_VIDEO_MB} MB)."))
            else: items.append(("video", vid.getvalue(), mime_for(vid.name, "video/mp4"), False))
    items = [it for it in items if hashlib.sha256(it[1]).hexdigest() not in seen]
    if items:   # auto-add: no extra button click
        n = now_ist()
        for kind, data, mime, isdoc in items:
            at = f"{n:%d.%m.%Y %H:%M:%S} IST"; sha = hashlib.sha256(data).hexdigest(); seen.add(sha); stored = data
            gtxt = f"GPS {gps[0]:.5f}, {gps[1]:.5f} ±{round(gps[2])} m" + (" (manual)" if len(gps) > 3 else "") if gps else "GPS not available"
            if kind == "photo" and not isdoc:
                try: stored = stamp_image(data, [f"HS {h['hsno']} · {h['alias']}" if h else "Kaaval Sangili capture", at, gtxt])
                except Exception: stored = data
            it = dict(kind=kind, data=base64.b64encode(stored).decode() if kind == "photo" else "", hash=sha, size=len(data), at=at, gps=gps)
            try:
                with st.spinner("Gemini padikkudhu…"):
                    if kind == "photo": r = A.extract_image(data, mime, "ocr"); it.update(tr_text=r["raw_text"], conf=r["conf"], model=r["model"], tr_en="", tr_roman="", lang="")
                    else: r = A.transcribe(data, mime, kind); it.update(tr_text=r["transcript"], tr_en=r["english"], tr_roman=r["roman"], lang=r["lang"], conf=r["conf"], model=r["model"])
                if r.get("mock"): st.info(t("மாதிரி (MOCK) முடிவு – உண்மையான AI-க்கு GEMINI_API_KEY சேர்க்கவும்.", "MOCK result – add GEMINI_API_KEY for real AI."))
            except AIError as e:
                st.error(f"AI fail: {e}  → text-a remarks-la kai-yaala ezhudhunga."); it.update(tr_text="", tr_en="", tr_roman="", lang="", conf=0, model="failed")
            media.append(it)
        st.session_state["capn"] = n_ + 1; st.rerun()
    for i, m in enumerate(media):
        with st.container(border=True):
            st.markdown(f"{'📷🎥🎙'[['photo','video','audio'].index(m['kind'])]} {m['kind']} · {m['at']} · SHA-256 `{m['hash'][:16]}…`" + (" · " + loc_txt(loc_tag(m['gps'][0], m['gps'][1], m['gps'][2])) if m["gps"] else " · no location"))
            if m["kind"] == "photo" and m["data"]: st.image(base64.b64decode(m["data"]), width=220)
            st.markdown(f"{chip(LABEL, 'orange')} **Original AI text (not editable):** {m['tr_text'] or '–'}")
            if m["tr_en"]: st.caption("English gist: " + m["tr_en"])
            if m.get("tr_roman"): st.caption("Tanglish: " + m["tr_roman"])
            m["corr"] = st.text_area("Officer's correction (stored separately)", m.get("corr", ""), key=f"corr{i}")
            if st.button("Remove", key=f"rm{i}"): media.pop(i); st.rerun()
    return media

def capture_page():
    u = U(); st.subheader(t("📷 படம் / குரல் / வீடியோ பதிவு", "Capture – photo / voice / video")); gps = get_gps("capgps")
    if gps: st.success(f"📍 GPS ±{round(gps[2])} m · {loc_txt(loc_tag(gps[0], gps[1], gps[2]))}")
    else: st.info(t("📍 இடம் (GPS) கிடைக்கவில்லை – உலாவியில் 'Location → Allow' தேர்வு செய்யவும். இல்லையெனில் 'GPS not available' என்று பதிவாகும்.", "📍 GPS not found – allow Location in the browser, otherwise 'GPS not available' is stamped."))
    H = [h for h in all_mine(u) if h["status"] != "Closed"]
    h = st.selectbox(t("HS தேர்வு (விருப்பம்)", "HS (optional)"), [None] + H, format_func=lambda x: t("— HS இல்லை —", "— no HS —") if not x else f"{x['hsno']} · {x['alias']}")
    capture_block(h, gps)
    if h and u["role"] not in ("sp", "dsp") and st.session_state.get("pm") and st.button("➡ Intha items-oda Visit entry-ku po"): st.session_state["visit_hs"] = h["id"]; st.session_state["page"] = "Visit entry"; st.rerun()

def _small_jpeg(data, w=420):
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB"); im.thumbnail((w, w * 2)); b = io.BytesIO(); im.save(b, "JPEG", quality=80); return b.getvalue()


def marks_page():
    """Photo of a person -> visible identification marks + features (Tamil/English) -> one-click report. Description only, no face-matching."""
    u = U(); st.subheader("அடையாளக் குறிகள் / Marks & features report"); A = ai_banner("marks")
    st.caption(t("ஒருவரின் படம் எடுத்தால் தெரியும் அடையாளக் குறிகள் (பச்சை, தழும்பு, மச்சம்) மற்றும் உடல் அம்சங்களை AI எழுதும். நீங்கள் சரிபார்த்து 'அறிக்கை உருவாக்கு' அழுத்தினால் தமிழ் அறிக்கை கிடைக்கும். ஆளை அடையாளம் காட்டாது – படத்தில் தெரிவதை மட்டுமே எழுதும்.", "Take a photo – AI writes the visible marks (tattoo, scar, mole) and features. Check, then press Generate report for a Tamil report. It never identifies the person – only what is visible."))
    n_ = st.session_state.setdefault("mkn", 0)
    H = [h for h in all_mine(u) if h["status"] != "Closed"]; h = st.selectbox(t("HS தேர்வு (அறிக்கையில் சேர்க்க – விருப்பம்)", "HS (optional – add to report)"), [None] + H, format_func=lambda x: t("— HS இல்லை —", "— no HS —") if not x else f"{x['hsno']} · {x['alias']}", key="mkhs")
    up = st.file_uploader(t("📸 படம் எடுக்கவும் / தேர்வு செய்யவும்", "📸 Take / choose a photo"), type=["jpg", "jpeg", "png", "webp"], key=f"mkup{n_}")
    with st.expander("Live camera (laptop / front camera)"): cam = st.camera_input("Take photo", key=f"mkcam{n_}", label_visibility="collapsed")
    src = cam or up
    if not src: st.session_state.pop("mk", None); return
    data = src.getvalue(); sha = hashlib.sha256(data).hexdigest(); M = st.session_state.get("mk")
    if not M or M["sha"] != sha:   # auto-run when a new photo arrives
        try:
            with st.spinner("Gemini padikkudhu…"): r = A.describe_person(data, mime_for(getattr(src, "name", "x.jpg"), "image/jpeg") if up and not cam else "image/jpeg")
        except AIError as e: st.error(f"AI fail: {e}"); return
        M = st.session_state["mk"] = dict(sha=sha, r=r, photo=base64.b64encode(_small_jpeg(data)).decode())
    r = M["r"]; st.image(base64.b64decode(M["photo"]), width=200)
    if r.get("mock"): st.info(t("மாதிரி (MOCK) முடிவு – உண்மையான AI-க்கு GEMINI_API_KEY சேர்க்கவும்.", "MOCK result – add GEMINI_API_KEY for real AI."))
    st.markdown(f"{chip(LABEL, 'orange')} Photo quality: **{r['quality'] or '–'}**" + (f" · {r['note']}" if r["note"] else ""))
    st.markdown("**Marks** – thevai illaadhadha delete pannalaam, thappu irundha thiruththalaam, puthusa add pannalaam")
    df = st.data_editor(pd.DataFrame(r["marks"], columns=["type", "loc", "loc_ta", "desc", "desc_ta", "conf"]).rename(columns={"type": "Type", "loc": "Location", "loc_ta": "இடம்", "desc": "Description", "desc_ta": "விவரம்", "conf": "Conf"}),
                        num_rows="dynamic", hide_index=True, width="stretch", key=f"mkm{sha[:8]}")
    st.markdown("**Features**"); feats = {}
    for k, (en, ta) in reports.FEAT_LBL.items():
        c1, c2 = st.columns(2); v = r["features"][k]
        feats[k] = dict(en=c1.text_input(en, v["en"], key=f"mkf{k}{sha[:8]}"), ta=c2.text_input(ta, v["ta"], key=f"mkt{k}{sha[:8]}"))
    chk = st.checkbox(t("✅ படத்துடன் சரிபார்த்தேன் – விவரங்கள் சரி", "✅ I checked against the photo – details are correct"), key=f"mkchk{sha[:8]}")
    if st.button(t("📄 அறிக்கை உருவாக்கு", "📄 Generate report"), type="primary", disabled=not chk):
        marks = [dict(type=x["Type"] or "", loc=x["Location"] or "", loc_ta=x["இடம்"] or "", desc=x["Description"] or "", desc_ta=x["விவரம்"] or "") for x in df.to_dict("records") if any(str(v) not in ("", "None", "nan") for k, v in x.items() if k != "Conf")]
        R = reports.person_report(u, marks, feats, M["photo"], h, r["note"], r["quality"]); st.session_state["mkrep"] = dict(R=R, pdf=reports.to_pdf(R), docx=reports.to_docx(R)); log(f"Marks report generated – photo sha256 {sha[:16]}… {len(marks)} marks" + (f" · HS {h['hsno']}" if h else ""))
    if not chk: st.caption(t("முதலில் மேலே உள்ள பெட்டியில் ✔ போடவும்.", "First tick the box above."))
    S = st.session_state.get("mkrep")
    if S:
        a, b = st.columns(2); st.success(f"{S['R']['title']} ready")
        a.download_button("⬇ PDF (Tamil)", S["pdf"], S["R"]["filename"] + ".pdf", "application/pdf", on_click=lambda: log("Export PDF – marks report"))
        b.download_button("⬇ Word", S["docx"], S["R"]["filename"] + ".docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", on_click=lambda: log("Export DOCX – marks report"))
        if st.button(t("🆕 புதிய நபர் – அழி", "🆕 New person – clear")): st.session_state["mkn"] = n_ + 1; st.session_state.pop("mkrep", None); st.session_state.pop("mk", None); st.rerun()

# ------------------------------------------------------------------ Dare officers
def dare_officers():
    u = U(); stf = st_filter("dstf"); H = [h for h in all_mine(u, stf) if h["status"] != "Closed"]; r = core.rnd()
    st.subheader("Dare அலுவலர்கள்"); st.info(f"{r['label']} – deadline {fmt(r['deadline'])} {r['time']} IST" + (" · **deadline over**" if core.deadline_over() else ""))
    offs = sorted({h["dare"] for h in H if h["dare"]}); rows = []
    for o in offs:
        L = [h for h in H if h["dare"] == o]; c = dare_count(L); rows.append((o, c))
    T = dare_count([h for h in H if h["dare"]]); st.caption(f"{T['done']}/{T['need']} visited · {T['nb']+T['seen']} notebook · {T['seen']} Inspector seen · {T['pending']+T['missed']} {'missed' if core.deadline_over() else 'pending'}")
    df = pd.DataFrame([[officer_name(o), c["hs"], c["done"], c["nb"] + c["seen"], c["seen"], c["pending"] + c["missed"], c["ret"]] for o, c in sorted(rows, key=lambda x: -(x[1]["pending"] + x[1]["missed"]))], columns=["Officer", "HS", "Visited", "Notebook", "Insp. seen", "Missed/Pending", "Returned"])
    st.dataframe(df, hide_index=True, width="stretch")
    no = [h for h in H if not h["dare"]]
    if no: st.error(f"HS without Dare officer: {len(no)} – nominate in 'Dare nomination'")
    sel = st.selectbox("Officer → all their HS", ["—"] + offs, format_func=lambda x: officer_name(x) if x != "—" else x)
    if sel != "—":
        for h in sorted([h for h in H if h["dare"] == sel], key=lambda h: ("missed ret pending visited nb seen jail".split().index(dare_status(h)), GRADES.index(h["grade"]))):
            s = dare_status(h); c = st.columns([5, 2, 2]); c[0].markdown(f"**{h['alias']}** HS {h['hsno']} `{h['grade']}` · Beat {h['beat']} · {DS[s][1]} {DS[s][0]}"); 
            if c[1].button("Open", key="do" + h["id"]): st.session_state["hs"] = h["id"]; st.session_state["page"] = "HS detail"; st.rerun()
            if (u["id"] == sel and s not in ("jail",)) and c[2].button("📝 Visit", key="dv" + h["id"]): st.session_state["visit_hs"] = h["id"]; st.session_state["page"] = "Visit entry"; st.rerun()

def my_dare():
    u = U(); H = [h for h in db.q("select * from hs where dare=:o", o=u["id"]) if h["status"] != "Closed"]; c = dare_count(H)
    st.subheader(t("👮 எனது Dare பட்டியல்", "👮 My Dare list")); st.markdown(f"**{u['rank']} {u['name']}**")
    st.progress(c["done"] / c["need"] if c["need"] else 1.0, text=t(f"இன்று {c['done']} / {c['need']} சந்திப்பு முடிந்தது · கடைசி நேரம் {core.rnd()['time']}", f"{c['done']} / {c['need']} visited today · deadline {core.rnd()['time']}"))
    if not H: st.info(t("உங்களுக்கு HS ஒதுக்கப்படவில்லை.", "No HS allocated to you.")); return
    for h in sorted(H, key=lambda h: ("missed ret pending visited nb seen jail".split().index(dare_status(h)))):
        s = dare_status(h); v = core.round_visit(h["id"])
        with st.container(border=True):
            c1 = st.columns([1, 5, 3])
            with c1[0]: img(h["photo"], 56)
            c1[1].markdown(f'<div class="ks-name">{html.escape(h["name"].replace("(Demo) ", ""))} @ {html.escape(h["alias"] or "")}</div><div class="ks-sub">HS {html.escape(h["hsno"])} · Beat {h["beat"]}</div><div class="ks-sub">🏠 {html.escape(h["address"] or "")}</div>'
                           + chip_html(t("வகை ", "Grade ") + h["grade"], GRADE_TONE.get(h["grade"], "gray")) + chip_html(DS[s][0], DARE_TONE.get(s, "gray")) + (f'<div class="ks-sub">Inspector: {html.escape(v["sign_remarks"] or "")}</div>' if s == "ret" and v else ""), unsafe_allow_html=True)
            with c1[2]:
                if s != "jail" and st.button(t("🎙 விசாரணை தொடங்கு", "🎙 Start interview"), key="mv" + h["id"], type="primary", width="stretch"): st.session_state["visit_hs"] = h["id"]; st.session_state["page"] = "Visit entry"; st.rerun()
                if s == "visited" and st.button(t("✔ குறிப்பேடு எழுதினேன்", "✔ Notebook written"), key="nb" + h["id"], width="stretch"): db.q("update checks set notebook=1 where id=:i", i=v["id"]); log(f"Notebook written – HS {h['hsno']}"); st.rerun()
                if h["lat"] is not None: st.link_button(t("🧭 வழி காட்டு", "🧭 Navigate"), gm_dir(h["lat"], h["lng"]), width="stretch")

def nominate():
    u = U(); 
    if not can_edit(u): st.info("SHO / Inspector only"); return
    st.subheader("Dare nomination (SHO)"); H = [h for h in all_mine(u) if h["status"] != "Closed"]; offs = [r["id"] for r in db.q("select id from users where dare=1 and st=:s", s=u["st"])]
    df = pd.DataFrame([[h["id"], h["hsno"], h["alias"], h["grade"], h["dare"] or ""] for h in H], columns=["id", "HS No", "Alias", "Gr", "Dare officer"])
    ed = st.data_editor(df, column_config={"Dare officer": st.column_config.SelectboxColumn(options=[""] + offs), "id": None}, disabled=["HS No", "Alias", "Gr"], hide_index=True, width="stretch")
    if st.button("Save nominations", type="primary"):
        n = 0
        for _, r in ed.iterrows():
            old = next(h["dare"] for h in H if h["id"] == r["id"])
            if (r["Dare officer"] or "") != (old or ""): db.q("update hs set dare=:d where id=:i", d=r["Dare officer"] or "", i=r["id"]); n += 1; log(f"Dare nominated {r['Dare officer'] or 'none'} – HS {r['HS No']}")
        st.success(f"{n} changed")

def review():
    u = U()
    if not can_sign(u): st.info("Inspector / SHO only"); return
    st.subheader("Inspector review – notebook & visits"); r = core.rnd(); H = {h["id"]: h for h in all_mine(u)}
    V = [c for c in db.q("select * from checks where dare=1 and date>=:a and date<=:b order by date, time", a=r["start"], b=r["deadline"]) if c["hs"] in H and not c["sign_status"]]
    st.caption(f"{len(V)} to review")
    for c in V:
        h = H[c["hs"]]
        with st.container(border=True):
            st.markdown(f"**{h['alias']}** HS {h['hsno']} · {c['by_name']} · {c['time']} · notebook: {'✔' if c['notebook'] else '✖ not yet'}  \n{c['remarks']}"); 
            if c["loc"]: st.caption(loc_txt(jl(c["loc"], {})))
            rem = st.text_input("Remarks (needed to return)", key="rr" + c["id"]); a, b = st.columns(2)
            if a.button("✔ Seen & signed", key="ok" + c["id"]): db.q("update checks set sign_status='seen',sign_by=:b,sign_at=:a where id=:i", b=u["name"], a=f"{now_ist():%Y-%m-%d %H:%M}", i=c["id"]); log(f"Signed – HS {h['hsno']}"); st.rerun()
            if b.button("↩ Return", key="rt" + c["id"]):
                if not rem: st.error("Remarks required")
                else: db.q("update checks set sign_status='returned',sign_by=:b,sign_at=:a,sign_remarks=:r where id=:i", b=u["name"], a=f"{now_ist():%Y-%m-%d %H:%M}", r=rem, i=c["id"]); log(f"Returned – HS {h['hsno']}: {rem}"); st.rerun()


# ------------------------------------------------------------------ scan & extract
def scan():
    u = U(); st.subheader("Scan & extract"); A = ai_banner("scan")
    st.caption("Photograph a document (HS card, register page, notice). The AI suggests the fields; you correct them and confirm. Nothing is saved without your confirmation.")
    typ = st.selectbox("Document type", ["HS card / register page", "Notice / summons", "ID card (Aadhaar is masked to last 4)", "Handwritten sheet"])
    n_ = st.session_state.setdefault("scn", 0)
    st.caption(t("📱 போனில்: **Browse files → Take photo**. படம் எடுத்ததும் தானாகப் படிக்கும் – வேறு பட்டன் தேவையில்லை.", "📱 On phone: **Browse files → Take photo**. It reads automatically – no other button."))
    up = st.file_uploader(t("📸 ஆவணத்தின் படம் எடுக்கவும்", "📸 Take a photo of the document"), type=["jpg", "jpeg", "png", "webp"], key=f"scup{n_}")
    with st.expander("Live camera (laptop / front camera)"): cam = st.camera_input("Camera", key=f"sccam{n_}", label_visibility="collapsed")
    src = cam or up
    if src:
        data = src.getvalue(); sha = hashlib.sha256(data).hexdigest(); cur = st.session_state.get("scan")
        if not cur or cur.get("sha") != sha:       # auto-extract when a new photo arrives
            try:
                with st.spinner("Gemini padikkudhu…"): r = A.extract_image(data, mime_for(getattr(src, "name", "x.jpg"), "image/jpeg") if up and not cam else "image/jpeg", "fields")
                r["sha"] = sha; st.session_state["scan"] = r
                for k in ("ta", "roman", "name", "father", "hsno", "address", "phone", "idno", "cases", "dates", "v"): st.session_state.pop("sc" + k, None)   # reset form fields for the new document
            except AIError as e: st.error(f"AI fail: {e}")
    else: st.session_state.pop("scan", None)
    s = st.session_state.get("scan")
    if s:
        st.markdown(f"{chip(LABEL, 'orange')} model: {s['model']}"); F = s["fields"]; C = s["conf"]; out = {}
        labels = {"name": "Name", "ta": "Name (Tamil)", "roman": "Name (Tanglish)", "father": "Father", "hsno": "HS No", "address": "Address", "phone": "Phone", "idno": "ID number (masked)", "cases": "Case numbers", "dates": "Dates"}
        for k, l in labels.items(): out[k] = st.text_input(f"{l}  — confidence {round(C.get(k,0)*100)}%" + ("  ⚠ low – check" if C.get(k, 0) < .75 else ""), F.get(k, ""), key="sc" + k)
        with st.expander("Raw text read from the photo"): st.write(s["raw_text"])
        chk = st.checkbox("I verified every field against the document", key="scv")
        if can_edit(u): 
            if st.button("Save as new HS (station: mine)") and chk:
                hid = "h" + hashlib.md5((out["hsno"] + now_ist().isoformat()).encode()).hexdigest()[:8]
                db.q("insert into hs(id,st,hsno,name,ta,alias,father,age,grade,beat,address,phone,status,cases,family,assoc,fin) values(:i,:s,:no,:n,:t,:a,:f,0,'C',1,:ad,:p,'Active','[]','[]','[]','{}')", i=hid, s=u["st"], no=out["hsno"], n=out["name"], t=out["ta"], a=out["roman"] or out["name"], f=out["father"], ad=out["address"], p=out["phone"])
                log(f"HS created from scan ({s['model']}) – {out['hsno']}"); st.success("HS created (grade C, beat 1 – edit as needed)")
        st.caption("In real use, delete the scanned image after verification if the SP office rule says so.")


# ------------------------------------------------------------------ map
def map_page():
    u = U(); st.subheader("Map / வரைபடம்"); S = my_stations(u); stn = st.selectbox("Station", S, index=S.index("te") if "te" in S else 0, format_func=lambda k: f"{stname(k)} ({sdof(k)})") if len(S) > 1 else S[0]
    g = GEO.get(stn, {"c": [10.78, 79.14]}); offs = [r["id"] for r in db.q("select id from users where dare=1 and st=:s", s=stn)]
    c1, c2, c3 = st.columns(3); beat = c1.selectbox("Beat", [0, 1, 2, 3, 4], format_func=lambda x: "All beats" if not x else f"Beat {x}"); off = c2.selectbox("Dare officer", [""] + offs, format_func=lambda x: officer_name(x) if x else "All"); vd = c3.selectbox("Visits", [0, 7, 30], format_func=lambda x: "today" if x == 0 else f"{x} days")
    lay = {k: st.checkbox(t, True, key="ly" + k) for k, t in [("hs", "HS houses"), ("visit", "Visit locations"), ("beat", "Beats"), ("limit", "Station limit"), ("pts", "Fixed points")]} if False else {}
    cc = st.columns(5); lay = {k: cc[i].checkbox(t, True, key="ly" + k) for i, (k, t) in enumerate([("hs", "HS"), ("visit", "Visits"), ("beat", "Beats"), ("limit", "Limit"), ("pts", "Points")])}
    H = [h for h in all_mine(u, stn) if h["status"] != "Closed" and (not beat or h["beat"] == beat) and (not off or h["dare"] == off)]; ids = {h["id"]: h for h in H}
    hs_pts = [dict(lat=h["lat"], lng=h["lng"], t=f"{h['hsno']} {h['alias']}", sub=f"{h['grade']} · Beat {h['beat']} · {h['address']}", beat=h["beat"], big=h["grade"] in ("A+", "A"), jail=h["status"] == "In jail", od=overdue(h)[0], id=h["id"]) for h in H if h["lat"] is not None]
    vis = []
    for c in db.q("select * from checks where lat is not null"):
        if c["hs"] in ids and days(c["date"]) <= vd:
            h = ids[c["hs"]]; dm = dist_m(h["lat"], h["lng"], c["lat"], c["lng"]) if h["lat"] is not None else None
            vis.append(dict(lat=c["lat"], lng=c["lng"], t=f"Visit {fmt(c['date'])} {c['time']}", sub=f"{c['by_name']} → {h['alias']}" + ("" if dm is None else f" · {dm} m from house"), hlat=h["lat"], hlng=h["lng"], d=dm or 0, id=c["id"]))
    key = secret("GOOGLE_MAPS_API_KEY")
    if key:
        import streamlit.components.v1 as components; components.html(google_map_html(key, stn, hs_pts, vis, lay, beat), height=440); st.caption("Google Maps – live")
    else:
        import pydeck as pdk; L = []
        if lay["beat"] and g.get("beats"): L.append(pdk.Layer("PolygonLayer", [dict(p=[[x[1], x[0]] for x in P], c=[int(BCOL[n][i:i + 2], 16) for i in (1, 3, 5)] + [40]) for n, P in g["beats"].items() if not beat or beat == n], get_polygon="p", get_fill_color="c", get_line_color=[80, 80, 80], line_width_min_pixels=1, stroked=True))
        if lay["limit"] and g.get("limit"): L.append(pdk.Layer("PathLayer", [dict(p=[[x[1], x[0]] for x in g["limit"] + [g["limit"][0]]])], get_path="p", get_color=[198, 40, 40], width_min_pixels=3))
        if lay["pts"] and g.get("pts"): L.append(pdk.Layer("ScatterplotLayer", [dict(p=[x[2], x[1]], t=x[0]) for x in g["pts"]], get_position="p", get_radius=25, radius_min_pixels=4, get_fill_color=[55, 71, 79]))
        if lay["hs"]: L.append(pdk.Layer("ScatterplotLayer", [dict(p=[x["lng"], x["lat"]], t=x["t"] + " · " + x["sub"], c=[int(BCOL[x["beat"]][i:i + 2], 16) for i in (1, 3, 5)], big=14 if x["big"] else 10) for x in hs_pts], get_position="p", get_radius="big", radius_min_pixels=6, get_fill_color="c", pickable=True, get_line_color=[255, 255, 255], stroked=True, line_width_min_pixels=1))
        if lay["visit"]: L.append(pdk.Layer("ScatterplotLayer", [dict(p=[x["lng"], x["lat"]], t=x["t"] + " · " + x["sub"]) for x in vis], get_position="p", get_radius=9, radius_min_pixels=4, get_fill_color=[0, 137, 123], pickable=True))
        st.pydeck_chart(pdk.Deck(layers=L, initial_view_state=pdk.ViewState(latitude=g["c"][0], longitude=g["c"][1], zoom=13.6), tooltip={"text": "{t}"}, map_style=None), width="stretch")
        st.caption("Schematic map (no GOOGLE_MAPS_API_KEY set) – dummy coordinates. Red outline = station limit, colours = beats, teal = visit locations.")
    st.caption(f"{len(hs_pts)} HS pinned · {len(vis)} visit point(s)" + ("" if g.get("limit") else " · station limit / beats not loaded for this station"))
    no = [h for h in H if h["lat"] is None]
    if no: st.warning(f"{len(no)} HS without house location: " + ", ".join(h["alias"] for h in no[:8]))
    if g.get("beat_names"): st.dataframe(pd.DataFrame([[n, g["beat_names"][n], sum(1 for h in H if h["beat"] == n)] for n in sorted(g["beat_names"])], columns=["Beat", "Area", "HS"]), hide_index=True)
    pick = st.selectbox("Open a pin", [""] + [p["id"] for p in hs_pts], format_func=lambda i: next((p["t"] for p in hs_pts if p["id"] == i), "—"))
    if pick:
        p = next(x for x in hs_pts if x["id"] == pick); st.markdown(f"**{p['t']}**  \n{p['sub']}"); a, b, c = st.columns(3); a.link_button("🧭 Navigate", gm_dir(p["lat"], p["lng"])); b.link_button("🔗 Map link", gm_pin(p["lat"], p["lng"]))
        if c.button("Open HS"): st.session_state["hs"] = pick; st.session_state["page"] = "HS detail"; st.rerun()
    far = [v for v in vis if v["d"] > 150]
    if far: st.warning(f"{len(far)} visit point(s) are more than 150 m from the house – check: " + "; ".join(v["sub"] for v in far[:5]))
    st.caption("Station limit and beats here are dummy. Real HS house locations are set by the officer standing at the house – never copied from files. Coordinates go to Google only when the live map loads or a link is tapped.")


# ------------------------------------------------------------------ contacts
def ct_can(c):
    u = U()
    if u["role"] == "sp": return True
    if c["pub"]: return False
    if u["role"] == "dsp": return c["scope"] in ("D", "sd:" + (u["sd"] or "")) or (c["scope"].startswith("st:") and sdof(c["scope"][3:]) == u["sd"])
    return u["role"] in ("sho", "writer", "insp") and (c["scope"] == "D" or c["scope"].startswith("sd:") or c["scope"] == "st:" + (u["st"] or ""))
def ct_scope(c): return "District" if c["scope"] == "D" else c["scope"][3:] + " S/D" if c["scope"].startswith("sd:") else stname(c["scope"][3:]) + " PS"
def contacts():
    u = U(); st.subheader("Contacts / தொடர்பு எண்கள்"); stf = st_filter("ctst") if len(my_stations(u)) > 1 else u["st"]; q = st.text_input("🔍 search")
    st.caption("Tap the number to call. Only public emergency numbers are pre-filled; the SHO / writer (station) and DSP / SP office (S/D, district) add the rest. Every change is audited.")
    sd = u["sd"] or (sdof(u["st"]) if u["st"] else None)
    show = lambda c: c["scope"] == "D" or (c["scope"].startswith("sd:") and (u["role"] == "sp" or c["scope"] == "sd:" + (sd or ""))) or (c["scope"].startswith("st:") and stf and c["scope"] == "st:" + stf)
    C = [c for c in db.q("select * from contacts") if show(c) and (not q or q.lower() in (c["name"] + c["num"] + c["note"]).lower())]
    for g, t in GROUPS:
        L = [c for c in C if c["g"] == g]
        if not L: continue
        st.markdown(f"#### {t}")
        for c in L:
            col = st.columns([5, 3, 1]); col[0].markdown(f"**{c['name']}**  \n:gray[{ct_scope(c)}{' · public number' if c['pub'] else ''}{' · ' + c['note'] if c['note'] and not c['pub'] else ''}]")
            col[1].markdown(f"[📞 {c['num']}](tel:{''.join(ch for ch in c['num'] if ch.isdigit() or ch == '+')})" if c["num"] else ":orange[number not added]")
            if ct_can(c) and col[2].button("✏", key="ce" + c["id"]): st.session_state["ct_edit"] = c["id"]
    e = st.session_state.get("ct_edit")
    if e:
        c = db.one("select * from contacts where id=:i", i=e)
        with st.form("ctf"):
            st.markdown(f"**Edit: {c['name']}** ({ct_scope(c)})"); num = st.text_input("Phone number", c["num"]); note = st.text_input("Note", c["note"])
            if st.form_submit_button("Save", type="primary"):
                db.q("update contacts set num=:n,note=:t where id=:i", n=num.strip(), t=note, i=e); log(f"Contact edited – {c['name']} ({ct_scope(c)}): {c['num'] or 'blank'} → {num.strip() or 'blank'}"); st.session_state.pop("ct_edit"); st.rerun()
    if can_edit(u) or u["role"] in ("sp", "dsp"):
        with st.expander("➕ Add another contact"):
            nm = st.text_input("Name / designation", key="ctn"); gg = st.selectbox("Group", [g for g in GROUPS if g[0] != "emerg"], format_func=lambda x: x[1]); nn = st.text_input("Number", key="ctp")
            if st.button("Add contact") and nm:
                db.q("insert into contacts(id,g,name,num,scope,note,pub) values(:i,:g,:n,:u,:s,'',0)", i="ct" + hashlib.md5((nm + str(now_ist())).encode()).hexdigest()[:8], g=gg[0], n=nm, u=nn, s=("st:" + u["st"]) if u["st"] else "D"); log(f"Contact added – {nm}"); st.rerun()


# ------------------------------------------------------------------ reports
def report_downloads(kinds, hsid=None, filt=None):
    u = U(); kind = st.selectbox("Report", kinds, format_func=lambda k: reports.REPORT_TYPES[k], key="rk" + str(hsid))
    if st.button("Generate report", type="primary", key="rg" + str(hsid)):
        R = reports.build(kind, u, filt or {}, hsid); st.session_state["rep" + str(hsid)] = dict(R=R, pdf=reports.to_pdf(R), docx=reports.to_docx(R), xlsx=reports.to_xlsx(R)); log(f"Report generated – {R['title']} ({'HS ' + hsid if hsid else 'filters'})")
    S = st.session_state.get("rep" + str(hsid))
    if S:
        R = S["R"]; st.success(f"{R['title']} – generated by {u['name']} on {now_ist():%d.%m.%Y %H:%M:%S} IST"); a, b, c = st.columns(3)
        for col, key, label, mime, ext in [(a, "pdf", "⬇ PDF", "application/pdf", "pdf"), (b, "docx", "⬇ Word", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"), (c, "xlsx", "⬇ Excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx")]:
            if col.download_button(label, S[key], f"{R['filename']}.{ext}", mime, key=f"dl{key}{hsid}", on_click=lambda k=key: log(f"Export {k.upper()} – {R['title']}")): pass
        for s in R["sections"][:4]:
            st.markdown(f"**{s['title']}**")
            if "lines" in s: st.code("\n".join(s["lines"]))
            else: st.dataframe(pd.DataFrame(s["rows"], columns=s["cols"]), hide_index=True, width="stretch")

def reports_page():
    u = U()
    if not can_export(u): st.info("Reports are not available for beat staff."); return
    st.subheader("Reports / அறிக்கைகள்"); S = my_stations(u); kinds = [k for k in reports.REPORT_TYPES if k not in reports.ONE_HS]
    c1, c2, c3 = st.columns(3); stf = c1.selectbox("Station", [""] + S, format_func=lambda k: stname(k) if k else "All"); sds = c2.selectbox("Sub-Division", [""] + sorted({sdof(k) for k in S})); bt = c3.selectbox("Beat", [0, 1, 2, 3, 4], format_func=lambda x: "All" if not x else str(x))
    c4, c5, c6 = st.columns(3); gr = c4.multiselect("Grade", GRADES); offs = [r["id"] for r in db.q("select id from users where dare=1")]; off = c5.selectbox("Dare officer", [""] + offs, format_func=lambda x: officer_name(x) if x else "All")
    rng = c6.date_input("Period", value=(__import__("datetime").date.fromisoformat(date_ago(6)), __import__("datetime").date.fromisoformat(today())))
    f = dict(st=stf or None, sd=sds or None, beat=bt, grade=gr, officer=off or None)
    if isinstance(rng, tuple) and len(rng) == 2: f["d1"], f["d2"] = str(rng[0]), str(rng[1])
    report_downloads(kinds, None, f)
    st.divider(); st.caption("One-HS reports (HS Details Sheet with photos, HS Profile, Financial Investigation, Offender Statement): HS register → Open → 'Formats & reports'.")


# ------------------------------------------------------------------ settings / audit
def settings():
    u = U()
    if u["role"] not in ("sp", "sho", "insp"): st.info("Not allowed"); return
    st.subheader("Settings"); sp = u["role"] == "sp"; r = core.rnd(); fq = core.freq()
    st.markdown("**Dare round**"); a, b, c = st.columns(3); lab = a.text_input("Label", r["label"]); dd = b.date_input("Deadline date", __import__("datetime").date.fromisoformat(r["deadline"])); tm = c.text_input("Deadline time (IST, HH:MM)", r["time"])
    if st.button("Save round"): db.set_setting("round", {**r, "label": lab, "deadline": str(dd), "time": tm}); log(f"Dare round changed to {dd} {tm}"); st.rerun()
    st.markdown("**Check frequency (days)** " + ("" if sp else "– set by SP office")); cc = st.columns(4); nf = {g: cc[i].number_input(g, 1, 90, fq[g], disabled=not sp, key="fq" + g) for i, g in enumerate(GRADES)}
    if sp and st.button("Save frequency"): db.set_setting("freq", nf); log("Check frequency changed"); st.rerun()
    st.markdown("**Users**"); rows = db.q("select id,name,rank,role,st,sd,beat,dare,active from users" + ("" if sp else " where st=:s"), **({} if sp else {"s": u["st"]})); st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.markdown("**AI service**"); ai_banner("set"); st.caption("Key: GEMINI_API_KEY in Streamlit secrets / environment. Tier: GEMINI_TIER=paid for real data. Maps: GOOGLE_MAPS_API_KEY.")
    if demo_mode() and sp and st.button("↺ Reset demo data"): db.seed(today()); st.rerun()

def audit_page():
    u = U()
    if u["role"] not in ("sp", "sho", "insp"): st.info("Not allowed"); return
    st.subheader("Audit log"); st.dataframe(pd.DataFrame(db.q("select ist as time, user, action from audit order by id desc limit 300")), hide_index=True, width="stretch")


# ------------------------------------------------------------------ import real HS list (CSV / Excel)
def import_page():
    """SHO / Inspector / SP upload the station HS list. Data goes to the app database only – never into GitHub."""
    from . import importer
    u = U()
    if u["role"] not in ("sp", "sho", "insp"): st.info("Not allowed"); return
    st.subheader("HS list import (CSV / Excel)")
    ok, note = importer.allowed()
    if not ok: st.error(note); st.caption("Template (dummy rows) download panni format paarkalaam:"); st.download_button("⬇ Template CSV", importer.template_csv(), "hs_import_template.csv", "text/csv"); return
    if note: st.warning(note)
    st.info("Real HS data = CONFIDENTIAL. SP written permission + login (REQUIRE_LOGIN=1) illaama cloud-la podaadheenga. File GitHub-la commit pannaadheenga.")
    st.download_button("⬇ Template CSV (dummy rows)", importer.template_csv(), "hs_import_template.csv", "text/csv")
    f = st.file_uploader("Station HS list – .csv or .xlsx", type=["csv", "xlsx"], key="imp_file")
    if not f: return
    rows = importer.read_rows(f.getvalue(), f.name); clean, err, warn = importer.validate(rows)
    mine = set(my_stations(u)); outside = sorted({r["station"] for r in clean} - mine)
    if outside: err.append("No access to station(s): " + ", ".join(stname(s) for s in outside)); clean = [r for r in clean if r["station"] in mine]
    st.caption(f"{len(rows)} rows read · {len(clean)} OK · {len(err)} with errors")
    for e in err: st.error(e)
    for w in warn: st.warning(w)
    if not clean: return
    st.dataframe(pd.DataFrame(clean)[["station", "hs_no", "hs_type", "category", "name", "beat", "status", "bond_status", "mcu_status", "dare_officer"]], hide_index=True, width="stretch")
    pv = importer.preview(clean)
    for s, p in pv.items():
        st.markdown(f"**{stname(s)}**: {p['in_file']} in file → {p['new']} new, {p['update']} update" + (f" · {len(p['not_in_file'])} HS already in app but NOT in file" if p["not_in_file"] else ""))
    gone = sum(len(p["not_in_file"]) for p in pv.values())
    rep = st.checkbox(f"Remove the {gone} HS not in the file (dummy HS, with their visits/photos/actions)", value=demo_mode() and gone > 0, disabled=not gone)
    if st.button("Import", type="primary"):
        r = importer.apply(clean, f"{u['rank']} {u['name']} ({u['id']})", replace=rep)
        log(f"HS list import from file {f.name}: {r}"); st.success(f"Done – {r['new']} new, {r['updated']} updated, {r['removed']} removed."); st.balloons()


# ------------------------------------------------------------------ senior-officer Ask / one-HS format
def _hs_table(H):
    lines = ["HS No | Name | Alias | Grade | Beat | Status | Dare officer | Last check (days ago) | Overdue | Address | Occupation"]
    for h in H:
        o, d = overdue(h); lines.append(" | ".join(str(x) for x in [h["hsno"], h["name"], h["alias"] or "", h["grade"], h["beat"], h["status"], dare_lbl(h), "never" if d == 999 or d is None else d, "yes" if o else "no", h["address"] or "", h["occupation"] or ""]))
    return "\n".join(lines)


def ask_page():
    u = U()
    if not is_sup(u): st.info(t("அனுமதி இல்லை", "Not allowed")); return
    H = all_mine(u); st.subheader(t("💬 கேளுங்கள் – HS தகவல்", "💬 Ask – HS information")); st.caption(t(f"{scope_lbl(u)} · {len(H)} HS", f"{scope_lbl(u)} · {len(H)} HS"))
    def show(rows, cols): st.dataframe(pd.DataFrame(rows, columns=cols), hide_index=True, width="stretch") if rows else st.success(t("யாரும் இல்லை 👍", "None 👍"))
    def row(h, extra=None):
        o, d = overdue(h); return [h["hsno"], h["name"], h["grade"], h["beat"], dare_lbl(h), "–" if d in (None, 999) else d] + ([extra] if extra is not None else [])
    cols = ["HS No", t("பெயர்", "Name"), t("வகை", "Grade"), "Beat", "Dare", t("கடைசி சோதனை (நாள்)", "Last check (days)")]
    QUICK = [("⏰ சோதனை தாமதமானவர்கள்", "Overdue", lambda h: overdue(h)[0]), ("🔴 A+ / A வகை", "Grade A+/A", lambda h: h["grade"] in ("A+", "A")),
             ("🚫 தலைமறைவு", "Absconding", lambda h: h["status"] == "Absconding"), ("🔒 சிறையில்", "In jail", lambda h: h["status"] == "In jail"),
             ("❓ Dare அலுவலர் இல்லை", "No Dare officer", lambda h: not h["dare"] and h["status"] not in ("In jail", "Closed")), ("📝 இன்று சந்திக்காதவர்கள்", "Not visited this round", lambda h: dare_status(h) in ("pending", "missed"))]
    c = st.columns(2)
    for i, (ta, en, f) in enumerate(QUICK):
        if c[i % 2].button(t(ta, en), key="qq%d" % i, width="stretch"): st.session_state["askq"] = i
    i = st.session_state.get("askq")
    if i is not None:
        ta, en, f = QUICK[i]; R = [row(h) for h in H if f(h)]; st.markdown(f"**{t(ta, en)} – {len(R)}**"); show(R, cols)
    st.markdown("**" + t("பீட் வாரியாக", "By beat") + "**"); bb = {}
    for h in H: bb.setdefault(h["beat"], {"n": 0, "o": 0}); bb[h["beat"]]["n"] += 1; bb[h["beat"]]["o"] += 1 if overdue(h)[0] else 0
    show([[b, v["n"], v["o"]] for b, v in sorted(bb.items())], ["Beat", t("மொத்தம்", "Total"), t("தாமதம்", "Overdue")])
    st.divider(); st.markdown("**" + t("உங்கள் சொந்த கேள்வி (AI)", "Your own question (AI)") + "**"); st.caption(t("எ.கா: 'பீட் 2-ல் A வகையில் யார் தாமதம்?'  – AI பதில் தானியங்கி; சரிபார்க்கவும். பெயர்/முகவரி Google-க்கு செல்லும் – உண்மை தரவுக்கு paid key வேண்டும்.", "e.g. 'Who in beat 2 grade A is overdue?' – AI answer is automatic; verify. HS details go to Google – real data needs a paid key."))
    qn = st.text_input(t("கேள்வி", "Question"), key="askt")
    if st.button(t("பதில் சொல்", "Answer"), type="primary") and qn.strip():
        try:
            with st.spinner(t("யோசிக்கிறேன்…", "Thinking…")): R = ai().ask(qn, _hs_table(H))
            log("Ask AI"); st.session_state["askans"] = R
        except AIError as e: st.error(str(e))
    R = st.session_state.get("askans")
    if R: st.markdown(R["answer"]); chip_txt = t("AI தானியங்கி – சரிபார்க்கவும்", "AI auto-generated – verify"); st.caption("🤖 " + chip_txt)


def format_page():
    u = U()
    if not is_sup(u): st.info(t("அனுமதி இல்லை", "Not allowed")); return
    st.subheader(t("📑 ஒரு HS-க்கு படிவம் எடு", "📑 Get the format for one HS")); H = sorted(all_mine(u), key=lambda h: h["name"])
    if not H: st.info(t("HS இல்லை", "No HS")); return
    qs = st.text_input(t("பெயர் / HS எண் தேடு", "Search name / HS no"), key="fmq"); L = [h for h in H if hs_matches(h, qs)] if qs else H
    if not L: st.warning(t("கிடைக்கவில்லை", "No match")); return
    h = st.selectbox(t("HS தேர்வு", "Choose HS"), L, format_func=lambda h: f"{h['name']} @ {h['alias'] or ''} · {h['hsno']} · {h['grade']}", key="fmh")
    st.caption(f"👮 {dare_lbl(h)} · Beat {h['beat']} · {h['address'] or ''}")
    report_downloads([k for k in reports.REPORT_TYPES if k in reports.ONE_HS], h["id"])
