"""Create / reset a user with a bcrypt-hashed password (real deployment, REQUIRE_LOGIN=1).
Usage:  DATABASE_URL=... python scripts/create_user.py <id> "<Name>" "<Rank>" <role> [station_key] [beat]
roles: sp dsp insp sho writer staff   ·  station_key e.g. te (see kaaval/config.py)   ·  password is asked on the terminal (never on the command line)."""
import getpass, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bcrypt
from kaaval import db
if len(sys.argv) < 5: sys.exit(__doc__)
uid, name, rank, role = sys.argv[1:5]; st = sys.argv[5] if len(sys.argv) > 5 else None; beat = int(sys.argv[6]) if len(sys.argv) > 6 else None
pw = getpass.getpass("Password (min 10 characters): ")
if len(pw) < 10: sys.exit("Too short")
h = bcrypt.hashpw(pw.encode(), bcrypt.gensalt(12)).decode(); db.engine()
db.q("delete from users where id=:i", i=uid); db.q("insert into users(id,pw_hash,name,rank,role,st,sd,beat,dare,active,label) values(:i,:p,:n,:r,:ro,:s,NULL,:b,0,1,:l)", i=uid, p=h, n=name, r=rank, ro=role, s=st, b=beat, l=f"{rank} {name}")
db.audit("admin-script", f"User {uid} ({role}) created/reset"); print("done")
