# Put the report on your phone: step-by-step

**Result:** a private web page at an address like `https://fitness-report.pages.dev`.
- It asks for your email and sends a one-time code. Only your email gets in.
- It refreshes itself from COROS, Strava and Hevy every 3 hours. MacroFactor comes from an export you upload once a week (Part I).
- It sits on your home screen like an app.

**Cost:** £0 (GitHub Free and Cloudflare Free plans).

**Time:** about 40 minutes. Do it on a computer, not your phone; there's a lot of copying and pasting.

**Your repository:** https://github.com/jamie-milne-98/fitness-report (private, so keep it that way)

> **Golden rule:** passwords and keys only ever go into the two **Secrets** screens described below (GitHub → Settings → Secrets, and Cloudflare). Never paste them into a file in the repository, an issue, or a commit.

> **No `.env` file is needed for this guide.** `.env.example` is only a blank template for people running the app on their own computer. Don't fill it in, and don't copy it to `.env.dev` or similar. Everything for the website goes into GitHub Secrets.

---

## Before you start: have these ready

- [ ] Cloudflare account (you already have one; the storage space for soreness is already created in it)
- [ ] GitHub account (`jamie-milne-98`)
- [ ] Hevy's **Strava integration** switched on (free, and yours already is; see Step 5)
- [ ] Your COROS login (email + password)
- [ ] The MacroFactor app on your phone (for the weekly export, Part I)
- [ ] Your Strava login

Open a notes app or text file on your computer to hold values **temporarily** while you work. **Delete it when you've finished.** Each time this guide says *"save as **NAME**"*, write the NAME and the value there.

---

## Part A: Cloudflare (10 min)

### Step 1: Find your Cloudflare Account ID
1. Go to https://dash.cloudflare.com and log in.
2. In the left menu, click **Workers & Pages**.
3. On the right-hand side of that page you'll see **Account ID** with a copy button.
   - It's also the long string in the browser address bar: `dash.cloudflare.com/`**`<this part>`**`/...`
4. Copy it and save as **CLOUDFLARE_ACCOUNT_ID**.

### Step 2: Create a Cloudflare API token
This lets GitHub upload the site and read/write the soreness storage, and nothing else.
1. Top-right of the Cloudflare dashboard: click the **person icon** → **My Profile**.
2. Left menu: **API Tokens** → **Create Token**.
3. You'll be offered templates (*Read all resources*, *Workers AI*, *Edit Cloudflare Workers*…). **Don't use any of them.** Choose **Start from scratch (custom)** (on older screens: **Create Custom Token** → **Get started**). The templates either can't deploy or give far more access than needed.
4. **Token name:** `fitness-report GitHub`
5. If asked whether to start with an **account**, **zone** or **user** policy, choose **Account policy** and select your account. Don't add zone or user policies; nothing here needs them.
   **Permissions**: add two rows (**+ Add more**, or a second account policy if the screen only allows one permission per policy):

   | 1st dropdown | 2nd dropdown | 3rd dropdown |
   |---|---|---|
   | Account | Cloudflare Pages | Edit |
   | Account | Workers KV Storage | Edit |

6. **Account Resources:** Include → *your account*.
   - **Zone Resources** (if shown): leave empty. **Client IP filtering:** leave blank, because GitHub's servers change IP. **TTL:** optional; if you set an end date, add a calendar reminder to replace the token before it expires.
7. Leave everything else as it is → **Continue to summary** → **Create Token**.
8. **Copy the token now.** Cloudflare only shows it once. Save as **CLOUDFLARE_API_TOKEN**.

### Step 3: Storage ID (already done)
I created the soreness storage (a "KV namespace" called `fitness-report`) in your account. Save this as **KV_NAMESPACE_ID**:
```
cff173c2518d44acb57312cbc302e42c
```
(You can see it under Workers & Pages → **KV** in the left menu, under Storage & Databases.)

---

## Part B: Collect your app keys (10 min)

### Step 4: MacroFactor (nothing to collect)
MacroFactor blocks logins from outside its own app, so there's no password to store. Instead you upload its official data export once a week, straight from the website (Part I). **If you already added `MACROFACTOR_EMAIL` / `MACROFACTOR_PASSWORD` secrets to GitHub, delete them now:** Settings → Secrets → click each → **Remove secret**.

### Step 5: Hevy (no Pro needed: it comes in through Strava)
Your Hevy workouts already post to Strava with every set in the description (e.g. *"Bench Press (Barbell) / Set 2: 80 kg x 8"*). The report reads them from there. **You don't need a Hevy key.**

