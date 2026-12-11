"""Screens for the station work modules (kaaval/work.py). Same look as the HS screens: metrics on top, coloured flags, table, edit, import, PDF/Word/Excel."""
import pandas as pd
import streamlit as st
from . import db, work as W, reports
from .config import stname, now_ist, demo_mode
from .core import my_stations, can_edit, can_export
from .ui import U, log, chip

COL = {"red": "🔴", "orange": "🟠", "blue": "🔵", "gray": "⚪"}


def _stations():
    u = U(); S = my_stations(u)
    if len(S) > 1:
        k = st.selectbox("Station", [""] + S, format_func=lambda x: stname(x) if x else "All my stations", key="wk_st")
        return [k] if k else S
    return S


def _df(R, mod, cols=None):
    spec = [(c, l, t) for c, l, t in W.MOD[mod]["cols"] if not cols or c in cols]
    return pd.DataFrame([[stname(r["station"]) if c == "station" else (W.fmtd(r.get(c, "")) if t == "d" else r.get(c, "")) for c, _, t in spec] for r in R], columns=[l for _, l, _ in spec])


def _table(R, mod, cols=None):
    if not R: st.info("No rows yet – import the station file below (template has dummy rows).")
    else: st.dataframe(_df(R, mod, cols), hide_index=True, width="stretch")


def _editor(R, mod, fields):
    """Quick update of a few fields for one row (editors only). Every change is audited."""
    if not (R and can_edit(U())): return
    key = W.MOD[mod]["key"]
    with st.expander("✏ Update one row"):
        r = st.selectbox("Row", R, format_func=lambda x: f"{x.get(key)} – {x.get('name') or x.get('task') or x.get('register') or x.get('school') or x.get('subject') or x.get('csr_no') or ''}"[:90], key=f"ed_{mod}")
        ch = {}
        with st.form(f"edf_{mod}_{r['_id']}"):
            for f in fields:
                lab = dict((c, l) for c, l, _ in W.MOD[mod]["cols"])[f]; kind = dict((c, t) for c, _, t in W.MOD[mod]["cols"])[f]; opts = W.choices(mod, f)
                if kind == "c" and opts:
                    cur = r.get(f) if r.get(f) in opts else opts[0]; ch[f] = st.selectbox(lab, opts, index=opts.index(cur), key=f"e_{mod}_{f}")
                elif kind == "d":
                    v = st.text_input(lab + " (dd.mm.yyyy)", W.fmtd(r.get(f, "")), key=f"e_{mod}_{f}"); ch[f] = v
                else: ch[f] = st.text_input(lab, r.get(f, ""), key=f"e_{mod}_{f}")
            if st.form_submit_button("Save", type="primary"):
                bad = []
                for f in fields:
                    if dict((c, t) for c, _, t in W.MOD[mod]["cols"])[f] == "d":
                        p = W.pdate(ch[f]); (bad.append(f) if p is None else ch.__setitem__(f, p))
                if mod == "reg" and r.get("paper_only") == "Y" and any(ch.get(x, "") != r.get(x, "") for x in ("remarks",)): bad.append("remarks (paper-only register)")
                if bad: st.error("Check: " + ", ".join(bad)); return
                diff = {f: v for f, v in ch.items() if v != r.get(f, "")}
                if diff: W.set_field(r["_id"], diff, f"{U()['rank']} {U()['name']} ({U()['id']})"); st.success("Saved"); st.rerun()


