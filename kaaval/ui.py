"""Streamlit screens. Every screen checks the logged-in user's role/scope through core.* helpers."""
import base64, hashlib, io, json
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


def U(): return st.session_state["user"]
def log(a): db.audit((f"{U()['rank']} {U()['name']} ({U()['id']})" + ("" if require_login() else " [unverified]")) if "user" in st.session_state else "anon", a)
def ai() -> AI:
    return AI(audit_cb=lambda kind, sha, n, ms, status, model: log(f"AI call {kind} · {model} · sha256 {sha[:16]}… · {n} bytes · {ms} ms · {status}"))
def img(b64, w=70):
    if b64: st.image(base64.b64decode(b64), width=w)
def chip(t, c="gray"): return f":{c}-background[{t}]"
def scope_lbl(u): return "Thanjavur District" if u["role"] == "sp" else f"{u['sd']} Sub-Division" if u["role"] == "dsp" else stname(u["st"]) + " PS" + (f" – Beat {u['beat']}" if u["role"] == "staff" and u["beat"] else "")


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
    if od: st.error(f"⏰ {len(od)} HS check overdue"); st.dataframe(pd.DataFrame([[stname(h["st"]), h["hsno"], h["alias"], h["grade"], h["beat"], overdue(h)[1]] for h in od[:15]], columns=["Station", "HS No", "Alias", "Gr", "Beat", "Days"]), hide_index=True, width="stretch")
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
    q = st.text_input("🔍 Search – name / alias / HS No / father (Tamil, English or Tanglish)", placeholder="kutty, குட், D-105 …")
    c1, c2, c3 = st.columns(3); gr = c1.multiselect("Grade", GRADES); bt = c2.selectbox("Beat", ["All", 1, 2, 3, 4]); sts = c3.selectbox("Status", ["All", "Active", "In jail", "Absconding", "Staying outside"])
    H = all_mine(u, stf)
    if q: H = [h for h in H if hs_matches(h, q)]
    if gr: H = [h for h in H if h["grade"] in gr]
    if bt != "All": H = [h for h in H if h["beat"] == bt]
    if sts != "All": H = [h for h in H if h["status"] == sts]
    st.caption(f"{len(H)} HS")
    for h in H[:60]:
        o, d = overdue(h); c = st.columns([1, 6, 2])
        with c[0]: img(h["photo"], 50)
        fa, fb, _ = prof.completeness(h); npho = prof.photo_count(h["id"])
        c[1].markdown(f"**{h['name'].replace('(Demo) ','')}** {h['ta'] or ''} @ {h['alias']} · `{h['grade']}` · HS {h['hsno']}  \n{stname(h['st'])} · Beat {h['beat']} · {h['status']}" + (f" · :red[check overdue {d} d]" if o else "")
                      + f"  \n📷 {npho} · Profile {fa}/{fb}" + (" ✅" if fa == fb else ""))
        if c[2].button("Open", key="o" + h["id"]): st.session_state["hs"] = h["id"]; st.session_state["page"] = "HS detail"; st.rerun()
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
    present = st.radio("HS present?", ["Present", "Absent"], horizontal=True) == "Present"
    f = {k: st.text_input(l, key="v_" + k) for k, l in [("work", "Present work / income source"), ("fam", "Family at home"), ("assoc", "Associates seen"), ("phone", "Current phone"), ("veh", "Vehicles"), ("bank", "Bank accounts (any new?)"), ("prop", "Property (any new?)"), ("neigh", "Neighbour enquiry")]}
    remarks = st.text_area("Remarks (mandatory)", key="v_rem")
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
        log(f"Visit saved – HS {h['hsno']} ({len(media)} media)"); st.session_state["pm"] = []; st.success("Saved. Date/time was stamped by the server."); st.session_state.pop("visit_hs")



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
    st.caption("Date, time and GPS automatic-aa stamp aagum. AI text = suggestion ('auto-generated, verify').")
    t1, t2, t3 = st.tabs(["📷 Photo", "🎙 Voice", "🎥 Video"])
    items = []
    with t1:
        cam = st.camera_input("Camera-la photo edunga (browser camera permission → Allow)", key="cam")
        up = st.file_uploader("…allathu phone camera / gallery-la irundhu photo", type=["jpg", "jpeg", "png", "webp"], key="phup")
        doc = st.checkbox("Idhu document / card (stamp podaadhe – text mela varaadhu)", key="isdoc")
        src = cam or up
        if src: items.append(("photo", src.getvalue(), mime_for(getattr(src, "name", "x.jpg"), "image/jpeg") if up and not cam else "image/jpeg", doc))
    with t2:
        vo = st.audio_input("Voice note – mic button click panni pesunga", key="vo")
        vf = st.file_uploader("…allathu audio file (m4a, mp3, wav)", type=["m4a", "mp3", "wav", "ogg", "aac"], key="vaup")
        if vo: items.append(("audio", vo.getvalue(), "audio/wav", False))
        if vf: items.append(("audio", vf.getvalue(), mime_for(vf.name, "audio/mpeg"), False))
    with t3:
        st.caption(f"Streamlit-la native video recorder illa. Phone-la 'Browse files' click panna 'Take video / Camera' option varum; video eduthu anuppalam (max {MAX_VIDEO_MB} MB, mp4/mov/webm/3gp).")
        vid = st.file_uploader("Video", type=["mp4", "mov", "webm", "3gp"], key="vidup")
        if vid:
            if vid.size > MAX_VIDEO_MB * 1024 * 1024: st.error(f"Video {vid.size // 1048576} MB – {MAX_VIDEO_MB} MB-ku mela vendaam. Short video edunga.")
            else: items.append(("video", vid.getvalue(), mime_for(vid.name, "video/mp4"), False))
    if st.button("➕ Add captured items + run AI text", key="addcap", type="primary"):
        if not items: st.error("Mudhalla photo / voice / video edunga.")
        n = now_ist()
        for kind, data, mime, isdoc in items:
            at = f"{n:%d.%m.%Y %H:%M:%S} IST"; sha = hashlib.sha256(data).hexdigest(); stored = data
            gtxt = f"GPS {gps[0]:.5f}, {gps[1]:.5f} ±{round(gps[2])} m" + (" (manual)" if len(gps) > 3 else "") if gps else "GPS not available"
            if kind == "photo" and not isdoc:
                try: stored = stamp_image(data, [f"HS {h['hsno']} · {h['alias']}" if h else "Kaaval Sangili capture", at, gtxt])
                except Exception: stored = data
            it = dict(kind=kind, data=base64.b64encode(stored).decode() if kind == "photo" else "", hash=sha, size=len(data), at=at, gps=gps)
            try:
                with st.spinner("Gemini padikkudhu…"):
                    if kind == "photo": r = A.extract_image(data, mime, "ocr"); it.update(tr_text=r["raw_text"], conf=r["conf"], model=r["model"], tr_en="", tr_roman="", lang="")
                    else: r = A.transcribe(data, mime, kind); it.update(tr_text=r["transcript"], tr_en=r["english"], tr_roman=r["roman"], lang=r["lang"], conf=r["conf"], model=r["model"])
                if r.get("mock"): st.info("MOCK: ithu dummy text. Unmai text-ku GEMINI_API_KEY add pannunga.")
            except AIError as e:
                st.error(f"AI fail: {e}  → text-a remarks-la kai-yaala ezhudhunga."); it.update(tr_text="", tr_en="", tr_roman="", lang="", conf=0, model="failed")
            media.append(it)
        if items: st.rerun()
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
    u = U(); st.subheader("Capture & AI – photo / voice / video"); gps = get_gps("capgps")
    if gps: st.success(f"📍 GPS ±{round(gps[2])} m · {loc_txt(loc_tag(gps[0], gps[1], gps[2]))}")
    else: st.info("GPS varala – browser-la location 'Allow' pannunga. Illaina stamp-la 'GPS not available' nu varum.")
    H = [h for h in all_mine(u) if h["status"] != "Closed"]
    h = st.selectbox("HS (optional – stamp-ku)", [None] + H, format_func=lambda x: "— no HS —" if not x else f"{x['hsno']} · {x['alias']}")
    capture_block(h, gps)
    if h and u["role"] not in ("sp", "dsp") and st.session_state.get("pm") and st.button("➡ Intha items-oda Visit entry-ku po"): st.session_state["visit_hs"] = h["id"]; st.session_state["page"] = "Visit entry"; st.rerun()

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
    u = U(); H = [h for h in db.q("select * from hs where dare=:o", o=u["id"]) if h["status"] != "Closed"]; st.subheader("எனது Dare பட்டியல்"); c = dare_count(H)
    st.info(f"{c['done']}/{c['need']} visited today · deadline {core.rnd()['time']} IST"); 
    for h in sorted(H, key=lambda h: ("missed ret pending visited nb seen jail".split().index(dare_status(h)))):
        s = dare_status(h); v = core.round_visit(h["id"]); c1 = st.columns([5, 2, 2, 2]); c1[0].markdown(f"**{h['alias']}** `{h['grade']}` · HS {h['hsno']} · Beat {h['beat']}  \n{h['address']}  \n{DS[s][1]} {DS[s][0]}" + (f" — Inspector: {v['sign_remarks']}" if s == "ret" else ""))
        if s != "jail" and c1[1].button("📝 Visit", key="mv" + h["id"]): st.session_state["visit_hs"] = h["id"]; st.session_state["page"] = "Visit entry"; st.rerun()
        if s == "visited" and c1[2].button("✔ Notebook", key="nb" + h["id"]): db.q("update checks set notebook=1 where id=:i", i=v["id"]); log(f"Notebook written – HS {h['hsno']}"); st.rerun()
        if h["lat"] is not None: c1[3].link_button("🧭", gm_dir(h["lat"], h["lng"]))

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
    cam = st.camera_input("Camera"); up = st.file_uploader("…or upload a photo", type=["jpg", "jpeg", "png", "webp"])
    src = cam or up
    if src and st.button("Extract text", type="primary"):
        try:
            with st.spinner("Gemini padikkudhu…"): st.session_state["scan"] = A.extract_image(src.getvalue(), src.type or "image/jpeg", "fields")
        except AIError as e: st.error(f"AI fail: {e}")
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
