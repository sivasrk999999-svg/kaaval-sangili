"""Database layer. Demo = SQLite file (git-ignored). Real = managed Postgres (e.g. Supabase, Mumbai region) via DATABASE_URL secret.
Same SQLAlchemy code runs on both. Passwords are bcrypt hashes. Dummy seed data only."""
import base64, io, json, os
import bcrypt
from sqlalchemy import create_engine, text
from .config import secret, now_ist, demo_mode, STATIONS, SDS, DEFAULT_FREQ, PILOT_STATION
from .geo import GEO, house_pos

_ENGINE = None
SCHEMA = [
    "create table if not exists users(id text primary key, pw_hash text, name text, rank text, role text, st text, sd text, beat integer, dare integer default 0, active integer default 1, label text)",
    """create table if not exists hs(id text primary key, st text, hsno text, name text, ta text, alias text, father text, age integer, grade text, beat integer, address text, phone text,
       status text, occupation text, photo text, dare text, lat double precision, lng double precision, geo_src text, opened_on text, cases text, family text, assoc text, fin text)""",
    """create table if not exists checks(id text primary key, hs text, date text, time text, ts text, by_user text, by_name text, dare integer, present integer, lat double precision, lng double precision,
       loc text, work text, income text, fam text, assoc text, phone text, veh text, bank text, prop text, neigh text, action text, remarks text, notebook integer default 0,
       sign_status text, sign_by text, sign_at text, sign_remarks text, photo text)""",
    """create table if not exists media(id text primary key, check_id text, kind text, at text, hash text, size integer, lat double precision, lng double precision, loc text, dur text,
       data text, tr_text text, tr_en text, tr_roman text, lang text, conf double precision, model text, auto integer default 1)""",
    "create table if not exists media_corr(id integer primary key autoincrement, media_id text, at text, by_user text, body text)",
    "create table if not exists acts(id text primary key, hs text, type text, date text, status text, ref text, due text, note text)",
    "create table if not exists contacts(id text primary key, g text, name text, num text, scope text, note text, pub integer default 0)",
    "create table if not exists audit(id integer primary key autoincrement, t text, ist text, user text, action text)",
    "create table if not exists settings(k text primary key, v text)",
]


def engine():
    global _ENGINE
    if _ENGINE is None:
        url = secret("DATABASE_URL") or "sqlite:///" + os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "kaaval_demo.db")
        if url.startswith("sqlite:///"): os.makedirs(os.path.dirname(url[10:]), exist_ok=True)
        if url.startswith("postgres://"): url = "postgresql+psycopg2://" + url[11:]
        _ENGINE = create_engine(url, pool_pre_ping=True)
        if url.startswith("postgres"):  # autoincrement syntax differs
            global SCHEMA
            SCHEMA = [s.replace("integer primary key autoincrement", "serial primary key") for s in SCHEMA]
        with _ENGINE.begin() as c:
            for s in SCHEMA: c.execute(text(s))
        ensure_seed()
    return _ENGINE


def reset_engine():
    global _ENGINE
    _ENGINE = None


def q(sql, **p):
    with engine().begin() as c:
        r = c.execute(text(sql), p)
        return [dict(x._mapping) for x in r] if r.returns_rows else r.rowcount


def one(sql, **p):
    r = q(sql, **p); return r[0] if r else None


def get_setting(k, default=None):
    r = one("select v from settings where k=:k", k=k); return json.loads(r["v"]) if r else default


def set_setting(k, v):
    q("delete from settings where k=:k", k=k); q("insert into settings(k,v) values(:k,:v)", k=k, v=json.dumps(v))


def audit(user, action):
    n = now_ist(); q("insert into audit(t,ist,user,action) values(:t,:i,:u,:a)", t=n.isoformat(), i=n.strftime("%d.%m.%Y %H:%M:%S IST"), u=user, a=action)