def _import(mod):
    u = U()
    if u["role"] not in ("sp", "sho", "insp"): return
    spec = W.MOD.get(mod, {"title": "Contact directory"})
    with st.expander(f"⬆ Import {spec['title']} (CSV / Excel)"):
        ok, note = W.allowed()
        st.download_button("⬇ Template CSV (dummy rows)", W.template_csv(mod), f"{mod}_template.csv", "text/csv", key=f"tpl_{mod}")
        if not ok: st.error(note); return
        if note: st.warning(note)
        st.caption("Real station file = confidential. Upload here only; never commit it to GitHub.")
        f = st.file_uploader("File", type=["csv", "xlsx"], key=f"up_{mod}")
        if not f: return
        raw = W.read_rows(f.getvalue(), f.name)
        if mod == "contacts": clean, err, warn = W.validate_contacts(raw)
        else: clean, err, warn = W.validate(mod, raw)
        mine = set(my_stations(u)); out = [r for r in clean if r["station"] not in mine]
        if out: err.append(f"{len(out)} row(s) for stations outside your scope skipped"); clean = [r for r in clean if r["station"] in mine]
        st.caption(f"{len(raw)} rows read · {len(clean)} OK · {len(err)} errors")
        for e in err[:20]: st.error(e)
        for w in warn[:20]: st.warning(w)
        if not clean: return
        rep = mod != "contacts" and st.checkbox("Replace: remove rows of this station that are not in the file", key=f"rep_{mod}")
        if st.button("Import", type="primary", key=f"imp_{mod}"):
            by = f"{u['rank']} {u['name']} ({u['id']})"
            r = W.apply_contacts(clean, by) if mod == "contacts" else W.apply(mod, clean, by, replace=rep)
            log(f"Station work import {mod} from {f.name}: {r}"); st.success(f"Done – {r}"); st.rerun()


