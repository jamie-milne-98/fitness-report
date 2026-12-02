"""Run: python -m pytest tests"""
import json
import os
import sys
from datetime import date

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend import db, metrics  # noqa: E402
from backend.sources import strava  # noqa: E402


def _fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init()


def test_sync_gear_reads_profile_and_retires_missing(tmp_path, monkeypatch):
    _fresh_db(tmp_path, monkeypatch)
    with db.session() as c:
        db.upsert(c, "gear", {"id": "g-old", "kind": "shoes", "name": "Old pair", "brand": None, "model": None,
                              "distance_m": 800000, "is_primary": 0, "retired": 0, "raw": "{}"})

    def handler(req):
        if req.url.path.endswith("/athlete"):
            return httpx.Response(200, json={"shoes": [{"id": "g1", "name": "Daily", "primary": True, "distance": 1000}], "bikes": []})
        return httpx.Response(200, json={"id": "g1", "brand_name": "Brooks", "model_name": "Ghost 16", "distance": 412345.0, "retired": False})

    real = httpx.Client
    monkeypatch.setattr(strava.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    assert strava.sync_gear({"Authorization": "Bearer x"}) == 1
    with db.session() as c:
        rows = {r["id"]: dict(r) for r in c.execute("SELECT * FROM gear")}
    assert rows["g1"]["brand"] == "Brooks" and rows["g1"]["distance_m"] == 412345.0 and rows["g1"]["is_primary"] == 1
    assert rows["g-old"]["retired"] == 1


def test_gear_report_adds_recent_wear(tmp_path, monkeypatch):
    _fresh_db(tmp_path, monkeypatch)
    with db.session() as c:
        db.upsert(c, "gear", {"id": "g1", "kind": "shoes", "name": "Daily", "brand": "Brooks", "model": "Ghost",
                              "distance_m": 500000, "is_primary": 1, "retired": 0, "raw": "{}"})
        for i, (d, m) in enumerate([("2026-09-01", 10000), ("2026-11-20", 16000), ("2026-11-30", 8000)]):
            c.execute("INSERT INTO activities (id, source, start_time, date, sport, distance_m, raw) VALUES (?, 'strava', ?, ?, 'run', ?, ?)",
                      (f"strava:{i}", d + "T08:00:00Z", d, m, json.dumps({"gear_id": "g1"})))
    g = metrics._gear(date(2026, 12, 2))[0]
    assert g["km"] == 500.0 and g["activities"] == 3 and g["first_used"] == "2026-09-01"
    assert g["km_per_week"] == 3.0  # 24 km in the last 8 weeks