# ---------------------------------------------------------------- seed (DUMMY)
FN = ["Kutti", "Saravanan", "Babu", "Maari", "Selvam", "Raja", "Karthi", "Manikandan", "Vijay", "Suresh", "Ganesh", "Arun", "Dinesh", "Prakash", "Bala", "Senthil", "Muthu", "Ramesh", "Pandi", "Siva", "Kannan", "Velu", "Durai", "Anbu"]
TA = ["குட்டி", "சரவணன்", "பாபு", "மாரி", "செல்வம்", "ராஜா", "கார்த்தி", "மணிகண்டன்", "விஜய்", "சுரேஷ்", "கணேஷ்", "அருண்", "தினேஷ்", "பிரகாஷ்", "பாலா", "செந்தில்", "முத்து", "ரமேஷ்", "பாண்டி", "சிவா", "கண்ணன்", "வேலு", "துரை", "அன்பு"]
AL = ["Kutti", "Sara", "Babloo", "Maari", "Selva", "Bullet", "Kaali", "Mani", "Kuruvi", "Soori", "Ganja Ganesh", "Sappai", "Tiger", "Kokki", "Bala", "Thalai", "Muthu", "Rocket", "Pandi", "Siva", "Kannan", "Velu", "Durai", "Anbu"]
USERS = [  # id, name, rank, role, st, sd, beat, dare
    ("sp", "SP (Demo)", "SP", "sp", None, None, None, 0), ("dsp", "DSP Town (Demo)", "DSP", "dsp", None, "Thanjavur Town", None, 0),
    ("insp", "Inspector (Demo)", "Inspector", "insp", "te", None, None, 1), ("sho", "SHO i/c (Demo)", "SHO", "sho", "te", None, None, 0),
    ("2860", "Writer A", "HC 2860", "writer", "te", None, None, 0), ("1101", "Staff B", "Gr I PC 1101", "staff", "te", None, 1, 1), ("848", "Staff C", "SSI 848", "staff", "te", None, 3, 1),
] + [(f"d{i}", f"Demo-{i}", r, "staff", "te", None, None, 1) for i, r in zip(range(1, 9), ["SI", "SI", "SSI", "HC", "HC", "HC", "GrI PC", "GrI PC"])] + [("kesho", "SHO (Demo)", "SHO", "sho", "ke", None, None, 0)]


def _avatar(i, label):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (120, 120), (60 + (i * 37) % 120, 90 + (i * 53) % 110, 120 + (i * 29) % 100)); d = ImageDraw.Draw(im)
    d.ellipse((40, 18, 80, 58), fill=(235, 220, 205)); d.rounded_rectangle((22, 66, 98, 130), 22, fill=(235, 220, 205)); d.text((6, 4), label[:6], fill=(255, 255, 255))
    b = io.BytesIO(); im.save(b, "JPEG", quality=70); return base64.b64encode(b.getvalue()).decode()


def ensure_seed():
    today = now_ist().strftime("%Y-%m-%d")
    if demo_mode():
        if one("select count(*) n from users")["n"] == 0 or (not get_setting("imported") and (get_setting("seed_day") != today or get_setting("pilot") != PILOT_STATION)): seed(today)
    elif one("select count(*) n from contacts")["n"] == 0:      # real deployment: NO dummy HS/users – only empty contact list + default settings
        from .contacts import contact_seed
        for c in contact_seed(): q("insert into contacts(id,g,name,num,scope,note,pub) values(:id,:g,:name,:num,:scope,:note,:pub)", **c)
        set_setting("freq", DEFAULT_FREQ); set_setting("round", {"label": "Dare officer HS visit", "start": today, "deadline": today, "time": "17:00"})
    auto_import()


