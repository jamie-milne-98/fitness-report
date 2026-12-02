"""Life RPG: turns synced training and nutrition data into an XP ledger.

The game model (levels with titles, an XP ledger, weekly missions with a bonus chest, a main quest line,
streaks and hidden achievements) is ported from gamify by defmylife (https://github.com/defmylife/gamify,
MIT licence). gamify awards XP for Claude Code sessions; here XP comes from runs, gym sessions and food.

This module owns the fitness part of the ledger. It is persisted (SQLite kv "rpg.state"; in the hosted
version Cloudflare KV "rpg_ledger", see cloud.py) so XP already earned is never lost when old data drops out
of the report window. Days in the last RECOMPUTE_DAYS are recalculated on every build, so a MacroFactor
export uploaded a week late still backdates the XP. Older days keep the awards they were given.

The browser (frontend/rpg.js) adds the parts that change live: certification revision, level, streak,
main quests and achievements.
"""
import os
from collections import defaultdict
from datetime import date, timedelta

from . import db

RECOMPUTE_DAYS = 21

# Exponential levels: up to level 15 each level needs 20% more XP than the last (500 XP for level 2, 600 more for
# level 3, ...); after that the growth slows to 2% a level, so levels 50 and 100 stay long-term but reachable
# (about 300k and 1.2M XP). Doing more earns more XP, so the curve has to outrun it.
FIRST_STEP, GROWTH, KNEE, LATE_GROWTH, MAX_LEVEL = 500, 1.2, 15, 1.02, 100
TITLES = {1: "Cadet", 2: "Ensign", 3: "Pilot", 4: "Navigator", 5: "Lieutenant", 6: "Commander", 7: "Captain",
          8: "Star Captain", 9: "Commodore", 10: "Admiral", 11: "Fleet Admiral", 15: "Void Walker",
          20: "Star Forger", 25: "Nebula Warden", 30: "Galactic Sovereign", 40: "Celestial Architect",
          50: "Legend of the Cosmos", 75: "Eternal Voyager", 100: "Odyssey Complete"}


def level_xp(level: int) -> int:
    """Total XP needed to reach a level, rounded to the nearest 50."""
    total, step = 0.0, FIRST_STEP
    for n in range(2, level + 1):  # step = XP from level n-1 to level n
        if n > 2:
            step *= GROWTH if n <= KNEE else LATE_GROWTH
        total += step
    return int(round(total / 50) * 50)


def levels() -> list[dict]:
    title, out = TITLES[1], []
    for i in range(1, MAX_LEVEL + 1):
        title = TITLES.get(i, title)
        out.append({"level": i, "xp": level_xp(i), "title": title})
    return out


def config() -> dict:
    return {
        "weekly_km": float(os.getenv("RPG_WEEKLY_KM") or 20),
        "weekly_gym": int(os.getenv("RPG_WEEKLY_GYM") or 3),
        "steps": int(os.getenv("RPG_STEPS") or 10000),
        "start": os.getenv("RPG_START") or None,  # optional YYYY-MM-DD: no XP before this day
    }


# ---------- daily directives ----------

def _protein_target(d: dict):
    if d.get("protein_target"):
        return d["protein_target"]
    return round(1.6 * d["weight_trend"]) if d.get("weight_trend") else None


def day_checks(d: dict, cfg: dict) -> dict:
    """What was achieved on one day. Calories only count as 'under target' when at least 60% of the target
    was logged, so an unlogged or half-logged day doesn't earn XP for eating less."""
    cal, tgt = d.get("calories"), d.get("cal_target")
    prot, ptgt = d.get("protein"), _protein_target(d)
    return {
        "run_km": d.get("run_km") or 0,
        "gym": int(d.get("gym_sessions") or 0),
        "active": (d.get("other_min") or 0) >= 20,
        "steps": (d.get("steps") or 0) >= cfg["steps"],
        "fuel_log": bool(cal),
        "protein": bool(prot and ptgt and prot >= ptgt),
        "under_cal": bool(cal and tgt and 0.6 * tgt <= cal <= tgt),
    }


def day_awards(d: dict, cfg: dict) -> list[list]:
    """[[id, label, xp], ...] for one day."""
    ch = day_checks(d, cfg)
    out = []
    if ch["run_km"] >= 0.5:
        out.append(["run", f"Run {ch['run_km']:.1f} km", min(60, round(10 + 2 * ch["run_km"]))])
    if ch["gym"]:
        n = min(ch["gym"], 2)
        out.append(["gym", "Gym session" + (f" ×{n}" if n > 1 else ""), 25 * n])
    if ch["active"]:
        out.append(["active", "Other training", 10])
    if ch["steps"]:
        out.append(["steps", f"{cfg['steps']:,}+ steps", 10])
    if ch["fuel_log"]:
        out.append(["fuel_log", "Food logged", 5])
    if ch["protein"]:
        out.append(["protein", "Protein target hit", 20])
    if ch["under_cal"]:
        out.append(["under_cal", "Under calorie target", 20])
    if ch["protein"] and ch["under_cal"]:
        out.append(["perfect_fuel", "Perfect fuel day", 10])
    return out