1. Check it's still on: Hevy app → **Profile** → ⚙️ **Settings** → **Integrations** → **Strava** should be connected.
2. Keep logging in Hevy as normal. Each finished workout appears on Strava within a minute or two, and in the report at the next refresh.

What you lose compared with the paid Hevy API: RPE isn't included, and workouts from before you connected Strava won't appear. Warm-up sets aren't marked in the Strava text, so the report treats a set lighter than 60% of that exercise's top set, done before it, as a warm-up.

*If you ever buy Hevy Pro:* create a key at https://hevy.com/settings?developer and add it as the secret `HEVY_API_KEY`. The report then switches to the official Hevy API automatically.

### Step 6: COROS
1. Save your COROS login as **COROS_EMAIL** and **COROS_PASSWORD**.
2. Check it works by logging in at https://t.coros.com (COROS Training Hub).
3. Your account is UK-based, so the default server (Europe) is right and you don't need to set anything else.

### Step 7: Create a Strava "app"
Strava makes you register a small app to get API access. It's free and takes 2 minutes.
1. Go to https://www.strava.com/settings/api
2. Fill in:
   - **Application Name:** `Fitness Report`
   - **Category:** `Visualizer`
   - **Website:** `http://localhost`
   - **Authorization Callback Domain:** `localhost` ← must be exactly this
3. Agree to the terms → **Create**. It will ask for an icon: upload any image (e.g. `frontend/pwa/icon-512.png` from this repo).
4. On the app page, copy:
   - **Client ID** → save as **STRAVA_CLIENT_ID**
   - **Client Secret** (click *show*) → save as **STRAVA_CLIENT_SECRET**

### Step 8: Decide the allowed email
This is the **only** email that will be able to open the site. Save it as **ALLOWED_EMAIL**.

---

## Part C: Put everything into GitHub Secrets (5 min)

### Step 9: Add repository secrets
1. Open https://github.com/jamie-milne-98/fitness-report/settings/secrets/actions
2. Make sure the **Secrets** tab is selected.
3. For each row below: click **New repository secret**, type the **Name** exactly as shown (capitals and underscores matter), paste the value, then click **Add secret**.

- [ ] `CLOUDFLARE_ACCOUNT_ID`
- [ ] `CLOUDFLARE_API_TOKEN`
- [ ] `KV_NAMESPACE_ID`
- [ ] `COROS_EMAIL`
- [ ] `COROS_PASSWORD`
- [ ] `STRAVA_CLIENT_ID`
- [ ] `STRAVA_CLIENT_SECRET`
- [ ] `ALLOWED_EMAIL`

Once saved, GitHub never shows a secret's value again, not even to you. That's normal. To change one, click it and choose **Update**.

### Step 10: Optional settings (Variables, not secrets)
These aren't private. Only add them if you want to change the defaults. Same page → **Variables** tab → **New repository variable**:

| Name | Default if you skip it | Why you might change it |
|---|---|---|
| `MAX_HR` | `190` | Set your real max heart rate for better load and intensity numbers |
| `REST_HR` | median of your COROS resting HR | Usually leave it |
| `TZ_NAME` | `Europe/London` | Only if you move time zone |
| `COROS_API_HOST` | `teameuapi.coros.com` | Only if COROS login fails (try `teamapi.coros.com`) |
| `RPG_WEEKLY_KM` | `20` | Life RPG: the weekly running mission, in km |
| `RPG_WEEKLY_GYM` | `3` | Life RPG: the weekly gym-sessions mission |
| `RPG_STEPS` | `10000` | Life RPG: the daily steps directive |
| `RPG_START` | first day of data | Life RPG: a date (YYYY-MM-DD) before which no XP is awarded, if you'd rather start at level 1 |

The Life RPG needs no extra secrets. It keeps your XP ledger (`rpg_ledger`) and your certifications, revision log and wish list (`rpg_player`) in the same Cloudflare storage as the soreness log.

---

## Part D: Connect Strava (3 min, no laptop setup needed)

### Step 11: Approve the app in Strava
1. Copy this address, replace `YOUR_CLIENT_ID` with your **STRAVA_CLIENT_ID**, and open it in your browser:
   ```
   https://www.strava.com/oauth/authorize?client_id=YOUR_CLIENT_ID&response_type=code&redirect_uri=http://localhost&approval_prompt=force&scope=read,activity:read_all,profile:read_all
   ```
