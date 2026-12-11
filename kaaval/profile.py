"""Detailed HS profile (field details) + HS photo gallery.
Stored in two extra tables so existing databases need no migration:
  hs_extra(hs, data)  – JSON dict of the field details below (one row per HS)
  hs_photos(...)      – one row per uploaded photo (stamped JPEG, base64), kind = face / house / vehicle …
DUMMY data only in the demo. For real use photos should move to private object storage (India region) – see README."""
import base64, hashlib, io, json
from . import db
from .config import now_ist

PHOTO_KINDS = {"face": "Face – front", "face_side": "Face – side", "full": "Full body", "house": "House", "vehicle": "Vehicle",
               "mark": "Tattoo / identification mark", "other": "Other"}

# key, label, kind ("text" / "select" / "date"), options
FIELDS = {
    "A. Register (from station HS list / import)": [
        ("hs_type", "HS type", "select", ["", "Rowdy", "Suspect", "KD", "MOB", "DC", "HO"]), ("status_detail", "Present status – details (jail Cr No / staying where)", "text", None),
        ("dare_officer", "Dare officer (as per order)", "text", None), ("dare_officer_phone", "Dare officer cell", "text", None),
        ("district_list", "District list status (LIR / yet to bind over …)", "text", None), ("remarks", "Remarks / beat action", "text", None)],
    "B. Address, location & mobile": [
        ("present_address", "Present residential address", "text", None), ("landmark", "Landmark / street", "text", None),
        ("native", "Native place / other address", "text", None), ("mobiles", "HS mobile No(s). (comma separated)", "text", None),
        ("whatsapp", "WhatsApp / other app ID", "text", None), ("vehicles", "Vehicle(s) used (Reg. No.)", "text", None)],
    "C. Source of income": [
        ("workplace", "Occupation / work place", "text", None), ("employer", "Employer / contact", "text", None),
        ("monthly_income", "Monthly income (approx., Rs.)", "text", None), ("spending", "Property / vehicles / unusual spending", "text", None),
        ("bank_upi", "Bank a/c / UPI (if known)", "text", None)],
    "Identification": [
        ("height", "Height", "text", None), ("build", "Build / complexion", "text", None), ("id_marks", "Identification marks", "text", None),
        ("aadhaar4", "Aadhaar – last 4 digits only", "text", None), ("education", "Education", "text", None)],
    "MCU & bond": [
        ("mcu_status", "MCU status", "select", ["", "Taken", "Pending", "Not applicable"]), ("mcu_date", "MCU date / reference", "text", None),
        ("bond_status", "Bond status", "select", ["", "In force", "Expired", "Violated", "Not executed", "Proposed", "No bond"]),
        ("bond_ref", "Bond – section & MC No. (e.g. 126 BNSS, MC 132/2026)", "text", None),
        ("bond_from", "Bond from (dd.mm.yyyy)", "text", None), ("bond_to", "Bond to (dd.mm.yyyy)", "text", None)],
}
LISTS = {
    "contacts": ("E. Phone contacts (who he talks to frequently)", ["Name / relation", "Mobile", "Remarks"]),
    "court": ("F. Pending cases & court appearance", ["PS & Cr No / CC No", "Court", "Next hearing", "Appearing? / NBW"]),
}
KEY_FIELDS = ["present_address", "mobiles", "workplace", "monthly_income", "mcu_status", "bond_status", "id_marks"]   # used for completeness

def get_extra(hid):
    r = db.one("select data from hs_extra where hs=:h", h=hid)
    try: return json.loads(r["data"]) if r and r["data"] else {}
    except Exception: return {}


def save_extra(hid, data, by):
    d = {k: v for k, v in data.items() if v not in (None, "", [])}
    d.update({k: [list(map(lambda x: "" if x is None else str(x), r)) for r in v if any(str(x or "").strip() for x in r)] for k, v in d.items() if k in LISTS})
    if "aadhaar4" in d: d["aadhaar4"] = "".join(c for c in str(d["aadhaar4"]) if c.isdigit())[-4:]      # never store the full Aadhaar number
    db.q("delete from hs_extra where hs=:h", h=hid)
    db.q("insert into hs_extra(hs,data,updated_at,updated_by) values(:h,:d,:t,:b)", h=hid, d=json.dumps(d, ensure_ascii=False), t=now_ist().strftime("%d.%m.%Y %H:%M IST"), b=by)
    return d


