"""Fill the database with ~8 months of realistic synthetic data. Run: python -m backend.demo
Real syncs overwrite nothing here except the tables they own; run `python -m backend.demo --clear` to wipe."""
import json
import math
import random
import sys
from datetime import date, datetime, timedelta, timezone

from . import db

TEMPLATES = [  # id, title, primary, secondary, start kg, reps
    ("bench", "Bench Press (Barbell)", "chest", ["triceps", "shoulders"], 80, 6),
    ("ohp", "Overhead Press (Barbell)", "shoulders", ["triceps"], 50, 6),
    ("row", "Bent Over Row (Barbell)", "upper_back", ["lats", "biceps"], 70, 8),
    ("pullup", "Lat Pulldown (Cable)", "lats", ["biceps"], 60, 10),
    ("curl", "Bicep Curl (Dumbbell)", "biceps", ["forearms"], 14, 10),
    ("pushdown", "Triceps Pushdown", "triceps", [], 25, 12),
    ("lateral", "Lateral Raise (Dumbbell)", "shoulders", [], 10, 12),
    ("squat", "Squat (Barbell)", "quadriceps", ["glutes", "adductors"], 100, 5),
    ("rdl", "Romanian Deadlift (Barbell)", "hamstrings", ["glutes", "lower_back"], 90, 8),
    ("lunge", "Bulgarian Split Squat", "quadriceps", ["glutes"], 20, 10),
    ("calf", "Standing Calf Raise", "calves", [], 60, 12),
    ("legcurl", "Seated Leg Curl", "hamstrings", [], 45, 12),
    ("plank", "Cable Crunch", "abdominals", [], 40, 12),
    ("shrug", "Shrug (Dumbbell)", "traps", [], 30, 12),
]
T = {t[0]: t for t in TEMPLATES}
UPPER_A = ["bench", "row", "ohp", "curl", "pushdown"]
UPPER_B = ["ohp", "pullup", "bench", "lateral", "curl", "shrug"]
LOWER = ["squat", "rdl", "lunge", "calf", "legcurl", "plank"]
PLAN = {0: ("gym", "Upper A", UPPER_A), 1: ("run", "Easy run", 8), 2: ("gym", "Lower", LOWER),
        3: ("run", "Tempo run", 10), 4: ("gym", "Upper B", UPPER_B), 5: ("run", "Long run", 18), 6: ("run", "Recovery run", 6)}


