import subprocess, sys, os, textwrap


def test_pilot_station_only_tanjore_east(tmp_path):
    code = textwrap.dedent("""
        from kaaval import db, core
        db.engine()
        assert {h["st"] for h in db.q("select * from hs")} == {"te"}
        assert {u["st"] for u in db.q("select * from users") if u["st"]} == {"te"}
        assert core.my_stations({"role": "sp"}) == ["te"]
        print("ok")""")
    env = dict(os.environ, PILOT_STATION="te", DATABASE_URL=f"sqlite:///{tmp_path}/p.db", DEMO_MODE="1")
    r = subprocess.run([sys.executable, "-c", code], env=env, cwd=os.path.dirname(os.path.dirname(__file__)), capture_output=True, text=True)
    assert "ok" in r.stdout, r.stderr
