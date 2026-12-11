"""Model Police Station screens: UI pendency reduction, CCTV mapping, case property (seized vehicles) court disposal. DUMMY data in the demo."""
from datetime import date
import pandas as pd
import streamlit as st
from . import db, station as S
from .config import stname, sdof, now_ist
from .core import fmt, days, today, my_stations, can_edit, jl
from .geo import GEO, BCOL, gm_dir, gm_pin
from .ui import U, log, get_gps, report_downloads


def _stn(key):
    L = my_stations(U())
    if len(L) < 2: return L[0] if L else None
    return st.selectbox("Station", L, index=L.index("te") if "te" in L else 0, format_func=lambda k: f"{stname(k)} ({sdof(k)})", key=key)


def _d(v):
    return date.fromisoformat(v) if v else None


def _rgb(h): return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


# ------------------------------------------------------------------ UI pendency
def ui_page():
    u = U(); edit = can_edit(u); stn = _stn("uist"); C = S.ui_mine(u, stn); P = [c for c in C if c["status"] == "UI"]; s = S.ui_summary(C)
    st.subheader("UI pendency reduction / புலன் விசாரணை நிலுவை குறைப்பு")
    st.caption("Model Police Station goal: every UI case has an IO, a written UI reason, a next action with a date, and a work-done entry at least once a week. " + ("Your own cases only." if u["role"] == "staff" else ""))
    a, b, c, d = st.columns(4); a.metric("UI pending", s["pending"], f"{s['net']:+d} vs 1st", delta_color="inverse"); b.metric("> 90 days", s["over90"]); c.metric("> 1 year", s["over365"]); d.metric("RED", s["red"])
    pr = min(1.0, s["closed"] / s["target"]) if s["target"] else 0.0
    st.progress(pr, text=f"This month: disposed {s['closed']} of target {s['target']} ({S.ui_target()['pct']}% of {s['opening']} opening) · charge sheets {s['cs']} · new FIRs {s['new']}")
    t1, t2, t3, t4 = st.tabs(["RED list", "Age / reason / IO", "All UI cases", "Report"])
    with t1:
        R = [c for c in P if S.ui_flags(c)]
        if not R: st.success("No RED cases.")
        for c in sorted(R, key=lambda x: x["fir_date"]):
            st.markdown(f"🔴 **{c['crno']}** · {c['head']} · {days(c['fir_date'])} days · IO {S.io_name(c['io'])}  \n:red[{'; '.join(S.ui_flags(c))}]")
    with t2:
        st.markdown("**Age-wise**"); st.bar_chart(pd.DataFrame({"UI cases": [sum(1 for c in P if S.band(days(c['fir_date'])) == b[2]) for b in S.BANDS]}, index=[b[2] for b in S.BANDS]), horizontal=True)
        st.markdown("**Reason-wise** – what is holding the case"); st.dataframe(pd.DataFrame([[r, sum(1 for c in P if (c["reason"] or "Reason not written") == r)] for r in S.UI_REASONS], columns=["UI reason", "Cases"]), hide_index=True, width="stretch")
        if u["role"] != "staff":
            st.markdown("**IO-wise**"); R = S.report("ui", u, stn)["sections"][3]; st.dataframe(pd.DataFrame(R["rows"], columns=R["cols"]), hide_index=True, width="stretch")
        st.markdown("**Head-wise**"); st.dataframe(pd.DataFrame([[h, sum(1 for c in P if c["head"] == h)] for h in S.UI_HEADS if any(c["head"] == h for c in P)], columns=["Head", "UI"]), hide_index=True)
    with t3:
        f1, f2, f3 = st.columns(3); ag = f1.selectbox("Age", ["All"] + [b[2] for b in S.BANDS]); rs = f2.selectbox("Reason", ["All"] + S.UI_REASONS); only = f3.checkbox("RED only")
        L = [c for c in P if (ag == "All" or S.band(days(c["fir_date"])) == ag) and (rs == "All" or (c["reason"] or "Reason not written") == rs) and (not only or S.ui_flags(c))]
        st.dataframe(pd.DataFrame([[c["crno"], fmt(c["fir_date"]), days(c["fir_date"]), c["head"], S.io_name(c["io"]), c["reason"], c["next_action"], fmt(c["due"]), "🔴" if S.ui_flags(c) else "🟢"] for c in L],
                                  columns=["Cr. No", "FIR", "Days", "Head", "IO", "UI reason", "Next action", "Due", ""]), hide_index=True, width="stretch")
        pick = st.selectbox("Open a case", [""] + [c["id"] for c in L], format_func=lambda i: next((f"{c['crno']} – {c['head']}" for c in L if c["id"] == i), "—"), key="uipick")
        if pick: _ui_case(u, edit, db.one("select * from ui_cases where id=:i", i=pick))
        if edit:
            with st.expander("➕ Add UI case"):
                with st.form("uiadd"):
                    a, b = st.columns(2); cr = a.text_input("Cr. No (e.g. 412/26)"); fd = b.date_input("FIR date", value=date.fromisoformat(today()), max_value=date.fromisoformat(today()))
                    sec = a.text_input("Sections"); hd = b.selectbox("Head", S.UI_HEADS)
                    ios = db.q("select id,label from users where st=:s and role in ('staff','insp','sho')", s=stn); io = a.selectbox("IO", [x["id"] for x in ios], format_func=S.io_name); rsn = b.selectbox("UI reason", S.UI_REASONS)
                    if st.form_submit_button("Add", type="primary") and cr:
                        i = "ui" + now_ist().strftime("%y%m%d%H%M%S")
                        db.q("insert into ui_cases(id,st,crno,fir_date,sections,head,io,reason,next_action,due,status,updates,last_upd,remarks) values(:i,:s,:c,:f,:x,:h,:io,:r,'',null,'UI','[]',:t,'')",
                             i=i, s=stn, c=cr.strip(), f=str(fd), x=sec, h=hd, io=io, r=rsn, t=today()); log(f"UI case added – {cr}"); st.rerun()
        if u["role"] in ("sho", "insp"):
            with st.expander("🎯 Monthly reduction target"):
                pct = st.slider("Dispose this % of the UI pending on the 1st of the month", 5, 100, S.ui_target()["pct"], 5)
                if st.button("Save target"): db.set_setting("ui_target", {"pct": pct}); log(f"UI reduction target set to {pct}%"); st.rerun()
    with t4:
        if u["role"] == "staff": st.info("Report is for SHO / Inspector / Writer.")
        else: report_downloads(["ui"], "ui", {"st": stn})


