from kaaval import db, reports, station as S
from kaaval.core import today, days
from tests.test_app import enter

db.engine()
USER = lambda i: db.one("select * from users where id=:i", i=i)


def test_ui_flags_summary_and_disposal():
    sho = USER("sho"); C = S.ui_mine(sho); P = [c for c in C if c["status"] == "UI"]
    assert P and all(c["st"] == "te" for c in C)
    s = S.ui_summary(C); assert s["pending"] == len(P) and s["red"] > 0 and s["target"] >= 1
    c = next(x for x in P if "no IO" in S.ui_flags(x)); assert not c["io"]
    stale = next(x for x in P if x["last_upd"] is None); assert any("no work-done" in f for f in S.ui_flags(stale))
    S.ui_update(stale["id"], sho, "(test) witness examined", "Witness examination pending", "Examine 2 more", today())
    c2 = db.one("select * from ui_cases where id=:i", i=stale["id"]); assert c2["last_upd"] == today() and not any("no work-done" in f for f in S.ui_flags(c2))
    S.ui_close(stale["id"], sho, S.UI_DISPOSAL[0], "CC 12/26"); assert S.ui_summary(S.ui_mine(sho))["closed"] == s["closed"] + 1
    assert S.ui_summary(S.ui_mine(sho))["pending"] == s["pending"] - 1


def test_ui_scope_staff_and_other_station():
    io = next(c["io"] for c in S.ui_mine(USER("sho")) if c["io"] and c["io"] != "insp")
    assert all(c["io"] == io for c in S.ui_mine(USER(io)))
    assert S.ui_mine(USER("kesho")) == []          # Kumbakonam SHO cannot see Tanjore East cases


def test_cctv_near_and_gaps():
    sho = USER("sho"); C = S.cctv_mine(sho); x = C[0]
    N = S.cctv_near(x["lat"], x["lng"], C, 100); assert N[0]["id"] == x["id"] and N[0]["dist"] == 0
    assert all(N[i]["dist"] <= N[i + 1]["dist"] for i in range(len(N) - 1))
    gaps = S.cctv_gaps("te", C); assert any("Delta Cop" in g["place"] for g in gaps)   # seed leaves Delta Cop point without a camera
    S.cctv_check(x["id"], sho, "Not working", "(test) DVR off"); assert db.one("select status from cctv where id=:i", i=x["id"])["status"] == "Not working"


def test_property_flags_and_move():
    sho = USER("sho"); L = S.prop_mine(sho); p = next(x for x in L if x["stage"].startswith("1") and days(x["seized_on"]) > 30)
    assert "no action after 30 days" in S.prop_flags(p)
    S.prop_move(p["id"], sho, S.STAGES[4], "(test) returned to owner", mode=S.MODES[0], order_ref="CMP 1/26")
    q = db.one("select * from prop where id=:i", i=p["id"]); assert q["disposed_on"] == today() and q["order_ref"] == "CMP 1/26" and S.prop_flags(q) == []


def test_station_reports_all_formats():
    for k in ("ui", "cctv", "prop"):
        R = reports.build(k, USER("sho"), {"st": "te"})
        assert R["sections"] and R["title"]
        assert reports.to_pdf(R)[:4] == b"%PDF" and reports.to_docx(R)[:2] == b"PK" and reports.to_xlsx(R)[:2] == b"PK"


def test_station_pages_render(monkeypatch):
    monkeypatch.setenv("SHOW_EXTRA_MODULES", "1")
    at = enter("sho")
    for pg in ["UI pendency", "CCTV map", "Case property", "Dashboard"]:
        at.sidebar.radio(key="nav").set_value(pg).run(); assert not at.exception, pg
    at = enter("848"); opts = at.sidebar.radio(key="nav").options
    assert "UI pendency" in opts and "CCTV map" in opts and "Case property" not in opts
    at.sidebar.radio(key="nav").set_value("UI pendency").run(); assert not at.exception