def import_hs(rows, st_code, replace=False):
    """Upsert parsed rows (data_io.parse) for ONE station. replace=True first removes that station's HS that are not in the file (and their checks)."""
    import hashlib
    users = {r["id"] for r in q("select id from users where st=:s", s=st_code)}; new = upd = 0; keep = set()
    for r in rows:
        ex = one("select id from hs where st=:s and lower(hsno)=lower(:n)", s=st_code, n=r["hsno"])
        hid = ex["id"] if ex else "h" + hashlib.md5((st_code + r["hsno"]).encode()).hexdigest()[:10]; keep.add(hid)
        dare = r["dare"] if r["dare"] in users else None
        p = dict(i=hid, s=st_code, no=r["hsno"], n=r["name"], t=r["ta"], a=r["alias"], f=r["father"], ag=r["age"], g=r["grade"], b=r["beat"], ad=r["address"], p=r["phone"], stt=r["status"], oc=r["occupation"], d=dare, la=r["lat"], ln=r["lng"])
        if ex:
            q("update hs set name=:n,ta=:t,alias=:a,father=:f,age=:ag,grade=:g,beat=:b,address=:ad,phone=:p,status=:stt,occupation=:oc,dare=coalesce(:d,dare),lat=coalesce(:la,lat),lng=coalesce(:ln,lng) where id=:i", **p); upd += 1
        else:
            q("insert into hs(id,st,hsno,name,ta,alias,father,age,grade,beat,address,phone,status,occupation,dare,lat,lng,geo_src,opened_on,cases,family,assoc,fin) values(:i,:s,:no,:n,:t,:a,:f,:ag,:g,:b,:ad,:p,:stt,:oc,:d,:la,:ln,:gs,:op,'[]','[]','[]','{}')", gs="import" if r["lat"] is not None else None, op=now_ist().strftime("%Y-%m-%d"), **p); new += 1
    gone = 0
    if replace:
        for h in q("select id from hs where st=:s", s=st_code):
            if h["id"] not in keep: q("delete from checks where hs=:i", i=h["id"]); q("delete from hs where id=:i", i=h["id"]); gone += 1
    set_setting("imported", True); return new, upd, gone


def wipe_demo_hs(st_code):
    for t in ("checks", "media", "media_corr", "acts"):
        try: q(f"delete from {t} where hs in (select id from hs where st=:s)", s=st_code)
        except Exception: pass
    q("delete from hs where st=:s", s=st_code)


def auto_import():
    """If the secret HS_DATA_FILE names a file inside the app's data/ folder, load it (again only when the file changes)."""
    from .config import secret
    from . import data_io
    name = secret("HS_DATA_FILE")
    if not name: return
    path = data_io.safe_data_path(name)
    if not path: return
    raw = open(path, "rb").read(); sha = data_io.file_sha(raw)
    if get_setting("hs_file_sha") == sha: return
    rows, errs = data_io.parse(data_io.read_file(raw, path))
    if not rows: return
    stc = PILOT_STATION or "te"
    if not get_setting("imported"): wipe_demo_hs(stc)
    import_hs(rows, stc, replace=True); set_setting("hs_file_sha", sha)


