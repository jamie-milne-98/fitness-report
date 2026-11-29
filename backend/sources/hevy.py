"""Hevy official public API (https://api.hevyapp.com/docs). Needs Hevy Pro; key from hevy.com/settings?developer."""
import json
import os

import httpx

from .. import db
from .common import local_date

BASE = "https://api.hevyapp.com/v1"


def _client() -> httpx.Client:
    key = os.getenv("HEVY_API_KEY")
    if not key:
        raise RuntimeError("HEVY_API_KEY is not set")
    return httpx.Client(base_url=BASE, headers={"api-key": key}, timeout=30)


def _paged(client: httpx.Client, path: str, key: str, page_size: int, **params):
    page = 1
    while True:
        r = client.get(path, params={"page": page, "pageSize": page_size, **params})
        if r.status_code == 404:  # Hevy returns 404 past the last page
            return
        r.raise_for_status()
        body = r.json()
        yield from body.get(key, [])
        if page >= body.get("page_count", page):
            return
        page += 1


def _store_workout(c, w: dict) -> None:
    c.execute("DELETE FROM workout_sets WHERE workout_id = ?", (w["id"],))
    start, end = w["start_time"], w.get("end_time")
    from datetime import datetime

    dur = None
    if end:
        dur = (datetime.fromisoformat(end.replace("Z", "+00:00")) - datetime.fromisoformat(start.replace("Z", "+00:00"))).total_seconds()
    db.upsert(c, "workouts", {
        "id": w["id"], "title": w.get("title"), "start_time": start, "end_time": end,
        "date": local_date(start), "duration_s": dur, "raw": json.dumps(w),
    })
    for ex in w.get("exercises", []):
        for s in ex.get("sets", []):
            c.execute(
                "INSERT INTO workout_sets VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (w["id"], ex.get("index"), ex.get("title"), ex.get("exercise_template_id"),
                 s.get("index"), s.get("type") or "normal", s.get("weight_kg"), s.get("reps"),
                 s.get("rpe"), s.get("distance_meters"), s.get("duration_seconds")),
            )


def sync() -> dict:
    with _client() as client, db.session() as c:
        # Exercise templates carry the muscle groups the body map uses.
        n_templates = 0
        for t in _paged(client, "/exercise_templates", "exercise_templates", 100):
            db.upsert(c, "exercise_templates", {
                "id": t["id"], "title": t.get("title"), "type": t.get("type"),
                "primary_muscle": t.get("primary_muscle_group"),
                "secondary_muscles": json.dumps(t.get("secondary_muscle_groups") or []),
            })
            n_templates += 1

        since = db.kv_get(c, "hevy.since")
        n = 0
        if since:  # incremental: the events feed includes edits and deletions
            for ev in _paged(client, "/workouts/events", "events", 10, since=since):
                if ev.get("type") == "deleted":
                    c.execute("DELETE FROM workouts WHERE id = ?", (ev.get("id"),))
                elif ev.get("workout"):
                    _store_workout(c, ev["workout"])
                n += 1
        else:
            for w in _paged(client, "/workouts", "workouts", 10):
                _store_workout(c, w)
                n += 1
        from datetime import datetime, timezone

        db.kv_set(c, "hevy.since", datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    return {"workouts": n, "templates": n_templates}
