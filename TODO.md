# TODO and aspirations

Ideas for the Training Report, roughly in priority order. Tick items off as they're done.

---

## 1. My own calorie and food tracking (replace MacroFactor)

**Why:** MacroFactor blocks outside sign-ins, so nutrition currently arrives by a manual weekly export. That export has daily totals only, so no meal times. Owning the data removes the weekly step and unlocks meal-timing insights.

**Goal:** log food from my phone on the dashboard, using my own recipes, and have it feed every nutrition chart and insight automatically.

- [ ] **Food database**
  - [ ] Ingredients with nutrition per 100 g (calories, protein, carbs, fat, fibre, plus optional sugar/salt)
  - [ ] Barcode / name lookup via Open Food Facts (free, open data), with results saved into my own database
  - [ ] Custom foods I add by hand
- [ ] **Recipes**
  - [ ] Recipe = ingredients + grams, with a number of servings; nutrition per serving calculated automatically
  - [ ] Edit a recipe and past logs keep their original values (store a snapshot when logging)
  - [ ] "Batch cook" helper: total cooked weight → per-gram nutrition, so I can log by weighing a portion
- [ ] **Logging** (phone-first)
  - [ ] Quick log: recent and favourite foods, recipes, "same as yesterday's breakfast"
  - [ ] Time of each entry recorded automatically, which feeds Daily rhythm (eating window, last meal) and What moves your recovery
  - [ ] Meal labels (breakfast / lunch / dinner / snack / pre- or post-workout)
  - [ ] Water, caffeine and alcohol as optional tags, to test their effect on next-morning HRV
- [ ] **Targets and coaching**
  - [ ] Daily calorie / protein / carb / fat targets, with different targets for training, rest and long-run days
  - [ ] Adaptive expenditure (TDEE) estimate from intake + weight trend, similar to MacroFactor's approach
  - [ ] Weekly check-in: suggest target changes towards a weight goal
- [ ] **Migration:** import my full MacroFactor history (the existing export importer already reads it) so charts stay continuous
- [ ] **Tech:** Cloudflare D1 (SQLite, free tier) behind the same Cloudflare Access login; Pages Functions for the API; a logging screen in the dashboard
- [ ] Keep MacroFactor upload working until this is trusted

---

## 2. Sleep (removed for now)

**Why it's not in the dashboard:** COROS records sleep (score, stages, sleep window, sleep HR), but the unofficial COROS connection the site uses doesn't return it reliably, and COROS's partner API only exposes very limited sleep data. All sleep features were removed. The last version with them is in git history (commit `920e54e`, in `backend/analysis.py` and `frontend/app.js`) if they're worth reviving.

**Ways to unblock (pick one):**
- [ ] Apply for COROS's official API (COROS Open Platform / partner programme) and check what sleep fields it includes
- [ ] Apple Health / Google Health Connect: COROS syncs sleep there; an export app (e.g. Health Auto Export) could post sleep to the site on a schedule
- [ ] Manual: a quick "bedtime / wake time" entry on the dashboard each morning
- [ ] Re-check the unofficial COROS daily data occasionally in case sleep fields appear

**What to rebuild once sleep data exists:**
- [ ] Sleep duration tile, chart and readiness component
- [ ] Bedtime / wake-up consistency, weekend "social jet lag"
- [ ] Sleep bars on the Daily rhythm timeline (eating window → sleep)
- [ ] Last meal → bedtime gap (needs meal times too, see section 1)
- [ ] What moves your recovery: bedtime and sleep duration vs next-morning HRV / resting HR

---

## 3. Dashboard and analysis ideas

- [ ] **Per-second data** (Strava streams or COROS FIT files): true time in heart-rate zones, aerobic decoupling on long runs, cadence
- [ ] **Race predictions** from best efforts (Riegel formula) and a goal race countdown with a taper suggestion
- [ ] **Goals:** race date, target weight, strength targets (e.g. bench e1RM), with progress bars
- [ ] **Personal records feed:** new lift e1RM bests and run best efforts as they happen
- [x] **Shoe mileage** from Strava gear, with a replacement forecast (Hangar page)
- [ ] **Hangar:** a reminder (phone/email) when something moves to *Replace*; link replacements to the wish list so a new pair of shoes can be a reward
- [ ] **Planned vs actual:** compare COROS scheduled workouts with what I actually did
- [ ] **HRV-guided suggestion:** a daily "go hard / keep easy / rest" based on HRV vs baseline, form and soreness
- [ ] **Injury and soreness trends:** which regions keep coming back, and what training preceded them
- [ ] **Weekly summary** pushed to my phone or email (Sunday evening)
- [ ] **Food assessment and calorie reduction:**
  - [ ] Flag foods that are bad for me (high fat, e.g. a high share of calories from fat), with how often I eat them and how many calories they add
  - [ ] Suggest ways to cut calories: lower-fat swaps, smaller portions of the worst offenders, and the days or meals where I tend to overeat
  - [ ] Note: the MacroFactor export only has daily totals, so per-food flags need my own food logging (section 1); until then, work from daily fat and calorie totals
- [ ] Hevy RPE and real warm-up flags (needs Hevy Pro; the code switches over automatically when a key is added)
- [ ] Changes from my review of dashboard v2 (to add tomorrow)

---

## 4. Life RPG and certifications

The Command Deck and Certifications pages are live (see README, *Life RPG*). Ideas from here:

- [ ] **Certifications list:** replace the three example quests (AWS Cloud Practitioner, AZ-900, Security+) with the ones I actually want
- [ ] **Learning games, one per certification** (the "Training simulation" slot on each certification card):
  - [ ] Flashcard "asteroid" game: answer before the rock hits, spaced repetition decides which cards return
  - [ ] Scenario missions: a short story per exam domain (e.g. "the ship's network is down") with multiple-choice decisions
  - [ ] Timed mock-exam "boss fight" that unlocks when revision hours reach the study goal; score feeds an exam-readiness gauge
  - [ ] XP for games (capped, like revision) and a per-domain mastery map
- [ ] **Revision timer:** start/stop on the phone instead of typing minutes
- [x] **Level-up rewards:** wish list on the Rewards page, matched to milestone levels by price
- [ ] **Wish list:** add the things I actually want (the reward track only ever shows my own items)
- [x] **Seasonal campaigns:** a 6–8 week arc tied to a race or exam date, with its own quests
  - [ ] Campaign ideas: a pace goal for the race (from race predictions, section 3) and a mock-exam score quest once the boss fight exists
- [ ] **Food XP from the food assessment (section 3):** bonus XP for swapping a flagged high-fat food
- [ ] **Two-way sync with the gamify Claude Code plugin** (`~/.gamify/`), so coding sessions earn XP on the same board

---

## 5. Maintenance and tech debt

- [ ] **Branch previews:** let a branch deploy to a preview address (with the preview environment's settings) instead of replacing the live site, so changes can be tried safely
- [ ] **Run the tests in GitHub Actions** on every push (`tests/`)
- [ ] **MacroFactor export:** confirm the real column names from my first upload and add a test for that exact layout
- [ ] **COROS (unofficial):** watch for breakage; the build log shows the per-source status
- [ ] **Clean up old MacroFactor uploads** in Cloudflare storage (e.g. keep the last 12 months)
- [ ] **Token renewals:** the GitHub `GH_DISPATCH_TOKEN` expires after 1 year. Renew it and update the secret
- [ ] Delete the `dashboard-insights-v2` branch (merged)
