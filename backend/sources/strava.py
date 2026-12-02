"""Strava official API v3 with OAuth2. Create an app at strava.com/settings/api,
set its Authorization Callback Domain to `localhost`, then visit /auth/strava once."""
import calendar
import json
import os
import time

import httpx

from .. import db
from .common import sport_from_name

API = "https://www.strava.com/api/v3"
TOKEN_URL = "https://www.strava.com/oauth/token"


def authorize_url(redirect_uri: str) -> str:
    cid = os.getenv("STRAVA_CLIENT_ID")
    if not cid:
        raise RuntimeError("STRAVA_CLIENT_ID is not set")
    return (f"https://www.strava.com/oauth/authorize?client_id={cid}&response_type=code"
            f"&redirect_uri={redirect_uri}&approval_prompt=auto&scope=read,activity:read_all,profile:read_all")


def _token_request(**data) -> dict:
    r = httpx.post(TOKEN_URL, data={
        "client_id": os.getenv("STRAVA_CLIENT_ID"),
        "client_secret": os.getenv("STRAVA_CLIENT_SECRET"), **data,
    }, timeout=30)
    r.raise_for_status()
    return r.json()


def exchange_code(code: str) -> None:
    tok = _token_request(code=code, grant_type="authorization_code")
    with db.session() as c:
        db.kv_set(c, "strava.token", {k: tok[k] for k in ("access_token", "refresh_token", "expires_at")})
        if tok.get("athlete"):
            db.kv_set(c, "strava.athlete", tok["athlete"])


def _access_token() -> str:
    with db.session() as c:
        tok = db.kv_get(c, "strava.token")
        if not tok:
            raise RuntimeError("Strava not connected yet: open /auth/strava")
        if tok["expires_at"] - 60 < time.time():
            new = _token_request(refresh_token=tok["refresh_token"], grant_type="refresh_token")
            tok = {k: new[k] for k in ("access_token", "refresh_token", "expires_at")}
            db.kv_set(c, "strava.token", tok)
    return tok["access_token"]


def sync(days_back: int = 365) -> dict:
    headers = {"Authorization": f"Bearer {_access_token()}"}
    with db.session() as c:
        after = db.kv_get(c, "strava.after") or int(time.time() - days_back * 86400)
    newest, n, page = after, 0, 1
    with httpx.Client(base_url=API, headers=headers, timeout=30) as client, db.session() as c:
        while True:
            r = client.get("/athlete/activities", params={"after": after, "per_page": 100, "page": page})
            r.raise_for_status()
            acts = r.json()
            if not acts:
                break
            for a in acts:
                start_epoch = calendar.timegm(time.strptime(a["start_date"], "%Y-%m-%dT%H:%M:%SZ"))
                newest = max(newest, start_epoch)
                db.upsert(c, "activities", {
                    "id": f"strava:{a['id']}", "source": "strava", "start_time": a["start_date"],
                    "date": a["start_date_local"][:10],
                    "sport": sport_from_name(a.get("sport_type") or a.get("type")),
                    "name": a.get("name"), "duration_s": a.get("moving_time"),
                    "distance_m": a.get("distance"), "elevation_m": a.get("total_elevation_gain"),
                    "avg_hr": a.get("average_heartrate"), "max_hr": a.get("max_heartrate"),
                    "calories": (a.get("kilojoules") or 0) / 4.184 or None,
                    "training_load": None, "duplicate_of": None, "raw": json.dumps(a),
                })
                n += 1
            page += 1
        db.kv_set(c, "strava.after", newest - 3600)  # small overlap catches late uploads
    out = {"activities": n}
    try:
        out["gear"] = sync_gear(headers)
    except Exception as e:  # gear is a nice-to-have; never fail the activity sync over it
        out["gear_error"] = str(e)
    return out


def sync_gear(headers: dict) -> int:
    """Shoes and bikes on the athlete profile (needs the profile:read_all scope), with brand/model from /gear/{id}.
    Strava's distance is the lifetime total of every activity tagged with that gear."""
    with httpx.Client(base_url=API, headers=headers, timeout=30) as client, db.session() as c:
        r = client.get("/athlete")
        r.raise_for_status()
        ath = r.json()
        n = 0
        for kind, items in (("shoes", ath.get("shoes") or []), ("bike", ath.get("bikes") or [])):
            for g in items:
                detail = {}
                d = client.get(f"/gear/{g['id']}")
                if d.status_code == 200:
                    detail = d.json()
                db.upsert(c, "gear", {
                    "id": g["id"], "kind": kind, "name": g.get("name") or detail.get("name"),
                    "brand": detail.get("brand_name"), "model": detail.get("model_name"),
                    "distance_m": detail.get("distance", g.get("distance")),
                    "is_primary": int(bool(g.get("primary"))), "retired": int(bool(detail.get("retired", g.get("retired")))),
                    "raw": json.dumps({**g, **detail}),
                })
                n += 1
        # gear no longer on the profile was removed or retired in Strava
        seen = [g["id"] for g in (ath.get("shoes") or []) + (ath.get("bikes") or [])]
        c.execute(f"UPDATE gear SET retired = 1 WHERE id NOT IN ({','.join('?' * len(seen)) or "''"})", seen)
    return n
