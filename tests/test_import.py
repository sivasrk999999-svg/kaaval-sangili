import pandas as pd, io
from kaaval import db, data_io
from tests.test_app import enter


def _file(n=3):
    rows = [[f"X-{i}", f"Test{i}", "", "Al", "F", 30, "A", 2, "Addr", "9", "Driver", "Active", "", 10.78, 79.13] for i in range(n)]
    rows.append(["X-0", "Dup", "", "", "", "", "A", 1, "", "", "", "", "", "", ""])      # duplicate HS no
    rows.append(["X-9", "BadGrade", "", "", "", "", "Z", "q", "", "", "", "weird", "", "", ""])
    b = io.BytesIO(); pd.DataFrame(rows, columns=[c[1] for c in data_io.COLS]).to_excel(b, index=False); return b.getvalue()


def test_parse_validates():
    rows, errs = data_io.parse(data_io.read_file(_file(), "a.xlsx"))
    assert len(rows) == 4 and any("repeated" in e for e in errs) and any("Grade" in e for e in errs) and rows[-1]["grade"] == "C" and rows[-1]["status"] == "Active"
    assert data_io.parse(pd.DataFrame({"x": [1]}))[0] == []


def test_import_survives_daily_reseed_and_pages():
    db.ensure_seed(); rows, _ = data_io.parse(data_io.read_file(_file(), "a.xlsx"))
    db.wipe_demo_hs("te"); new, upd, gone = db.import_hs(rows, "te", True); assert new == 4
    assert db.import_hs(rows, "te")[:2] == (0, 4)
    db.set_setting("seed_day", "1999-01-01"); db.ensure_seed()
    assert db.one("select count(*) n from hs where st='te'")["n"] == 4
    at = enter("sho")
    for pg in ["Ask", "One HS format", "Import HS"]:
        at.sidebar.radio(key="nav").set_value(pg).run(); assert not at.exception, pg
    at.sidebar.radio(key="nav").set_value("Ask").run(); [b for b in at.button if "தாமத" in b.label][0].click().run(); assert not at.exception
    assert data_io.safe_data_path("../app.py") is None
