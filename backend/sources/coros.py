"""COROS has no public API (only an approval-based partner programme). This module uses the
same endpoints the COROS Training Hub website (t.coros.com) calls. It is UNOFFICIAL: COROS can
change it without notice, so parsing is deliberately defensive and raw payloads are kept.

Region hosts: teamapi.coros.com (global/US), teameuapi.coros.com (EU/UK), teamcnapi.coros.com (CN).
"""
import hashlib
import json
import os
from datetime import date, timedelta

import httpx

from .. import db
from .common import local_date, to_iso

# COROS sportType codes -> our sport buckets
SPORT = {100: "run", 101: "run", 102: "run", 103: "run", 104: "walk", 105: "walk",
         200: "ride", 201: "ride", 202: "ride", 203: "ride", 299: "ride",
         300: "swim", 301: "swim", 400: "other", 402: "strength", 900: "walk"}


def _host() -> str:
    return os.getenv("COROS_API_HOST", "teameuapi.coros.com")


def _login() -> str:
    email, pwd = os.getenv("COROS_EMAIL"), os.getenv("COROS_PASSWORD")
    if not (email and pwd):
        raise RuntimeError("COROS_EMAIL / COROS_PASSWORD are not set")
    r = httpx.post(f"https://{_host()}/account/login", json={
        "account": email, "accountType": 2, "pwd": hashlib.md5(pwd.encode()).hexdigest(),
    }, timeout=30)
    r.raise_for_status()
    body = r.json()
    if body.get("result") != "0000":
        raise RuntimeError(f"COROS login failed: {body.get('message')} (wrong region host? try teamapi.coros.com)")
    return body["data"]["accessToken"]


def _get(client: httpx.Client, path: str, **params) -> dict:
    r = client.get(path, params=params)
    r.raise_for_status()
    body = r.json()
    if body.get("result") != "0000":
        raise RuntimeError(f"COROS {path}: {body.get('message')}")
    return body.get("data") or {}


def _first(d: dict, *keys):
    for k in keys:
        if d.get(k) not in (None, "", 0):
            return d[k]
    return None


def _ymd(v) -> str | None:
    s = str(v or "")
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 and s.isdigit() else None


def _sleep_fields(d: dict) -> dict:
    """Sleep duration and window, if this account's daily data includes them. Field names aren't documented,
    so look for plausible keys and sanity-check the units. Window is stored as local 'YYYY-MM-DDTHH:MM'."""
    out = {}
    for k, v in d.items():
        kl = k.lower()
        if "sleep" not in kl or not isinstance(v, (int, float)) or v <= 0:
            continue
        if any(w in kl for w in ("start", "begin", "bed", "fallasleep")) and "start" not in out:
            out["start"] = v
        elif any(w in kl for w in ("end", "wake", "getup")) and "end" not in out:
            out["end"] = v
        elif any(w in kl for w in ("time", "duration", "total")) and "min" not in out and "hrv" not in kl and "hr" != kl[-2:]:
            out["min"] = v / 60 if v > 1500 else v  # seconds or minutes
    res = {}
    if out.get("min") and 120 <= out["min"] <= 900:
        res["sleep_min"] = round(out["min"])
    for key, col in (("start", "sleep_start"), ("end", "sleep_end")):
        v = out.get(key)
        if v and v > 1e12:
            v /= 1000  # ms epoch
        if v and 1e9 < v < 4e9:
            from datetime import datetime as _dt
            from .common import TZ
            res[col] = _dt.fromtimestamp(v, TZ).strftime("%Y-%m-%dT%H:%M")
    return res


def sync(days_back: int = 365) -> dict:
    token = _login()
    n_act = n_days = 0
    stop_before = (date.today() - timedelta(days=days_back)).strftime("%Y%m%d")
    with httpx.Client(base_url=f"https://{_host()}", headers={"accessToken": token}, timeout=30) as client, db.session() as c:
        page = 1
        while True:
            data = _get(client, "/activity/query", size=50, pageNumber=page)
            items = data.get("dataList") or []
            for a in items:
                start = a.get("startTime")
                if not start:
                    continue
                day = _ymd(a.get("date")) or local_date(start)
                if day.replace("-", "") < stop_before:
                    items = []
                    break
                dist = a.get("distance")
                db.upsert(c, "activities", {
                    "id": f"coros:{a.get('labelId')}", "source": "coros", "start_time": to_iso(start),
                    "date": day, "sport": SPORT.get(a.get("sportType"), "other"), "name": a.get("name"),
                    "duration_s": _first(a, "totalTime", "workoutTime"),
                    "distance_m": dist, "elevation_m": _first(a, "ascent", "elevGain"),
                    "avg_hr": _first(a, "avgHr", "avgHeartRate"), "max_hr": _first(a, "maxHr"),
                    "calories": (a.get("calorie") or 0) / 1000 if (a.get("calorie") or 0) > 20000 else a.get("calorie"),
                    "training_load": _first(a, "trainingLoad"), "duplicate_of": None, "raw": json.dumps(a),
                })
                n_act += 1
            if not items or page >= (data.get("totalPage") or page):
                break
            page += 1

        # Daily analysis: training load trend, resting HR, HRV where the account exposes them.
        try:
            data = _get(client, "/analyse/query")
            field_names = set()
            for d in data.get("dayList") or []:
                field_names.update(d.keys())
                day = _ymd(d.get("happenDay"))
                if not day:
                    continue
                db.upsert_daily(c, "daily_health", day, {
                    "rhr": _first(d, "rhr", "testRhr", "restingHr"),
                    "hrv": _first(d, "avgSleepHrv", "sleepHrv", "hrv"),
                    "ati": _first(d, "ati"), "cti": _first(d, "cti"),
                    "vo2max": _first(d, "vo2max", "vo2Max"),
                    "recovery_pct": _first(d, "recoveryPct", "recovery"),
                    **_sleep_fields(d),
                    "raw": json.dumps(d),
                })
                n_days += 1
        except (httpx.HTTPError, RuntimeError) as e:  # endpoint shape varies by firmware/account
            return {"activities": n_act, "days": n_days, "warning": f"daily metrics unavailable: {e}"}
        with_sleep = c.execute("SELECT COUNT(*) FROM daily_health WHERE sleep_min IS NOT NULL").fetchone()[0]
    # Field NAMES only (no values) go to the build log, to see what this account's daily data contains.
    return {"activities": n_act, "days": n_days, "days_with_sleep": with_sleep, "daily_fields": sorted(field_names)}
