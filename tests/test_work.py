import os, glob
from kaaval import db, work as W, reports
from tests.test_app import enter

TPL = os.path.join(os.path.dirname(os.path.dirname(__file__)), "templates", "work")
SHO = lambda: db.one("select * from users where id='sho'")

def test_demo_seed_all_modules():
    W.ensure()
    for m in W.MOD: assert W.rows(m, ["te"]), m
    assert all(r["_demo"] == 1 for r in W.rows("task"))

def test_templates_dummy_and_valid():
    files = sorted(glob.glob(os.path.join(TPL, "*.csv"))); assert len(files) == len(W.MOD) + 1
    for f in files:
        mod = os.path.basename(f)[:-13]; raw = W.read_rows(open(f, "rb").read(), f)
        clean, err, _ = (W.validate_contacts(raw) if mod == "contacts" else W.validate(mod, raw)); assert clean and not err, (mod, err)
        assert all("(demo)" in str(r).lower() or "dummy" in str(r).lower() or "demo" in str(r).lower() for r in raw), mod

def test_dates_and_validation():
    assert W.pdate("09.12.2026") == "2026-12-09" and W.pdate("9/12/26") == "2026-12-09" and W.pdate("2026-12-09 00:00:00") == "2026-12-09" and W.pdate("31.02.2026") is None and W.pdate("") == ""
    raw = W.read_rows(b"station,hs_no,mcu_status,mcu_date,in_district_list\nte,1/20,taken,01.12.2026,yes\nxx,2/20,Pending,,\nte,1/20,Pending,,\nte,3/20,Pending,99.99.2026,\n", "a.csv")
    clean, err, _ = W.validate("mcu", raw)
    assert len(clean) == 1 and clean[0]["mcu_status"] == "Taken" and clean[0]["in_district_list"] == "Y" and clean[0]["mcu_date"] == "2026-12-01" and len(err) == 3
    assert W.validate("mcu", W.read_rows(b"station,name\nte,x\n", "a.csv"))[1][0].startswith("Missing column")
    bad = W.read_rows(b"station,reg_no,register,paper_only,remarks\nte,5,Informer,Y,call 9876543210\n", "a.csv"); assert "paper-only" in W.validate("reg", bad)[1][0]

def test_import_replaces_dummy_and_stops_reseed():
    raw = W.read_rows(b"station,hs_no,name,hs_type,mcu_status,in_district_list\nTanjore East,T-1/20,(Test) A,Rowdy,Pending,N\nte,T-2/20,(Test) B,Rowdy,Taken,Y\n", "a.csv")
    clean, err, _ = W.validate("mcu", raw); r = W.apply("mcu", clean, "test"); assert not err and r["new"] == 2 and r["removed"] == 20
    m = W.mcu_summary(W.rows("mcu", ["te"]), 5); assert len(m["pend_rowdy"]) == 1 and m["gap"] == 4 and len(m["flags"]) == 3
    db.set_setting("work_seed_day", "2000-01-01"); W.ensure(); assert len(W.rows("mcu", ["te"])) == 2 and len(W.rows("task", ["te"])) == 52
    db.seed(db.now_ist().strftime("%Y-%m-%d")); W.ensure(); assert len(W.rows("mcu", ["te"])) == 20      # reset demo wipes settings -> dummy again

def test_rules():
    W.ensure(); assert any("expires" in a for _, _, a in W.bond_alerts(W.rows("bond"))) and any("LIR still pending" in a for _, _, a in W.bond_alerts(W.rows("bond")))
    M = W.dist_match(W.rows("dist"), W.rows("stsheet")); fl = [x[1] for x in M]
    assert any(f.startswith("Missing") for f in fl) and any(f.startswith("Station DONE") for f in fl) and any(x[0] == "blue" for x in M)
    t = W.task_summary(W.rows("task")); assert t["done"] + t["pending"] == 52 and t["overdue"]
    txt = W.follow_up_text(["te"], "11 AM"); assert "Morning check" in txt and "Tasks:" in txt and "SHO i/c, Tanjore East PS" in txt
    a = W.paper_aging(W.rows("paper")); assert sum(r[-1] for r in a["by_type"]) == len(a["pending"])
    r = W.rows("task")[1]; W.set_field(r["_id"], {"status": "Done"}, "t"); assert next(x for x in W.rows("task") if x["_id"] == r["_id"])["done_on"] == W._today()

def test_contacts_import_media_group():
    clean, err, _ = W.validate_contacts(W.read_rows(open(os.path.join(TPL, "contacts_template.csv"), "rb").read(), "c.csv"))
    W.apply_contacts(clean, "t"); assert db.one("select count(*) n from contacts where g='media'")["n"] == 1

def test_reports_all_sections():
    W.ensure()
    for sec in W.SECTIONS:
        if sec in ("Contacts import", "Dare visits"): continue
        R = W.report(sec, SHO(), ["te"]); assert reports.to_pdf(R)[:4] == b"%PDF" and reports.to_xlsx(R) and reports.to_docx(R)

def test_pages(monkeypatch):
    at = enter("sho"); at.sidebar.radio[0].set_value("Task board").run(); assert not at.exception
    at.sidebar.radio[0].set_value("Station work").run(); assert not at.exception
    for sec in W.SECTIONS:
        at.selectbox(key="wk_sec").set_value(sec).run(); assert not at.exception, sec
    at.selectbox(key="wk_sec").set_value("MCU tracker").run()
    assert any("OFF" in e.value for e in at.error)                  # import blocked without login / LOCAL_ONLY
    at1 = enter("1101"); assert "Station work" not in at1.sidebar.radio[0].options and "Task board" in at1.sidebar.radio[0].options
    at2 = enter("sp"); at2.sidebar.radio[0].set_value("Station work").run(); assert not at2.exception
