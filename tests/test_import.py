import os
import streamlit.testing.v1 as T
from kaaval import db, importer, profile as prof, reports
from tests.test_app import enter

TPL = os.path.join(os.path.dirname(os.path.dirname(__file__)), "templates", "hs_import_template.csv")
CSV = ("station,hs_no,hs_type,category,name,alias,father,age,beat,address,status,status_detail,bond_status,bond_ref,mcu_status,dare_officer,dare_officer_phone,remarks\n"
       "Tanjore East,T-1/20,Rowdy,C,(Test) Alpha,Al,S/o X,33,Beat 3,Demo St,Present,,In force,\"126 BNSS, MC 1/26\",Taken,HC 0 Test,90000,ok\n"
       "te,T-2/20,suspect,A list,(Test) Beta,,,25,4,Demo St 2,Staying at Trichy,Staying at Trichy,,,Pending,,,\n").encode()

def test_template_matches_columns_and_is_dummy():
    rows = importer.read_rows(open(TPL, "rb").read(), TPL); assert list(rows[0]) == importer.COLUMNS
    assert all("Dummy" in r["name"] for r in rows)
    clean, err, _ = importer.validate(rows); assert not err and len(clean) == 2

def test_validate_errors():
    bad = b"station,hs_no,category,name,status\nxx,1/20,Z,,Present\nte,2/20,C,Ok,Present\nte,2/20,C,Dup,Present\nte,3/20,C,Bad,sleeping\n"
    clean, err, _ = importer.validate(importer.read_rows(bad, "a.csv"))
    assert len(clean) == 1 and len(err) == 3 and any("repeated" in e for e in err) and any("station" in e for e in err)
    assert importer.validate(importer.read_rows(b"hs_no,name\n1,a\n", "a.csv"))[1][0].startswith("Missing column")

def test_xlsx_read():
    import io, openpyxl
    wb = openpyxl.Workbook(); ws = wb.active; ws.append(["Station", "HS No", "Cat", "Name"]); ws.append(["te", "X-1/20", "B", "(Test) Xl"])
    b = io.BytesIO(); wb.save(b); clean, err, _ = importer.validate(importer.read_rows(b.getvalue(), "a.xlsx")); assert not err and clean[0]["category"] == "B"

def test_import_blocked_without_login(monkeypatch):
    monkeypatch.delenv("LOCAL_ONLY", raising=False); assert importer.allowed()[0] is False
    monkeypatch.setenv("LOCAL_ONLY", "1"); assert importer.allowed()[0] is True

def test_apply_update_replace_and_reseed_stop(monkeypatch):
    clean, err, _ = importer.validate(importer.read_rows(CSV, "a.csv")); assert not err
    n_te = db.one("select count(*) n from hs where st='te'")["n"]; pv = importer.preview(clean)["te"]
    assert pv["new"] == 2 and len(pv["not_in_file"]) == n_te
    keep = db.one("select id from hs where st='te' and hsno like 'D-%' limit 1")["id"]
    r = importer.apply(clean, "test", replace=True); assert r == {"new": 2, "updated": 0, "removed": n_te}
    assert db.one("select count(*) n from hs where st='te'")["n"] == 2 and not db.one("select id from hs where id=:i", i=keep)
    assert db.one("select count(*) n from checks where hs=:i", i=keep)["n"] == 0 and db.one("select count(*) n from hs where st!='te'")["n"] > 0
    h = db.one("select * from hs where hsno='T-2/20'"); ex = prof.get_extra(h["id"])
    assert h["status"] == "Staying outside" and h["grade"] == "A" and h["beat"] == 4 and ex["hs_type"] == "Suspect" and ex["mcu_status"] == "Pending"
    a = db.one("select * from hs where hsno='T-1/20'"); prof.save_extra(a["id"], {**prof.get_extra(a["id"]), "id_marks": "mole"}, "t")
    r = importer.apply(clean, "test"); assert r["updated"] == 2 and prof.get_extra(a["id"])["id_marks"] == "mole"        # field details kept
    S = reports.build("hs_sheet", db.one("select * from users where id='sho'"), {}, a["id"]); rows = dict((x[0], x[1]) for x in S["sections"][0]["rows"])
    assert rows["Dare officer"] == "HC 0 Test (90000)" and "(Rowdy)" in rows["HS No. / Category"]
    db.set_setting("seed_day", "2000-01-01"); db.ensure_seed(); assert db.one("select id from hs where hsno='T-1/20'")      # no daily wipe after real import
    db.seed(db.now_ist().strftime("%Y-%m-%d")); assert not db.get_setting("real_data")

def test_import_page(monkeypatch):
    at = enter("sho"); at.sidebar.radio(key="nav").set_value("Import HS list").run(); assert not at.exception and any("OFF" in e.value for e in at.error)
    monkeypatch.setenv("LOCAL_ONLY", "1"); at = enter("sho"); at.sidebar.radio(key="nav").set_value("Import HS list").run(); assert not at.exception and not at.error
    assert not [o for o in enter("1101").sidebar.radio(key="nav").options if "Import" in o or "ஏற்று" in o]
