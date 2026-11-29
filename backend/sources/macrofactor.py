"""MacroFactor, read-only. A Python port of the read calls in the unofficial Rust crate
`macro-factor-api` 0.4.0 (github.com/benthecarman/macro-factor-api): sign in to MacroFactor's
Firebase project and read the user's Firestore documents. Unofficial; can break if MacroFactor
changes its schema. Your account needs a password set (Settings > Account in the app)."""
import os
from datetime import date, timedelta

import httpx

from .. import db

# Public client identifiers shipped inside the MacroFactor app (taken from the crate, not secrets).
FIREBASE_WEB_API_KEY = "AIzaSyA17Uwy37irVEQSwz6PIyX3wnkHrDBeleA"
PROJECT_ID = "sbs-diet-app"
DOCS = f"https://firestore.googleapis.com/v1/projects/{PROJECT_ID}/databases/(default)/documents"


def _sign_in() -> tuple[str, str]:
    """Returns (id_token, uid). Caches the refresh token so the password is only used once."""
    with db.session() as c:
        refresh = db.kv_get(c, "macrofactor.refresh_token")
    if refresh:
        r = httpx.post(f"https://securetoken.googleapis.com/v1/token?key={FIREBASE_WEB_API_KEY}",
                       data={"grant_type": "refresh_token", "refresh_token": refresh}, timeout=30)
        if r.is_success:
            j = r.json()
            return j["id_token"], j["user_id"]
    email, pwd = os.getenv("MACROFACTOR_EMAIL"), os.getenv("MACROFACTOR_PASSWORD")
    if not (email and pwd):
        raise RuntimeError("MACROFACTOR_EMAIL / MACROFACTOR_PASSWORD are not set")
    r = httpx.post(f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={FIREBASE_WEB_API_KEY}",
                   json={"email": email, "password": pwd, "returnSecureToken": True}, timeout=30)
    if r.status_code == 403 and "APP_BLOCKED" in r.text:
        raise RuntimeError("MacroFactor now only accepts sign-ins from its own app, so this unofficial "
                           "connection no longer works. Remove the MACROFACTOR_* secrets to silence this.")
    if r.status_code == 400:
        msg = (r.json().get("error") or {}).get("message", "")
        raise RuntimeError(f"MacroFactor sign-in refused: {msg} (check email/password)")
    r.raise_for_status()
    j = r.json()
    with db.session() as c:
        db.kv_set(c, "macrofactor.refresh_token", j["refreshToken"])
    return j["idToken"], j["localId"]


def _value(v: dict):
    """Decode a Firestore REST typed value."""
    if "stringValue" in v: return v["stringValue"]
    if "integerValue" in v: return int(v["integerValue"])
    if "doubleValue" in v: return float(v["doubleValue"])
    if "booleanValue" in v: return v["booleanValue"]
    if "nullValue" in v: return None
    if "mapValue" in v: return _fields(v["mapValue"].get("fields", {}))
    if "arrayValue" in v: return [_value(x) for x in v["arrayValue"].get("values", [])]
    for k in ("timestampValue", "referenceValue", "geoPointValue", "bytesValue"):
        if k in v: return v[k]
    return v


def _fields(f: dict) -> dict:
    return {k: _value(v) for k, v in f.items()}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _get(client: httpx.Client, path: str) -> dict | None:
    r = client.get(f"{DOCS}/{path}")
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return _fields(r.json().get("fields", {}))


def _year_docs(client, uid, collection, start: date, end: date):
    """Yearly docs keyed by MMDD -> yields (date, value dict)."""
    for year in range(start.year, end.year + 1):
        doc = _get(client, f"users/{uid}/{collection}/{year}") or {}
        for key, val in doc.items():
            if key.startswith("_") or len(key) != 4 or not isinstance(val, dict):
                continue
            try:
                d = date(year, int(key[:2]), int(key[2:]))
            except ValueError:
                continue
            if start <= d <= end:
                yield d.isoformat(), val


def sync(days_back: int = 365) -> dict:
    token, uid = _sign_in()
    end = date.today()
    start = end - timedelta(days=days_back)
    counts = {}
    with httpx.Client(headers={"Authorization": f"Bearer {token}"}, timeout=30) as client, db.session() as c:
        n = 0
        for d, v in _year_docs(client, uid, "nutrition", start, end):
            db.upsert_daily(c, "nutrition", d, {
                "calories": _num(v.get("k")), "protein": _num(v.get("p")), "carbs": _num(v.get("c")),
                "fat": _num(v.get("f")), "sugar": _num(v.get("269")), "fiber": _num(v.get("291")),
            })
            n += 1
        counts["nutrition_days"] = n

        n = 0
        for d, v in _year_docs(client, uid, "scale", start, end):
            db.upsert_daily(c, "weight", d, {"weight_kg": _num(v.get("w")), "body_fat": _num(v.get("f"))})
            n += 1
        counts["weigh_ins"] = n

        n = 0
        for d, v in _year_docs(client, uid, "steps", start, end):
            db.upsert_daily(c, "steps", d, {"steps": int(_num(v.get("st")) or 0)})
            n += 1
        counts["step_days"] = n

        profile = _get(client, f"users/{uid}") or {}
        planner = profile.get("planner") or {}
        db.kv_set(c, "macrofactor.goals", {
            # MacroFactor stores targets per weekday (Mon..Sun) as arrays
            "calories": [_num(x) for x in planner.get("calories", [])],
            "protein": [_num(x) for x in planner.get("protein", [])],
            "carbs": [_num(x) for x in planner.get("carbs", [])],
            "fat": [_num(x) for x in planner.get("fat", [])],
            "tdee": _num(planner.get("tdeeValue")),
            "program": planner.get("programType"),
        })
    return counts
