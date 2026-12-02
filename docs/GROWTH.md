# The Daily Growth Queue

The machine does the research, drafting and bookkeeping; **you** read, edit and post.
About 10-15 minutes a day. Nothing ever posts into a Reddit community (or any community
you don't own) automatically. That's a hard rule, not a setting. See HANDOFF.md section 10
for why: platform rules, domain bans, and your college applications.

| Part | What runs it | Posts anywhere? |
|---|---|---|
| 1. Research: what works in each subreddit, its rules, best times | `python growth/research.py` (weekly) | No, read-only |
| 2. Drafts: posts/comments grounded in today's brief, in your voice | `python growth/daily_queue.py` (daily) | No, local file |
| 3. Review: approve / edit / reject, copy to clipboard | `python growth/daily_queue.py review` | **You** post by hand |
| 4. Attribution: which posts produced subscribers | `python growth/attribution.py` | No |
| 5. Your own Bluesky feed: today's headline + link | daily workflow (automatic) | Yes, your own labeled account only |

Built-in honesty guards (in code, not just the prompt):
- A draft with a link always says you built the site ("I built this…" is added if missing).
- If a subreddit's rules restrict self-promotion, or it hasn't been researched yet, the link is
  stripped and the draft becomes a no-link "helpful comment" idea.
- Every link carries the UTM tags from `docs/UTM.md`.

## One-time setup

### Reddit read-only app (for research)  (5 min)
1. Log in to Reddit → go to https://www.reddit.com/prefs/apps → **are you a developer? create an app…**
2. Name: `bull-brief-research` · type: **script** · redirect uri: `http://localhost:8080` → **create app**.
3. The client ID is the short string under the app name; the secret is labeled **secret**.
4. In PowerShell (each session, or add to your profile):
   ```powershell
   $env:REDDIT_CLIENT_ID="paste-id"; $env:REDDIT_CLIENT_SECRET="paste-secret"
   ```
   Never put these in a file in the repo.
5. Read Reddit's API terms on that page; this tool only reads public data, slowly.

### Bluesky (your own automated channel)  (10 min)
1. Create an account for the brief at https://bsky.app → **Sign up**. Use an email you check;
   pick a handle like `thebullbrief.bsky.social`.
2. **Edit profile**:
   - Display name: `The Bull Brief`
   - Avatar: `assets/brand/avatar.png` · Banner: `assets/brand/banner.png`
     (remake them with `python scripts/make_social_images.py`)
   - Bio (the disclosure that this is automated):
     *Automated daily feed of The Bull Brief: real financial news explained for high schoolers.
     Free newsletter: dhamedian.github.io/The-Bull-Brief · Built by a high school student · Not financial advice*
3. **Settings → Privacy and security → App passwords → Add App Password** → name `github-actions`
   → copy it. (An app password can post but can't change the account's password or settings.)
4. GitHub repo → Settings → Secrets and variables → Actions:
   - **Secrets** tab → New secret `BLUESKY_APP_PASSWORD` = the app password
   - **Variables** tab → New variable `BLUESKY_HANDLE` = your handle, e.g. `thebullbrief.bsky.social`
5. Every daily run then posts the lead story with its picture card. It skips stale briefs and never
   double-posts. Preview tomorrow's post anytime: `python scripts/post_bluesky.py --dry-run`.

### Brevo attributes (for attribution)  (3 min)
1. Brevo → **Contacts** → **Settings** (gear) → **Contact attributes** → **Add a new attribute**,
   type **Text**, four times: `UTM_SOURCE`, `UTM_MEDIUM`, `UTM_CAMPAIGN`, `UTM_CONTENT`.
2. Cloudflare → your `bull-brief` Worker → Settings → Variables → add Text
   `BREVO_UTM_ATTRIBUTES` = `true` → Deploy.

## Your daily routine (10-15 min)

```powershell
cd "$HOME\OneDrive\Documents\The-Bull-Brief"
python growth/daily_queue.py          # makes today's drafts (needs GROQ_API_KEY set)
python growth/daily_queue.py review   # opens the review page in your browser
```
For each draft: read the community's rules (linked), edit it into your own words, **Approve**
(copies it and opens the subreddit's submit page), post it yourself. Then **stay and answer
comments for an hour**. That's the part that actually converts.

Once a week: `python growth/research.py`. Once a month: `python growth/attribution.py` and
prune `growth/config.json` toward what works.

Also worth it, by hand: one LinkedIn post a week about what you built and learned.
X: its free API tier is too write-limited to be worth automating right now.