def _ui_case(u, edit, c):
    st.markdown(f"#### {c['crno']} · {c['sections']}\nFIR {fmt(c['fir_date'])} · **{days(c['fir_date'])} days** · {c['head']} · IO {S.io_name(c['io'])} · status **{c['status']}**")
    fl = S.ui_flags(c)
    if fl: st.error("; ".join(fl))
    st.markdown(f"UI reason: **{c['reason']}** · Next action: **{c['next_action'] or '–'}** by **{fmt(c['due'])}**")
    for x in reversed(jl(c["updates"])): st.caption(f"{fmt(x[0])} {x[1]} · {x[2]} – {x[3]}")
    if c["status"] != "UI" or not (edit or c["io"] == u["id"]): return
    with st.form("uiupd" + c["id"]):
        w = st.text_area("Work done today (what was done, with whom)", key="uiw"); a, b = st.columns(2)
        rsn = a.selectbox("UI reason", S.UI_REASONS, index=S.UI_REASONS.index(c["reason"]) if c["reason"] in S.UI_REASONS else len(S.UI_REASONS) - 1)
        na = b.text_input("Next action", c["next_action"] or ""); due = a.date_input("Next action date", value=_d(c["due"]) or date.fromisoformat(today()))
        if st.form_submit_button("Save work done", type="primary"):
            if not w.strip(): st.error("Write the work done.")
            else: S.ui_update(c["id"], u, w.strip(), rsn, na, str(due)); log(f"UI work done – {c['crno']}"); st.rerun()
    if edit:
        with st.form("uicl" + c["id"]):
            a, b = st.columns([2, 3]); dp = a.selectbox("Disposal", S.UI_DISPOSAL); nt = b.text_input("Court / CC No. or final report ref")
            st.caption("Final reports need Inspector / SHO approval and go to court as per BNSS 193. Mark disposed only after it is actually filed.")
            if st.form_submit_button("Mark disposed"): S.ui_close(c["id"], u, dp, nt); log(f"UI disposed – {c['crno']} – {dp}"); st.rerun()


