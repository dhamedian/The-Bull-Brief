# Your steps (things only you can do)

Everything here needs your logins, so the code can't do it for you. Do them **in order**.
Each step says how you'll know it worked.

## Right now (Dec 18): deploy the Worker fix (10 min, once)

**Why:** on Friday Dec 18 the Worker did nothing all day (no 6 AM ET run, no email). Cloudflare
numbers weekdays differently from GitHub, so its `1-5` schedule skipped Fridays (and would have
fired on Sundays). The fix (Worker v2: runs every day, skips weekends and market holidays in code)
is in git but only works once it's deployed to Cloudflare. Until then the health check fails with
"Worker deployed".

**Easiest: let GitHub deploy it for you (now and every future Worker change).**
1. Cloudflare dashboard → top right profile icon → **My Profile** → **API Tokens** →
   **Create Token** → template **Edit Cloudflare Workers** → **Use template**.
2. Account Resources: **Include** → your account. Zone Resources: **All zones** (fine, you have
   none). → **Continue to summary** → **Create Token** → copy it (shown once).
3. GitHub repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**
   → name `CLOUDFLARE_API_TOKEN`, paste → **Add secret**.
4. Repo → **Actions** → **Deploy Cloudflare Worker** → **Run workflow** → `main` → **Run workflow**.
   ✅ Worked when the run is green and its last step says "Worker reports version 2".
   (If it says the token can see more than one account: also add secret `CLOUDFLARE_ACCOUNT_ID`,
   copied from Cloudflare → Workers & Pages → right sidebar **Account ID**, and run it again.)

Your Worker secrets (`BREVO_API_KEY`, `GITHUB_TOKEN`) and dashboard variables are kept.

**Plan B, by hand:** Cloudflare → Workers & Pages → **bull-brief** → **Edit code** → replace
everything with `worker/src/index.js` from the repo → **Deploy**. Then **Settings** → **Triggers**
→ **Cron Triggers**: change all five to every day: `0 11 * * *`, `45 11 * * *`, `0 13 * * *`,
`30 15 * * *`, `0 17 * * *`. ✅ https://bull-brief.dhamedian1.workers.dev/health shows `"version":2`.

---

## Right now (Dec 2): three quick things

**A. Restart GitHub's schedule (3 min).** On Dec 2 neither scheduled workflow fired (daily run at
10:30 UTC, health check at 16:00 UTC), even though both show as active.
1. Repo → **Actions** → left sidebar **Daily AI Content Update** → the **⋯** button (top right) →
   **Disable workflow**. Then the same **⋯** → **Enable workflow**. This re-registers the schedule.
2. Do the same for **Health Check**.
3. **Daily AI Content Update** → **Run workflow** → `main` → **Run workflow**, to publish today's brief.

**B. Let the Worker restart a missed run (5 min).** So a missed GitHub schedule can't take the
brief down again:
1. https://github.com/settings/personal-access-tokens/new (Fine-grained token).
2. Name `bull-brief-worker`, Expiration **1 year**, Repository access **Only select repositories**
   → `The-Bull-Brief`.
3. Permissions → Repository permissions → **Actions: Read and write** (nothing else) →
   **Generate token** → copy it.
4. Cloudflare → **Workers & Pages** → **bull-brief** → **Settings** → **Variables and Secrets** →
   **Add** → Type **Secret**, name `GITHUB_TOKEN`, paste → **Deploy**.
   (Set a calendar reminder to renew it in a year.)

**C. Sign in to Cloudflare in Claude's browser pane** (or tell Claude you're signed in) so the new
Worker code can be deployed: it adds the daily email, the welcome email and the backup trigger.

---

## Step 1: Pause Make.com BEFORE pushing  (2 min)

Every push to GitHub fires the Make.com webhook, which tries to email subscribers whatever
`content.json` says. Right now that is the **August 14** brief. Switch it off until a fresh
brief exists.

1. Go to https://www.make.com and log in.
2. Left sidebar → **Scenarios** → click the Bull Brief scenario.
3. Bottom-left, flip the **ON/OFF** switch (it may say "Scheduling") to **OFF**.

✅ Worked if the scenario list shows it as inactive (grey).

## Step 2: Push the fixes to GitHub  (3 min)

1. Open PowerShell and run:
   ```powershell
   cd "$HOME\OneDrive\Documents\The-Bull-Brief"
   git push origin main
   ```
2. The first time, a GitHub sign-in window pops up (Git Credential Manager). Click
   **Sign in with your browser**, log in, click **Authorize**.

✅ Worked if the command ends with `main -> main` and https://github.com/dhamedian/The-Bull-Brief
shows the new README with two badges.

(Optional: install the GitHub CLI with `winget install GitHub.cli`, then `gh auth login` →
GitHub.com → HTTPS → Yes → Login with a web browser.)

## Step 3: Groq key  (3 min)

The old key may be fine, but after 3.5 months of failed calls, make sure.

1. Go to https://console.groq.com → log in → **API Keys** (left sidebar) → **Create API Key**
   → name it `bull-brief-actions` → **Submit** → **copy the key** (you only see it once).
2. Go to https://github.com/dhamedian/The-Bull-Brief → **Settings** (top tab) →
   left sidebar **Secrets and variables** → **Actions**.
