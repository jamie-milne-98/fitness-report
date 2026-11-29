# Training Report

A self-hosted dashboard that pulls your **COROS**, **Strava**, **Hevy** and **MacroFactor** data into one SQLite file through their APIs and shows gym, running, recovery and nutrition together. It also has a clickable body map for logging soreness and pain.

It doesn't depend on Claude or MCP. It runs on your machine, syncs on a schedule, and can export a single offline HTML file.

**Want it on your phone, privately, for free?** See [DEPLOY.md](DEPLOY.md). GitHub Actions syncs every 3 hours and Cloudflare Pages hosts it behind a login that only accepts your email.

## Quick start

```bash
./run.sh
```

Open http://localhost:8000. The first run loads **demo data** so you can explore the dashboard. Put your keys in `.env` (created from `.env.example`) and press **Sync**. The first real sync replaces the demo data.

## Data sources

| Source | How | What it gives the report | Stability |
|---|---|---|---|
| **Hevy (default, free)** | Via Strava. Hevy's free Strava integration writes every set into the Strava activity description; `sources/hevy_strava.py` parses it, and `muscles.py` maps exercise names to muscle groups | Workouts, sets, reps, weight (no RPE; warm-ups inferred) | Relies on Hevy's description format |
| **Hevy (optional, Pro)** | Official API, `api-key` header, key from hevy.com → Settings → Developer. Used automatically when `HEVY_API_KEY` is set | Adds RPE, real warm-up flags and Hevy's own muscle tags | Official |
| **Strava** | Official API v3, OAuth. Create an app at strava.com/settings/api with callback domain `localhost`, then open **http://localhost:8000/auth/strava** once | All activities (runs, rides, walks, anything not recorded on COROS) | Official. Note Strava's API terms restrict some uses of the data; personal dashboards are fine |
| **COROS** | **Unofficial.** COROS only offers a partner API (you have to apply). This uses the same login and endpoints as the COROS Training Hub website | Activities with COROS training load; daily resting HR, HRV, fatigue/fitness indices and VO₂max where your account exposes them | Can break without notice. Raw payloads are stored so parsing can be fixed |
| **MacroFactor** | **Unofficial.** Python port of the read calls in the [`macro-factor-api`](https://docs.rs/crate/macro-factor-api/latest) Rust crate (Firebase sign-in, then Firestore reads). Set a password on your account in the app first | Daily calories/macros/fibre, calorie & protein targets per weekday, TDEE, scale weight & body fat, steps | Can break if MacroFactor changes its schema |

**Why the MacroFactor client is ported to Python rather than calling the crate:** it keeps the app to one language and one process. The crate is a thin Firestore client, and its document layout (`nutrition/{year}`, `scale/{year}`, `steps/{year}` keyed by `MMDD`, plus `planner` on the user document) is mirrored exactly in `backend/sources/macrofactor.py`. After the first sign-in only a refresh token is kept (in `data/fitness.db`). You can remove the password from `.env` after that.

**Duplicates:** COROS usually auto-uploads to Strava, so the same run arrives twice. Sessions that start within 3 minutes of each other are merged, preferring COROS because it has training load. Strength sessions recorded on the watch are dropped when a Hevy workout starts within 30 minutes, because Hevy has the set detail.

## What's on the dashboard

1. **Headline tiles** with sparklines: fitness, form, 7-day run km and working sets, HRV, resting HR, sleep, weight trend, calories, protein (g/kg), VO₂max, steps.
2. **Readiness** (0–100): an openly calculated average of HRV vs 4-week baseline, resting HR vs baseline, sleep, form and your logged soreness. Each component is shown with its own score.
3. **Insights**: rules applied to your data. They cover load spikes (acute:chronic ratio > 1.5), running volume jumps above 30% week on week, protein under 1.6 g/kg, a muscle that is sore *and* heavily trained, pain logged as pain rather than DOMS, the same pain recurring 3+ times in 30 days, major muscle groups trained lightly this week, and HRV suppressed 3 days running.
4. **Body map** (front + back, left/right). Tap a muscle or joint to log **sore / tight / pain / injury**, 0–10, with a date and notes. The panel shows how many sets hit that muscle in the last 72 h and 7 days, and how far you've run in the last 72 h, so you can see what caused it. Layers:
   - *Soreness*: entries fade over about 4 days. Pain or injury in the last 7 days gets a dashed red outline.
   - *Sets · 7 days / 28 days*: training volume per muscle from Hevy (primary muscle = 1 set, secondary = 0.5).
   - Running regions are included (knee, shin, ankle/Achilles, foot, hip flexors) because they are where runners usually get hurt.
5. **Training load**: daily load stacked as run / gym / other, with fitness (42-day) and fatigue (7-day) curves, plus a **form** chart with overreaching / productive / fresh bands.
6. **Consistency calendar**: 26 weeks of daily load.
7. **Weekly running km** and **weekly working sets**, side by side.
8. **Run intensity distribution** (easy / moderate / hard minutes per week), to check that most running is easy.
9. **Aerobic efficiency**: speed per heartbeat for each run, plus a trend line. It rises as aerobic fitness improves.
10. **Strength**: estimated 1RM trend per top lift, with best set and % change.
11. **Recovery**: HRV, resting HR (daily + 7-day average) and sleep against 8 h.
12. **Nutrition & body**: calories and protein against MacroFactor targets; scale weight with a smoothed trend.
13. Tables of recent runs and the soreness log.

Everything computed rather than measured is labelled in the page footer.

## Commands

```bash
python -m backend.demo            # reseed demo data
python -m backend.demo --clear    # wipe all data
python -m backend.export out.html # single-file offline snapshot (open it anywhere, even on your phone)
curl -X POST "localhost:8000/api/sync?source=hevy"   # sync one source
```

API: `GET /api/report?days=365`, `GET/POST /api/soreness`, `DELETE /api/soreness/{id}`, `POST /api/sync`, `GET /api/status`.

## Layout

```
backend/
  app.py            FastAPI app, sync orchestration, soreness API
  db.py             SQLite schema (data/fitness.db)
  metrics.py        load, fitness/fatigue, e1RM, muscle volume, readiness, insights
  sources/          coros.py · strava.py · hevy.py · macrofactor.py
  demo.py           synthetic data
  export.py         static HTML snapshot
  cloud.py          GitHub Actions build for the hosted version
functions/          Cloudflare Pages functions: login check, soreness API, sync button
.github/workflows/  scheduled sync + deploy
frontend/           index.html · app.js · bodymap.js · styles.css · vendor/chart.js (bundled, works offline)
```

## Good next additions

- **Per-second streams** (Strava `/activities/{id}/streams`, or COROS FIT files) for true time-in-HR-zone and aerobic decoupling on long runs.
- **Race predictions** from best efforts (Riegel formula).
- **Shoe mileage** from Strava gear.
- **Correlations**: next-day HRV vs late meals, or soreness vs protein.
