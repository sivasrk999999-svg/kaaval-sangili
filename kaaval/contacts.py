"""Official contacts. ONLY public emergency numbers are pre-filled; every other number is blank until a person adds it."""
from .config import STATIONS, SDS

PUBLIC = [("Police control room (Dial 100)", "100"), ("Emergency response – ERSS (Dial 112)", "112"), ("Fire & rescue (Dial 101)", "101"), ("Ambulance (Dial 108)", "108"),
          ("Women helpline (Dial 181)", "181"), ("Women in distress – police (Dial 1091)", "1091"), ("Childline (Dial 1098)", "1098"), ("Cyber crime helpline (Dial 1930)", "1930")]
DISTRICT = [("SP, Thanjavur", "police"), ("ADSP, Thanjavur", "police"), ("District Control Room, Thanjavur", "police"), ("District Special Branch / OCIU", "police"), ("Cyber Crime PS, Thanjavur", "police"),
            ("DLSA – District Legal Services Authority", "legal"), ("Public Prosecutor, Thanjavur", "legal"), ("Principal District Court office", "legal"),
            ("Thanjavur Medical College Hospital (TMCH) – Casualty / MRD", "med"), ("Collector office / Control room", "rev")]
STATION = [("police", "Inspector"), ("police", "SHO i/c"), ("police", "Station landline / reception"), ("police", "Writer / GDO"), ("legal", "Judicial Magistrate court (jurisdiction)"),
           ("legal", "APP – Assistant Public Prosecutor"), ("med", "Government hospital – MRD / Casualty"), ("rev", "Tahsildar"), ("rev", "Fire station (local)")]
GROUPS = [("emerg", "🚨 Emergency (public numbers)"), ("police", "👮 Police officers & control rooms"), ("legal", "⚖ Courts & legal"), ("med", "🏥 Medical"), ("rev", "🏛 Revenue & others"), ("media", "📰 Media (official use only)"), ("other", "📒 Other")]


def contact_seed():
    out = []; n = [0]
    def add(g, name, num, scope, pub=0):
        n[0] += 1; out.append(dict(id=f"ct{n[0]}", g=g, name=name, num=num, scope=scope, note="Public emergency number" if pub else "", pub=pub))
    for nm, num in PUBLIC: add("emerg", nm, num, "D", 1)
    for nm, g in DISTRICT: add(g, nm, "", "D")
    for sd in SDS: add("police", f"DSP / SDPO – {sd} S/D", "", "sd:" + sd)
    for k in STATIONS:
        for g, nm in STATION: add(g, nm, "", "st:" + k)
    return out
