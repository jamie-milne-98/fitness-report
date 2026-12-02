# Training Report · My Odyssey

**My Odyssey** is the dashboard's look: a futuristic, starfield-themed **life RPG** on top of the training report. You earn XP for runs, gym sessions, hitting protein, staying under your calories and revising for certifications; you level up, keep a streak, work through a main quest line and unlock hidden achievements. See [Life RPG](#life-rpg).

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
| **Strava** | Official API v3, OAuth. Create an app at strava.com/settings/api with callback domain `localhost`, then open **http://localhost:8000/auth/strava** once | All activities (runs, rides, walks, anything not recorded on COROS), and your **shoes and bikes** with lifetime distance (`/athlete` + `/gear/{id}`, needs the `profile:read_all` scope the sign-in already asks for) | Official. Note Strava's API terms restrict some uses of the data; personal dashboards are fine |
| **COROS** | **Unofficial.** COROS only offers a partner API (you have to apply). This uses the same login and endpoints as the COROS Training Hub website | Activities with COROS training load; daily resting HR, HRV, fatigue/fitness indices and VO₂max where your account exposes them | Can break without notice. Raw payloads are stored so parsing can be fixed |
| **MacroFactor** | **Export upload.** MacroFactor blocks sign-ins from outside its own app, so you upload its official *Quick Export* (xlsx/csv/zip) about weekly via the dashboard's Nutrition card. Columns are matched by meaning, and all uploads are merged | Daily calories/macros/fibre, calorie & protein targets, expenditure (TDEE), scale weight, body fat, steps | Official export; manual weekly step |