# ------------------------------------------------------------------ CCTV
def cctv_page():
    u = U(); stn = _stn("ccst"); C = S.cctv_mine(u, stn); g = GEO.get(stn, {"c": [10.78, 79.14]})
    st.subheader("CCTV mapping / CCTV வரைபடம்")
    a, b, c, d = st.columns(4); a.metric("Points", len(C)); b.metric("Cameras", sum(x["cams"] for x in C)); c.metric("Working", sum(1 for x in C if x["status"] == "Working")); d.metric("Not / partly", sum(1 for x in C if x["status"] != "Working"))
    t1, t2, t3, t4, t5 = st.tabs(["Map", "Nearest cameras", "Coverage gaps", "Register / check", "Report"])
    with t1:
        f1, f2, f3 = st.columns(3); bt = f1.selectbox("Beat", [0, 1, 2, 3, 4], format_func=lambda x: "All beats" if not x else f"Beat {x}", key="ccb"); sf = f2.multiselect("Status", S.CAM_STATUS, S.CAM_STATUS); ot = f3.selectbox("Owner", ["All"] + S.OWNER_TYPES)
        hsl = st.checkbox("Show A+/A HS houses", True)
        L = [x for x in C if (not bt or x["beat"] == bt) and x["status"] in sf and (ot == "All" or x["owner_type"] == ot)]
        _cctv_map(stn, g, L, bt, hsl)
        st.caption("Green = working, orange = partly, red = not working. Grey ring = camera does not face the road. Shaded circle = 150 m cover of a working road-facing camera. Purple = A+/A HS house. Dummy locations.")
    with t2:
        st.caption("For a crime spot: pick a place or use your phone GPS, and get the cameras around it in order of distance – go and collect footage before it is overwritten.")
        src = st.radio("From", ["Fixed point / HS house", "My GPS / type coordinates"], horizontal=True)
        la = ln = None
        if src.startswith("Fixed"):
            opts = [(p[0], p[1], p[2]) for p in g.get("pts", [])] + [(f"HS {h['hsno']} {h['alias']}", h["lat"], h["lng"]) for h in db.q("select * from hs where st=:s and lat is not null", s=stn)]
            if opts: o = st.selectbox("Place", opts, format_func=lambda x: x[0]); la, ln = o[1], o[2]
        else:
            loc = get_gps("ccgps"); x1, x2 = st.columns(2)
            la = x1.number_input("Latitude", value=float(loc[0]) if loc else float(g["c"][0]), format="%.6f"); ln = x2.number_input("Longitude", value=float(loc[1]) if loc else float(g["c"][1]), format="%.6f")
        rad = st.select_slider("Radius (m)", [100, 200, 300, 500, 1000], 300)
        if la is not None:
            N = S.cctv_near(la, ln, C, rad)
            st.markdown(f"**{len(N)} camera point(s) within {rad} m**")
            for x in N:
                col = st.columns([5, 2, 2]); col[0].markdown(f"**{x['place']}** · {x['dist']} m · {x['status']}  \n:gray[{x['owner']} · {x['cams']} cam · keeps {x['rec_days']} days · {'road-facing' if x['road'] else 'premises only'}]")
                col[1].markdown(f"[📞 Call](tel:{''.join(ch for ch in x['phone'] or '' if ch.isdigit())})" if x["phone"] else ""); col[2].link_button("🧭 Go", gm_dir(x["lat"], x["lng"]))
            short = [x for x in N if x["rec_days"] and x["rec_days"] <= 7 and x["status"] != "Not working"]
            if short: st.warning(f"{len(short)} of these keep footage only {min(x['rec_days'] for x in short)}–7 days – collect first: " + ", ".join(x["place"] for x in short))
    with t3:
        hs = [h for h in db.q("select * from hs where st=:s", s=stn)]; G = S.cctv_gaps(stn, C, hs)
        st.caption(f"Fixed points and A+/A HS houses with no WORKING ROAD-FACING camera within {S.NEAR_M} m. Use this list to request new cameras from shops / banks / corporation.")
        st.dataframe(pd.DataFrame([[x["place"], x["beat"], x["nearest"] if x["nearest"] is not None else "none"] for x in G], columns=["Place", "Beat", "Nearest working camera (m)"]), hide_index=True, width="stretch")
    with t4:
        st.dataframe(pd.DataFrame([[x["beat"], x["place"], x["owner_type"], x["cams"], "Yes" if x["road"] else "No", x["rec_days"], x["status"], fmt(x["checked_on"]), x["checked_by"]] for x in C],
                                  columns=["Beat", "Place", "Owner", "Cams", "Road", "Rec. days", "Status", "Checked", "By"]), hide_index=True, width="stretch")
        old = [x for x in C if not x["checked_on"] or days(x["checked_on"]) > 30]
        if old: st.warning(f"{len(old)} point(s) not checked for over 30 days.")
        pk = st.selectbox("Check / update a point", [""] + [x["id"] for x in C], format_func=lambda i: next((x["place"] for x in C if x["id"] == i), "—"))
        if pk:
            x = next(y for y in C if y["id"] == pk); a, b = st.columns(2); a.link_button("🧭 Navigate", gm_dir(x["lat"], x["lng"])); b.link_button("🔗 Map link", gm_pin(x["lat"], x["lng"]))
            with st.form("ccchk"):
                s_ = st.radio("Status today", S.CAM_STATUS, index=S.CAM_STATUS.index(x["status"]), horizontal=True); r = st.text_input("Remarks", x["remarks"] or "")
                if st.form_submit_button("Save check", type="primary"): S.cctv_check(pk, u, s_, r); log(f"CCTV checked – {x['place']}: {s_}"); st.rerun()
        with st.expander("➕ Add CCTV point (stand at the camera and allow location)"):
            loc = get_gps("ccadd")
            with st.form("ccadd"):
                a, b = st.columns(2); pl = a.text_input("Place / shop name"); bt = b.selectbox("Beat", [1, 2, 3, 4])
                la = a.number_input("Latitude", value=float(loc[0]) if loc else float(g["c"][0]), format="%.6f"); ln = b.number_input("Longitude", value=float(loc[1]) if loc else float(g["c"][1]), format="%.6f")
                ot = a.selectbox("Owner type", S.OWNER_TYPES); ow = b.text_input("Owner / contact person"); ph = a.text_input("Phone"); cm = b.number_input("Cameras", 1, 64, 2)
                rd = a.checkbox("Faces the road", True); nt = b.checkbox("Night vision", True); rec = a.number_input("Recording kept (days)", 1, 90, 15); s_ = b.selectbox("Status", S.CAM_STATUS)
                if st.form_submit_button("Add point", type="primary") and pl:
                    db.q("""insert into cctv(id,st,beat,place,lat,lng,owner_type,owner,phone,cams,road,night,rec_days,status,checked_on,checked_by,remarks)
                            values(:i,:s,:b,:p,:la,:ln,:ot,:o,:ph,:c,:r,:n,:rd,:st,:t,:by,:rm)""", i="cc" + now_ist().strftime("%y%m%d%H%M%S"), s=stn, b=bt, p=pl, la=la, ln=ln, ot=ot, o=ow, ph=ph, c=cm, r=int(rd), n=int(nt), rd=rec, st=s_,
                         t=today(), by=f"{u['rank']} {u['name']}", rm="location: " + ("officer GPS" if loc else "manual")); log(f"CCTV point added – {pl}"); st.rerun()
    with t5:
        if u["role"] == "staff": st.info("Report is for SHO / Inspector / Writer.")
        else: report_downloads(["cctv"], "cctv", {"st": stn})