def extra_meta(hid):
    return db.one("select updated_at, updated_by from hs_extra where hs=:h", h=hid)


def photos(hid):
    return db.q("select * from hs_photos where hs=:h order by main desc, at desc", h=hid)


def photo_count(hid):
    return db.one("select count(*) n from hs_photos where hs=:h", h=hid)["n"]


def thumb(data: bytes, side=240) -> str:
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB"); im.thumbnail((side, side))
    b = io.BytesIO(); im.save(b, "JPEG", quality=80); return base64.b64encode(b.getvalue()).decode()


def add_photo(h, kind, raw: bytes, stored: bytes, by_user, by_name, gps=None, note="", at=None, make_main=False):
    """raw = original bytes (hashed), stored = stamped JPEG. The first face photo becomes the HS main photo automatically."""
    at = at or now_ist().strftime("%d.%m.%Y %H:%M:%S IST")
    pid = "p" + hashlib.md5((h["id"] + kind + at + hashlib.sha256(raw).hexdigest()).encode()).hexdigest()[:12]
    first_face = kind == "face" and not db.one("select id from hs_photos where hs=:h and main=1", h=h["id"])
    db.q("insert into hs_photos(id,hs,kind,at,by_user,by_name,hash,lat,lng,data,note,main) values(:i,:h,:k,:a,:u,:n,:s,:la,:ln,:d,:no,0)", i=pid, h=h["id"], k=kind, a=at, u=by_user, n=by_name,
         s=hashlib.sha256(raw).hexdigest(), la=gps[0] if gps else None, ln=gps[1] if gps else None, d=base64.b64encode(stored).decode(), no=note)
    if make_main or first_face: set_main(h["id"], pid)
    return pid


def set_main(hid, pid):
    p = db.one("select data from hs_photos where id=:p and hs=:h", p=pid, h=hid)
    if not p: return False
    db.q("update hs_photos set main=0 where hs=:h", h=hid); db.q("update hs_photos set main=1 where id=:p", p=pid)
    db.q("update hs set photo=:t where id=:h", t=thumb(base64.b64decode(p["data"])), h=hid); return True


def delete_photo(hid, pid):
    was_main = db.one("select main from hs_photos where id=:p and hs=:h", p=pid, h=hid)
    n = db.q("delete from hs_photos where id=:p and hs=:h", p=pid, h=hid)
    if was_main and was_main["main"]:
        nxt = db.one("select id from hs_photos where hs=:h and kind='face' order by at desc limit 1", h=hid)
        if nxt: set_main(hid, nxt["id"])
    return n


def main_photo(h):
    """Best photo for print: the main uploaded photo (full size) else the register thumbnail."""
    p = db.one("select data from hs_photos where hs=:h and main=1", h=h["id"])
    return p["data"] if p else h.get("photo")


def completeness(h, ex=None, n_photos=None):
    """(filled, total, missing labels) – what the SHO checks before review."""
    ex = get_extra(h["id"]) if ex is None else ex; n_photos = photo_count(h["id"]) if n_photos is None else n_photos
    lab = {"present_address": "Present address", "mobiles": "Mobile No", "workplace": "Work place", "monthly_income": "Income", "mcu_status": "MCU status", "bond_status": "Bond status", "id_marks": "Identification marks"}
    checks = [("Face photo", n_photos > 0 and bool(db.one("select id from hs_photos where hs=:h and kind='face'", h=h["id"]))),
              ("House photo", bool(db.one("select id from hs_photos where hs=:h and kind='house'", h=h["id"]))),
              ("House GPS", h.get("lat") is not None)] + [(lab[k], bool(ex.get(k))) for k in KEY_FIELDS] + \
             [("Associates", bool(json.loads(h.get("assoc") or "[]"))), ("Phone contacts", bool(ex.get("contacts"))), ("Court appearance", bool(ex.get("court")))]
    miss = [k for k, ok in checks if not ok]; return len(checks) - len(miss), len(checks), miss