# ---------- weekly missions ----------

WEEK_CHEST = 150


def week_missions(days: list[dict], cfg: dict) -> list[dict]:
    """Progress on each weekly mission for one Monday-Sunday week (days = that week's daily rows)."""
    checks = [day_checks(d, cfg) for d in days]
    rest = sum(1 for c in checks if c["run_km"] < 0.5 and not c["gym"] and not c["active"])
    m = [
        {"id": "w_km", "label": f"Run {cfg['weekly_km']:g} km", "xp": 100, "unit": "km",
         "progress": round(sum(c["run_km"] for c in checks), 1), "target": cfg["weekly_km"]},
        {"id": "w_gym", "label": f"{cfg['weekly_gym']} gym sessions", "xp": 75, "unit": "sessions",
         "progress": sum(c["gym"] for c in checks), "target": cfg["weekly_gym"]},
        {"id": "w_protein", "label": "Hit protein on 5 days", "xp": 75, "unit": "days",
         "progress": sum(c["protein"] for c in checks), "target": 5},
        {"id": "w_cal", "label": "Under calories on 5 days", "xp": 75, "unit": "days",
         "progress": sum(c["under_cal"] for c in checks), "target": 5},
        {"id": "w_rest", "label": "Take a rest day", "xp": 25, "unit": "days", "progress": rest, "target": 1},
    ]
    for x in m:
        x["done"] = x["progress"] >= x["target"]
    return m


def week_awards(days: list[dict], cfg: dict) -> list[list]:
    ms = week_missions(days, cfg)
    out = [[x["id"], x["label"], x["xp"]] for x in ms if x["done"]]
    if len(out) == len(ms):
        out.append(["w_chest", "Supply cache: every weekly mission", WEEK_CHEST])
    return out


# ---------- milestones (feed main quests and achievements in rpg.js) ----------

def _first_cumulative(series, target):
    total = 0
    for k, v in series:
        total += v
        if total >= target:
            return k
    return None


def _first_streak(flags, n):
    run = 0
    for k, ok in flags:
        run = run + 1 if ok else 0
        if run >= n:
            return k
    return None


def milestones(daily: list[dict], runs: list[dict], weeks: dict, cfg: dict) -> dict:
    """Date each fitness milestone was first reached, within the data given."""
    daily = sorted(daily, key=lambda d: d["date"])
    checks = [(d["date"], day_checks(d, cfg)) for d in daily]
    runs = sorted(runs, key=lambda r: r["date"])
    first_run = lambda km: next((r["date"] for r in runs if r["km"] >= km), None)  # noqa: E731
    out = {
        "first_run": first_run(0.5),
        "first_gym": next((k for k, c in checks if c["gym"]), None),
        "first_fuel": next((k for k, c in checks if c["fuel_log"]), None),
        "run_5k": first_run(5), "run_10k": first_run(10), "run_half": first_run(21.1), "run_marathon": first_run(42.2),
        "km_100": _first_cumulative([(k, c["run_km"]) for k, c in checks], 100),
        "km_500": _first_cumulative([(k, c["run_km"]) for k, c in checks], 500),
        "km_1000": _first_cumulative([(k, c["run_km"]) for k, c in checks], 1000),
        "gym_10": _first_cumulative([(k, c["gym"]) for k, c in checks], 10),
        "gym_50": _first_cumulative([(k, c["gym"]) for k, c in checks], 50),
        "gym_100": _first_cumulative([(k, c["gym"]) for k, c in checks], 100),
        "sets_1000": _first_cumulative([(d["date"], d.get("gym_sets") or 0) for d in daily], 1000),
        "protein_7": _first_streak([(k, c["protein"]) for k, c in checks], 7),
        "protein_14": _first_streak([(k, c["protein"]) for k, c in checks], 14),
        "steps_20k": next((d["date"] for d in daily if (d.get("steps") or 0) >= 20000), None),
    }
    wk = sorted(weeks.items())
    week_end = lambda m: (date.fromisoformat(m) + timedelta(days=6)).isoformat()  # noqa: E731
    has = lambda aw, i: any(a[0] == i for a in aw)  # noqa: E731
    out["cal_week"] = next((week_end(m) for m, aw in wk if has(aw, "w_cal")), None)
    out["perfect_week"] = next((week_end(m) for m, aw in wk if has(aw, "w_chest")), None)
    run_ = 0
    out["km_4_weeks"] = None
    prev = None
    for m, aw in wk:  # four consecutive weeks hitting the weekly km mission
        consecutive = prev and (date.fromisoformat(m) - date.fromisoformat(prev)).days == 7
        run_ = (run_ + 1 if consecutive else 1) if has(aw, "w_km") else 0
        prev = m
        if run_ >= 4:
            out["km_4_weeks"] = week_end(m)
            break
    return {k: v for k, v in out.items() if v}


