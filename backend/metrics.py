"""Turns raw synced rows into the dashboard payload. Everything computed here (as opposed to
reported by a source) is marked as an estimate in the UI."""
import json
import math
import os
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from . import analysis, db, rpg

# Hevy muscle groups -> body-map region ids (identical names where possible)
HEVY_TO_REGION = {
    "abdominals": "abdominals", "shoulders": "shoulders", "biceps": "biceps", "triceps": "triceps",
    "forearms": "forearms", "quadriceps": "quadriceps", "hamstrings": "hamstrings", "calves": "calves",
    "glutes": "glutes", "abductors": "abductors", "adductors": "adductors", "lats": "lats",
    "upper_back": "upper_back", "traps": "traps", "lower_back": "lower_back", "chest": "chest", "neck": "neck",
}
MAJOR_GROUPS = ["chest", "shoulders", "lats", "upper_back", "quadriceps", "hamstrings", "glutes", "biceps", "triceps", "calves"]
# Running loads these regions; used to colour the body map for runs too (as "running stress", not sets)
RUN_REGIONS = {"quadriceps": 0.5, "hamstrings": 0.5, "calves": 1.0, "glutes": 0.5}


def _days(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def _ewma(values, tau):
    out, cur, k = [], 0.0, 1 - math.exp(-1 / tau)
    for v in values:
        cur += (v - cur) * k
        out.append(round(cur, 1))
    return out


def _trimp(duration_s, avg_hr, rest_hr, max_hr):
    """Banister TRIMP (male coefficients) from session average HR. Estimate."""
    if not (duration_s and avg_hr) or max_hr <= rest_hr:
        return None
    hrr = max(0.0, min(1.0, (avg_hr - rest_hr) / (max_hr - rest_hr)))
    return duration_s / 60 * hrr * 0.64 * math.exp(1.92 * hrr)


def _e1rm(weight, reps):
    if not weight or not reps or reps > 12:
        return None
    return weight if reps == 1 else weight * (1 + reps / 30)  # Epley


def build(days: int = 180) -> dict:
    end = date.today()
    start = end - timedelta(days=days - 1)
    warm = start - timedelta(days=84)  # extra history so 42-day fitness curve is warmed up
    s_iso, w_iso = start.isoformat(), warm.isoformat()
    max_hr = float(os.getenv("MAX_HR", 190))

    with db.session() as c:
        acts = [dict(r) for r in c.execute("SELECT * FROM activities WHERE date >= ? ORDER BY start_time", (w_iso,))]
        workouts = [dict(r) for r in c.execute("SELECT * FROM workouts WHERE date >= ? ORDER BY start_time", (w_iso,))]
        sets = [dict(r) for r in c.execute(
            """SELECT s.*, w.date, t.primary_muscle, t.secondary_muscles FROM workout_sets s
               JOIN workouts w ON w.id = s.workout_id
               LEFT JOIN exercise_templates t ON t.id = s.template_id
               WHERE w.date >= ?""", (w_iso,))]
        health = {r["date"]: dict(r) for r in c.execute("SELECT * FROM daily_health WHERE date >= ?", (w_iso,))}
        nutrition = {r["date"]: dict(r) for r in c.execute("SELECT * FROM nutrition WHERE date >= ?", (w_iso,))}
        weight = {r["date"]: dict(r) for r in c.execute("SELECT * FROM weight WHERE date >= ?", (w_iso,))}
        steps = {r["date"]: r["steps"] for r in c.execute("SELECT * FROM steps WHERE date >= ?", (w_iso,))}
        food = [dict(r) for r in c.execute("SELECT * FROM food_entries WHERE date >= ? ORDER BY date, minute", (w_iso,))]
        soreness = [dict(r) for r in c.execute(
            "SELECT * FROM soreness WHERE date >= ? ORDER BY date DESC, id DESC", ((end - timedelta(days=90)).isoformat(),))]
        goals = db.kv_get(c, "macrofactor.goals") or {}  # fallback weekday targets (demo data)
        mf_import = db.kv_get(c, "macrofactor.last_import")
        last_sync = db.kv_get(c, "last_sync") or {}
        demo = bool(db.kv_get(c, "demo"))

    rhr_vals = [h["rhr"] for h in health.values() if h.get("rhr")]
    rest_hr = float(os.getenv("REST_HR") or (statistics.median(rhr_vals) if rhr_vals else 55))

    # --- de-duplicate: COROS runs usually also land on Strava; prefer COROS (it has training load) ---
    acts.sort(key=lambda a: (a["source"] != "coros", a["start_time"]))
    kept, seen = [], []
    for a in acts:
        t = datetime.fromisoformat(a["start_time"].replace("Z", "+00:00")).timestamp()
        if any(abs(t - s) < 180 for s in seen):
            continue
        seen.append(t)
        kept.append(a)
    # watch-recorded strength sessions duplicate Hevy; Hevy has the detail
    hevy_starts = [datetime.fromisoformat(w["start_time"].replace("Z", "+00:00")).timestamp() for w in workouts]
    acts = [a for a in kept if not (a["sport"] == "strength" and any(
        abs(datetime.fromisoformat(a["start_time"].replace("Z", "+00:00")).timestamp() - h) < 1800 for h in hevy_starts))]

    # --- per-day aggregation ---
    day = defaultdict(lambda: defaultdict(float))
    runs = []
    for a in acts:
        d = day[a["date"]]
        load = a["training_load"] or _trimp(a["duration_s"], a["avg_hr"], rest_hr, max_hr) or (a["duration_s"] or 0) / 60 * 0.8
        if a["sport"] == "run":
            d["run_load"] += load
            d["run_km"] += (a["distance_m"] or 0) / 1000
            d["run_min"] += (a["duration_s"] or 0) / 60
            pct = (a["avg_hr"] or 0) / max_hr
            bucket = "easy_min" if pct < 0.80 else "moderate_min" if pct < 0.88 else "hard_min"
            if a["avg_hr"]:
                d[bucket] += (a["duration_s"] or 0) / 60
            km = (a["distance_m"] or 0) / 1000
            pace = a["duration_s"] / km if km > 0.5 else None
            ef = ((a["distance_m"] / (a["duration_s"] / 60)) / a["avg_hr"]) if (a["avg_hr"] and a["duration_s"] and km > 0.5) else None
            runs.append({"date": a["date"], "name": a["name"], "km": round(km, 2), "pace_s_km": round(pace) if pace else None,
                         "avg_hr": a["avg_hr"], "ef": round(ef, 3) if ef else None, "load": round(load),
                         "elev": a["elevation_m"], "source": a["source"]})
        else:
            d["other_load"] += load
            d["other_min"] += (a["duration_s"] or 0) / 60

    wo_rpe = defaultdict(list)
    muscle_by_day = defaultdict(lambda: defaultdict(float))
    lift_hist = defaultdict(lambda: defaultdict(lambda: None))
    lift_best_set = {}
    ex_count = Counter()
    for s in sets:
        if s["set_type"] == "warmup":
            continue
        d = day[s["date"]]
        d["gym_sets"] += 1
        d["tonnage"] += (s["weight_kg"] or 0) * (s["reps"] or 0)
        if s["rpe"]:
            wo_rpe[s["workout_id"]].append(s["rpe"])
        if s["primary_muscle"] in HEVY_TO_REGION:
            muscle_by_day[s["date"]][HEVY_TO_REGION[s["primary_muscle"]]] += 1
        for m in json.loads(s["secondary_muscles"] or "[]"):
            if m in HEVY_TO_REGION:
                muscle_by_day[s["date"]][HEVY_TO_REGION[m]] += 0.5
        e = _e1rm(s["weight_kg"], s["reps"])
        if e:
            ex_count[s["exercise_title"]] += 1
            cur = lift_hist[s["exercise_title"]][s["date"]]
            if cur is None or e > cur:
                lift_hist[s["exercise_title"]][s["date"]] = e
                key = (s["exercise_title"], s["date"])
                lift_best_set[key] = (s["weight_kg"], s["reps"])
    for w in workouts:
        d = day[w["date"]]
        rpe = statistics.mean(wo_rpe[w["id"]]) if wo_rpe[w["id"]] else 7.0
        d["gym_load"] += (w["duration_s"] or 3600) / 60 * rpe * 0.25  # session-RPE scaled to TRIMP-ish units. Estimate.
        d["gym_sessions"] += 1
        d["gym_min"] += (w["duration_s"] or 0) / 60

    # --- daily series with fitness/fatigue ---
    all_days = list(_days(warm, end))
    loads = [day[d.isoformat()]["run_load"] + day[d.isoformat()]["gym_load"] + day[d.isoformat()]["other_load"] for d in all_days]
    ctl, atl = _ewma(loads, 42), _ewma(loads, 7)

    # weight trend: EWMA over interpolated daily scale weights (MacroFactor-style smoothing)
    w_trend, cur = {}, None
    for d in all_days:
        v = (weight.get(d.isoformat()) or {}).get("weight_kg")
        if v:
            cur = v if cur is None else cur + 0.1 * (v - cur)
        w_trend[d.isoformat()] = round(cur, 2) if cur else None

    daily = []
    for i, d in enumerate(all_days):
        if d < start:
            continue
        k = d.isoformat()
        x, h, n = day[k], health.get(k, {}), nutrition.get(k, {})
        wd = d.weekday()
        tgt = lambda key: (goals.get(key) or [None] * 7)[wd] if len(goals.get(key) or []) == 7 else None
        daily.append({
            "date": k,
            "run_load": round(x["run_load"]), "gym_load": round(x["gym_load"]), "other_load": round(x["other_load"]),
            "load": round(loads[i]), "ctl": ctl[i], "atl": atl[i], "tsb": round(ctl[i] - atl[i], 1),
            "run_km": round(x["run_km"], 2), "gym_sets": int(x["gym_sets"]), "gym_sessions": int(x["gym_sessions"]),
            "other_min": round(x["other_min"]), "tonnage": round(x["tonnage"]),
            "rhr": h.get("rhr"), "hrv": h.get("hrv"),
            "recovery": h.get("recovery_pct"), "vo2max": h.get("vo2max"),
            "calories": n.get("calories"), "protein": n.get("protein"), "carbs": n.get("carbs"), "fat": n.get("fat"),
            "cal_target": n.get("cal_target") or tgt("calories"), "protein_target": n.get("protein_target") or tgt("protein"),
            "expenditure": n.get("expenditure"),
            "weight": (weight.get(k) or {}).get("weight_kg"), "weight_trend": w_trend[k], "steps": steps.get(k),
        })

    # --- weekly rollup (ISO weeks, Monday start) ---
    weekly = defaultdict(lambda: defaultdict(float))
    for d in all_days:
        if d < start:
            continue
        wk = (d - timedelta(days=d.weekday())).isoformat()
        x = day[d.isoformat()]
        for f in ("run_km", "run_min", "gym_sets", "tonnage", "gym_sessions", "easy_min", "moderate_min", "hard_min"):
            weekly[wk][f] += x[f]
        weekly[wk]["runs"] += sum(1 for r in runs if r["date"] == d.isoformat())
    weekly_list = [{"week": wk, **{k: round(v, 1) for k, v in vals.items()}} for wk, vals in sorted(weekly.items())]

    # --- strength: top lifts e1RM history + PRs ---
    top = [e for e, _ in ex_count.most_common(6)]
    lifts = {e: [{"date": dk, "e1rm": round(v, 1), "set": f"{lift_best_set[(e, dk)][0]:g} kg × {lift_best_set[(e, dk)][1]}"}
                 for dk, v in sorted(lift_hist[e].items()) if dk >= s_iso] for e in top}
    prs = []
    for e in top:
        hist = sorted(lift_hist[e].items())
        if hist:
            best_d, best_v = max(hist, key=lambda kv: kv[1])
            prs.append({"exercise": e, "e1rm": round(best_v, 1), "date": best_d,
                        "set": f"{lift_best_set[(e, best_d)][0]:g} kg × {lift_best_set[(e, best_d)][1]}"})

    # --- muscle volume windows ---
    def muscle_window(n_days):
        out = defaultdict(float)
        for d in _days(end - timedelta(days=n_days - 1), end):
            for m, v in muscle_by_day[d.isoformat()].items():
                out[m] += v
        return {k: round(v, 1) for k, v in out.items()}

    run_km_7 = sum(day[d.isoformat()]["run_km"] for d in _days(end - timedelta(days=6), end))
    muscle_recent = {d.isoformat(): dict(muscle_by_day[d.isoformat()]) for d in _days(end - timedelta(days=13), end)}
    run_recent = {d.isoformat(): round(day[d.isoformat()]["run_km"], 1) for d in _days(end - timedelta(days=13), end)}

    readiness = _readiness(daily, soreness, end)
    insights = _insights(daily, weekly_list, muscle_window(7), soreness, end, run_km_7)
    deep = analysis.analyse({"acts": acts, "workouts": workouts, "max_hr": max_hr, "health": health, "food": food,
                             "end": end, "daily_all": daily, "muscle_by_day": muscle_by_day, "lift_hist": lift_hist,
                             "ex_count": ex_count, "day": day})
    insights += deep.pop("insights")
    rank = {"critical": 0, "warning": 1, "info": 2, "good": 3}
    insights.sort(key=lambda i: rank.get(i["level"], 9))  # stable: keeps rule order within a level
    if mf_import and not demo:
        age = (datetime.now() - datetime.fromisoformat(mf_import["at"])).days
        if age >= 8:
            insights.insert(0, {"level": "info", "title": f"MacroFactor export is {age} days old",
                                "detail": "Export from MacroFactor (More → Data Management → Data Export → Quick Export) "
                                          "and upload it on the Nutrition card."})

    out = {
        "generated": datetime.now().isoformat(timespec="minutes"), "demo": demo,
        "range": {"start": s_iso, "end": end.isoformat(), "days": days},
        "settings": {"max_hr": max_hr, "rest_hr": round(rest_hr)},
        "last_sync": last_sync, "goals": goals, "macrofactor_import": mf_import,
        "daily": daily, "weekly": weekly_list, "runs": sorted(runs, key=lambda r: r["date"], reverse=True)[:400],
        "lifts": lifts, "prs": prs,
        "muscle_sets_7d": muscle_window(7), "muscle_sets_28d": muscle_window(28),
        "muscle_by_day": muscle_recent, "run_km_by_day": run_recent, "run_regions": RUN_REGIONS,
        "run_km_7d": round(run_km_7, 1),
        "soreness": soreness, "readiness": readiness, "insights": insights, "analysis": deep,
    }
    out["gear"] = _gear(end)
    out["rpg"] = rpg.build(out)
    return out


def _gear(end: date) -> list[dict]:
    """Strava shoes with lifetime km (Strava's own total) plus recent wear from activities tagged with them,
    used on the Hangar page to project when each pair reaches its replacement distance."""
    since = (end - timedelta(days=55)).isoformat()
    with db.session() as c:
        gear = [dict(r) for r in c.execute("SELECT id, kind, name, brand, model, distance_m, is_primary, retired FROM gear")]
        usage = {r["g"]: dict(r) for r in c.execute(
            """SELECT json_extract(raw, '$.gear_id') AS g, MIN(date) AS first_used, MAX(date) AS last_used,
                      SUM(CASE WHEN date >= ? THEN distance_m ELSE 0 END) AS m_56d, COUNT(*) AS n
               FROM activities WHERE source = 'strava' AND json_valid(raw) AND json_extract(raw, '$.gear_id') IS NOT NULL
               GROUP BY g""", (since,))}
    out = []
    for g in gear:
        u = usage.get(g["id"], {})
        out.append({"id": g["id"], "kind": g["kind"], "name": g["name"], "brand": g["brand"], "model": g["model"],
                    "km": round((g["distance_m"] or 0) / 1000, 1), "primary": bool(g["is_primary"]), "retired": bool(g["retired"]),
                    "first_used": u.get("first_used"), "last_used": u.get("last_used"),
                    "km_per_week": round((u.get("m_56d") or 0) / 1000 / 8, 1), "activities": u.get("n", 0)})
    return sorted(out, key=lambda x: (x["retired"], x["kind"], -x["km"]))


def _readiness(daily, soreness, end):
    """Transparent composite. Each component 0-100; the score is their mean. Estimate, not a medical signal."""
    comps = []
    last = daily[-28:]

    def baseline(key):
        vals = [d[key] for d in last[:-1] if d.get(key)]
        return (statistics.mean(vals), statistics.pstdev(vals) or 1) if len(vals) >= 5 else (None, None)

    today = next((d for d in reversed(daily) if d.get("hrv") or d.get("rhr")), daily[-1] if daily else {})
    m, sd = baseline("hrv")
    if m and today.get("hrv"):
        z = (today["hrv"] - m) / sd
        comps.append({"name": "HRV vs 4-wk baseline", "score": round(max(0, min(100, 60 + 20 * z))),
                      "detail": f"{today['hrv']:.0f} ms vs {m:.0f} ms"})
    m, sd = baseline("rhr")
    if m and today.get("rhr"):
        z = (today["rhr"] - m) / sd
        comps.append({"name": "Resting HR vs baseline", "score": round(max(0, min(100, 60 - 20 * z))),
                      "detail": f"{today['rhr']:.0f} bpm vs {m:.0f} bpm"})
    if daily:
        tsb = daily[-1]["tsb"]
        comps.append({"name": "Form (fitness − fatigue)", "score": round(max(0, min(100, (tsb + 30) / 45 * 100))),
                      "detail": f"{tsb:+.0f}"})
    recent = [s for s in soreness if s["date"] >= (end - timedelta(days=1)).isoformat()]
    worst = max((s["level"] for s in recent), default=0)
    comps.append({"name": "Soreness (last 48 h)", "score": 100 - worst * 10,
                  "detail": f"worst {worst}/10" if recent else "nothing logged"})
    return {"score": round(statistics.mean(c["score"] for c in comps)) if comps else None, "components": comps}


def _insights(daily, weekly, muscle_7d, soreness, end, run_km_7):
    out = []
    if daily:
        last = daily[-1]
        acwr = last["atl"] / last["ctl"] if last["ctl"] > 5 else None
        if acwr and acwr > 1.5:
            out.append({"level": "warning", "title": "Load spike",
                        "detail": f"Acute:chronic load ratio is {acwr:.2f}. Above ~1.5 is linked to higher injury risk, so consider an easier day."})
        elif acwr and acwr < 0.8:
            out.append({"level": "info", "title": "Load is tapering",
                        "detail": f"Acute:chronic ratio {acwr:.2f}. Good for a taper or deload; if not intended, fitness is starting to drop."})
    full = [w for w in weekly if w["week"] < (end - timedelta(days=end.weekday())).isoformat()]
    if len(full) >= 2 and full[-2]["run_km"] > 5:
        ch = (full[-1]["run_km"] - full[-2]["run_km"]) / full[-2]["run_km"]
        if ch > 0.3:
            out.append({"level": "warning", "title": "Running volume jumped",
                        "detail": f"Last full week was {full[-1]['run_km']:.0f} km, {ch:+.0%} on the week before. ~10–20% is a safer step."})
    last14 = daily[-14:]
    prot = [d["protein"] for d in last14 if d.get("protein")]
    wts = [d["weight_trend"] for d in last14 if d.get("weight_trend")]
    if prot and wts:
        gpk = statistics.mean(prot) / wts[-1]
        lvl, msg = ("good", "on target for strength and endurance work") if gpk >= 1.6 else ("warning", "below the ~1.6 g/kg usually recommended when lifting")
        out.append({"level": lvl, "title": f"Protein {gpk:.1f} g/kg", "detail": f"14-day average {statistics.mean(prot):.0f} g/day, {msg}."})
    if len(wts) >= 14:
        rate = (wts[-1] - wts[0]) / (len(wts) - 1) * 7
        out.append({"level": "info", "title": f"Weight trend {rate:+.2f} kg/week",
                    "detail": f"Smoothed scale weight is {wts[-1]:.1f} kg."})
    recent_sore = [s for s in soreness if s["date"] >= (end - timedelta(days=2)).isoformat() and s["level"] >= 6]
    for s in recent_sore[:3]:
        sets_ = muscle_7d.get(s["region"], 0)
        label = s["region"].replace("_", " ")
        if s["kind"] in ("pain", "injury"):
            out.append({"level": "critical", "title": f"{label.title()} pain {s['level']}/10",
                        "detail": "Logged as pain, not ordinary soreness. Avoid loading it; if it persists or is sharp, see a physio."})
        elif sets_ >= 6:
            out.append({"level": "warning", "title": f"{label.title()} is sore and heavily trained",
                        "detail": f"{s['level']}/10 soreness with {sets_:g} sets in the last 7 days. Consider training something else today."})
    region_counts = Counter(s["region"] for s in soreness if s["kind"] in ("pain", "injury") and s["date"] >= (end - timedelta(days=30)).isoformat())
    for r, n in region_counts.items():
        if n >= 3:
            out.append({"level": "critical", "title": f"Recurring {r.replace('_', ' ')} pain",
                        "detail": f"Logged {n} times in 30 days. A recurring pattern is worth getting assessed."})
    hrv = [d["hrv"] for d in daily[-31:] if d.get("hrv")]
    if len(hrv) > 10 and all(v < statistics.mean(hrv[:-3]) - statistics.pstdev(hrv[:-3]) for v in hrv[-3:]):
        out.append({"level": "warning", "title": "HRV suppressed 3 days running",
                    "detail": "Usually points to accumulated fatigue, illness or stress. Prioritise recovery."})
    return out
