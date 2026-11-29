"""Deeper analysis on top of metrics.build(): weekly scorecard, daily rhythm (training / sleep / meal
timing), what moves recovery, training balance, running quality and fuelling. Every function copes
with missing data: a section with nothing to show returns None/empty and the UI explains what's needed.

All "effects" are associations in your own history, not proof of cause."""
import statistics
from collections import defaultdict
from datetime import date, datetime, timedelta

from .sources.common import TZ

UPPER_PUSH = ("chest", "shoulders", "triceps")
UPPER_PULL = ("lats", "upper_back", "biceps")
LEGS = ("quadriceps", "hamstrings", "glutes", "calves", "adductors", "abductors")
UPPER = ("chest", "shoulders", "triceps", "lats", "upper_back", "biceps", "forearms", "traps")
SET_BAND = (10, 20)  # common evidence-based weekly hard-set range per muscle for hypertrophy


def _d(iso: str) -> date:
    return date.fromisoformat(iso)


def _local(iso_utc: str) -> datetime:
    return datetime.fromisoformat(iso_utc.replace("Z", "+00:00")).astimezone(TZ)


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return statistics.mean(xs) if xs else None


def _r(v, n=1):
    return None if v is None else round(v, n)


def _clock_min(dt_iso: str | None) -> int | None:
    """'YYYY-MM-DDTHH:MM' local -> minutes after midnight."""
    if not dt_iso:
        return None
    t = datetime.fromisoformat(dt_iso)
    return t.hour * 60 + t.minute


# ---------------------------------------------------------------- sessions
def sessions(acts, workouts, max_hr):
    out = []
    for a in acts:
        lt = _local(a["start_time"])
        kind = "run" if a["sport"] == "run" else "other"
        pct = (a["avg_hr"] or 0) / max_hr
        out.append({"date": a["date"], "kind": kind, "hour": lt.hour + lt.minute / 60, "wd": lt.weekday(),
                    "km": (a["distance_m"] or 0) / 1000 if kind == "run" else 0,
                    "intensity": None if not a["avg_hr"] else "easy" if pct < 0.80 else "moderate" if pct < 0.88 else "hard",
                    "min": (a["duration_s"] or 0) / 60, "name": a.get("name")})
    for w in workouts:
        lt = _local(w["start_time"])
        out.append({"date": w["date"], "kind": "gym", "hour": lt.hour + lt.minute / 60, "wd": lt.weekday(),
                    "km": 0, "intensity": None, "min": (w["duration_s"] or 0) / 60, "name": w.get("title")})
    runs = [s for s in out if s["kind"] == "run"]
    if runs:  # "long" = at least 1.5x your median run and 12 km+
        med = statistics.median(s["km"] for s in runs)
        for s in runs:
            s["long"] = s["km"] >= max(12, 1.5 * med)
    return sorted(out, key=lambda s: (s["date"], s["hour"]))


