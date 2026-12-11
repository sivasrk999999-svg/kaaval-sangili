"""Import the station's HS list from an Excel / CSV file. Pure functions (no Streamlit) so they can be tested.
Only columns in COLS are read; everything else in the file is ignored. Rows are validated and nothing is written until the officer confirms."""
import io, hashlib, os, re
import pandas as pd
from .config import GRADES

COLS = [("hsno", "HS No", ["hs no", "hsno", "hs number", "hs எண்", "எண்"]), ("name", "Name", ["name", "பெயர்"]), ("ta", "Name (Tamil)", ["name (tamil)", "tamil name", "name tamil", "தமிழ் பெயர்"]),
        ("alias", "Alias", ["alias", "பட்டப்பெயர்", "alias name"]), ("father", "Father", ["father", "father name", "தந்தை பெயர்", "father's name"]), ("age", "Age", ["age", "வயது"]),
        ("grade", "Grade", ["grade", "வகை", "category"]), ("beat", "Beat", ["beat", "பீட்"]), ("address", "Address", ["address", "முகவரி"]), ("phone", "Phone", ["phone", "mobile", "தொலைபேசி", "phone no"]),
        ("occupation", "Occupation", ["occupation", "தொழில்", "work"]), ("status", "Status", ["status", "நிலை"]), ("dare", "Dare Officer ID", ["dare officer id", "dare officer", "dare", "dare id"]),
        ("lat", "Latitude", ["latitude", "lat"]), ("lng", "Longitude", ["longitude", "lng", "lon", "long"])]
STATUSES = ["Active", "In jail", "Absconding", "Closed"]
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def template_xlsx() -> bytes:
    ex = pd.DataFrame([["D-101/15", "Kutti S.", "குட்டி எஸ்.", "Kutti", "Selvam", 34, "A", 2, "No.12, Gandhi Road, Thanjavur", "9840012345", "Driver", "Active", "", 10.7870, 79.1378]], columns=[c[1] for c in COLS])
    b = io.BytesIO(); ex.to_excel(b, index=False); return b.getvalue()


def read_file(data: bytes, name: str) -> pd.DataFrame:
    if name.lower().endswith((".xlsx", ".xlsm")): return pd.read_excel(io.BytesIO(data), dtype=str).fillna("")
    for enc in ("utf-8-sig", "utf-16", "cp1252"):
        try: return pd.read_csv(io.BytesIO(data), dtype=str, encoding=enc).fillna("")
        except Exception: continue
    raise ValueError("Could not read the file – use .xlsx or .csv")


def parse(df: pd.DataFrame):
    """-> (rows, errors). rows are dicts keyed by COLS keys; errors are readable strings with the file row number."""
    norm = {re.sub(r"\s+", " ", str(c)).strip().lower(): c for c in df.columns}; pick = {}
    for key, label, alts in COLS:
        for a in [label.lower()] + alts:
            if a in norm: pick[key] = norm[a]; break
    errs = [f"Column missing: {label}" for key, label, _ in COLS if key in ("hsno", "name") and key not in pick]
    if errs: return [], errs
    rows, seen = [], set()
    for i, r in df.iterrows():
        n = i + 2; g = lambda k: str(r[pick[k]]).strip() if k in pick else ""
        if not any(str(v).strip() for v in r.values): continue
        row = {k: g(k) for k, _, _ in COLS}
        if not row["hsno"] or not row["name"]: errs.append(f"Row {n}: HS No and Name are required"); continue
        if row["hsno"].lower() in seen: errs.append(f"Row {n}: HS No {row['hsno']} repeated in the file"); continue
        seen.add(row["hsno"].lower())
        gr = row["grade"].upper().replace(" ", "") or "C"
        if gr not in GRADES: errs.append(f"Row {n}: Grade '{row['grade']}' → use one of {', '.join(GRADES)} (set to C)"); gr = "C"
        row["grade"] = gr
        try: row["beat"] = int(float(row["beat"])) if row["beat"] else 1
        except ValueError: errs.append(f"Row {n}: Beat must be a number (set to 1)"); row["beat"] = 1
        try: row["age"] = int(float(row["age"])) if row["age"] else 0
        except ValueError: row["age"] = 0
        st_ = next((s for s in STATUSES if s.lower() == row["status"].lower()), "Active"); row["status"] = st_
        for k in ("lat", "lng"):
            try: row[k] = float(row[k]) if row[k] else None
            except ValueError: errs.append(f"Row {n}: {k} is not a number (ignored)"); row[k] = None
        if (row["lat"] is None) != (row["lng"] is None): row["lat"] = row["lng"] = None
        rows.append(row)
    return rows, errs


def file_sha(data: bytes) -> str: return hashlib.sha256(data).hexdigest()


def safe_data_path(p: str):
    """The configured HS file must live inside this app's data/ folder – nowhere else."""
    full = os.path.realpath(os.path.join(DATA_DIR, p) if not os.path.isabs(p) else p)
    return full if full.startswith(os.path.realpath(DATA_DIR) + os.sep) and os.path.isfile(full) else None
