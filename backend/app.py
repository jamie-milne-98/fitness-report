"""FastAPI app: JSON API + serves the dashboard. Run: uvicorn backend.app:app --port 8000"""
import os
import re
import threading
import time
import traceback
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from . import db, metrics  # noqa: E402
from .sources import coros, hevy, hevy_strava, macrofactor_export, strava  # noqa: E402

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
# order matters: hevy_strava reads the Strava activities that strava.sync() just stored
SOURCES = {"coros": coros, "strava": strava, "hevy": hevy, "hevy_strava": hevy_strava, "macrofactor": macrofactor_export}
REQUIRED_ENV = {
    "coros": ["COROS_EMAIL", "COROS_PASSWORD"],
    "strava": ["STRAVA_CLIENT_ID", "STRAVA_CLIENT_SECRET"],
    "hevy": ["HEVY_API_KEY"],
    "hevy_strava": ["STRAVA_CLIENT_ID", "STRAVA_CLIENT_SECRET"],
    "macrofactor": [],  # uploaded export files, no login
}

db.init()
app = FastAPI(title="Fitness Report")
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")
_sync_lock = threading.Lock()


def configured(name: str) -> bool:
    if name == "hevy_strava" and os.getenv("HEVY_API_KEY"):
        return False  # official Hevy API (Pro) takes over when a key is set
    if name == "macrofactor":  # "configured" once at least one export has been uploaded
        d = macrofactor_export.IMPORT_DIR
        return d.exists() and any(d.iterdir())
    return all(os.getenv(k) for k in REQUIRED_ENV[name])


def run_sync(names=None) -> dict:
    results = {}
    with _sync_lock:
        if any(configured(n) for n in names or SOURCES):
            with db.session() as c:  # first real sync replaces the demo dataset entirely
                if db.kv_get(c, "demo"):
                    for t in ("activities", "workouts", "workout_sets", "exercise_templates", "daily_health",
                              "nutrition", "weight", "steps", "soreness", "gear"):
                        c.execute(f"DELETE FROM {t}")
                    db.kv_set(c, "macrofactor.goals", None)
                    db.kv_set(c, "rpg.state", None)  # demo XP must not carry over
                    db.kv_set(c, "demo", False)
        for name in names or SOURCES:
            if not configured(name):
                results[name] = {"status": "not configured"}
                continue
            if name == "hevy_strava" and results.get("strava", {}).get("status") == "error":
                results[name] = {"status": "skipped", "error": "Strava sync failed"}
                continue
            try:
                results[name] = {"status": "ok", **SOURCES[name].sync()}
            except Exception as e:  # one broken source must not block the others
                traceback.print_exc()
                results[name] = {"status": "error", "error": str(e)}
            results[name]["at"] = datetime.now().isoformat(timespec="minutes")
        with db.session() as c:
            state = db.kv_get(c, "last_sync") or {}
            state.update(results)
            db.kv_set(c, "last_sync", state)
            if any(r["status"] == "ok" for r in results.values()):
                db.kv_set(c, "demo", False)
    return results


@app.on_event("startup")
def _auto_sync():
    hours = float(os.getenv("AUTO_SYNC_HOURS", 0) or 0)
    if hours > 0:
        def loop():
            while True:
                run_sync()
                time.sleep(hours * 3600)
        threading.Thread(target=loop, daemon=True).start()


@app.get("/", response_class=HTMLResponse)
def index():
    return FileResponse(FRONTEND / "index.html")


@app.get("/api/report")
def report(days: int = 180):
    return metrics.build(max(14, min(days, 730)))


@app.get("/api/status")
def status():
    with db.session() as c:
        last = db.kv_get(c, "last_sync") or {}
        strava_ok = bool(db.kv_get(c, "strava.token"))
    return {name: {"configured": configured(name), "last": last.get(name),
                   **({"connected": strava_ok} if name == "strava" else {})} for name in SOURCES}


@app.post("/api/sync")
def sync_all(source: str | None = None):
    if source and source not in SOURCES:
        raise HTTPException(404, "unknown source")
    return run_sync([source] if source else None)


@app.get("/auth/strava")
def strava_auth(request: Request):
    return RedirectResponse(strava.authorize_url(str(request.url_for("strava_callback"))))


@app.get("/auth/strava/callback", name="strava_callback")
def strava_callback(code: str | None = None, error: str | None = None):
    if error or not code:
        raise HTTPException(400, f"Strava authorisation failed: {error}")
    strava.exchange_code(code)
    run_sync(["strava"])
    return RedirectResponse("/")


class SorenessIn(BaseModel):
    date: str = Field(default_factory=lambda: date.today().isoformat())
    region: str
    side: str = "both"
    level: int = Field(ge=0, le=10)
    kind: str = "doms"
    note: str | None = None