3. Under **Repository secrets**, find `GROQ_API_KEY` → pencil icon → paste → **Update secret**.
   (If it isn't there: **New repository secret** → Name `GROQ_API_KEY` → paste → **Add secret**.)
4. Back in Groq **API Keys**, delete any old keys you no longer use.

## Step 4: Finnhub key  (3 min, optional but recommended)

Without it, stock prices come from Yahoo Finance's unofficial endpoint (works today, could break).

1. Go to https://finnhub.io/register → sign up (free) → confirm your email.
2. https://finnhub.io/dashboard → copy the **API key**.
3. GitHub repo → **Settings → Secrets and variables → Actions → New repository secret** →
   Name `FINNHUB_API_KEY` → paste → **Add secret**.

## Step 5: Turn on failure emails  (2 min)

1. Go to https://github.com/settings/notifications.
2. Scroll to **System** → **Actions** → set to **Notify me: Only notify for failed workflows**
   (email ticked).
3. Go to the repo page → top right **Watch** → **All Activity** (so new issues email you; the
   workflows open an issue whenever something breaks).

## Step 6: Run the pipeline by hand and check it  (5 min)

1. Repo → **Actions** tab.
2. If you see a yellow banner saying the scheduled workflow was **disabled because of 60 days
   of inactivity**, click **Enable workflow**. (GitHub does this automatically to public repos
   with no commits for 60 days, which is very likely what happened here.)
3. Left sidebar → **Daily AI Content Update** → **Run workflow** (right side) → branch `main` →
   green **Run workflow** button.
4. Wait ~1-3 minutes, refresh. Click the run.

✅ Worked if: every step has a green check, and the **Commit and push** step shows
`Daily content update: <today's date>`.
❌ If it's red: click the red step and read the `Error:` line. "GROQ_API_KEY is not set" →
redo Step 3. "model ... no longer available" → Groq retired another model; go to
https://console.groq.com/docs/deprecations, pick the recommended replacement, then repo →
Settings → Secrets and variables → Actions → **Variables** tab → New variable `GROQ_MODEL`.

5. Wait ~1 more minute for GitHub Pages, then open https://thebullbrief.pages.dev/
   and hard-refresh (Ctrl+Shift+R). Check:
   - the date under the logo is today's, and there's **no** yellow "this is the brief from…" box
   - every story card opens and has real text plus a "Source:" link; nothing says `undefined`
   - the Market Snapshot badge says **"As of <time> PT"** (it should NOT say Live)
6. **Actions → Health Check → Run workflow**. ✅ Worked if it's green.

## Step 7: The daily email  (done by the Cloudflare Worker, nothing to do)

The Worker that handles signups also sends the email. Every weekday morning (11:00, 11:45, 13:00
and 15:30 UTC) it checks the live site; once today's brief is up, it creates and sends a Brevo
campaign named "Bull Brief YYYY-MM-DD" to list 2. It never sends stale news and never sends
twice. It uses the Brevo key you already gave the Worker, so there's no extra secret.

- See what it would do right now (sends nothing): https://bull-brief.dhamedian1.workers.dev/email-status
- Check it worked: Brevo → **Campaigns** → "Bull Brief <today>" shows **Sent**.
- To pause it: Cloudflare → Workers → bull-brief → Settings → Variables → add Text `DAILY_EMAIL` = `off`.
- Keep the **Make.com scenario OFF** (or delete it); it isn't needed any more.
- New subscribers also get a welcome email right away (turn off with `WELCOME_EMAIL` = `off`).

## Step 8: Subscribe form (Cloudflare Worker)  (done, one test left)

Done: the Worker `bull-brief` is live at https://bull-brief.dhamedian1.workers.dev with your Brevo
key, and every subscribe form on the site (home page and each story page) uses it.

**Real test (2 min):** on the live site, subscribe with a real address of yours. You should see
"✓ You're subscribed!" and get a welcome email. Then Brevo → **Contacts** → search that email →
it must be in list #2.

## Step 9: Deliverability  (20 min, matters a lot)

Gmail and Yahoo reject or spam bulk mail "from" a @gmail.com address sent through another
company's servers. Until you have your own domain, many emails will land in spam.

- Short term: Brevo → **Senders, Domains & Dedicated IPs** → **Senders** → confirm the sender is
  verified. Send yourself a test campaign; check Gmail's **Spam** folder.
- Real fix (upgrade C1): claim the free domain from the GitHub Student Developer Pack
  (https://education.github.com/pack → Namecheap or .TECH offer), then Brevo → **Domains** →
  **Add a domain** and add the SPF / DKIM / DMARC records it shows you at your domain registrar.
  Ask Claude to walk you through it when you get there.

## Step 10: Optional extras (each has its own guide)

- **Growth Queue + your Bluesky feed:** `docs/GROWTH.md` (Reddit read-only app, Bluesky app
  password, 4 Brevo contact attributes).
- **Strategy Lab write-ups:** `docs/STRATEGY_LAB.md`. The numbers update themselves monthly; the
  write-ups are yours to write.
- **Second-pass editor (D4)** is on by default. If Groq rate limits ever bite, add repo variable
  `CRITIQUE` = `off`.

## Step 11: Decide what to do with these (no rush)

- **VIX, 10-year Treasury yield, Fear & Greed** were cut: no reliable free source without
  another signup. If you want the 10-year yield back, sign up for a free FRED API key
  (https://fred.stlouisfed.org/docs/api/api_key.html) and Claude can add it (daily value, labeled).
- **Web analytics (A1):** sign up at https://www.goatcounter.com (free, cookieless, no consent
  banner needed) → pick a code like `bullbrief` → tell Claude the code and it'll add the one
  script tag.
- **HANDOFF.md** is in the folder but not committed. It includes your name and the section-10
  discussion. Committing it makes it public. Your call.