# ---------- ledger update (pure) ----------

def update(stored: dict, daily: list[dict], runs: list[dict], end: date, cfg: dict) -> dict:
    """Merge the stored ledger with awards recalculated from the current data window."""
    stored = stored or {}
    s_days, s_weeks, s_ms = stored.get("days", {}), stored.get("weeks", {}), stored.get("milestones", {})
    fresh_from = (end - timedelta(days=RECOMPUTE_DAYS - 1)).isoformat()
    start = cfg.get("start")
    daily = [d for d in daily if not start or d["date"] >= start]
    runs = [r for r in runs if not start or r["date"] >= start]
    win_start = daily[0]["date"] if daily else end.isoformat()

    days = {k: v for k, v in s_days.items() if k < win_start}
    for d in daily:
        k = d["date"]
        if k < fresh_from and k in s_days:
            days[k] = s_days[k]
        else:
            aw = day_awards(d, cfg)
            if aw:
                days[k] = aw

    by_week = defaultdict(list)
    for d in daily:
        dd = date.fromisoformat(d["date"])
        by_week[(dd - timedelta(days=dd.weekday())).isoformat()].append(d)
    weeks = {k: v for k, v in s_weeks.items() if k not in by_week}
    fresh_week = (date.fromisoformat(fresh_from) - timedelta(days=6)).isoformat()
    for m, rows in by_week.items():
        # partial first week of the data window: keep whatever was stored. With a start date, the first week counts
        # from the start day instead, so the week the game begins can still pay out.
        if m < win_start and not (start and win_start == start):
            if m in s_weeks:
                weeks[m] = s_weeks[m]
            continue
        if m < fresh_week and m in s_weeks:
            weeks[m] = s_weeks[m]
            continue
        aw = week_awards(rows, cfg)
        if aw:
            weeks[m] = aw
        else:
            weeks.pop(m, None)

    ms = dict(s_ms)
    for k, v in milestones(daily, runs, weeks, cfg).items():
        if k not in ms or v < ms[k]:
            ms[k] = v
    return {"version": 1, "days": dict(sorted(days.items())), "weeks": dict(sorted(weeks.items())), "milestones": ms}


# ---------- view for the dashboard ----------

def build(report: dict) -> dict:
    """Update the persisted ledger from a metrics report and return what the Command Deck needs."""
    cfg = config()
    end = date.fromisoformat(report["range"]["end"])
    with db.session() as c:
        stored = db.kv_get(c, "rpg.state") or {}
        state = update(stored, report["daily"], report["runs"], end, cfg)
        db.kv_set(c, "rpg.state", state)

    daily = report["daily"]
    today = daily[-1] if daily else {"date": end.isoformat()}
    monday = (end - timedelta(days=end.weekday())).isoformat()
    week_rows = [d for d in daily if d["date"] >= max(monday, cfg["start"] or monday)]
    ch = day_checks(today, cfg)
    earned = {a[0] for a in state["days"].get(today["date"], [])}
    nutrition_seen = max((d["date"] for d in daily if d.get("calories")), default=None)
    directives = [
        {"id": "train", "label": "Train: run or gym session", "xp": "25–60", "done": bool({"run", "gym"} & earned)},
        {"id": "steps", "label": f"Walk {cfg['steps']:,} steps", "xp": 10, "done": ch["steps"],
         "detail": f"{today.get('steps') or 0:,} so far" if today.get("steps") else ""},
        {"id": "fuel_log", "label": "Log your food", "xp": 5, "done": ch["fuel_log"]},
        {"id": "protein", "label": "Hit your protein target", "xp": 20, "done": ch["protein"],
         "detail": f"target {round(_protein_target(today))} g" if _protein_target(today) else ""},
        {"id": "under_cal", "label": "Stay under your calorie target", "xp": 20, "done": ch["under_cal"],
         "detail": f"target {round(today['cal_target'])} kcal" if today.get("cal_target") else ""},
    ]
    totals = {
        "run_km": round(sum(d.get("run_km") or 0 for d in daily), 1),
        "runs": len([r for r in report["runs"] if r["km"] >= 0.5]),
        "gym_sessions": int(sum(d.get("gym_sessions") or 0 for d in daily)),
        "sets": int(sum(d.get("gym_sets") or 0 for d in daily)),
        "days": len(daily),
    }
    return {
        "levels": levels(), "config": cfg, "chest_xp": WEEK_CHEST,
        "days": state["days"], "weeks": state["weeks"], "milestones": state["milestones"],
        "today": {"date": today["date"], "directives": directives, "nutrition_to": nutrition_seen},
        "week": {"start": monday, "missions": week_missions(week_rows, cfg)},
        "totals": totals,
    }