def iso(d: date, hour: int, minute: int = 0) -> str:
    return datetime(d.year, d.month, d.day, hour, minute, tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def seed(days: int = 240) -> None:
    rnd = random.Random(7)
    end = date.today()
    start = end - timedelta(days=days)
    with db.session() as c:
        for t in ("activities", "workouts", "workout_sets", "exercise_templates", "daily_health", "food_entries",
                  "nutrition", "weight", "steps", "soreness", "gear"):
            c.execute(f"DELETE FROM {t}")
        db.kv_set(c, "rpg.state", None)
        for tid, title, prim, sec, *_ in TEMPLATES:
            db.upsert(c, "exercise_templates", {"id": tid, "title": title, "type": "weight_reps",
                                                "primary_muscle": prim, "secondary_muscles": json.dumps(sec)})
        wt, hard_yesterday = 81.5, False
        gear_km = {"g-demo-daily": 210.0, "g-demo-daily2": 0.0, "g-demo-fast": 95.0}  # km before the demo window
        evening_yesterday = late_meal_yesterday = False
        d = start
        while d <= end:
            k = d.isoformat()
            t = (d - start).days / days
            week_in_block = ((d - start).days // 7) % 4  # 3 build weeks, 1 deload
            scale = 0.7 if week_in_block == 3 else 1 + 0.06 * week_in_block
            kind, title, spec = PLAN[d.weekday()]
            skip = rnd.random() < 0.08
            hard_today = False
            # training times: mostly mornings; Upper B and the tempo run are often evenings
            if kind == "gym":
                sh, sm = (18, 30) if (title == "Upper B" and rnd.random() < 0.7) else (7, 0)
            else:
                sh, sm = {"Easy run": (7, 0), "Tempo run": (19, 15), "Long run": (9, 0), "Recovery run": (8, 30)}[title]
            evening = sh >= 18 and not skip
            if kind == "gym" and not skip:
                wid = f"demo-{k}"
                dur = rnd.randint(55, 80) * 60
                db.upsert(c, "workouts", {"id": wid, "title": title, "start_time": iso(d, sh, sm), "end_time": None,
                                          "date": k, "duration_s": dur, "raw": "{}"})
                c.execute("UPDATE workouts SET end_time = ? WHERE id = ?",
                          ((datetime.fromisoformat(iso(d, sh, sm)[:-1]) + timedelta(seconds=dur)).isoformat() + "Z", wid))
                for ei, tid in enumerate(spec):
                    _, name, _, _, base, reps = T[tid]
                    prog = base * (1 + 0.14 * t + 0.01 * math.sin(t * 20)) * (0.9 if week_in_block == 3 else 1)
                    w = round(prog / 2.5) * 2.5
                    c.execute("INSERT INTO workout_sets VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                              (wid, ei, name, tid, 0, "warmup", round(w * 0.6 / 2.5) * 2.5, reps, None, None, None))
                    for si in range(1, 4 if week_in_block != 3 else 3):
                        r = reps + rnd.choice([-1, 0, 0, 1])
                        c.execute("INSERT INTO workout_sets VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                  (wid, ei, name, tid, si, "normal", w, r, rnd.choice([7, 7.5, 8, 8.5, 9]), None, None))
                hard_today = tid == "plank"
            elif kind == "run" and not skip:
                km = round(spec * scale * (0.85 + 0.3 * t) * rnd.uniform(0.9, 1.1), 2)
                base_pace = {"Easy run": 345, "Tempo run": 285, "Long run": 350, "Recovery run": 370}[title]
                pace = base_pace * (1 - 0.06 * t) * rnd.uniform(0.97, 1.03)
                hr = {"Easy run": 142, "Tempo run": 166, "Long run": 148, "Recovery run": 134}[title] - 4 * t + rnd.uniform(-3, 3)
                dur = km * pace
                load = dur / 60 * {"Easy run": 1.1, "Tempo run": 1.9, "Long run": 1.3, "Recovery run": 0.9}[title]
                aid = f"coros:demo-{k}"
                row = {"id": aid, "source": "coros", "start_time": iso(d, sh, sm), "date": k, "sport": "run", "name": title,
                       "duration_s": round(dur), "distance_m": km * 1000, "elevation_m": round(km * rnd.uniform(4, 14)),
                       "avg_hr": round(hr), "max_hr": round(hr + 18), "calories": round(km * 70),
                       "training_load": round(load), "duplicate_of": None, "raw": "{}"}
                db.upsert(c, "activities", row)
                # same run also on Strava, to exercise de-duplication
                shoe = "g-demo-fast" if title == "Tempo run" else ("g-demo-daily" if t < 0.55 else "g-demo-daily2")
                gear_km[shoe] += km
                db.upsert(c, "activities", {**row, "id": f"strava:demo-{k}", "source": "strava", "training_load": None,
                                            "raw": json.dumps({"gear_id": shoe})})
                hard_today = title in ("Tempo run", "Long run")
            if d.weekday() == 5 and rnd.random() < 0.3:
                db.upsert(c, "activities", {"id": f"strava:walk-{k}", "source": "strava", "start_time": iso(d, 10), "date": k,
                                            "sport": "walk", "name": "Hike", "duration_s": 7200, "distance_m": 9000,
                                            "elevation_m": 350, "avg_hr": 112, "max_hr": 140, "calories": 600,
                                            "training_load": None, "duplicate_of": None, "raw": "{}"})
            fitness = 0.6 + 0.4 * t
            late = evening_yesterday or late_meal_yesterday  # late training/eating -> worse next-morning recovery
            db.upsert_daily(c, "daily_health", k, {
                "rhr": round(54 - 5 * t + (2.5 if hard_yesterday else 0) + (1.5 if late else 0) + rnd.uniform(-1.5, 1.5)),
                "hrv": round(56 + 12 * t - (6 if hard_yesterday else 0) - (7 if late else 0) + rnd.uniform(-6, 6)),
                "recovery_pct": round(min(100, 70 + 25 * fitness - (25 if hard_yesterday else 0) + rnd.uniform(-8, 8))),
                "vo2max": round(50 + 3.5 * t, 1),
            })
            cal_target = 2550 if d.weekday() in (2, 5) else 2350
            cal = round(rnd.gauss(cal_target + 40, 220))
            prot = round(rnd.gauss(162, 18))
            fat = round(rnd.gauss(78, 12))
            db.upsert_daily(c, "nutrition", k, {"calories": cal, "protein": prot, "fat": fat,
                                                "carbs": round((cal - prot * 4 - fat * 9) / 4), "fiber": round(rnd.gauss(32, 6)),
                                                "cal_target": cal_target, "protein_target": 165,
                                                "expenditure": round(2600 + 60 * t + rnd.uniform(-30, 30))})
            # timed food log: 4-5 eating occasions; dinner later after evening sessions
            dinner = (21 * 60 + 15) if evening else rnd.choice([18 * 60 + 45, 19 * 60 + 15, 19 * 60 + 45])
            meals = [(rnd.randint(7 * 60 + 20, 8 * 60 + 40), 0.22, 0.25), (rnd.randint(12 * 60 + 20, 13 * 60 + 40), 0.28, 0.3),
                     (rnd.randint(15 * 60 + 30, 16 * 60 + 30), 0.1, 0.07), (dinner, 0.32, 0.33)]
            if rnd.random() < 0.35:
                meals.append((rnd.randint(21 * 60 + 30, 22 * 60 + 30), 0.08, 0.05))
            for minute, kf, pf in meals:
                c.execute("INSERT INTO food_entries(date, minute, name, calories, protein) VALUES (?,?,?,?,?)",
                          (k, minute, None, round(cal * kf), round(prot * pf)))
            late_meal_today = max(m[0] for m in meals) >= 21 * 60
            wt += -0.022 + rnd.uniform(-0.01, 0.01)
            if rnd.random() < 0.85:
                db.upsert_daily(c, "weight", k, {"weight_kg": round(wt + rnd.gauss(0, 0.45), 1)})
            db.upsert_daily(c, "steps", k, {"steps": round(rnd.gauss(9500, 2500))})
            if kind == "gym" and title == "Lower" and not skip and rnd.random() < 0.6:
                nd = (d + timedelta(days=1)).isoformat()
                c.execute("INSERT INTO soreness(date, region, side, level, kind, note) VALUES (?,?,?,?,?,?)",
                          (nd, rnd.choice(["quadriceps", "glutes", "hamstrings"]), "both", rnd.randint(3, 7), "doms", None))
            hard_yesterday = hard_today
            evening_yesterday, late_meal_yesterday = evening, late_meal_today
            d += timedelta(days=1)

        y = (end - timedelta(days=1)).isoformat()
        for row in [(end.isoformat(), "quadriceps", "both", 6, "doms", "Bulgarian split squats"),
                    (end.isoformat(), "knee", "left", 4, "pain", "Outside of knee, after long run, worse downhill"),
                    (y, "calves", "right", 5, "tight", None),
                    ((end - timedelta(days=9)).isoformat(), "knee", "left", 3, "pain", "Mild, stairs"),
                    ((end - timedelta(days=4)).isoformat(), "lower_back", "both", 3, "tight", "After RDLs")]:
            c.execute("INSERT INTO soreness(date, region, side, level, kind, note) VALUES (?,?,?,?,?,?)", row)
        for gid, name, brand, model, retired in [("g-demo-daily", "Daily trainer (old)", "Brooks", "Ghost 15", 1),
                                                 ("g-demo-daily2", "Daily trainer", "Brooks", "Ghost 16", 0),
                                                 ("g-demo-fast", "Tempo shoe", "Nike", "Pegasus Plus", 0)]:
            db.upsert(c, "gear", {"id": gid, "kind": "shoes", "name": name, "brand": brand, "model": model,
                                  "distance_m": round(gear_km[gid] * 1000), "is_primary": int(gid == "g-demo-daily2"),
                                  "retired": retired, "raw": "{}"})
        db.kv_set(c, "macrofactor.goals", {"calories": [2350, 2350, 2550, 2350, 2350, 2550, 2350],
                                           "protein": [165] * 7, "carbs": [], "fat": [], "tdee": 2620, "program": "cut"})
        db.kv_set(c, "demo", True)


if __name__ == "__main__":
    db.init()
    if "--clear" in sys.argv:
        with db.session() as c:
            for t in ("activities", "workouts", "workout_sets", "daily_health", "nutrition", "weight", "steps", "soreness", "gear"):
                c.execute(f"DELETE FROM {t}")
            db.kv_set(c, "rpg.state", None)
            db.kv_set(c, "demo", False)
        print("cleared")
    else:
        seed()
        print("demo data written")