@app.post("/api/macrofactor")
async def macrofactor_upload(request: Request):
    """Body = the raw export file; X-Filename header = its name. Stored, then all uploads re-imported."""
    name = request.headers.get("X-Filename", "export.xlsx")
    if not name.lower().endswith((".xlsx", ".csv", ".zip")):
        raise HTTPException(415, "Upload the MacroFactor export (.xlsx, .csv or .zip)")
    data = await request.body()
    if not data or len(data) > 20_000_000:
        raise HTTPException(413, "File empty or over 20 MB")
    days = macrofactor_export.parse(name, data)
    if not days:
        raise HTTPException(422, "No dated rows found. In MacroFactor use Data Export → Quick Export.")
    macrofactor_export.save_upload(name, data)
    return {"days": len(days), "first": min(days), "last": max(days), **run_sync(["macrofactor"])["macrofactor"]}


@app.get("/api/rpg")
def rpg_player():
    """Life RPG player data (callsign, certifications, revision log). Same shape as functions/api/rpg.js."""
    with db.session() as c:
        return db.kv_get(c, "rpg.player")


@app.put("/api/rpg")
async def rpg_player_save(request: Request):
    body = await request.json()
    if not isinstance(body, dict) or not isinstance(body.get("certs"), list) or not isinstance(body.get("revision"), list):
        raise HTTPException(422, "invalid player data")
    ids = {c.get("id") for c in body["certs"] if isinstance(c, dict)}
    for r in body["revision"]:
        if not isinstance(r, dict) or r.get("cert_id") not in ids or not isinstance(r.get("minutes"), int) or not 1 <= r["minutes"] <= 720:
            raise HTTPException(422, "invalid revision entry")
    for w in body.get("wishlist") or []:
        price = w.get("price") if isinstance(w, dict) else None
        if not isinstance(price, (int, float)) or not 0 <= price <= 100000 or not str(w.get("name", "")).strip():
            raise HTTPException(422, "invalid wish list item")
        if w.get("url") and not str(w["url"]).lower().startswith(("http://", "https://")):
            raise HTTPException(422, "wish list links must start with http:// or https://")
    for b in body.get("reward_bands") or []:
        if not isinstance(b, dict) or not 0 <= b.get("min", -1) <= b.get("max", -1):
            raise HTTPException(422, "invalid price band")
    for c in body.get("campaigns") or []:
        ok = isinstance(c, dict) and c.get("kind") in ("race", "exam") and str(c.get("start_date", "")) <= str(c.get("target_date", ""))
        if not ok or (c["kind"] == "race" and not 1 <= float(c.get("distance_km") or 0) <= 200) or (c["kind"] == "exam" and c.get("cert_id") not in ids):
            raise HTTPException(422, "invalid campaign")
        for q in c.get("custom") or []:
            if not isinstance(q, dict) or not isinstance(q.get("xp"), int) or not 50 <= q["xp"] <= 500:
                raise HTTPException(422, "invalid campaign quest")
    for a in body.get("assets") or []:
        if not isinstance(a, dict) or not str(a.get("name", "")).strip() or not re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", str(a.get("acquired", ""))):
            raise HTTPException(422, "invalid device")
    for v in (body.get("gear_prefs") or {}).values():
        if not isinstance(v, dict) or not 100 <= float(v.get("limit_km") or 0) <= 3000:
            raise HTTPException(422, "shoe limits must be 100-3000 km")
    body["updated_at"] = datetime.now().isoformat(timespec="seconds")
    with db.session() as c:
        db.kv_set(c, "rpg.player", body)
    return body


@app.get("/api/soreness")
def soreness_list(region: str | None = None):
    with db.session() as c:
        q = "SELECT * FROM soreness" + (" WHERE region = ?" if region else "") + " ORDER BY date DESC, id DESC LIMIT 500"
        return [dict(r) for r in c.execute(q, (region,) if region else ())]


@app.post("/api/soreness")
def soreness_add(s: SorenessIn):
    if s.side not in ("left", "right", "both") or s.kind not in ("doms", "tight", "pain", "injury"):
        raise HTTPException(422, "bad side or kind")
    with db.session() as c:
        cur = c.execute("INSERT INTO soreness(date, region, side, level, kind, note) VALUES (?,?,?,?,?,?)",
                        (s.date, s.region, s.side, s.level, s.kind, s.note))
        return {"id": cur.lastrowid}


@app.delete("/api/soreness/{sid}")
def soreness_delete(sid: int):
    with db.session() as c:
        c.execute("DELETE FROM soreness WHERE id = ?", (sid,))
    return {"ok": True}
