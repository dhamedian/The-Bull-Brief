# Your steps (things only you can do)

Everything here needs your logins, so the code can't do it for you. Do them **in order**.
Each step says how you'll know it worked.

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

5. Wait ~1 more minute for GitHub Pages, then open https://dhamedian.github.io/The-Bull-Brief/
   and hard-refresh (Ctrl+Shift+R). Check:
   - the date under the logo is today's, and there's **no** yellow "this is the brief from…" box
   - every story card opens and has real text plus a "Source:" link; nothing says `undefined`
   - the Market Snapshot badge says **"As of <time> PT"** (it should NOT say Live)
6. **Actions → Health Check → Run workflow**. ✅ Worked if it's green.

## Step 7: Fix the email (pick ONE of A or B)  (15 min)

Now `content.json` has everything the email needs, already built:
`email.subject`, `email.preheader`, `email.html`, `email.text`.

### Option A (recommended): let GitHub send it, retire Make.com

Simpler, no 1,000-ops/month limit, and it refuses to send stale or duplicate emails.

1. Brevo → top-right your name → **SMTP & API** → **API Keys** tab → **Generate a new API key**
   → name `bull-brief-actions` → copy it.
   *While you're there:* delete any old key, including the one that leaked in the repo's history.
2. GitHub repo → Settings → Secrets and variables → Actions:
   - **Secrets** tab → New secret `BREVO_API_KEY` → paste.
   - **Variables** tab → New variable `BREVO_SENDER_EMAIL` → the sender address verified in
     Brevo (Brevo → **Senders, Domains & Dedicated IPs** → **Senders**).
   - **Variables** tab → New variable `EMAIL_VIA_ACTIONS` → value `true`.
3. Leave the Make.com scenario **OFF** for good (Step 1).
4. Actions → Daily AI Content Update → Run workflow. The new last step, **Send today's email
   via Brevo**, should be green. (If the brief was already generated today, the run will say
   "Nothing changed" and still send; it never sends the same day twice.)

✅ Worked if Brevo → **Campaigns** shows "Bull Brief YYYY-MM-DD" as Sent, and it's in your inbox.

### Option B: keep Make.com, fix module 13

1. Make.com → open the scenario → **delete the old body** of module 13 (HTTP POST
   `.../v3/emailCampaigns`).
2. Add a new module between the JSON-parse module and module 13: **JSON → Create JSON**.
   - Data structure → **Add** → name `brevo_campaign` → **Generate** → paste this sample → Save:
     ```json
     {"name":"x","subject":"x","previewText":"x","sender":{"name":"x","email":"x"},"recipients":{"listIds":[2]},"htmlContent":"x"}
     ```
   - Check that `listIds` is **Array** of **Number** (this is the "listIds are not in valid format" fix).
   - Map: subject → `email.subject`, previewText → `email.preheader`,
     htmlContent → `email.html`, listIds item → type `2` (number), sender → your verified sender.
     **Never paste HTML yourself**; mapping the field lets Make escape it (the `Unexpected token '<'` fix).
3. In module 13: Body type **Raw**, Content type **JSON (application/json)**, Request content =
   the **JSON string** output of the Create JSON module.
4. Turn the scenario ON, then run the GitHub workflow (Step 6).

## Step 8: Make the subscribe form real (Cloudflare Worker)  (15 min)

1. Go to https://dash.cloudflare.com/sign-up → create a free account.
2. Left sidebar → **Workers & Pages** → **Create** → **Create Worker** → name it `bull-brief` →
   **Deploy**.
3. Click **Edit code** → delete everything → paste the whole of `worker/src/index.js` from the
   repo → **Deploy**.
4. Back on the Worker → **Settings** → **Variables and Secrets** → **Add**:
   - Type **Secret**, name `BREVO_API_KEY`, value = a Brevo API key (Brevo → SMTP & API →
     API Keys → generate one called `bull-brief-worker`).
   - Type **Text**, name `ALLOWED_ORIGINS`, value `https://dhamedian.github.io`
   - Type **Text**, name `BREVO_LIST_ID`, value `2`
   → **Deploy**.
5. Copy the Worker URL from the top of its page (like `https://bull-brief.YOURNAME.workers.dev`).
   Open `that-URL/health` in a browser. ✅ You should see `{"ok":true}`.
6. Tell Claude the URL (or edit `index.html`: find `const SUBSCRIBE_ENDPOINT='';` and put
   `'https://bull-brief.YOURNAME.workers.dev/subscribe'` between the quotes), commit, push.
7. **Real test (required):** on the live site, subscribe with a real address of yours. You should
   see "✓ You're subscribed!". Then Brevo → **Contacts** → search that email → it must be in
   list #2. Not fixed until you've seen it there.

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
