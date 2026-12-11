import base64, io
import streamlit.testing.v1 as T
from PIL import Image
from kaaval import db, reports, profile as prof
from tests.test_app import enter

db.engine()
USER = lambda i: db.one("select * from users where id=:i", i=i)

def _jpg(color=(200, 50, 50)):
    b = io.BytesIO(); Image.new("RGB", (300, 400), color).save(b, "JPEG"); return b.getvalue()

def test_demo_seed_has_photos_and_details():
    assert prof.photo_count("h1") == 3 and {p["kind"] for p in prof.photos("h1")} == {"face", "house", "vehicle"}
    assert prof.get_extra("h1")["mcu_status"] in ("Taken", "Pending")
    a, b, miss = prof.completeness(db.one("select * from hs where id='h1'")); assert a == b and not miss
    a, b, miss = prof.completeness(db.one("select * from hs where id='h5'")); assert "Face photo" in miss

def test_save_extra_strips_aadhaar_and_blank_rows():
    d = prof.save_extra("h7", {"aadhaar4": "1234 5678 9012", "mobiles": "98400 00000", "contacts": [["Brother", "9", ""], ["", None, ""]]}, "test")
    assert d["aadhaar4"] == "9012" and d["contacts"] == [["Brother", "9", ""]] and prof.get_extra("h7")["mobiles"] == "98400 00000"

def test_add_photo_main_and_delete():
    h = db.one("select * from hs where id='h20'"); assert prof.photo_count("h20") == 0
    p1 = prof.add_photo(h, "face", _jpg(), _jpg(), "sho", "SHO test"); assert db.one("select main from hs_photos where id=:p", p=p1)["main"] == 1
    p2 = prof.add_photo(h, "face", _jpg((0, 0, 200)), _jpg((0, 0, 200)), "sho", "SHO test", make_main=True)
    assert db.one("select main from hs_photos where id=:p", p=p1)["main"] == 0 and prof.main_photo(h) == db.one("select data from hs_photos where id=:p", p=p2)["data"]
    prof.delete_photo("h20", p2); assert db.one("select main from hs_photos where id=:p", p=p1)["main"] == 1

def test_hs_sheet_and_gaps_reports_all_formats():
    R = reports.build("hs_sheet", USER("sho"), {}, "h1"); titles = [s["title"] for s in R["sections"]]
    for t in ["A. Register details", "B. Address", "C. Source of income", "D. Associates", "E. Phone contacts", "F. Pending cases", "G. Last visit", "Photos", "H. Officer"]:
        assert any(x.startswith(t) for x in titles), t
    assert R["sections"][0]["photo"] and len(R["sections"][7]["images"]) == 3
    pdf = reports.to_pdf(R); assert pdf[:4] == b"%PDF" and pdf.count(b"/Subtype /Image") >= 3      # main photo = face photo (fpdf stores it once)
    assert reports.to_docx(R)[:2] == b"PK" and reports.to_xlsx(R)[:2] == b"PK"
    G = reports.build("gaps", USER("sho"), {}); assert len(G["sections"][1]["rows"]) == 43 and reports.to_pdf(G)[:4] == b"%PDF"

def test_staff_cannot_print_other_station_sheet():
    other = next(h for h in db.q("select * from hs") if h["st"] != "te")
    try: reports.build("hs_sheet", USER("1101"), {}, other["id"]); assert False
    except PermissionError: pass

def test_hs_detail_tabs_and_field_save_by_staff():
    at = enter("1101"); h = next(x for x in db.q("select * from hs where st='te' and beat=1"))
    at.session_state["hs"] = h["id"]; at.session_state["page"] = "HS detail"; at.run(); assert not at.exception
    assert any(b.label == "Save photo(s)" for b in at.button)
    [t for t in at.text_input if t.key == "pf_landmark"][0].set_value("(test) near water tank")
    [b for b in at.button if b.label == "Save field details"][0].click().run(); assert not at.exception
    assert prof.get_extra(h["id"])["landmark"] == "(test) near water tank"
    assert "HS field details saved" in db.q("select action from audit order by id desc limit 1")[0]["action"]

def test_sp_view_only_no_upload():
    at = enter("sp"); at.session_state["hs"] = "h1"; at.session_state["page"] = "HS detail"; at.run(); assert not at.exception
    assert not any(b.label in ("Save photo(s)", "Save field details") for b in at.button)
