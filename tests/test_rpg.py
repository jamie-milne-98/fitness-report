"""Run: python -m pytest tests"""
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend import rpg  # noqa: E402

CFG = {"weekly_km": 20, "weekly_gym": 3, "steps": 10000, "start": None}


def day(k, **kw):
    return {"date": k, "run_km": 0, "gym_sessions": 0, "gym_sets": 0, "other_min": 0, **kw}


def ids(aw):
    return [a[0] for a in aw]


def test_day_awards():
    aw = rpg.day_awards(day("2026-01-05", run_km=8.2, gym_sessions=1, steps=12000, calories=2200, cal_target=2400,
                            protein=170, protein_target=165), CFG)
    assert ids(aw) == ["run", "gym", "steps", "fuel_log", "protein", "under_cal", "perfect_fuel"]
    assert aw[0][2] == 26  # 10 + 2 per km
    assert rpg.day_awards(day("2026-01-05", run_km=40), CFG)[0][2] == 60  # capped


def test_under_calories_needs_a_real_log():
    # 900 of a 2400 target is probably a half-logged day, not a win
    assert "under_cal" not in ids(rpg.day_awards(day("2026-01-05", calories=900, cal_target=2400), CFG))
    assert "under_cal" not in ids(rpg.day_awards(day("2026-01-05", calories=2500, cal_target=2400), CFG))


def test_protein_falls_back_to_bodyweight():
    aw = rpg.day_awards(day("2026-01-05", protein=130, weight_trend=80), CFG)  # 1.6 g/kg = 128 g
    assert "protein" in ids(aw)


def test_week_chest_needs_every_mission():
    mon = date(2026, 1, 5)
    rows = [day((mon + timedelta(days=i)).isoformat(), run_km=5 if i < 4 else 0, gym_sessions=1 if i in (0, 2, 4) else 0,
                calories=2200, cal_target=2400, protein=170, protein_target=165) for i in range(7)]
    aw = rpg.week_awards(rows, CFG)
    assert ids(aw) == ["w_km", "w_gym", "w_protein", "w_cal", "w_rest", "w_chest"]
    rows[0]["run_km"] = 0
    assert "w_chest" not in ids(rpg.week_awards(rows, CFG))


def test_ledger_keeps_old_xp_and_recomputes_recent_days():
    end = date(2026, 3, 1)
    daily = [day((end - timedelta(days=i)).isoformat(), run_km=5) for i in range(59, -1, -1)]
    first = rpg.update({}, daily, [], end, CFG)
    old_day = daily[0]["date"]
    assert old_day in first["days"]

    # 30 days later the window has moved: the oldest days are gone from the data but keep their XP
    later = end + timedelta(days=30)
    daily2 = [day((later - timedelta(days=i)).isoformat(), run_km=5) for i in range(59, -1, -1)]
    second = rpg.update(first, daily2, [], later, CFG)
    assert second["days"][old_day] == first["days"][old_day]

    # a late food upload backdates XP within the recompute window, but not before it
    recent, older = (later - timedelta(days=3)).isoformat(), (later - timedelta(days=40)).isoformat()
    for d in daily2:
        if d["date"] in (recent, older):
            d.update(calories=2000, cal_target=2400)
    third = rpg.update(second, daily2, [], later, CFG)
    assert "under_cal" in ids(third["days"][recent])
    assert "under_cal" not in ids(third["days"][older])


def test_milestones_are_kept():
    end = date(2026, 3, 1)
    daily = [day(end.isoformat(), run_km=10.5)]
    runs = [{"date": end.isoformat(), "km": 10.5}]
    s = rpg.update({}, daily, runs, end, CFG)
    assert s["milestones"]["run_10k"] == end.isoformat()
    s2 = rpg.update(s, [day((end + timedelta(days=1)).isoformat())], [], end + timedelta(days=1), CFG)
    assert s2["milestones"]["run_10k"] == end.isoformat()


def test_levels_grow_exponentially():
    lv = rpg.levels()
    assert len(lv) == 100 and lv[0]["xp"] == 0 and lv[1]["xp"] == 500
    steps = [b["xp"] - a["xp"] for a, b in zip(lv, lv[1:])]
    assert all(abs(b / a - 1.2) < 0.01 for a, b in zip(steps[5:40], steps[6:41]))  # +20% per level
    assert 9000 < lv[9]["xp"] < 11000 and 70000 < lv[19]["xp"] < 85000
