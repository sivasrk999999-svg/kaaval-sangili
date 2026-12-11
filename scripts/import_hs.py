"""Load the station HS list (CSV / Excel) into the app database – run on the station PC or against the real DATABASE_URL.
Usage:  python scripts/import_hs.py <file.csv|file.xlsx> [--replace] [--dry-run]
  --replace  remove HS of the same station that are not in the file (e.g. dummy demo HS) with their visits/photos/actions
  --dry-run  only check the file and show what would change
Needs REQUIRE_LOGIN=1 or LOCAL_ONLY=1 (same rule as the app). The file itself must NEVER be committed to git."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kaaval import db, importer

args = [a for a in sys.argv[1:] if not a.startswith("--")]
if not args: sys.exit(__doc__)
ok, note = importer.allowed()
if not ok: sys.exit(note)
path = args[0]; rows = importer.read_rows(open(path, "rb").read(), path); clean, err, warn = importer.validate(rows)
print(f"{len(rows)} rows read, {len(clean)} OK, {len(err)} with errors")
for x in err: print("ERROR  ", x)
for x in warn: print("WARNING", x)
db.engine()
for s, p in importer.preview(clean).items():
    print(f"{s}: {p['in_file']} in file -> {p['new']} new, {p['update']} update, {len(p['not_in_file'])} in app but not in file")
if "--dry-run" in sys.argv or not clean: sys.exit(0)
print(importer.apply(clean, "import-script", replace="--replace" in sys.argv))
