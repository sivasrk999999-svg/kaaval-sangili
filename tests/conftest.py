import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "t.db"); os.environ["DEMO_MODE"] = "1"; os.environ["PILOT_STATION"] = ""   # tests cover every station; pilot scoping is tested in test_pilot.py
for k in ("GEMINI_API_KEY", "GOOGLE_MAPS_API_KEY", "REQUIRE_LOGIN"): os.environ.pop(k, None)
