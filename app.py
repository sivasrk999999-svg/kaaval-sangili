"""Kaaval Sangili – HS management (Thanjavur District Police). Run: streamlit run app.py"""
import streamlit as st
from kaaval import ui, db
from kaaval.config import APP_NAME, APP_NAME_TA, demo_mode, require_login
from kaaval.core import can_edit, can_sign, can_export, is_sup

st.set_page_config(page_title=f"{APP_NAME}", page_icon="⛓", layout="wide", initial_sidebar_state="auto")
CSS = """<style>
html{font-size:17px}
.block-container{max-width:1200px;padding-top:2rem}
.stButton button,.stDownloadButton button,.stLinkButton a{min-height:3rem;font-size:1.05rem;font-weight:600}
[data-baseweb=select]>div,.stTextInput input{min-height:3rem}
[data-testid=stSidebar] [role=radiogroup] label{padding:9px 10px!important;font-size:1.05rem}
[data-testid=stMetric]{background:#fff;border:1px solid #E1E6EF;border-left:5px solid #1F3A68;border-radius:12px;padding:14px 18px;box-shadow:0 1px 3px rgba(20,30,60,.06)}
[data-testid=stMetricValue]{color:#1F3A68;font-weight:700}
[data-testid=stSidebar]{background:#1F3A68}
[data-testid=stSidebar] *{color:#EAF0FB!important}
[data-testid=stSidebar] .stButton button{background:transparent;border:1px solid #8FA5CC}
[data-testid=stSidebar] [data-testid=stAlert] *{color:#5C4400!important}
[data-testid=stSidebar] [role=radiogroup] label{border-radius:8px}
[data-testid=stSidebar] [role=radiogroup] label:has(input:checked){background:rgba(255,255,255,.18);font-weight:700}
[data-testid=stSidebar] [role=radiogroup] label>div:first-child{display:none}
h1,h2,h3{color:#1F3A68}
.stButton button,.stDownloadButton button{border-radius:10px}
[data-testid=stDataFrame]{border-radius:12px;box-shadow:0 1px 3px rgba(20,30,60,.06)}
[data-baseweb=tab-list]{gap:6px}
@media (max-width:640px){html{font-size:16px}.block-container{padding:3.5rem .8rem 4rem}[data-testid=stMetric]{padding:10px 12px}h1{font-size:1.6rem!important}h2,h3{font-size:1.25rem!important}[data-testid=stImage] img{max-width:56px}.stButton button,.stDownloadButton button,.stLinkButton a{width:100%}}
</style>"""
st.markdown(CSS, unsafe_allow_html=True)
if not demo_mode() and not require_login():
    st.error("REAL-DATA mode (DEMO_MODE=0) needs REQUIRE_LOGIN=1. Without a login anyone with the link could read and edit police data. App stopped."); st.stop()
db.engine()
if "user" not in st.session_state:
    ui.login(); st.stop()
u = st.session_state["user"]
PAGES = {"Dashboard": ui.dashboard, "Capture & AI": ui.capture_page, "Marks report": ui.marks_page, "Scan & extract": ui.scan, "HS register": ui.hs_list, "HS detail": ui.hs_detail, "Visit entry": ui.visit_entry, "Dare officers": ui.dare_officers,
         "My Dare list": ui.my_dare, "Dare nomination": ui.nominate, "Inspector review": ui.review, "Map": ui.map_page, "Contacts": ui.contacts, "Reports": ui.reports_page, "Ask": ui.ask_page, "One HS format": ui.format_page, "Import HS": ui.import_page, "Settings": ui.settings, "Audit log": ui.audit_page}
MENU_TA = {"Dashboard": "🏠 முகப்பு", "Capture & AI": "📷 படம் / குரல் பதிவு", "Marks report": "🔎 அடையாளக் குறிகள் அறிக்கை", "Scan & extract": "📄 ஆவணம் படிக்க", "HS register": "📒 HS பதிவேடு", "HS detail": "👤 HS விவரம்", "Visit entry": "✅ சந்திப்பு பதிவு",
           "Dare officers": "👮 Dare அலுவலர்கள்", "My Dare list": "📝 என் Dare பட்டியல்", "Dare nomination": "➕ Dare நியமனம்", "Inspector review": "🖊 ஆய்வாளர் சரிபார்ப்பு", "Map": "🗺 வரைபடம்", "Contacts": "📞 தொலைபேசி எண்கள்", "Reports": "📑 அறிக்கைகள்", "Ask": "💬 கேளுங்கள்", "One HS format": "📑 ஒரு HS படிவம்", "Import HS": "📥 HS பட்டியல் ஏற்று", "Settings": "⚙ அமைப்புகள்", "Audit log": "🕘 பதிவு வரலாறு"}
hide = set()
if u["role"] == "staff": hide |= {"Dare officers", "Dare nomination", "Inspector review", "Reports", "Settings", "Audit log", "Ask", "One HS format", "Import HS"}
if u["role"] in ("sp", "dsp"): hide |= {"Visit entry", "My Dare list", "Scan & extract"}
if u["role"] not in ("sp", "sho", "insp"): hide |= {"Settings", "Audit log"}
if not can_edit(u): hide |= {"Dare nomination", "Import HS"}
if u["role"] in ("sp", "dsp"): hide |= {"Import HS"}
if not can_sign(u): hide |= {"Inspector review"}
names = [p for p in PAGES if p not in hide and p != "HS detail" or (p == "HS detail" and st.session_state.get("page") == "HS detail")]
st.session_state.setdefault("page", "My Dare list" if u["role"] == "staff" and u.get("dare") and "My Dare list" in names else "Dashboard")
if st.session_state["page"] not in names: st.session_state["page"] = "Dashboard"
with st.sidebar:
    st.session_state.setdefault("lang", "ta"); st.radio("மொழி / Language", ["ta", "en"], key="lang", format_func=lambda x: "தமிழ்" if x == "ta" else "English", horizontal=True)
    st.markdown(f"### {APP_NAME_TA}\n**{APP_NAME}**"); st.caption(f"{u['rank']} {u['name']} · {ui.scope_lbl(u)}")
    st.session_state["nav"] = st.session_state["page"]        # buttons elsewhere can jump to a page by setting session_state["page"]
    st.radio("Menu", names, key="nav", label_visibility="collapsed", format_func=lambda n: ui.t(MENU_TA.get(n, n), n), on_change=lambda: st.session_state.update(page=st.session_state["nav"]))
    if st.button(ui.t("🚪 வெளியேறு", "🚪 Logout")): ui.log("Logout"); st.session_state.clear(); st.rerun()
    if demo_mode(): st.warning("DEMO – dummy data only" + ("" if require_login() else " · no login"))
PAGES[st.session_state["page"]]()
