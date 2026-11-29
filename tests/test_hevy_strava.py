"""Run: python -m pytest tests  (or python tests/test_hevy_strava.py)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.muscles import classify  # noqa: E402
from backend.sources.hevy_strava import _set_types, parse_description  # noqa: E402

SAMPLE = """Logged with hevyapp.com

Squat (Barbell)
Set 1: 40 kg x 10
Set 2: 100 kg x 5
Set 3: 100 kg x 5

Lat Pulldown (Cable)
"Slow negatives"
Set 1: 120 lbs x 8

Pull Up
Set 1: 6 reps

Plank
Set 1: 1min 15s
"""


def test_parse():
    ex = parse_description(SAMPLE)
    assert [e["title"] for e in ex] == ["Squat (Barbell)", "Lat Pulldown (Cable)", "Pull Up", "Plank"]
    assert ex[0]["sets"][1] == {"weight_kg": 100.0, "reps": 5, "duration_s": None, "distance_m": None}
    assert abs(ex[1]["sets"][0]["weight_kg"] - 54.43) < 0.01  # lbs converted
    assert ex[2]["sets"][0]["reps"] == 6 and ex[2]["sets"][0]["weight_kg"] is None
    assert ex[3]["sets"][0]["duration_s"] == 75
    assert _set_types(ex[0]["sets"]) == ["warmup", "normal", "normal"]


def test_muscles():
    assert classify("Squat (Barbell)")[0] == "quadriceps"
    assert classify("Triceps Kickback (Dumbbell)")[0] == "triceps"
    assert classify("Lying Leg Curl (Machine)")[0] == "hamstrings"
    assert classify("Hammer Curl (Dumbbell)")[0] == "biceps"


if __name__ == "__main__":
    test_parse(); test_muscles(); print("ok")
