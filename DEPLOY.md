# Put the report on your phone (free, private)

```
GitHub Actions (every 3 h)  ──sync──▶  COROS · Strava · Hevy · MacroFactor
        │ builds the page
        ▼
Cloudflare Pages  ◀── Cloudflare Access (only your email, one-time code)
        │                + a built-in check that refuses everything if Access is off
        ▼
Your phone: "Add to Home Screen". Soreness you log is saved in Cloudflare KV.
```

Everything here is on free plans: GitHub private repo + 2,000 Actions minutes a month (this uses about 500), Cloudflare Pages, Workers KV, and Zero Trust Free (up to 50 users). Cloudflare may ask for a payment card when you pick the Zero Trust Free plan. It isn't charged on that plan.

**Where your credentials live:** only in encrypted GitHub Actions secrets and Cloudflare's encrypted project settings. They never go in the repository: `.env`, `data/`, `wrangler.toml` and `site/` are all git-ignored, and the workflow prints no secrets. Keep the repository **private** anyway, because your training data is personal.

---

## 1. Cloudflare API token

Cloudflare dashboard → My Profile → **API Tokens** → Create Token → *Custom token*:
- Account → **Cloudflare Pages** → Edit
- Account → **Workers KV Storage** → Edit

Also copy your **Account ID** (dashboard home → right-hand side, or the URL).

The KV namespace `fitness-report` already exists. Its ID is `cff173c2518d44acb57312cbc302e42c`.

## 2. Strava refresh token (one time)

On your computer:

```bash
./run.sh
```

1. Put `STRAVA_CLIENT_ID` and `STRAVA_CLIENT_SECRET` in `.env` (callback domain `localhost` in your Strava app).
2. Open http://localhost:8000/auth/strava and approve.
3. Print the token to copy into the next step:

```bash
python -m backend.cloud strava-token
```

After that the cloud job keeps the latest token in KV itself (Strava rotates them).

## 3. GitHub secrets

Repository → Settings → Secrets and variables → Actions → **New repository secret**:

| Secret | Value |
|---|---|
| `CLOUDFLARE_API_TOKEN` | from step 1 |
| `CLOUDFLARE_ACCOUNT_ID` | from step 1 |
| `KV_NAMESPACE_ID` | `cff173c2518d44acb57312cbc302e42c` |
| `HEVY_API_KEY` | hevy.com → Settings → Developer (Hevy Pro) |
| `STRAVA_CLIENT_ID`, `STRAVA_CLIENT_SECRET` | strava.com/settings/api |
| `STRAVA_REFRESH_TOKEN` | from step 2 |
| `COROS_EMAIL`, `COROS_PASSWORD` | your COROS login |
| `MACROFACTOR_EMAIL`, `MACROFACTOR_PASSWORD` | your MacroFactor login |
| `ALLOWED_EMAIL` | the one email allowed to view the site |

Optional **Variables** tab (not secret): `COROS_API_HOST` (default `teameuapi.coros.com`; US accounts use `teamapi.coros.com`), `TZ_NAME` (default `Europe/London`), `MAX_HR`, `REST_HR`.

## 4. First run

Actions tab → **Build report** → Run workflow. This creates the Cloudflare Pages project and deploys it.

Then open Cloudflare → Workers & Pages → `fitness-report` to see its address, e.g. `fitness-report.pages.dev`. If that name was taken, it will have a suffix. **The site answers "Not configured" (503) until step 5 is done.** This is deliberate: it fails closed.

## 5. Lock it to you (Cloudflare Access)

Cloudflare dashboard → **Zero Trust**:
1. Pick a team name and the **Free** plan.
2. Settings → Authentication: make sure **One-time PIN** is enabled (it emails you a code; no password to manage).
3. Access → Applications → **Add an application** → *Self-hosted*:
   - Application domain: `fitness-report.pages.dev`. Add a second domain `*.fitness-report.pages.dev` to cover preview URLs. Use your actual subdomain from step 4.
   - Session duration: **1 month**, so your phone isn't asked every day.
   - Policy: Action **Allow**, Include → **Emails** → your email.
4. Open the application → Overview → copy the **Application Audience (AUD) Tag**.

Add two more GitHub secrets:

| Secret | Value |
|---|---|
| `ACCESS_TEAM_DOMAIN` | `<your-team>.cloudflareaccess.com` |
| `ACCESS_AUD` | the AUD tag |

Run the workflow again. Now open the site: you'll get a Cloudflare login page, enter your email, then type the code that's emailed to you.

**Check that it's locked:** open the address in a private window, or on someone else's phone. You should get the Cloudflare login, and a code sent to any other email address should be refused.

## 6. On your phone

Open the site in Safari (iPhone) → Share → **Add to Home Screen**. On Android, use Chrome → ⋮ → **Add to Home screen**. It opens full-screen like an app.

## 7. Optional: "Sync" button on the site

GitHub → Settings → Developer settings → **Fine-grained tokens** → Generate. Limit it to this repository only, with Permissions → **Actions: Read and write**. Save it as the GitHub secret `GH_DISPATCH_TOKEN`. Without it, the site still refreshes every 3 hours and the button shows "not configured".

---

**Notes**
- Soreness you log on the site shows on the map immediately. It counts towards readiness and insights after the next 3-hourly rebuild.
- If one source fails (e.g. COROS changes its unofficial API), the others still update and the error appears in the page footer. If *every* source fails, the previous version stays up.
- To rotate a password: change it in the app, then update the GitHub secret. Nothing else stores it.
