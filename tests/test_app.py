import os, streamlit.testing.v1 as T
from kaaval import db
APP = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.py")
def enter(uid):
    at = T.AppTest.from_file(APP, default_timeout=90).run(); assert not at.exception
    rows = db.q("select * from users where active=1 order by case role when 'sp' then 0 when 'dsp' then 1 when 'insp' then 2 when 'sho' then 3 when 'writer' then 4 else 5 end, id")
    at.selectbox[0].select_index([r["id"] for r in rows].index(uid)); at.button[0].click().run(); assert not at.exception; return at
def test_no_login_picker_and_pages():
    at = enter("sho")
    for pg in ["Dashboard", "Capture & AI", "Marks report", "HS register", "Visit entry", "My Dare list", "Dare officers", "Dare nomination", "Inspector review", "Reports", "Ask", "One HS format", "Import HS list", "Settings", "Audit log"]:
        at.sidebar.radio(key="nav").set_value(pg).run(); assert not at.exception, pg
    assert "unverified" in db.q("select user from audit where action like 'Entered as%' order by id desc limit 1")[0]["user"]
def test_staff_menu_restricted():
    at = enter("1101"); assert "Reports" not in at.sidebar.radio(key="nav").options and "Settings" not in at.sidebar.radio(key="nav").options
def test_real_mode_blocks_without_login(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "0"); monkeypatch.setenv("REQUIRE_LOGIN", "0")
    at = T.AppTest.from_file(APP, default_timeout=60).run(); assert any("REAL-DATA mode" in e.value for e in at.error)
def test_login_mode(monkeypatch):
    monkeypatch.setenv("REQUIRE_LOGIN", "1"); at = T.AppTest.from_file(APP, default_timeout=60).run()
    at.text_input[0].set_value("sho"); at.text_input[1].set_value("wrong"); at.button[0].click().run(); assert at.error and "user" not in at.session_state
    at.text_input[0].set_value("sho"); at.text_input[1].set_value("demo123"); at.button[0].click().run(); assert at.session_state["user"]["id"] == "sho"
def test_visit_save_and_review_and_contact_edit(monkeypatch):
    monkeypatch.setenv("SHOW_EXTRA_MODULES", "1")
    at = enter("d1"); hs = db.one("select * from hs where dare='d1' and status='Active' limit 1")
    at.session_state["visit_hs"] = hs["id"]; at.session_state["page"] = "Visit entry"; at.run(); assert not at.exception
    ta = [t for t in at.text_area if t.key == "v_rem"][0]; ta.set_value("(test) house visited"); [b for b in at.button if b.label == "Save visit"][0].click().run(); assert not at.exception
    c = db.one("select * from checks where hs=:h and remarks='(test) house visited'", h=hs["id"]); assert c and c["by_user"] == "d1" and c["date"] == db.now_ist().strftime("%Y-%m-%d")      # server date/time
    at2 = enter("insp"); at2.session_state["page"] = "Inspector review"; at2.run(); [b for b in at2.button if b.label.startswith("✔ Seen")][0].click().run()
    assert db.one("select sign_status s from checks where id=:i", i=c["id"])["s"] in (None, "seen")
    at3 = enter("sho"); at3.session_state["page"] = "Contacts"; at3.run(); [b for b in at3.button if b.label == "✏"][0].click().run()
    [t for t in at3.text_input if t.label == "Phone number"][0].set_value("04362 000000"); [b for b in at3.button if b.label == "Save"][0].click().run(); assert not at3.exception
    assert db.one("select count(*) n from contacts where num='04362 000000'")["n"] == 1 and "Contact edited" in db.q("select action from audit order by id desc limit 3")[0]["action"] + db.q("select action from audit order by id desc limit 3")[1]["action"]

def test_capture_page_banner_mock_and_no_hs_dead_end():
    at = enter("sho"); at.sidebar.radio(key="nav").set_value("Capture & AI").run(); assert not at.exception
    assert any("MOCK MODE" in w.value for w in at.warning)
    at.sidebar.radio(key="nav").set_value("Visit entry").run(); assert not at.exception and at.selectbox          # HS picker instead of "open an HS first"

def test_hs_check_only_menu(monkeypatch):
    extra = ("Scan & extract", "Map", "Contacts", "UI pendency", "CCTV map", "Case property", "ஆவணம் படிக்க", "வரைபடம்", "தொலைபேசி எண்கள்")
    at = enter("sho"); assert not [o for o in at.sidebar.radio(key="nav").options if any(x in o for x in extra)]
    at.session_state["page"] = "Case property"; at.run(); assert at.session_state["page"] == "Dashboard"      # hidden page cannot be opened
    assert len(enter("1101").sidebar.radio(key="nav").options) <= 7
