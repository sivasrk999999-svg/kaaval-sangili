"""Kaaval Sangili – HS management (Thanjavur District Police). Run: streamlit run app.py"""
import streamlit as st
from kaaval import ui, ui_station, db
from kaaval.config import APP_NAME, APP_NAME_TA, demo_mode, require_login, secret
from kaaval.core import can_edit, can_sign, can_export, is_sup

st.set_page_config(page_title=f"{APP_NAME}", page_icon="⛓", layout="centered")
if not demo_mode() and not require_login():
    st.error("REAL-DATA mode (DEMO_MODE=0) needs REQUIRE_LOGIN=1. Without a login anyone with the link could read and edit police data. App stopped."); st.stop()
db.engine()
if "user" not in st.session_state:
    ui.login(); st.stop()
u = st.session_state["user"]
# HS check only (SHO 11.12.2026): menu = what is needed at an HS house + supervision of HS checks.
PAGES = {"Dashboard": ui.dashboard, "HS register": ui.hs_list, "HS detail": ui.hs_detail, "Visit entry": ui.visit_entry, "Capture & AI": ui.capture_page,
         "My Dare list": ui.my_dare, "Dare officers": ui.dare_officers, "Dare nomination": ui.nominate, "Inspector review": ui.review,
         "Reports": ui.reports_page, "Import HS list": ui.import_page, "Settings": ui.settings, "Audit log": ui.audit_page}
# Other screens stay in the code but are OFF unless SHOW_EXTRA_MODULES=1 (secret / env). Not part of the HS-check app.
EXTRA = {"Scan & extract": ui.scan, "Map": ui.map_page, "Contacts": ui.contacts, "UI pendency": ui_station.ui_page, "CCTV map": ui_station.cctv_page, "Case property": ui_station.prop_page}
if secret("SHOW_EXTRA_MODULES", "0") == "1": PAGES.update(EXTRA)
hide = set()
if u["role"] == "staff": hide |= {"Case property", "Dare officers", "Dare nomination", "Inspector review", "Reports", "Import HS list", "Settings", "Audit log"}
if u["role"] in ("sp", "dsp"): hide |= {"Visit entry", "My Dare list", "Scan & extract"}
if u["role"] not in ("sp", "sho", "insp"): hide |= {"Import HS list", "Settings", "Audit log"}
if not can_edit(u): hide |= {"Dare nomination"}
if not can_sign(u): hide |= {"Inspector review"}
names = [p for p in PAGES if p not in hide and p != "HS detail" or (p == "HS detail" and st.session_state.get("page") == "HS detail")]
st.session_state.setdefault("page", "Dashboard")
if st.session_state["page"] not in names: st.session_state["page"] = "Dashboard"
with st.sidebar:
    st.markdown(f"### {APP_NAME_TA}\n**{APP_NAME}**"); st.caption(f"{u['rank']} {u['name']} · {ui.scope_lbl(u)}")
    st.session_state["nav"] = st.session_state["page"]        # buttons elsewhere can jump to a page by setting session_state["page"]
    st.radio("Menu", names, key="nav", label_visibility="collapsed", on_change=lambda: st.session_state.update(page=st.session_state["nav"]))
    if st.button("Logout"): ui.log("Logout"); st.session_state.clear(); st.rerun()
    if demo_mode(): st.warning(("REAL HS list loaded – confidential" if db.get_setting("real_data") else "DEMO – dummy data only") + ("" if require_login() else " · no login"))
PAGES[st.session_state["page"]]()
