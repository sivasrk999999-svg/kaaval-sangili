"""Settings, constants. Secrets come ONLY from Streamlit secrets or environment variables – never from code."""
import os
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))
APP_NAME_TA, APP_NAME = "காவல் சங்கிலி", "Kaaval Sangili"
DISTRICT = "THANJAVUR DISTRICT POLICE"
FOOTER = "Format prepared by DSP Trainee S S Sivaramakrishnan"


def now_ist() -> datetime:
    """Server clock in IST. Entry date/time is always taken from here – users cannot type or edit it."""
    return datetime.now(IST)


def secret(name: str, default: str = "") -> str:
    try:
        import streamlit as st
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return os.environ.get(name, default)


def demo_mode() -> bool:
    return secret("DEMO_MODE", "1") == "1"   # 1 = dummy data re-seeded daily; set 0 for a real deployment


def require_login() -> bool:
    """REQUIRE_LOGIN=1 switches on user id + (bcrypt) password. Default 0 = name/role picker for the DUMMY-DATA demo only.
    With no login anyone with the link can read/edit everything and the audit log cannot prove who did what."""
    return secret("REQUIRE_LOGIN", "0") == "1"


# Sample station list (3 sub-divisions). The real list comes from the District Police Office.
STATIONS = {
    "te": ("Tanjore East", "Thanjavur Town"), "tw": ("Tanjore West", "Thanjavur Town"), "mc": ("Medical College", "Thanjavur Town"),
    "ke": ("Kumbakonam East", "Kumbakonam"), "kw": ("Kumbakonam West", "Kumbakonam"), "pt": ("Pattukkottai Town", "Pattukkottai"),
}
PILOT_STATION = secret("PILOT_STATION", "te")     # this deployment serves ONE station only (default: Tanjore East). Set to "" to show every station.
if PILOT_STATION in STATIONS: STATIONS = {PILOT_STATION: STATIONS[PILOT_STATION]}
SDS = sorted({v[1] for v in STATIONS.values()})
stname = lambda k: STATIONS.get(k, ("?", "?"))[0]
sdof = lambda k: STATIONS.get(k, ("?", "?"))[1]
ROLE_LBL = {"sp": "District (SP/ADSP)", "dsp": "Sub-Division (DSP)", "insp": "Inspector", "sho": "SHO", "writer": "Writer", "staff": "Beat staff"}
GRADES = ["A+", "A", "B", "C"]
DEFAULT_FREQ = {"A+": 7, "A": 7, "B": 15, "C": 30}   # days between checks – NOT confirmed, SP office to fix
ACT_TYPES = {
    "bond": "Bond (BNSS 126/129 – Bind over)", "bondviol": "Bond violation report", "extern": "Externment proposal", "goondas": "Goondas Act proposal",
    "nbw": "NBW", "procl": "Proclamation (BNSS 84)", "bailcan": "Bail cancellation petition", "meet": "Rowdy meeting attendance",
    "drive": "Anti-rowdy drive / storming check", "cdr": "CDR verification", "ociu": "OCIU check (HS closure)",
    "freeze": "Property freezing / attachment (107 BNSS / 68F NDPS)",
}
ACT_STATUS = ["Proposed", "Sent to SDPO/SP", "Filed in court", "Ordered / Executed", "Pending execution", "Rejected", "Closed"]
OPEN_NOT = {"Closed", "Rejected", "Ordered / Executed"}
