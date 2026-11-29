"""Cloud build, run by GitHub Actions: sync every source into a throwaway database, merge the soreness
entries stored in Cloudflare KV, and write the static site to ./site for Cloudflare Pages.

    python -m backend.cloud build           # needs the env vars listed in DEPLOY.md
    python -m backend.cloud strava-token    # locally, after /auth/strava: prints the refresh token to store as a secret

Never prints credentials."""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if len(sys.argv) > 1 and sys.argv[1] == "build":
    os.environ["FITNESS_DB"] = str(Path(tempfile.mkdtemp()) / "fitness.db")  # must precede db import

import httpx  # noqa: E402

from . import db  # noqa: E402

KV_URL = "https://api.cloudflare.com/client/v4/accounts/{acct}/storage/kv/namespaces/{ns}/values/{key}"


def _kv(method: str, key: str, value=None):
    acct, ns, tok = (os.getenv(k) for k in ("CLOUDFLARE_ACCOUNT_ID", "KV_NAMESPACE_ID", "CLOUDFLARE_API_TOKEN"))
    if not (acct and ns and tok):
        return None
    url = KV_URL.format(acct=acct, ns=ns, key=key)
    headers = {"Authorization": f"Bearer {tok}"}
    if method == "GET":
        r = httpx.get(url, headers=headers, timeout=30)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()
    r = httpx.put(url, headers=headers, content=json.dumps(value), timeout=30)
    r.raise_for_status()


def build() -> int:
    from . import export
    from .app import run_sync

    db.init()
    # Strava rotates refresh tokens, so the current one lives in KV; the secret only seeds it.
    strava_tok = _kv("GET", "strava_token")
    if not strava_tok and os.getenv("STRAVA_REFRESH_TOKEN"):
        strava_tok = {"access_token": "", "refresh_token": os.environ["STRAVA_REFRESH_TOKEN"], "expires_at": 0}
    if strava_tok:
        with db.session() as c:
            db.kv_set(c, "strava.token", strava_tok)

    # Hevy-via-Strava: workouts already parsed are cached in KV so each is fetched from Strava only once
    hevy_cache = _kv("GET", "hevy_strava_cache") or {}
    with db.session() as c:
        db.kv_set(c, "hevy_strava.cache", hevy_cache)

    results = run_sync()
    for name, r in results.items():
        print(f"{name}: {r['status']}" + (f" ({r['error']})" if r.get("error") else ""))
    if not any(r["status"] == "ok" for r in results.values()):
        print("No source synced; keeping the previous deployment.")
        return 1

    with db.session() as c:
        new_tok = db.kv_get(c, "strava.token")
        for s in _kv("GET", "soreness") or []:
            c.execute("INSERT INTO soreness(id, date, region, side, level, kind, note, created_at) VALUES (?,?,?,?,?,?,?,?)",
                      (s["id"], s["date"], s["region"], s.get("side", "both"), s["level"], s.get("kind", "doms"),
                       s.get("note"), s.get("created_at")))
    with db.session() as c:
        new_cache = db.kv_get(c, "hevy_strava.cache") or {}
    if new_cache != hevy_cache:
        _kv("PUT", "hevy_strava_cache", new_cache)
    if new_tok and new_tok != strava_tok:
        _kv("PUT", "strava_token", new_tok)

    site = ROOT / "site"
    shutil.rmtree(site, ignore_errors=True)
    (site / "static").mkdir(parents=True)
    (site / "index.html").write_text(export.build_html(cloud=True))
    shutil.copytree(ROOT / "frontend" / "pwa", site / "static" / "pwa")
    (site / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    print("site built")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "build":
        sys.exit(build())
    elif cmd == "strava-exchange":
        # One-time Strava connection from GitHub Actions: swap the browser code for tokens, store them in KV.
        from .sources import strava
        code = os.getenv("STRAVA_AUTH_CODE", "").strip()
        if "code=" in code:  # accept the whole redirected URL too
            code = code.split("code=", 1)[1].split("&", 1)[0]
        if not code:
            sys.exit("STRAVA_AUTH_CODE is empty")
        db.init()
        strava.exchange_code(code)
        with db.session() as c:
            tok = db.kv_get(c, "strava.token")
            athlete = db.kv_get(c, "strava.athlete") or {}
        if _kv("PUT", "strava_token", tok) is None and not os.getenv("KV_NAMESPACE_ID"):
            sys.exit("Cloudflare KV settings missing; token not stored")
        print(f"Strava connected for athlete {athlete.get('firstname', '')}. Token stored in Cloudflare KV.")
    elif cmd == "strava-token":
        db.init()
        with db.session() as c:
            tok = db.kv_get(c, "strava.token")
        print(tok["refresh_token"] if tok else "Not connected: run the app locally and open /auth/strava first.")
    else:
        print(__doc__)