def _export(sec, stations):
    if not can_export(U()): return
    if st.button("Generate PDF / Word / Excel", key=f"wrep_{sec}"):
        R = W.report(sec, U(), stations); st.session_state["wrep"] = dict(sec=sec, R=R, pdf=reports.to_pdf(R), docx=reports.to_docx(R), xlsx=reports.to_xlsx(R)); log(f"Report generated – {R['title']}")
    S = st.session_state.get("wrep")
    if S and S["sec"] == sec:
        a, b, c = st.columns(3)
        for col, k, lab, mime in [(a, "pdf", "⬇ PDF", "application/pdf"), (b, "docx", "⬇ Word", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"), (c, "xlsx", "⬇ Excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")]:
            col.download_button(lab, S[k], f"{S['R']['filename']}.{k}", mime, key=f"wdl{k}")


def _flags(F):
    for r, lv, msg in F[:40]:
        st.markdown(f"{COL[lv]} **{r.get('hs_no') or r.get('register') or r.get('ref_no')}** {r.get('name', '')} – {msg}")
    if len(F) > 40: st.caption(f"+ {len(F) - 40} more in the PDF / Excel")


# ------------------------------------------------------------------ sections
def overview(S):
    t = W.task_summary(W.rows("task", S)); m = W.mcu_summary(W.rows("mcu", S), db.get_setting("mcu_district_pending")); b = W.bond_alerts(W.rows("bond", S))
    a = W.paper_aging(W.rows("paper", S)); l = W.lok_counter(W.rows("lok", S)); M = W.dist_match(W.rows("dist", S), W.rows("stsheet", S)); rf = W.reg_flags(W.rows("reg", S))
    c = st.columns(4); c[0].metric("Tasks done", t["done"]); c[1].metric("Pending", t["pending"]); c[2].metric("Overdue", len(t["overdue"])); c[3].metric("Due today", len(t["due_today"]))
    c = st.columns(4); c[0].metric(f"MCU pending (rowdy {len(m['pend_rowdy'])})", len(m["pend_all"])); c[1].metric("Bond/LIR alerts", len(b)); c[2].metric("Passport/summons pending", len(a["pending"])); c[3].metric("Lok Adalat closed", f"{l['closed']}/{l['total']}")
    c = st.columns(4); c[0].metric("District – missing in station sheet", sum(1 for x in M if x[1].startswith("Missing"))); c[1].metric("Registers needing action", len({r["_id"] for r, _, _ in rf}))
    c[2].metric("MCU district vs station", f"{m['district'] if m['district'] is not None else '?'} vs {len(m['pend_all'])}"); c[3].metric("Over 30 days (papers)", sum(1 for r in a["pending"] if W.age(r) > 30))
    if demo_mode() and not db.get_setting("work_real"): st.caption("DEMO rows (dummy). Import the station files under each section to use real data.")


def task_board(S):
    st.subheader("தினசரி பணி / Daily task follow-up")
    R = W.rows("task", S); t = W.task_summary(R)
    c = st.columns(4); c[0].metric("Done", t["done"]); c[1].metric("Pending", t["pending"]); c[2].metric("Overdue", len(t["overdue"])); c[3].metric("Done today", len(t["done_today"]))
    slot = st.radio("Follow-up", list(W.SLOTS), horizontal=True, index=min(2, max(0, (now_ist().hour >= 14) + (now_ist().hour >= 19))), key="slot")
    txt = W.follow_up_text(S, slot); st.code(txt, language=None); st.caption("Copy → WhatsApp. Draft only – send after you check.")
    f = st.radio("Show", ["Overdue", "Due today", "Pending", "Done", "All"], horizontal=True, key="tb_f")
    pick = {"Overdue": t["overdue"], "Due today": t["due_today"], "Pending": [r for r in R if r.get("status") == "Pending"], "Done": [r for r in R if r.get("status") == "Done"], "All": R}[f]
    if f == "Overdue": pick = sorted(pick, key=lambda r: r.get("due"))
    _table(pick, "task", ["task_no", "task", "owner", "due", "status", "done_on", "remarks"])
    if t["by_owner"]: st.markdown("**Owner-wise pending**"); st.dataframe(pd.DataFrame([[k, v[0], v[1]] for k, v in t["by_owner"]], columns=["Owner", "Pending", "Overdue"]), hide_index=True, width="stretch")
    _editor(R, "task", ["status", "due", "owner", "remarks"]); _import("task")


def mcu(S):
    R = W.rows("mcu", S); dp = db.get_setting("mcu_district_pending"); m = W.mcu_summary(R, dp)
    c = st.columns(5); [c[i].metric(k, m["cnt"][k]) for i, k in enumerate(["Taken", "Pending", "In jail", "Absent", "Staying outside"])]
    c = st.columns(3); c[0].metric("Pending – rowdy", len(m["pend_rowdy"])); c[1].metric("District says pending", "?" if dp is None else dp); c[2].metric("Gap (district – station)", "?" if m["gap"] is None else m["gap"])
    if m["gap"]: st.error(f"District figure {dp} vs station pending {len(m['pend_all'])} – {abs(m['gap'])} HS {'unaccounted in station list' if m['gap'] > 0 else 'extra in station list'}. Get the district name list and match HS No.")
    if can_edit(U()):
        with st.expander("District pending figure (from district MCU abstract)"):
            v = st.number_input("District says MCU pending (all types)", 0, 999, int(dp or 0), key="mcu_dp")
            if st.button("Save figure"): db.set_setting("mcu_district_pending", int(v)); log(f"MCU district pending figure set to {v}"); st.rerun()
    st.markdown(f"**Pending rowdy list ({len(m['pend_rowdy'])})**"); _table(m["pend_rowdy"], "mcu", ["hs_no", "name", "category", "in_district_list", "owner", "remarks"])
    if m["flags"]: st.markdown("**Mismatch flags**"); _flags([(r, "orange", f) for r, f in m["flags"]])
    with st.expander(f"All HS ({len(R)})"): _table(R, "mcu")
    _editor(R, "mcu", ["mcu_status", "mcu_date", "mcu_ref", "in_district_list", "owner", "remarks"]); _import("mcu")


def bond(S):
    R = W.rows("bond", S); A = W.bond_alerts(R)
    c = st.columns(5); [c[i].metric(k, sum(1 for r in R if r.get("bond_status") == k)) for i, k in enumerate(["Proposed", "Before Executive Magistrate", "In force", "Expired", "Violated"])]
    c = st.columns(3); c[0].metric("Expiring ≤ 30 days", sum(1 for r in R if r.get("bond_status") == "In force" and r.get("bond_to") and 0 <= W.days_from_today(r["bond_to"]) <= 30))
    c[1].metric("LIR pending", sum(1 for r in R if r.get("lir_status") == "Pending")); c[2].metric("Alerts", len(A))
    if A: st.markdown("**Alerts**"); _flags(A)
    _table(R, "bond", ["hs_no", "name", "section", "bond_status", "mc_no", "bond_from", "bond_to", "lir_status", "lir_ref", "owner"])
    _editor(R, "bond", ["bond_status", "mc_no", "bond_from", "bond_to", "lir_status", "lir_ref", "lir_date", "remarks"]); _import("bond")


def dist(S):
    D = W.rows("dist", S); T = W.rows("stsheet", S); M = W.dist_match(D, T)
    c = st.columns(4)
    for i, (lab, test) in enumerate([("Missing in station sheet", lambda x: x[1].startswith("Missing")), ("Done – district still pending", lambda x: x[1].startswith("Station DONE")),
                                     ("Not in district list", lambda x: x[0] == "blue"), ("Both pending", lambda x: x[1].startswith("Both"))]):
        c[i].metric(lab, sum(1 for x in M if test(x)))
    for lv, f, d, s in M:
        r = d or s; st.markdown(f"{COL[lv]} **{r['ref_no']}** – {r.get('subject', '')} · {f}" + (f" · {s.get('owner')}" if s and s.get("owner") else ""))
    with st.expander(f"District yet-to-action list ({len(D)})"): _table(D, "dist"); _import("dist")
    with st.expander(f"Station action sheet ({len(T)})"): _table(T, "stsheet"); _editor(T, "stsheet", ["station_status", "action_taken", "action_date", "owner"]); _import("stsheet")


def registers(S):
    R = W.rows("reg", S); F = W.reg_flags(R)
    c = st.columns(4); [c[i].metric(k, sum(1 for r in R if r.get("status") == k)) for i, k in enumerate(W.CH["status"]["reg"])]
    st.caption("SP order dt 09.12: 11 registers / outreach items. Informer register = paper only: no names or numbers in this app.")
    if F: _flags(F)
    _table(R, "reg", ["reg_no", "register", "status", "owner", "due", "last_updated", "paper_only", "remarks"])
    _editor(R, "reg", ["status", "owner", "due", "last_updated"]); _import("reg")


def papers(S):
    R = W.rows("paper", S); a = W.paper_aging(R)
    c = st.columns(len(W.AGE_BANDS) + 1); c[0].metric("Pending", len(a["pending"]))
    for i, (b, lo, hi) in enumerate(W.AGE_BANDS): c[i + 1].metric(b, sum(1 for r in a["pending"] if lo <= W.age(r) <= hi))
    st.markdown("**Type × age**"); st.dataframe(pd.DataFrame(a["by_type"], columns=["Type"] + [b for b, _, _ in W.AGE_BANDS] + ["Total"]), hide_index=True, width="stretch")
    st.markdown("**Staff × age**"); st.dataframe(pd.DataFrame(a["by_staff"], columns=["Staff"] + [b for b, _, _ in W.AGE_BANDS] + ["Total"]), hide_index=True, width="stretch")
    na = [r for r in a["pending"] if not r.get("allotted_to")]
    if na: st.warning(f"{len(na)} not allotted to staff yet: " + ", ".join(r["ref_no"] for r in na[:10]))
    with st.expander(f"All ({len(R)})"): _table(R, "paper")
    _editor(R, "paper", ["allotted_to", "allotted_on", "status", "remarks"]); _import("paper")


def lok(S):
    R = W.rows("lok", S); c_ = W.lok_counter(R); tgt = db.get_setting("lok_target"); sit = db.get_setting("lok_sitting")
    c = st.columns(4); c[0].metric("Closed / referred", c_["closed"]); c[1].metric("Pending", c_["pending"]); c[2].metric("Target", tgt or "–")
    c[3].metric("Days to sitting", W.days_from_today(sit) if sit else "–", W.fmtd(sit) if sit else None, delta_color="off")
    if tgt: st.progress(min(1.0, c_["closed"] / int(tgt)), text=f"{c_['closed']} / {tgt} closed")
    st.caption("Sitting date: confirm with DLSA.")
    st.dataframe(pd.DataFrame(c_["by_staff"], columns=["Staff", "Allotted", "Closed", "Pending", "%"]), hide_index=True, width="stretch")
    if can_edit(U()):
        with st.expander("Target and sitting date"):
            t = st.number_input("Target (CSRs to close)", 0, 999, int(tgt or 0), key="lok_t"); s = st.text_input("Sitting date (dd.mm.yyyy)", W.fmtd(sit or ""), key="lok_s")
            if st.button("Save", key="lok_save"):
                p = W.pdate(s)
                if p is None: st.error("Date?")
                else: db.set_setting("lok_target", int(t)); db.set_setting("lok_sitting", p); log(f"Lok Adalat target {t}, sitting {s}"); st.rerun()
    with st.expander(f"All CSRs ({len(R)})"): _table(R, "lok")
    _editor(R, "lok", ["status", "staff", "remarks"]); _import("lok")


def school(S):
    R = W.rows("school", S); up = sorted([r for r in R if r.get("status") in ("Planned", "Confirmed")], key=lambda r: r.get("visit_date", ""))
    c = st.columns(3); c[0].metric("Done", sum(1 for r in R if r.get("status") == "Done")); c[1].metric("Upcoming", len(up)); c[2].metric("Students reached", sum(int(r.get("students") or 0) for r in R if r.get("status") == "Done"))
    st.caption("Monthly Open House (SP order item 10). Teacher name only – no children's names or photos with faces in the app.")
    for r in up[:6]:
        d = W.days_from_today(r["visit_date"]); st.markdown(f"{'🟢' if r['status'] == 'Confirmed' else '🟠'} **{W.fmtd(r['visit_date'])} {r.get('time', '')}** – {r['school']} · class {r.get('class_group', '')} · {r.get('students', '?')} students · {r.get('officer', '')} " + chip(f"in {d} days" if d >= 0 else f"{-d} days ago", "blue" if d >= 0 else "red"))
    _table(R, "school", ["visit_no", "school", "visit_date", "class_group", "students", "officer", "status", "remarks"])
    if can_edit(U()):
        with st.expander("➕ Plan a visit"):
            with st.form("sch_add"):
                a, b = st.columns(2); sc = a.text_input("School"); dt = b.text_input("Date (dd.mm.yyyy)"); cl = a.text_input("Class"); n = b.text_input("Students"); off = a.text_input("Officer in charge")
                tp = st.text_input("Topics", "Station working, Dial 100/112, POCSO, cyber safety, road safety")
                if st.form_submit_button("Add", type="primary"):
                    p = W.pdate(dt)
                    if not sc or not p: st.error("School and a date (dd.mm.yyyy) needed")
                    else:
                        stn = S[0]; no = str(max([int(r["visit_no"]) for r in R if str(r.get("visit_no", "")).isdigit()] + [0]) + 1)
                        W.upsert("school", stn, dict(visit_no=no, school=sc, visit_date=p, class_group=cl, students="".join(ch for ch in n if ch.isdigit()), officer=off, topics=tp, status="Planned"), f"{U()['rank']} {U()['name']}")
                        log(f"School visit planned – {sc} {dt}"); st.rerun()
    _editor(R, "school", ["status", "visit_date", "students", "officer", "remarks"]); _import("school")


def contacts_import(S):
    n = db.q("select g, count(*) n from contacts group by g")
    st.markdown("Station contact directory (staff, officers, courts, hospitals, media …) → **Contacts** page. Groups: police / legal / med / rev / media / other.")
    st.dataframe(pd.DataFrame(n, columns=["g", "n"]).rename(columns={"g": "Group", "n": "Contacts"}), hide_index=True)
    st.caption("Real numbers only through import (login or LOCAL_ONLY). Media contacts: official use only.")
    _import("contacts")


def dare(S):
    st.info("Dare officer visit schedule + check entry already in the app:")
    c = st.columns(3)
    if c[0].button("Dare officers (progress)"): st.session_state["page"] = "Dare officers"; st.rerun()
    if c[1].button("My Dare list"): st.session_state["page"] = "My Dare list"; st.rerun()
    if c[2].button("Visit entry"): st.session_state["page"] = "Visit entry"; st.rerun()


SEC = {"Overview": overview, "Task board": task_board, "MCU tracker": mcu, "Bond-over & LIR": bond, "District pending match": dist, "Registers": registers,
       "Passport / summons": papers, "Lok Adalat": lok, "School visits": school, "Contacts import": contacts_import, "Dare visits": dare}


def station_work():
    W.ensure(); st.subheader("நிலையப் பணி / Station work")
    S = _stations(); sec = st.selectbox("Section", W.SECTIONS, key="wk_sec")
    SEC[sec](S)
    if sec not in ("Contacts import", "Dare visits"): st.divider(); _export(sec, S)


def task_page():
    W.ensure(); S = _stations(); task_board(S); st.divider(); _export("Task board", S)