def _cctv_map(stn, g, L, bt, hsl):
    import pydeck as pdk
    col = {"Working": [46, 125, 50], "Partly working": [239, 108, 0], "Not working": [198, 40, 40]}; Ly = []
    if g.get("beats"): Ly.append(pdk.Layer("PolygonLayer", [dict(p=[[x[1], x[0]] for x in P], c=_rgb(BCOL[n]) + [30]) for n, P in g["beats"].items() if not bt or bt == n], get_polygon="p", get_fill_color="c", get_line_color=[90, 90, 90], line_width_min_pixels=1, stroked=True))
    if g.get("limit"): Ly.append(pdk.Layer("PathLayer", [dict(p=[[x[1], x[0]] for x in g["limit"] + [g["limit"][0]]])], get_path="p", get_color=[198, 40, 40], width_min_pixels=3))
    Ly.append(pdk.Layer("ScatterplotLayer", [dict(p=[x["lng"], x["lat"]], r=S.NEAR_M) for x in L if x["status"] == "Working" and x["road"]], get_position="p", get_radius="r", get_fill_color=[46, 125, 50, 25], stroked=False))
    if hsl: Ly.append(pdk.Layer("ScatterplotLayer", [dict(p=[h["lng"], h["lat"]], t=f"HS {h['hsno']} {h['alias']}") for h in db.q("select * from hs where st=:s and lat is not null and grade in ('A+','A')", s=stn)], get_position="p", get_radius=8, radius_min_pixels=4, get_fill_color=[106, 27, 154], pickable=True))
    Ly.append(pdk.Layer("ScatterplotLayer", [dict(p=[x["lng"], x["lat"]], c=col[x["status"]], lc=[255, 255, 255] if x["road"] else [120, 120, 120], t=f"{x['place']} · {x['cams']} cam · {x['status']} · {x['owner_type']}") for x in L],
                        get_position="p", get_radius=14, radius_min_pixels=6, get_fill_color="c", get_line_color="lc", stroked=True, line_width_min_pixels=2, pickable=True))
    st.pydeck_chart(pdk.Deck(layers=Ly, initial_view_state=pdk.ViewState(latitude=g["c"][0], longitude=g["c"][1], zoom=13.6), tooltip={"text": "{t}"}, map_style=None), width="stretch")