**MacroFactor history:** an earlier version signed in with your MacroFactor password using a Python port of the unofficial [`macro-factor-api`](https://docs.rs/crate/macro-factor-api/latest) crate. MacroFactor now only accepts sign-ins from its own app, so that was removed in favour of the export upload. A future option is a recipe/food database of your own (see *Good next additions*).

**Duplicates:** COROS usually auto-uploads to Strava, so the same run arrives twice. Sessions that start within 3 minutes of each other are merged, preferring COROS because it has training load. Strength sessions recorded on the watch are dropped when a Hevy workout starts within 30 minutes, because Hevy has the set detail.

## What's on the dashboard

1. **Headline tiles** with sparklines: fitness, form, 7-day run km and working sets, HRV, resting HR, weight trend, calories, protein (g/kg), VO₂max, steps.
2. **Readiness** (0–100): an openly calculated average of HRV vs 4-week baseline, resting HR vs baseline, form and your logged soreness. Each component is shown with its own score.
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
11. **Recovery**: HRV and resting HR (daily + 7-day average).
12. **Nutrition & body**: calories and protein against your MacroFactor targets, with MacroFactor's expenditure (TDEE) line; scale weight with a smoothed trend. Upload button and last-upload status on the card.
13. Tables of recent runs and the soreness log.

### Deeper analysis (`backend/analysis.py`)
14. **This week**: scorecard of runs, distance, gym sessions, sets, rest days, HRV, resting HR, calories, protein and steps vs last week and your 4-week average (totals compared at this week's pace).
15. **Daily rhythm**: heatmaps of when you start runs and gym sessions; eating window, typical last-meal time and protein-rich meals per day; a 30-day eating-window timeline.
16. **What moves your recovery**: compares your own days (e.g. trained after 7pm vs earlier, later vs earlier last meal, higher vs lower protein/carbs/load/steps) against next-morning HRV and resting HR. Shows size, strength and number of days; associations, not proof.
17. **Running quality**: easy-running share (80/20), longest run as a share of the week, training monotony, rest days and streaks, and hard/long runs scheduled the day of or after leg sessions.
18. **Training balance**: weekly sets per muscle against the 10–20 set guideline; pull:push, hamstring:quad and lower:upper ratios; per-lift status (progressing / holding / stalled / regressing) with %/month trend.
19. **Fuelling**: calories and macros on training vs rest vs long-run days, target hit rates, logging gaps, and intake-vs-expenditure prediction vs your actual weight trend.

**Data these need:** meal times need a MacroFactor export that includes the food log with times. Everything else uses data already synced. Sections with missing data explain what's needed instead of showing blanks. Sleep tracking isn't included (see [TODO.md](TODO.md)).

Everything computed rather than measured is labelled in the page footer.

## Life RPG

The game model (levels and titles, an XP ledger, weekly missions with a bonus chest, a chapter-by-chapter main quest line, streaks and hidden achievements) is ported from [gamify](https://github.com/defmylife/gamify) by defmylife (MIT licence). gamify awards XP for Claude Code sessions; here XP comes from your own data, and nothing needs Claude Code to run.

**Pages:** Command Deck (level, XP, streak, daily directives, weekly missions, main quests, mission log, achievements, next reward) · Training · Recovery (readiness, body map) · Nutrition · Certifications · Rewards (wish list) · Hangar (device and shoe health).

| Earns XP | How much |
|---|---|
| Run | 10 + 2 per km (max 60 a day) |
| Gym session | 25 each (max 2 a day) |
| Other training, 20+ min | 10 |
| 10,000+ steps | 10 |
| Food logged · protein target hit · under calorie target (with 60%+ of it logged) · both targets | 5 · 20 · 20 · +10 |
| Weekly missions: run 20 km · 3 gym sessions · protein on 5 days · under calories on 5 days · a rest day | 100 · 75 · 75 · 75 · 25, plus 150 for all five |
| Revision for a certification | 1 per minute, up to 240 a day |
| Certification passed | 1,000 |
| Seasonal campaign quests | 150–500 each (your own quests 50–200), +500 for winning the campaign |
| Main quests and achievements | 50–1,000 each |

**Levels are exponential:** up to level 15 each level needs 20% more XP than the one before; after that the growth slows to 2% a level so the top levels stay reachable. Level 2 = 500 XP, level 5 ≈ 2,700, level 10 ≈ 10,400, level 15 ≈ 29,600, level 20 ≈ 58,000, level 30 ≈ 124,000, level 50 ≈ 302,000, level 100 ≈ 1.2 million (roughly 30 years at 40,000 XP a year). The more the app tracks, the more XP there is to earn, so the curve keeps levels meaningful. The streak counts days you trained, hit a food target or revised.

**Rewards (wish list):** add things you want to buy on the Rewards page. Every 5th level is a reward milestone with a price band; your earliest-added wish takes the first free milestone whose band covers its price, one item per milestone. Only items you added ever appear. Levels ending in 0 take bigger treats than the 5s around them, and 10, 25, 50 and 100 are landmark levels with the biggest. Default bands (editable on the page):

| Level | 5 | 10 ★ | 15 | 20 | 25 ★ | 30 | 35 | 40 | 45 | 50 ★ | … | 100 ★ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| £ | 0–15 | 30–50 | 10–20 | 40–60 | 75–100 | 50–75 | 20–30 | 60–90 | 25–40 | 150–250 | … | 300–500 |

When you reach a milestone the Command Deck shows the reward; mark it bought once you've treated yourself.

**Seasonal campaigns:** on the Command Deck, plan a 6–8 week campaign ending on a race or an exam date. It starts that many weeks before the date (or today, if sooner) and builds its own quests, scored from your data:

- *Race:* total km (weeks × weekly target) · one long run (75% of race distance for a half or longer, capped at 32 km; 120% for shorter races) · 3 runs a week in all but two weeks · one gym session per week · protein target on 60% of days · a taper (race week at most 70% of an average week) · race day (a run of at least 95% of the distance within a day of the date).
- *Exam:* the certification's study-hour goal · revision on 3 days a week · a final push in the last two weeks · training on 2 days a week · passing it (within a week of the date).

Add your own quests (+50/100/200 XP) and tick them off. Finish every quest to win the campaign (+500 XP and the *Season Champion* achievement). Ended campaigns go to the archive; removing a campaign removes its XP.

## Hangar

A health check on the things you own, with a best guess at when each needs replacing:

- **Devices** are judged by age against a typical lifespan for their type: laptop and tablet 5–7 years, phone, watch and headphones 3–5, console 6–9. Under 60% of the low end is *Nominal*, then *Monitor*, *Plan replacement* inside the window and *Replace* past it; the best guess is the middle of the window. A year alone counts from mid-year. Set an expected life on a device to override its type. Seeded with Mac (13-inch MacBook Pro 2020, Intel; its last macOS is Sequoia 15), Phone (iPhone 15 128 GB, 2025), Watch (2025), PS5 (2021) and iPad (2020); add, edit or mark devices replaced on the page.
- **Running shoes** come from Strava gear at each sync. Wear is distance against a limit (default 700 km, editable per shoe); the best guess projects the date it hits the limit from your last 8 weeks of km on that shoe. Retire a shoe in Strava and it moves to the retired list.

Devices and shoe limits are saved with the RPG player data (`/api/rpg`).

**How it's stored:** `backend/rpg.py` turns synced data into a daily and weekly XP ledger at every build and keeps it (SQLite locally, Cloudflare KV `rpg_ledger` when hosted), so XP isn't lost when old data leaves the 1-year window. The last 21 days are recalculated each build, so a late MacroFactor upload backdates XP. Certifications, revision, the wish list and price bands are saved through `/api/rpg` (KV `rpg_player`) and count straight away. Targets are adjustable with the `RPG_*` variables in [DEPLOY.md](DEPLOY.md) Step 10.

## Commands

```bash
python -m backend.demo            # reseed demo data
python -m backend.demo --clear    # wipe all data
python -m backend.export out.html # single-file offline snapshot (open it anywhere, even on your phone)
curl -X POST "localhost:8000/api/sync?source=hevy"   # sync one source
```

API: `GET /api/report?days=365`, `GET/PUT /api/rpg`, `GET/POST /api/soreness`, `DELETE /api/soreness/{id}`, `POST /api/sync`, `GET /api/status`.

## Layout

```
backend/
  app.py            FastAPI app, sync orchestration, soreness API
  db.py             SQLite schema (data/fitness.db)
  metrics.py        load, fitness/fatigue, e1RM, muscle volume, readiness, insights
  rpg.py            Life RPG: XP ledger, weekly missions, milestones
  sources/          coros.py · strava.py · hevy.py · hevy_strava.py · macrofactor_export.py
  demo.py           synthetic data
  export.py         static HTML snapshot
  cloud.py          GitHub Actions build for the hosted version
functions/          Cloudflare Pages functions: login check, soreness API, RPG player API, sync button
.github/workflows/  scheduled sync + deploy
frontend/           index.html · app.js · rpg.js (Command Deck, campaigns, Certifications, Rewards) · hangar.js · space.js (starfield)
                    · bodymap.js · styles.css · vendor/chart.js (bundled, works offline)
```

## Ideas and next steps

See [TODO.md](TODO.md).