2. Click **Authorize**.
3. The browser goes to an address starting `http://localhost/?state=&code=...` and shows **"This site can't be reached"**. **That's expected.**
4. Copy the **whole address** from the address bar.

### Step 12: Hand the code to GitHub (within a few minutes, because the code expires)
1. Open https://github.com/jamie-milne-98/fitness-report/actions
2. Left list: **Connect Strava** → **Run workflow** (grey button on the right).
3. Paste the address from Step 11 into the box → **Run workflow**.
4. Refresh after ~30 seconds. Look for a **green tick**. If you click into the run, the last step says *"Strava connected for athlete …"*.
   - **Red cross?** The code probably expired or was already used. Repeat Steps 11–12.

The Strava token is now stored in Cloudflare and renews itself. You never handle it.

---

## Part E: First build (5 min)

### Step 13: Run the main workflow
1. https://github.com/jamie-milne-98/fitness-report/actions → left list **Build report** → **Run workflow** → **Run workflow**.
2. Wait 2–3 minutes for a **green tick**.
3. Click the run → **build** → open the step **Sync sources and build site**. You'll see one line per source:
   ```
   coros: ok
   strava: ok
   hevy: not configured        ← expected (no Hevy Pro)
   hevy_strava: ok             ← your gym workouts, read from Strava
   macrofactor: not configured ← expected until your first export upload (Part I)
   ```
   Strava only allows about 100 requests per 15 minutes, so the first sync fetches your most recent 80 workouts. The rest (you have ~130) arrive on the next scheduled run 3 hours later, or run the workflow again after 15 minutes. After that, each new workout is fetched once.
   Any `error` line names the problem. See **Troubleshooting** at the bottom. The site still deploys as long as at least one source works.

### Step 14: Find your site's address
1. Cloudflare dashboard → **Workers & Pages** → click **fitness-report**.
2. Note the address, normally `fitness-report.pages.dev`. If that name was already taken by someone else, it has extra letters. **Yours is `fitness-report-ei5.pages.dev`.** Use *your* address from here on.
3. Open it. You should see **"Not configured: Cloudflare Access settings are missing."**

   **That's correct.** The site refuses to show anything until the login in Part F is set up.

---

## Part F: Lock it to your email (10 min)

Cloudflare's newer dashboard calls this area **Cloudflare One** (formerly *Zero Trust*). Its left menu has sections like *Access controls*, *Team & Resources* and *Settings*.

> **Ignore "Team & Resources"** (Application library, Devices, Users). It's for companies managing staff and devices. You'll appear under *Users* automatically after your first login. Don't install the WARP device app; it isn't needed.

Your site address from Step 14 is used below. Yours is **`fitness-report-ei5.pages.dev`**.