# ------------------------------------------------------------------ case property
def prop_page():
    u = U(); edit = can_edit(u); stn = _stn("prst"); Pr = S.prop_mine(u, stn); L = [p for p in Pr if not p["stage"].startswith("5")]
    st.subheader("Case property clearance / வழக்கு சொத்து ஒப்படைப்பு")
    st.caption("Seized bikes, cars and other property lying in the station: trace owner → petition in court (interim custody BNSS 497 / disposal BNSS 498, unclaimed BNSS 503; Prohibition vehicles through confiscation) → order → hand over / auction → clear the yard.")
    a, b, c, d = st.columns(4); a.metric("Lying in station", len(L)); b.metric("> 1 year", sum(1 for p in L if days(p["seized_on"]) > 365)); c.metric("Order received, not cleared", sum(1 for p in L if p["stage"].startswith("4")))
    d.metric("Cleared this month", sum(1 for p in Pr if p["stage"].startswith("5") and (p["disposed_on"] or "") >= S.month_start()))
    st.dataframe(pd.DataFrame([[s_, sum(1 for p in Pr if p["stage"] == s_)] for s_ in S.STAGES], columns=["Stage", "Items"]), hide_index=True)
    t1, t2, t3 = st.tabs(["Action list", "All property", "Report"])
    with t1:
        R = [p for p in L if S.prop_flags(p)]
        for p in sorted(R, key=lambda x: x["seized_on"]): st.markdown(f"🔴 **{p['crno']}** · {p['ptype']} {p['regno'] or ''} · {days(p['seized_on'])} days · {p['staff'] or 'no staff'}  \n:red[{'; '.join(S.prop_flags(p))}]")
        if not R: st.success("Nothing pending action.")
    with t2:
        f1, f2 = st.columns(2); ty = f1.selectbox("Type", ["All"] + S.PTYPES); sg = f2.selectbox("Stage", ["All"] + S.STAGES)
        V = [p for p in Pr if (ty == "All" or p["ptype"] == ty) and (sg == "All" or p["stage"] == sg)]
        st.dataframe(pd.DataFrame([[p["crno"], p["ptype"], p["regno"], p["make"], fmt(p["seized_on"]), days(p["seized_on"]), p["seized_under"], p["court"], p["stage"], fmt(p["next_hearing"]), p["staff"]] for p in V],
                                  columns=["Cr. No", "Type", "Reg. No", "Make", "Seized", "Days", "Under", "Court", "Stage", "Hearing", "Staff"]), hide_index=True, width="stretch")
        pk = st.selectbox("Open an item", [""] + [p["id"] for p in V], format_func=lambda i: next((f"{p['crno']} – {p['ptype']} {p['regno'] or ''}" for p in V if p["id"] == i), "—"))
        if pk:
            p = db.one("select * from prop where id=:i", i=pk)
            st.markdown(f"#### {p['crno']} · {p['ptype']} {p['regno'] or ''} ({p['make']})\nSeized {fmt(p['seized_on'])} under {p['seized_under']} · case {p['case_stage']} · {p['court']} · owner {p['owner']} · kept at {p['place']} · stage **{p['stage']}**")
            for x in reversed(jl(p["updates"])): st.caption(f"{fmt(x[0])} {x[1]} · {x[2]} – {x[3]}")
            if edit and not p["stage"].startswith("5"):
                with st.form("prmv"):
                    a, b = st.columns(2); sg = a.selectbox("Move to stage", S.STAGES, index=S.STAGES.index(p["stage"])); sf = b.text_input("Staff", p["staff"] or "")
                    ow = a.text_input("Owner", p["owner"] or ""); nh = b.date_input("Next hearing", value=_d(p["next_hearing"])); od = a.text_input("Court order ref", p["order_ref"] or "")
                    mo = b.selectbox("Disposal mode (stage 5)", [""] + S.MODES); tx = st.text_input("Work done")
                    if st.form_submit_button("Save", type="primary"):
                        S.prop_move(pk, u, sg, tx, staff=sf, owner=ow, next_hearing=str(nh) if nh else None, order_ref=od, mode=mo); log(f"Case property – {p['crno']}: {sg}"); st.rerun()
        if edit:
            with st.expander("➕ Add seized property"):
                with st.form("pradd"):
                    a, b = st.columns(2); cr = a.text_input("Cr. No"); ty = b.selectbox("Type", S.PTYPES); rg = a.text_input("Reg. No"); mk = b.text_input("Make / model")
                    sz = a.date_input("Seized on", value=date.fromisoformat(today())); su = b.selectbox("Seized under", S.SEIZED_UNDER); ct = a.text_input("Court"); sf = b.text_input("Staff")
                    if st.form_submit_button("Add", type="primary") and cr:
                        db.q("""insert into prop(id,st,crno,ptype,regno,make,seized_on,seized_under,case_stage,court,owner,owner_phone,stage,staff,place,remarks,updates)
                                values(:i,:s,:c,:t,:r,:m,:z,:u,'UI',:ct,'','',:sg,:sf,'Station yard','','[]')""", i="pr" + now_ist().strftime("%y%m%d%H%M%S"), s=stn, c=cr, t=ty, r=rg, m=mk, z=str(sz), u=su, ct=ct, sg=S.STAGES[0], sf=sf)
                        log(f"Case property added – {cr} {ty}"); st.rerun()
    with t3: report_downloads(["prop"], "prop", {"st": stn})