# ---------------------------------------------------------------- DUMMY seed helpers
def _demo_img(kind, i, label):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (480, 360), (210, 220, 230)); d = ImageDraw.Draw(im)
    if kind == "face":
        im = Image.new("RGB", (360, 440), (60 + (i * 37) % 120, 90 + (i * 53) % 110, 120 + (i * 29) % 100)); d = ImageDraw.Draw(im)
        d.ellipse((110, 60, 250, 220), fill=(235, 215, 195)); d.rounded_rectangle((60, 240, 300, 460), 60, fill=(235, 215, 195))
    elif kind == "house":
        d.rectangle((0, 260, 480, 360), fill=(150, 170, 120)); d.rectangle((120, 150, 360, 290), fill=(230, 200, 150)); d.polygon([(100, 155), (240, 60), (380, 155)], fill=(170, 70, 60)); d.rectangle((215, 210, 265, 290), fill=(90, 60, 40))
    else:
        d.rectangle((0, 280, 480, 360), fill=(120, 120, 120)); d.ellipse((90, 210, 190, 310), outline=(20, 20, 20), width=14); d.ellipse((300, 210, 400, 310), outline=(20, 20, 20), width=14)
        d.line((140, 260, 230, 180, 350, 260), fill=(200, 30, 30), width=12); d.rectangle((300, 120, 380, 150), fill=(250, 250, 250)); d.text((306, 128), "TN 49 XX", fill=(0, 0, 0))
    d.text((8, 8), f"DEMO {label}", fill=(255, 255, 255)); b = io.BytesIO(); im.save(b, "JPEG", quality=75); return b.getvalue()


def seed_demo(H, today):
    """Dummy field details for most Tanjore East HS and demo photos for the first three – leaves a few blank so gaps show."""
    from .media import stamp_image
    with db.engine().begin() as c:
        from sqlalchemy import text
        for t in ("hs_extra", "hs_photos"): c.execute(text(f"delete from {t}"))
    for i, h in enumerate(H):
        if h["st"] != "te" or i % 5 == 4: continue
        d = {"present_address": h["address"], "landmark": f"Near demo temple {i % 4 + 1}", "mobiles": h["phone"], "workplace": f"(demo) {h['occupation']}",
             "monthly_income": str(6000 + (i * 750) % 12000), "mcu_status": ["Taken", "Pending"][i % 2], "mcu_date": "" if i % 2 else "MCU (demo) 0{}.11.2026".format(i % 9 + 1),
             "bond_status": ["In force", "Expired", "No bond", "Proposed"][i % 4], "bond_ref": "126 BNSS, MC (demo) {}/2026".format(100 + i) if i % 4 in (0, 1) else "",
             "bond_from": "23.02.2026" if i % 4 == 0 else "", "bond_to": "22.02.2027" if i % 4 == 0 else "", "id_marks": "(demo) mole on left cheek" if i % 3 == 0 else "",
             "contacts": [[f"(Demo) Brother", f"98400 1{2000 + i}", "Daily"]] if i % 3 != 2 else [],
             "court": [[f"Demo PS Cr. D{200 + i}/2{i % 5 + 1} / CC (demo) {10 + i}/2025", "JM-II Thanjavur (demo)", "", "Appearing" if i % 6 else "Absent – NBW issued"]] if i % 5 in (0, 1) else []}
        save_extra(h["id"], d, "system (demo)")
    for i, h in enumerate(H[:3]):
        for kind in ("face", "house", "vehicle"):
            raw = _demo_img(kind, i, h["alias"]); at = f"{today[8:]}.{today[5:7]}.{today[:4]} 10:{10 + i:02d}:00 IST"
            st = stamp_image(raw, [f"HS {h['hsno']} · {h['alias']} · {PHOTO_KINDS[kind]}", at, f"GPS {h['lat'] or 10.78:.5f}, {h['lng'] or 79.14:.5f} (demo)"])
            add_photo(h, kind, raw, st, "848", "SSI 848", gps=(h["lat"], h["lng"]) if h["lat"] else None, note="(demo photo)", at=at)