### Step 15: Find your team domain
You won't be asked to choose a team name. Cloudflare creates one automatically.
1. Cloudflare dashboard → **Zero Trust** / **Cloudflare One**.
2. Left menu → **Settings** (near the bottom) → find **Team name and domain**. You can rename it here if you like.
3. Save the full domain, e.g. `something.cloudflareaccess.com` (no `https://`), as **ACCESS_TEAM_DOMAIN**.
   - If it asks you to choose a **plan** at any point, pick **Free** (£0, up to 50 users; it may ask for a card but won't charge it).

### Step 16: Email-code login (usually nothing to do)
**One-time PIN** (a code emailed to you) is on by default. Only if Step 21 doesn't offer an email code: go to **Settings → Authentication**, or **Integrations → Identity providers** on some layouts → **Login methods** → **Add** → **One-time PIN** → **Save**.

### Step 17: Create the login screen (start from the Pages project)
The usual *Create application* screen only offers domains you own, and `pages.dev` isn't one, so start from the Pages project instead.

**17a. Pages project settings**: main Cloudflare dashboard → **Workers & Pages** → **fitness-report** → **Settings**:
1. **Runtime → Fail open/closed**: click ✏️ → choose **Fail closed** → save. *(With "Fail open", if the site's code ever errors or hits the free daily limit, Cloudflare serves the page without the built-in login check. Closed means it shows an error instead.)*
2. **General → Preview access** → click **Restrict previews** → confirm. This creates an Access application, but only for preview addresses (`*.fitness-report-ei5.pages.dev`). As the card says, the main address is managed in Zero Trust. That's 17b.

**17b. Extend it to your main address**: **Cloudflare One / Zero Trust** → **Access controls** → **Applications**:
1. Open the application that was just created (named after `fitness-report`) → **Edit** / **Configure**.
2. In the **hostname / application domain** section, change `*.fitness-report-ei5.pages.dev` to **`fitness-report-ei5.pages.dev`**: clear the `*` subdomain box, or delete the `*.` if it's one field.
   - If there's an **Add hostname/domain** button, add `*.fitness-report-ei5.pages.dev` back as a second entry so previews stay protected too. If not, skip it; the site's own check still blocks preview addresses.
3. **Session duration:** **1 month**, so your phone isn't asked every day (the default is 24 hours). Two other settings can override this:
   - the **policy's** own session duration: set it to **Same as application session timeout** (step 4);
   - a **global session timeout** (Cloudflare One → **Settings → Authentication**): leave it unset, or set it to 1 month or longer.
   Keeping 24 hours is fine too; you'll just enter an email code once a day.
4. **Policies** (tab or section): exactly one rule:
   - **Action:** Allow
   - **Include** → **Emails** → your **ALLOWED_EMAIL**
   - **Session duration** on the policy: **Same as application session timeout**
   - Remove anything else, e.g. *Everyone*, an email domain, or a "login methods" group.
5. **Save**.

*Can't edit the hostname, or the screens look different?* Screenshot the application's edit page and ask Claude.

### Step 18: Copy the application's AUD tag
Cloudflare One → **Access controls** → **Applications** → your app → **Overview** / **Basic information** → copy **Application Audience (AUD) Tag** (a long hex string). Save as **ACCESS_AUD**.

### Step 19: Add the last two secrets to GitHub
https://github.com/jamie-milne-98/fitness-report/settings/secrets/actions → **New repository secret**:
- [ ] `ACCESS_TEAM_DOMAIN`, e.g. `something.cloudflareaccess.com` (no `https://`)
- [ ] `ACCESS_AUD`

### Step 20: Rebuild
Actions → **Build report** → **Run workflow**. Wait for the green tick.

### Step 21: Test the lock (don't skip this)
1. Open `https://fitness-report-ei5.pages.dev`. You get a **Cloudflare sign-in page** → enter your email → type the code from your inbox → the dashboard loads. ✅
2. Open the address in a **private/incognito window** → you should get the sign-in page, *not* the dashboard. ✅
3. In that private window, enter a **different email that you own** (so you can check its inbox).
   - Cloudflare will still say *"A code has been emailed to …"*. **That's normal.** It shows this for every address so strangers can't discover which emails are allowed.
   - The real test: **no email should arrive** in that inbox (check spam, wait 2–3 minutes). ✅
   - If a code *does* arrive, the policy is too broad. Open it and remove everything except **Include → Emails → your email** (watch for *Everyone* or an email domain like `gmail.com`). Even then, the site's own check would answer **Forbidden** to any email other than `ALLOWED_EMAIL`, but fix the policy anyway.

If step 2 shows your dashboard without asking you to sign in, **stop**. Re-check Step 17b.2 (the `*` probably wasn't removed). Don't worry if you see **"Forbidden"** or **"Not configured"** instead: that's the site's own lock working while Access is being set up.

---

## Part G: On your phone (2 min)

### Step 22: Add to home screen
- **iPhone:** open the address in **Safari** → sign in with the email code → tap **Share** (square with arrow) → **Add to Home Screen** → **Add**.
- **Android:** open in **Chrome** → sign in → **⋮** menu → **Add to Home screen**.

It opens full-screen. You'll be asked for an email code about once a month.

---

## Part H: Optional "Sync" button on the site (5 min)

Without this, the site still refreshes every 3 hours. This makes the **Sync** button start a refresh straight away, **and makes a MacroFactor upload show up within ~3 minutes instead of at the next scheduled refresh.** Recommended.

1. GitHub → your profile picture → **Settings** → bottom of left menu **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**.
2. Fill in:
   - **Name:** `fitness-report sync`
   - **Expiration:** 1 year (put a reminder in your calendar)
   - **Repository access:** **Only select repositories** → `fitness-report`
   - **Permissions**: there are two groups, **Repository permissions** and **Account permissions**. Use **Repository permissions** only:
     1. Click **Repository permissions** (or its **+ Add permissions** button). It only appears once a repository is selected above.
     2. Find **Actions** (search for it if there's a search box) and select it.
     3. In the dropdown next to **Actions**, choose **Read and write**.
     4. **Metadata: Read-only** is added automatically. That's required and fine. Leave everything else, including all Account permissions, untouched.
   - The summary before generating should show only **Actions: Read and write** and **Metadata: Read-only**, for `fitness-report`.
3. **Generate token** → copy it.
4. Add it as a repository secret named `GH_DISPATCH_TOKEN` (same Secrets page as before).
5. Run **Build report** once more so the site picks it up.

---

## Part I: Weekly MacroFactor export (2 min, once a week)

Pick a regular time, e.g. **Sunday evening**. The dashboard shows a reminder in *Insights* if your last upload is more than 8 days old.

### On your phone (easiest)
1. Open **MacroFactor** → **More** (bottom right) → **Data Management** → **Data Export**.
2. Choose **Quick Export**.
   - **Time frame:** *last 2 weeks* is plenty for weekly use. A little overlap is fine, because the newest upload wins for any day that appears twice. For your **first** upload, choose **All time** to load your history.
   - Include **Nutrition** (Workouts not needed).
3. Tap **Export**. When the share sheet appears, choose **Save to Files** (iPhone) or save it to Downloads (Android).
   - If MacroFactor emails the file instead: open the email and save the attachment to Files.
4. Open your dashboard (home-screen icon) → scroll to **Nutrition & body** → **Upload MacroFactor export** → pick the file.
5. You'll see *"MacroFactor export uploaded. The dashboard is rebuilding."* Reload after ~3 minutes (needs Part H; otherwise it appears at the next 3-hourly refresh).

### What it brings in
Daily calories, protein, carbs, fat, fibre, **your calorie and protein targets**, **MacroFactor's expenditure (TDEE) estimate**, scale weight, body fat (if logged) and steps.

### Good to know
- **Every upload is kept and merged**, so weekly 2-week exports build up your full history. Nothing is lost if you skip a week; just export a longer time frame next time.
- Uploaded wrong file? It's harmless if it isn't a MacroFactor export: the importer ignores files with no date column.
- The file goes only to your private Cloudflare storage, behind the same email login as the site.

---

## You're done: clean up
- [ ] **Delete the temporary notes file** with your keys in it.
- [ ] Bookmark https://github.com/jamie-milne-98/fitness-report/actions. That's where you'll see if a sync breaks.
- [ ] Optional: GitHub emails you when a scheduled run fails. Leave that on.

---

## Troubleshooting

| You see | Meaning | Fix |
|---|---|---|
| Site says **Not configured** | `ACCESS_TEAM_DOMAIN`, `ACCESS_AUD` or `ALLOWED_EMAIL` secret missing | Add them (Steps 8, 19), then rerun **Build report** |
| Site says **Forbidden** after signing in | The email you signed in with isn't `ALLOWED_EMAIL`, or the AUD tag is wrong | Check both secrets; the AUD must come from *this* app (Step 18) |
| Dashboard shows without signing in | Access isn't covering the main address | Step 17: remove the `*` from the domain |
| No gym data / `hevy_strava: ok` with `workouts: 0` | Hevy → Strava sync is off, or workouts are private-only to Hevy | Step 5: check Hevy → Settings → Integrations → Strava |
| `hevy_strava: skipped` | Strava itself failed that run | Fix the `strava:` error first |
| An exercise lands on the wrong muscle in the body map | The muscle is guessed from the exercise name | Add a rule in `backend/muscles.py` (or ask Claude) |
| `coros: error … login failed` | Wrong password or wrong region server | Check login at t.coros.com; try variable `COROS_API_HOST` = `teamapi.coros.com` |
| `coros: ok` but no HRV / resting HR | COROS's unofficial daily endpoint didn't return those fields for your account | Activities still work. Tell Claude and the parser can be adjusted |
| `strava: error … not connected` | Strava step not done or failed | Redo Steps 11–12 |
| Upload says *No dated rows found* | Wrong export type | In MacroFactor choose **Quick Export** (not a workout or program export) |
| Uploaded, but nutrition charts unchanged | The rebuild hasn't run yet, or the Sync button isn't set up (Part H) | Wait for the next 3-hourly refresh, or run **Build report** in GitHub Actions |
| `macrofactor: error …` in the footer | A file couldn't be read | Re-export with Quick Export and upload again |
| `Connect Strava` red cross | Code expired or already used | Redo Steps 11–12 quickly |
| Workflow fails at **Deploy** with an auth error | Cloudflare token missing a permission | Step 2: both permission rows, set to *Edit* |
| Soreness entries vanish | They're saved immediately; the map fades them out after ~4 days by design | See the **Soreness log** table at the bottom of the page |

**Changing a password later:** change it in the app, then update the matching GitHub secret. Nothing else stores it.

**Pausing everything:** Actions → **Build report** → **⋯** → **Disable workflow**.
