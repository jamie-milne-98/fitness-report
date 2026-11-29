# Training Report

A self-hosted dashboard that pulls your **COROS**, **Strava**, **Hevy** and **MacroFactor** data into one SQLite file (APIs where available, MacroFactor's own export file otherwise) and shows gym, running, recovery and nutrition together. It also has a clickable body map for logging soreness and pain.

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
| **MacroFactor** | **Export upload.** MacroFactor blocks sign-ins from outside its own app, so you upload its official *Quick Export* (xlsx/csv/zip) about weekly via the dashboard's Nutrition card. Columns are matched by meaning, and all uploads are merged | Daily calories/macros/fibre, calorie & protein targets, expenditure (TDEE), scale weight, body fat, steps | Official export; manual weekly step |

**MacroFactor history:** an earlier version signed in with your MacroFactor password using a Python port of the unofficial [`macro-factor-api`](https://docs.rs/crate/macro-factor-api/latest) crate. MacroFactor now only accepts sign-ins from its own app, so that was removed in favour of the export upload. A future option is a recipe/food database of your own (see *Good next additions*).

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
12. **Nutrition & body**: calories and protein against your MacroFactor targets, with MacroFactor's expenditure (TDEE) line; scale weight with a smoothed trend. Upload button and last-upload status on the card.
13. Tables of recent runs and the soreness log.

### Deeper analysis (`backend/analysis.py`)
14. **This week**: scorecard of runs, distance, gym sessions, sets, rest days, sleep, HRV, resting HR, calories, protein and steps vs last week and your 4-week average (totals compared at this week's pace).
15. **Daily rhythm**: heatmaps of when you start runs and gym sessions; bedtime and wake-up consistency, weekend "social jet lag"; eating window, last meal → bed gap and protein-rich meals per day; a 30-day timeline of eating window then sleep.
16. **What moves your recovery**: compares your own days (e.g. trained after 7pm vs earlier, later vs earlier last meal, higher vs lower protein/carbs/load/steps, later bedtime) against next-morning HRV, that night's sleep and next-morning resting HR. Shows size, strength and number of days; associations, not proof.
17. **Running quality**: easy-running share (80/20), longest run as a share of the week, training monotony, rest days and streaks, and hard/long runs scheduled the day of or after leg sessions.
18. **Training balance**: weekly sets per muscle against the 10–20 set guideline; pull:push, hamstring:quad and lower:upper ratios; per-lift status (progressing / holding / stalled / regressing) with %/month trend.
19. **Fuelling**: calories and macros on training vs rest vs long-run days, target hit rates, logging gaps, and intake-vs-expenditure prediction vs your actual weight trend.

**Data these need:** sleep times come from COROS if your account's daily data includes them. The build log prints the field names COROS returns, so this can be checked. Meal times need a MacroFactor export that includes the food log with times. Everything else uses data already synced. Sections with missing data explain what's needed instead of showing blanks.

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
  sources/          coros.py · strava.py · hevy.py · hevy_strava.py · macrofactor_export.py
  demo.py           synthetic data
  export.py         static HTML snapshot
  cloud.py          GitHub Actions build for the hosted version
functions/          Cloudflare Pages functions: login check, soreness API, sync button
.github/workflows/  scheduled sync + deploy
frontend/           index.html · app.js · bodymap.js · styles.css · vendor/chart.js (bundled, works offline)
```

## Good next additions

- **Your own food & recipe database** (planned): store recipes and ingredients in SQLite/KV, log meals from the dashboard, and replace the weekly MacroFactor export.

- **Per-second streams** (Strava `/activities/{id}/streams`, or COROS FIT files) for true time-in-HR-zone and aerobic decoupling on long runs.
- **Race predictions** from best efforts (Riegel formula).
- **Shoe mileage** from Strava gear.
- **Correlations**: next-day HRV vs late meals, or soreness vs protein.
