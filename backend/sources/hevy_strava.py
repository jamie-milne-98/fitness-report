"""Hevy workouts via Strava (no Hevy Pro needed).

With Hevy's free Strava integration switched on, each Hevy workout becomes a Strava "WeightTraining"
activity whose description lists every set ("Bench Press (Barbell)\\nSet 2: 80 kg x 8"). Strava's
activity list doesn't include descriptions, so each new workout is fetched once, parsed, and cached
(locally in the database, in Cloudflare KV for the hosted build). Runs after strava.sync().

Limits: only workouts since the integration was switched on; no RPE; warm-up sets aren't labelled, so a
set lighter than 60% of that exercise's heaviest set, before it, is treated as a warm-up (estimate)."""
import json
import os
import re

import httpx

from .. import db
from ..muscles import classify
from . import strava

SET_WEIGHT = re.compile(r"^Set\s+\w+:\s*([\d.]+)\s*(kg|lbs?)\s*x\s*(\d+)", re.I)
SET_REPS = re.compile(r"^Set\s+\w+:\s*(\d+)\s*reps?", re.I)
SET_TIME = re.compile(r"^Set\s+\w+:\s*(?:(\d+)\s*h(?:r|our)?s?\s*)?(?:(\d+)\s*min\s*)?(?:(\d+)\s*s(?:ec)?\b)?", re.I)
SET_DIST = re.compile(r"^Set\s+\w+:\s*([\d.]+)\s*(km|m|mi)\b", re.I)
ASSISTED = re.compile(r"assist", re.I)
LB = 0.45359237


def parse_description(text: str) -> list[dict]:
    """-> [{"title": str, "sets": [{"weight_kg", "reps", "duration_s", "distance_m"}]}]"""
    exercises, cur = [], None
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.lower().startswith("logged with"):
            continue
        if line.lower().startswith("set "):
            if cur is None:
                continue
            s = {"weight_kg": None, "reps": None, "duration_s": None, "distance_m": None}
            if m := SET_WEIGHT.match(line):
                w = float(m.group(1)) * (LB if m.group(2).lower().startswith("lb") else 1)
                s["weight_kg"], s["reps"] = round(w, 2), int(m.group(3))
            elif m := SET_REPS.match(line):
                s["reps"] = int(m.group(1))
            elif m := SET_DIST.match(line):
                d = float(m.group(1))
                s["distance_m"] = d * {"km": 1000, "m": 1, "mi": 1609.34}[m.group(2).lower()]
            elif (m := SET_TIME.match(line)) and any(m.groups()):
                h, mi, se = (int(x or 0) for x in m.groups())
                s["duration_s"] = h * 3600 + mi * 60 + se
            else:
                continue
            cur["sets"].append(s)
        elif line.startswith('"') and line.endswith('"'):
            continue  # exercise note
        else:
            cur = {"title": line, "sets": []}
            exercises.append(cur)
    return [e for e in exercises if e["sets"]]


def _set_types(sets: list[dict]) -> list[str]:
    weights = [s["weight_kg"] or 0 for s in sets]
    top = max(weights) if weights else 0
    first_top = weights.index(top) if top else 0
    return ["warmup" if top and i < first_top and w < 0.6 * top else "normal" for i, w in enumerate(weights)]


def store(c, activity: dict, exercises: list[dict]) -> None:
    wid = f"strava-hevy:{activity['id']}"
    c.execute("DELETE FROM workout_sets WHERE workout_id = ?", (wid,))
    db.upsert(c, "workouts", {
        "id": wid, "title": activity.get("name"), "start_time": activity["start_date"], "end_time": None,
        "date": activity["start_date_local"][:10], "duration_s": activity.get("elapsed_time") or activity.get("moving_time"),
        "raw": json.dumps({"source": "strava", "strava_id": activity["id"]}),
    })
    for ei, ex in enumerate(exercises):
        tid = "name:" + re.sub(r"[^a-z0-9]+", "-", ex["title"].lower()).strip("-")
        prim, sec = classify(ex["title"])
        db.upsert(c, "exercise_templates", {"id": tid, "title": ex["title"], "type": "parsed",
                                            "primary_muscle": prim, "secondary_muscles": json.dumps(sec)})
        assisted = bool(ASSISTED.search(ex["title"]))  # assistance weight isn't load: keep reps, drop weight
        for si, (s, kind) in enumerate(zip(ex["sets"], _set_types(ex["sets"]))):
            c.execute("INSERT INTO workout_sets VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (wid, ei, ex["title"], tid, si, kind, None if assisted or not s["weight_kg"] else s["weight_kg"],
                       s["reps"], None, s["distance_m"], s["duration_s"]))


def sync(cache: dict | None = None) -> dict:
    """cache: {strava_activity_id: {"activity": {...}, "exercises": [...]}}; updated in place and saved."""
    max_fetch = int(os.getenv("HEVY_STRAVA_MAX_FETCH", 80))  # Strava allows 100 requests / 15 min
    with db.session() as c:
        if cache is None:
            cache = db.kv_get(c, "hevy_strava.cache") or {}
        rows = c.execute("SELECT raw FROM activities WHERE source = 'strava' AND sport = 'strength' ORDER BY start_time DESC").fetchall()
    todo = [json.loads(r["raw"]) for r in rows]
    todo = [a for a in todo if str(a["id"]) not in cache]
    fetched, pending, limited = 0, 0, False
    headers = {"Authorization": f"Bearer {strava._access_token()}"}
    with httpx.Client(base_url=strava.API, headers=headers, timeout=30) as client:
        for a in todo:
            if fetched >= max_fetch or limited:
                pending += 1
                continue
            r = client.get(f"/activities/{a['id']}")
            if r.status_code == 429:
                limited = True
                pending += 1
                continue
            r.raise_for_status()
            d = r.json()
            fetched += 1
            desc = d.get("description") or ""
            keep = {k: d.get(k) for k in ("id", "name", "start_date", "start_date_local", "elapsed_time", "moving_time")}
            cache[str(a["id"])] = {"activity": keep, "exercises": parse_description(desc) if "hevy" in desc.lower() else []}
    n = 0
    with db.session() as c:
        for item in cache.values():
            if item["exercises"]:
                store(c, item["activity"], item["exercises"])
                n += 1
        db.kv_set(c, "hevy_strava.cache", cache)
    out = {"workouts": n, "fetched": fetched}
    if pending:
        out["warning"] = f"{pending} older workouts still to fetch; they'll arrive on the next syncs (Strava rate limit)"
    return out