def seed(today):
    from .contacts import contact_seed
    with engine().begin() as c:
        for t in ["users", "hs", "checks", "media", "media_corr", "acts", "contacts", "audit", "settings"]: c.execute(text(f"delete from {t}"))
    pw = bcrypt.hashpw(b"demo123", bcrypt.gensalt(4)).decode()
    for u in USERS:
        if u[4] and u[4] not in STATIONS or u[5] and u[5] not in SDS: continue      # pilot: only this station's users
        q("insert into users(id,pw_hash,name,rank,role,st,sd,beat,dare,active,label) values(:i,:p,:n,:r,:ro,:st,:sd,:b,:d,1,:l)", i=u[0], p=pw, n=u[1], r=u[2], ro=u[3], st=u[4], sd=u[5], b=u[6], d=u[7], l=f"{u[2]} {u[1]}")
    OFF = ["1101", "848"] + [f"d{i}" for i in range(1, 9)]; NODARE = [40, 41, 42]; JAIL = [0, 3, 30]; rr = 0
    from datetime import date, timedelta
    td = date.fromisoformat(today); dago = lambda n: (td - timedelta(days=n)).isoformat(); dahead = lambda n: dago(-n)
    st_of = lambda i: "te" if i < 43 else ["tw", "tw", "mc", "ke", "ke", "kw", "pt", "pt"][i - 43]
    grade_of = lambda i: ("A+" if i < 2 else "A" if i < 7 else "B" if i < 21 else "C") if i < 43 else ["A", "B", "C", "B", "A", "C", "B", "C"][i - 43]
    last = lambda i: [2, 9, 4, 20, 6, 13, 31, 12, 40, 8, 25, 3, 55, 15, 1, 70][i % 16]
    H = []
    for i in range(51):
        k = i % 24; suf = (" " + chr(65 + (i - 24) % 26) + ".") if i >= 24 else ""; st = st_of(i); gr = grade_of(i); dare = ""
        if st not in STATIONS: continue        # pilot: only this station's HS
        if st == "te" and i not in NODARE: dare = "insp" if gr in ("A+", "A") else OFF[rr % len(OFF)]; rr += (0 if gr in ("A+", "A") else 1)
        h = dict(id=f"h{i+1}", st=st, hsno=f"D-{101+i}/{15+i%10}", name=f"(Demo) {FN[k]}{suf}", ta=TA[k] + suf, alias=AL[k] + (f" {i}" if i >= 24 else ""), father=f"(Demo) Father {i+1}", age=24 + (i * 2) % 30,
                 grade=gr, beat=(i % 4) + 1, address=f"No.{10+i}, Demo Street {i+1}, {STATIONS[st][0]} (demo)", phone=f"98400 0{1000+i}"[-12:], status="In jail" if i in JAIL else ("Absconding" if i == 8 else "Active"),
                 occupation=["Driver", "Daily wage", "Unemployed", "Fish stall", "Painter", "Auto driver"][i % 6], photo=_avatar(i, AL[k]), dare=dare, opened_on=dago(400 + i * 30))
        la, ln = house_pos(h, i); h["lat"], h["lng"], h["geo_src"] = la, ln, "demo"
        if st == "te" and i % 11 == 10: h["lat"] = h["lng"] = None; h["geo_src"] = ""   # a few without location
        h["cases"] = json.dumps([[f"Demo PS Cr. D{200+i}/2{i%5+1}", ["BNS 109", "BNS 118(1)", "BNS 309(4)", "NDPS 20(b)", "BNS 351(2)"][i % 5], ["UI", "PT", "PT", "Convicted", "Acquitted"][i % 5], "", ""]])
        h["family"] = json.dumps([["Mother", "(Demo) Mother, 55, same address", "", "Housewife", "No"]] if i < 3 else [])
        h["assoc"] = json.dumps([[f"(Demo) Associate {i+1}, 30", "Co-accused", "Same case (demo)", "", ""]] if i % 2 == 0 else [])
        h["fin"] = json.dumps({"bank": [["(Demo) Mother", "Demo Bank", "XXXX1234 (demo)", "85000", ""]] if i < 2 else [], "property": [["Demo village", "S.No 000/0 (demo)", "House site", "Wife", "Doc 0000/2024", "650000", "Not explained"]] if i == 0 else [], "vehicle": [], "income": [], "it": [], "other": [], "gold": []})
        H.append(h)
        q("""insert into hs(id,st,hsno,name,ta,alias,father,age,grade,beat,address,phone,status,occupation,photo,dare,lat,lng,geo_src,opened_on,cases,family,assoc,fin)
             values(:id,:st,:hsno,:name,:ta,:alias,:father,:age,:grade,:beat,:address,:phone,:status,:occupation,:photo,:dare,:lat,:lng,:geo_src,:opened_on,:cases,:family,:assoc,:fin)""", **h)
    for i, h in enumerate(H):
        d = dago(last(i)); la = (h["lat"] or 10.78) + 0.0001 * (i % 5 - 2); ln = (h["lng"] or 79.14) + 0.0001 * (i % 3 - 1)
        q("insert into checks(id,hs,date,time,ts,by_user,by_name,dare,present,lat,lng,work,remarks,notebook) values(:id,:hs,:d,:t,:ts,:bu,:bn,0,:p,:la,:ln,:w,:r,0)", id=f"c{i}", hs=h["id"], d=d, t=f"10:{10+i%50}", ts=d + "T10:00:00+05:30",
          bu="1101" if i % 2 else "848", bn="Gr I PC 1101" if i % 2 else "SSI 848", p=int(i != 8), la=la, ln=ln, w="(demo) " + h["occupation"], r="Not at home – mother said gone to Chennai" if i == 8 else "Present, warned")
    from .geo import loc_tag
    for i, h in enumerate(H):
        if not h["dare"] or h["status"] == "In jail" or not (i % 9 < 5): continue
        tm = f"{9+i%6:02d}:{(i*7)%60:02d}"; far = i % 7 == 3
        la = (h["lat"] or 10.78) + (0.0042 if far else 0.00012 * (i % 4 - 1)); ln = (h["lng"] or 79.14) + (0.0031 if far else 0.0001 * (i % 3 - 1))
        nb = i % 2 == 0; seen = nb and i % 4 == 0; ret = i % 13 == 5; ss = "returned" if ret else "seen" if seen else None
        q("""insert into checks(id,hs,date,time,ts,by_user,by_name,dare,present,lat,lng,loc,work,fam,assoc,phone,neigh,remarks,notebook,sign_status,sign_by,sign_at,sign_remarks)
             values(:id,:hs,:d,:t,:ts,:bu,:bn,1,1,:la,:ln,:loc,:w,'Mother & wife at home (demo)','No new associates (demo)',:ph,'No complaint (demo)','(demo) House visited, enquired in person',:nb,:ss,'Inspector (Demo)',:sa,:sr)""",
          id=f"dv{i}", hs=h["id"], d=today, t=tm, ts=f"{today}T{tm}:00+05:30", bu=h["dare"], bn=("Inspector K. Manikandan (Demo)" if h["dare"] == "insp" else next(f"{u[2]} {u[1]}" for u in USERS if u[0] == h["dare"])), la=la, ln=ln, loc=json.dumps(loc_tag(la, ln, 8)), w="(demo) " + h["occupation"], ph=h["phone"],
          nb=int(nb or ret), ss=ss, sa=f"{today} 11:40" if ss else None, sr="Bank and property details not enquired – revisit" if ret else "")
    acts = [("a1", "h1", "bond", 40, "Ordered / Executed", "Bond 1 year (demo)", -325, "Executive Magistrate order (demo)"), ("a2", "h2", "goondas", 12, "Sent to SDPO/SP", "Proposal (demo)", -5, "3 cases in 2 years"),
            ("a3", "h9", "nbw", 30, "Pending execution", "D200/21 – JM-II (demo)", 2, "Absconding"), ("a4", "h9", "procl", 5, "Proposed", "BNSS 84 (demo)", -10, "After NBW unexecuted"),
            ("a5", "h6", "bailcan", 18, "Filed in court", "Crl.MP (demo)", -4, "Threatened witness"), ("a6", "h4", "bondviol", 3, "Proposed", "(demo)", -7, "New case during bond"),
            ("a7", "h3", "extern", 20, "Proposed", "(demo)", -15, ""), ("a8", "h5", "meet", 6, "Closed", "Rowdy meeting (demo)", None, "Attended"),
            ("a10", "h16", "ociu", 10, "Proposed", "(demo)", -20, "Inactive 5+ years"), ("a11", "h1", "freeze", 4, "Proposed", "(demo)", -8, "Debit freeze request to bank + EC for property")]
    for a in acts:
        q("insert into acts(id,hs,type,date,status,ref,due,note) values(:i,:h,:t,:d,:s,:r,:du,:n)", i=a[0], h=a[1], t=a[2], d=dago(a[3]), s=a[4], r=a[5], du=dago(a[6]) if a[6] is not None else "", n=a[7])
    for c in contact_seed():
        q("insert into contacts(id,g,name,num,scope,note,pub) values(:id,:g,:name,:num,:scope,:note,:pub)", **c)
    set_setting("freq", DEFAULT_FREQ); set_setting("round", {"label": "Dare officer HS visit", "start": today, "deadline": today, "time": "17:00"}); set_setting("seed_day", today); set_setting("pilot", PILOT_STATION)
    audit("system", "Demo data loaded")