# ---------------------------------------------------------------- weekly scorecard
def week_card(daily_all, sess, end):
    by = {d["date"]: d for d in daily_all}
    monday = end - timedelta(days=end.weekday())

    def window(a: date, b: date):
        days = [(a + timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]
        rows = [by[k] for k in days if k in by]
        ss = [s for s in sess if days[0] <= s["date"] <= days[-1]]
        active = {s["date"] for s in ss}
        return {
            "runs": sum(1 for s in ss if s["kind"] == "run"),
            "run_km": sum(s["km"] for s in ss),
            "gym": sum(1 for s in ss if s["kind"] == "gym"),
            "sets": sum(r["gym_sets"] for r in rows),
            "rest_days": len([k for k in days if k not in active]),
            "sleep_h": _mean([r["sleep_h"] for r in rows]),
            "hrv": _mean([r["hrv"] for r in rows]),
            "rhr": _mean([r["rhr"] for r in rows]),
            "calories": _mean([r["calories"] for r in rows]),
            "protein": _mean([r["protein"] for r in rows]),
            "steps": _mean([r["steps"] for r in rows]),
        }

    this = window(monday, end)
    last = window(monday - timedelta(days=7), monday - timedelta(days=1))
    prev4 = [window(monday - timedelta(days=7 * k), monday - timedelta(days=7 * k - 6)) for k in range(1, 5)]
    avg4 = {k: _mean([w[k] for w in prev4]) for k in this}
    spec = [  # key, label, unit, decimals, higher_is_better (None = neutral), is_total
        ("runs", "Runs", "", 0, None, True), ("run_km", "Running distance", "km", 1, None, True),
        ("gym", "Gym sessions", "", 0, None, True), ("sets", "Working sets", "", 0, None, True),
        ("rest_days", "Rest days", "", 0, None, True), ("sleep_h", "Sleep / night", "h", 1, True, False),
        ("hrv", "HRV", "ms", 0, True, False), ("rhr", "Resting HR", "bpm", 0, False, False),
        ("calories", "Calories / day", "kcal", 0, None, False), ("protein", "Protein / day", "g", 0, True, False),
        ("steps", "Steps / day", "", 0, True, False),
    ]
    rows = [{"key": k, "label": l, "unit": u, "dp": dp, "better": hb, "total": tot,
             "this": _r(this[k], dp), "last": _r(last[k], dp), "avg4": _r(avg4[k], dp)} for k, l, u, dp, hb, tot in spec]
    return {"days_in": (end - monday).days + 1, "rows": rows}


# ---------------------------------------------------------------- rhythm
def rhythm(sess, health, food, end):
    cutoff = (end - timedelta(weeks=12)).isoformat()
    heat = defaultdict(lambda: defaultdict(int))
    for s in sess:
        if s["date"] >= cutoff and s["kind"] in ("run", "gym"):
            heat[s["kind"]][(s["wd"], int(s["hour"]))] += 1
    heat_out = {k: [{"wd": wd, "h": h, "n": n} for (wd, h), n in v.items()] for k, v in heat.items()}
    typical = {}
    for kind in ("run", "gym"):
        hrs = [s["hour"] for s in sess if s["kind"] == kind and s["date"] >= cutoff]
        if len(hrs) >= 4:
            typical[kind] = {"median": round(statistics.median(hrs), 2), "sd": round(statistics.pstdev(hrs), 2),
                             "evening_share": round(sum(h >= 19 for h in hrs) / len(hrs), 2), "n": len(hrs)}

    # sleep windows are stored on the wake-up date (COROS convention)
    nights = []
    for k in sorted(health):
        h = health[k]
        if k < (end - timedelta(days=90)).isoformat() or not (h.get("sleep_start") and h.get("sleep_end")):
            continue
        bed, wake = datetime.fromisoformat(h["sleep_start"]), datetime.fromisoformat(h["sleep_end"])
        bed_rel = (bed - datetime.combine(_d(k) - timedelta(days=1), datetime.min.time())).total_seconds() / 3600
        wake_rel = (wake - datetime.combine(_d(k) - timedelta(days=1), datetime.min.time())).total_seconds() / 3600
        nights.append({"wake_date": k, "night_of": (_d(k) - timedelta(days=1)).isoformat(),
                       "bed": round(bed_rel, 2), "wake": round(wake_rel, 2),  # hours after midnight of the evening before
                       "weekend": (_d(k) - timedelta(days=1)).weekday() in (4, 5)})  # Fri/Sat nights
    sleep_stats = None
    if len(nights) >= 7:
        recent = nights[-28:]
        wk = [n["bed"] for n in recent if not n["weekend"]]
        we = [n["bed"] for n in recent if n["weekend"]]
        sleep_stats = {"bed_avg": round(_mean([n["bed"] for n in recent]), 2),
                       "bed_sd_min": round(statistics.pstdev([n["bed"] for n in recent]) * 60),
                       "wake_avg": round(_mean([n["wake"] for n in recent]), 2),
                       "wake_sd_min": round(statistics.pstdev([n["wake"] for n in recent]) * 60),
                       "weekend_shift_min": round((_mean(we) - _mean(wk)) * 60) if wk and we else None,
                       "n": len(recent)}

    meals_by_day = defaultdict(list)
    for e in food:
        if e.get("minute") is not None:
            meals_by_day[e["date"]].append(e)
    bed_by_night = {n["night_of"]: n["bed"] for n in nights}
    meal_days = []
    for k in sorted(meals_by_day):
        if k < (end - timedelta(days=90)).isoformat():
            continue
        es = sorted(meals_by_day[k], key=lambda e: e["minute"])
        # group entries within 45 min into one "meal"
        meals, cur = [], None
        for e in es:
            if cur and e["minute"] - cur["end"] <= 45:
                cur["end"] = e["minute"]; cur["protein"] += e.get("protein") or 0; cur["kcal"] += e.get("calories") or 0
            else:
                cur = {"start": e["minute"], "end": e["minute"], "protein": e.get("protein") or 0, "kcal": e.get("calories") or 0}
                meals.append(cur)
        last_min = es[-1]["minute"]
        kcal_total = sum(e.get("calories") or 0 for e in es)
        late_kcal = sum(e.get("calories") or 0 for e in es if e["minute"] >= 20 * 60)
        meal_days.append({"date": k, "first": round(es[0]["minute"] / 60, 2), "last": round(last_min / 60, 2),
                          "meals": len(meals), "protein_meals": sum(m["protein"] >= 25 for m in meals),
                          "late_share": round(late_kcal / kcal_total, 2) if kcal_total else None,
                          "gap_to_bed_h": round(bed_by_night[k] - last_min / 60, 2) if k in bed_by_night else None})
    meal_stats = None
    if len(meal_days) >= 5:
        recent = meal_days[-28:]
        meal_stats = {"first_avg": round(_mean([m["first"] for m in recent]), 2),
                      "last_avg": round(_mean([m["last"] for m in recent]), 2),
                      "window_avg": round(_mean([m["last"] - m["first"] for m in recent]), 1),
                      "meals_avg": round(_mean([m["meals"] for m in recent]), 1),
                      "protein_meals_avg": round(_mean([m["protein_meals"] for m in recent]), 1),
                      "gap_to_bed_avg": _r(_mean([m["gap_to_bed_h"] for m in recent]), 1),
                      "late_share_avg": _r(_mean([m["late_share"] for m in recent]), 2), "n": len(recent)}
    return {"heat": heat_out, "typical": typical, "nights": nights[-60:], "sleep": sleep_stats,
            "meal_days": meal_days[-60:], "meals": meal_stats}


# ---------------------------------------------------------------- what moves recovery
def effects(daily_all, sess, rhythm_out):
    by = {d["date"]: d for d in daily_all}
    evening = {s["date"] for s in sess if s["hour"] >= 19 and s["kind"] in ("run", "gym")}
    trained = {s["date"] for s in sess if s["kind"] in ("run", "gym")}
    last_meal = {m["date"]: m["last"] for m in rhythm_out["meal_days"]}
    bed = {n["night_of"]: n["bed"] for n in rhythm_out["nights"]}

    def nxt(k):
        return (_d(k) + timedelta(days=1)).isoformat()

    factors = [  # name, fn(day) -> value | None, binary?, unit
        ("Training load", lambda k: by[k]["load"], False, ""),
        ("Training after 7pm", lambda k: (k in evening) if k in trained else None, True, ""),
        ("Calories", lambda k: by[k]["calories"], False, "kcal"),
        ("Protein", lambda k: by[k]["protein"], False, "g"),
        ("Carbs", lambda k: by[k]["carbs"], False, "g"),
        ("Last meal", lambda k: last_meal.get(k), False, "h"),
        ("Bedtime", lambda k: bed.get(k), False, "h"),
        ("Steps", lambda k: by[k]["steps"], False, ""),
    ]
    outcomes = [  # name, fn(day) -> next-morning value, higher_is_better, unit
        ("next-morning HRV", lambda k: (by.get(nxt(k)) or {}).get("hrv"), True, "ms"),
        ("that night's sleep", lambda k: (by.get(nxt(k)) or {}).get("sleep_h"), True, "h"),
        ("next-morning resting HR", lambda k: (by.get(nxt(k)) or {}).get("rhr"), False, "bpm"),
    ]
    out = []
    keys = [d["date"] for d in daily_all][-120:]
    for fname, ff, binary, funit in factors:
        for oname, of, hib, ounit in outcomes:
            pairs = [(ff(k), of(k)) for k in keys]
            pairs = [(f, o) for f, o in pairs if f is not None and o is not None]
            if binary:
                hi = [o for f, o in pairs if f]
                lo = [o for f, o in pairs if not f]
                hi_label, lo_label = "after 7pm", "earlier"
            else:
                if len(pairs) < 14:
                    continue
                med = statistics.median(f for f, _ in pairs)
                hi = [o for f, o in pairs if f > med]
                lo = [o for f, o in pairs if f <= med]
                hi_label, lo_label = ("later", "earlier") if fname in ("Last meal", "Bedtime") else ("higher", "lower")
            if len(hi) < 5 or len(lo) < 5:
                continue
            diff = statistics.mean(hi) - statistics.mean(lo)
            base = statistics.mean(lo + hi)
            pooled = statistics.pstdev(lo + hi) or 1
            benefit = diff if hib else -diff  # >0 means the "high/yes" condition goes with better recovery
            out.append({"factor": fname, "outcome": oname, "binary": binary, "hi_label": hi_label, "lo_label": lo_label,
                        "diff": round(diff, 2), "pct": round(diff / base * 100, 1) if base else None,
                        "benefit": round(benefit / pooled, 2), "unit": ounit, "n_hi": len(hi), "n_lo": len(lo),
                        "strength": "clear" if abs(diff / pooled) >= 0.5 else "moderate" if abs(diff / pooled) >= 0.25 else "weak"})
    out.sort(key=lambda e: -abs(e["benefit"]))
    return out


# ---------------------------------------------------------------- training balance
def balance(muscle_by_day, lift_hist, ex_count, end):
    w4 = defaultdict(float)
    for i in range(28):
        for m, v in (muscle_by_day.get((end - timedelta(days=i)).isoformat()) or {}).items():
            w4[m] += v
    weekly = {m: round(v / 4, 1) for m, v in w4.items()}
    grp = lambda names: sum(weekly.get(m, 0) for m in names)
    ratios = {
        "pull_push": round(grp(UPPER_PULL) / grp(UPPER_PUSH), 2) if grp(UPPER_PUSH) else None,
        "ham_quad": round(weekly.get("hamstrings", 0) / weekly["quadriceps"], 2) if weekly.get("quadriceps") else None,
        "lower_upper": round(grp(LEGS) / grp(UPPER), 2) if grp(UPPER) else None,
    }
    lifts = []
    cutoff8 = (end - timedelta(weeks=8)).isoformat()
    cutoff12 = (end - timedelta(weeks=12)).isoformat()
    for ex, _ in ex_count.most_common(25):
        hist = sorted((k, v) for k, v in lift_hist[ex].items() if v)
        recent = [(k, v) for k, v in hist if k >= cutoff8]
        if len(recent) < 3:
            continue
        best_d, best_v, running = None, 0, 0
        for k, v in hist:
            if v > running + 1e-9:
                running, best_d, best_v = v, k, v
        pts = [((_d(k) - end).days, v) for k, v in hist if k >= cutoff12]
        slope = None
        if len(pts) >= 3:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            mx, my = statistics.mean(xs), statistics.mean(ys)
            var = sum((x - mx) ** 2 for x in xs)
            if var:
                slope = sum((x - mx) * (y - my) for x, y in pts) / var * 30 / my * 100  # % per month
        weeks_since = (end - _d(best_d)).days / 7
        status = ("regressing" if slope is not None and slope < -2 else
                  "progressing" if weeks_since < 3 or (slope or 0) > 1 else
                  "stalled" if weeks_since >= 4 else "holding")
        lifts.append({"exercise": ex, "sessions_8w": len(recent), "best": round(best_v, 1), "best_date": best_d,
                      "weeks_since_best": round(weeks_since, 1), "trend_pct_month": _r(slope, 1), "status": status,
                      "last": round(hist[-1][1], 1)})
    return {"weekly_sets": weekly, "band": SET_BAND, "ratios": ratios, "lifts": lifts}


# ---------------------------------------------------------------- running quality
def running(day, sess, muscle_by_day, daily_all, end):
    last28 = [(end - timedelta(days=i)).isoformat() for i in range(28)]
    mins = {b: sum(day[k][b + "_min"] for k in last28) for b in ("easy", "moderate", "hard")}
    tot = sum(mins.values())
    easy_share = round(mins["easy"] / tot, 2) if tot else None

    monday = end - timedelta(days=end.weekday())
    long_share = []
    for k in range(1, 5):
        a, b = monday - timedelta(days=7 * k), monday - timedelta(days=7 * k - 6)
        rs = [s for s in sess if s["kind"] == "run" and a.isoformat() <= s["date"] <= b.isoformat()]
        wk = sum(s["km"] for s in rs)
        if wk > 0:
            long_share.append({"week": a.isoformat(), "longest": round(max(s["km"] for s in rs), 1),
                               "week_km": round(wk, 1), "share": round(max(s["km"] for s in rs) / wk, 2)})
    long_share.reverse()

    loads7 = [d["load"] for d in daily_all[-7:]]
    monotony = round(statistics.mean(loads7) / statistics.pstdev(loads7), 2) if len(loads7) == 7 and statistics.pstdev(loads7) else None
    strain = round(sum(loads7) * monotony) if monotony else None

    leg_days = {k for k, m in muscle_by_day.items() if m.get("quadriceps", 0) + m.get("hamstrings", 0) + m.get("glutes", 0) >= 6}
    cutoff = (end - timedelta(weeks=8)).isoformat()
    clashes = []
    for s in sess:
        if s["kind"] != "run" or s["date"] < cutoff:
            continue
        quality = s.get("long") or s["intensity"] in ("moderate", "hard")
        prev = (_d(s["date"]) - timedelta(days=1)).isoformat()
        if quality and (prev in leg_days or s["date"] in leg_days):
            clashes.append({"date": s["date"], "run": s.get("name") or "Run", "km": round(s["km"], 1),
                            "after": "same day" if s["date"] in leg_days else "day after leg session"})

    active = {s["date"] for s in sess if s["kind"] in ("run", "gym", "other")}
    days56 = [(end - timedelta(days=i)).isoformat() for i in range(55, -1, -1)]
    streak = longest = 0
    for k in days56:
        streak = streak + 1 if k in active else 0
        longest = max(longest, streak)
    rest_per_week = round(sum(1 for k in days56 if k not in active) / 8, 1)
    return {"easy_share": easy_share, "minutes": {k: round(v) for k, v in mins.items()}, "long_share": long_share,
            "monotony": monotony, "strain": strain, "clashes": clashes[-12:], "rest_per_week": rest_per_week,
            "current_streak": streak, "longest_streak_8w": longest}


# ---------------------------------------------------------------- fuelling
def fuel(daily_all, sess, end):
    last = [d for d in daily_all[-28:]]
    logged = [d for d in last if d.get("calories")]
    if len(logged) < 5:
        return None
    trained = {s["date"] for s in sess if s["kind"] in ("run", "gym")}
    long_days = {s["date"] for s in sess if s.get("long")}

    def avg(rows):
        return {k: _r(_mean([r.get(k) for r in rows]), 0) for k in ("calories", "protein", "carbs", "fat")} | {"n": len(rows)}

    groups = {"Training days": avg([d for d in logged if d["date"] in trained]),
              "Rest days": avg([d for d in logged if d["date"] not in trained]),
              "Long-run days": avg([d for d in logged if d["date"] in long_days])}
    with_t = [d for d in logged if d.get("cal_target")]
    cal_hit = round(sum(abs(d["calories"] - d["cal_target"]) <= 0.1 * d["cal_target"] for d in with_t) / len(with_t), 2) if with_t else None
    with_p = [d for d in logged if d.get("protein_target") and d.get("protein") is not None]
    prot_hit = round(sum(d["protein"] >= 0.95 * d["protein_target"] for d in with_p) / len(with_p), 2) if with_p else None
    bal = [d["calories"] - d["expenditure"] for d in logged if d.get("expenditure")]
    predicted = round(statistics.mean(bal) * 7 / 7700, 2) if len(bal) >= 7 else None
    wt = [d["weight_trend"] for d in last if d.get("weight_trend")]
    actual = round((wt[-1] - wt[0]) / max(1, len(wt) - 1) * 7, 2) if len(wt) >= 14 else None
    return {"groups": groups, "cal_hit": cal_hit, "protein_hit": prot_hit, "logged_days": len(logged), "of_days": len(last),
            "balance_kcal": _r(_mean(bal), 0), "predicted_kg_week": predicted, "actual_kg_week": actual}


# ---------------------------------------------------------------- insights from the above
def _hm(h):
    if h is None:
        return "–"
    h %= 24
    return f"{int(h):02d}:{int(round((h % 1) * 60)) % 60:02d}"


def insights(a):
    out = []
    b, r, f, rh = a["balance"], a["running"], a["fuel"], a["rhythm"]
    stalled = [l for l in b["lifts"] if l["status"] in ("stalled", "regressing")]
    if stalled:
        names = ", ".join(f"{l['exercise']} ({l['weeks_since_best']:.0f} wks)" for l in stalled[:3])
        out.append({"level": "info", "title": f"{len(stalled)} lift{'s' if len(stalled) > 1 else ''} not progressing",
                    "detail": f"No new best in 4+ weeks: {names}. Try a rep-range change, a variation swap or a deload week."})
    pp = b["ratios"]["pull_push"]
    if pp is not None and pp < 0.8:
        out.append({"level": "warning", "title": f"Pulling {pp:.1f}× pushing",
                    "detail": "Fewer back/biceps sets than chest/shoulder/triceps sets. Aim for at least 1:1 to protect shoulders and posture."})
    hq = b["ratios"]["ham_quad"]
    if hq is not None and hq < 0.5:
        out.append({"level": "warning", "title": "Hamstrings under-trained vs quads",
                    "detail": f"Hamstring sets are {hq:.0%} of quad sets. More hamstring work (RDLs, curls, Nordics) helps knee health and running."})
    under = [m for m in ("chest", "lats", "upper_back", "quadriceps", "hamstrings", "glutes", "shoulders")
             if b["weekly_sets"] and b["weekly_sets"].get(m, 0) < 6]
    if under and b["weekly_sets"]:
        out.append({"level": "info", "title": "Below the weekly set guideline",
                    "detail": ", ".join(m.replace("_", " ") for m in under) + f" average under 6 sets/week over 4 weeks (guide: {SET_BAND[0]}–{SET_BAND[1]})."})
    if r["easy_share"] is not None and r["easy_share"] < 0.7 and sum(r["minutes"].values()) > 60:
        out.append({"level": "warning", "title": f"Only {r['easy_share']:.0%} of running is easy",
                    "detail": "Most endurance coaches aim for ~80% easy. Slowing easy runs down usually builds fitness faster with less fatigue."})
    ls = r["long_share"][-1] if r["long_share"] else None
    if ls and ls["share"] > 0.4 and ls["week_km"] >= 15:
        out.append({"level": "warning", "title": f"Long run was {ls['share']:.0%} of the week",
                    "detail": f"{ls['longest']} km of {ls['week_km']} km. Above ~35–40% raises injury risk; spread more distance into other runs."})
    if r["monotony"] and r["monotony"] > 2:
        out.append({"level": "warning", "title": f"Training monotony {r['monotony']:.1f}",
                    "detail": "Daily load has been very similar all week. Above 2 is linked to staleness; make hard days harder and easy days easier."})
    if len(r["clashes"]) >= 2:
        out.append({"level": "info", "title": f"{len(r['clashes'])} quality runs right after leg days (8 wks)",
                    "detail": "Hard or long runs on the day of, or the day after, a leg session. Swap the order or add a buffer day if those runs feel flat."})
    if r["current_streak"] >= 10:
        out.append({"level": "warning", "title": f"{r['current_streak']} days without a rest day",
                    "detail": "Even an easy walk-only day helps. Schedule one in the next 2 days."})
    s = rh.get("sleep")
    if s and s["bed_sd_min"] > 60:
        out.append({"level": "warning", "title": f"Bedtime varies by ±{s['bed_sd_min']} min",
                    "detail": f"Average {_hm(s['bed_avg'])}. A consistent bedtime (within ~30 min) is one of the strongest levers for HRV and sleep quality."})
    if s and s.get("weekend_shift_min") and s["weekend_shift_min"] > 75:
        out.append({"level": "info", "title": f"Weekend bedtime {s['weekend_shift_min']} min later",
                    "detail": "Fri/Sat nights shift your body clock (\"social jet lag\"), which often shows up as worse Monday recovery."})
    m = rh.get("meals")
    if m and m["gap_to_bed_avg"] is not None and m["gap_to_bed_avg"] < 2:
        out.append({"level": "info", "title": f"Last meal {m['gap_to_bed_avg']:.1f} h before bed",
                    "detail": f"Average last meal {_hm(m['last_avg'])}. Finishing eating 2–3 h before bed often improves sleep HR and HRV."})
    if m and m["protein_meals_avg"] < 3:
        out.append({"level": "info", "title": f"{m['protein_meals_avg']:.1f} protein-rich meals a day",
                    "detail": "Spreading protein over 3–4 meals with 25 g+ each supports muscle repair better than 1–2 big servings."})
    for e in a["effects"][:6]:
        if e["strength"] == "clear" and e["n_hi"] + e["n_lo"] >= 20:
            better = e["benefit"] > 0
            cond = f"a {e['hi_label']} {e['factor'].lower()} than usual" if not e["binary"] else e["factor"].lower()
            out.append({"level": "good" if better else "warning",
                        "title": f"{e['factor']} ↔ {e['outcome']}",
                        "detail": f"On days with {cond}, {e['outcome']} averages {abs(e['diff']):.1f} {e['unit']} "
                                  f"{'higher' if e['diff'] > 0 else 'lower'} ({'better' if better else 'worse'}). "
                                  f"Based on {e['n_hi'] + e['n_lo']} days; an association, not proof."})
            break
    if f:
        g = f["groups"]
        if g["Long-run days"]["n"] >= 2 and g["Rest days"]["calories"] and g["Long-run days"]["calories"] \
                and g["Long-run days"]["calories"] < g["Rest days"]["calories"] + 150:
            out.append({"level": "warning", "title": "Long-run days aren't fuelled more",
                        "detail": f"{g['Long-run days']['calories']:.0f} kcal on long-run days vs {g['Rest days']['calories']:.0f} on rest days. "
                                  "Add carbs before/after long runs to recover faster."})
        if f["logged_days"] < f["of_days"] - 4:
            out.append({"level": "info", "title": f"Nutrition logged on {f['logged_days']}/{f['of_days']} days",
                        "detail": "Gaps make targets, expenditure and these comparisons less reliable."})
        if f["predicted_kg_week"] is not None and f["actual_kg_week"] is not None \
                and abs(f["predicted_kg_week"] - f["actual_kg_week"]) > 0.35:
            out.append({"level": "info", "title": "Weight trend doesn't match logged intake",
                        "detail": f"Intake vs expenditure predicts {f['predicted_kg_week']:+.2f} kg/week, trend shows {f['actual_kg_week']:+.2f}. "
                                  "Usually under-logged snacks/drinks, or water shifts from training changes."})
    return out


def analyse(ctx) -> dict:
    sess = sessions(ctx["acts"], ctx["workouts"], ctx["max_hr"])
    rh = rhythm(sess, ctx["health"], ctx["food"], ctx["end"])
    a = {
        "week": week_card(ctx["daily_all"], sess, ctx["end"]),
        "rhythm": rh,
        "effects": effects(ctx["daily_all"], sess, rh),
        "balance": balance(ctx["muscle_by_day"], ctx["lift_hist"], ctx["ex_count"], ctx["end"]),
        "running": running(ctx["day"], sess, ctx["muscle_by_day"], ctx["daily_all"], ctx["end"]),
        "fuel": fuel(ctx["daily_all"], sess, ctx["end"]),
    }
    a["insights"] = insights(a)
    return a
