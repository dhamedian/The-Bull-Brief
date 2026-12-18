# The Bull Brief

[![Daily AI Content Update](https://github.com/dhamedian/The-Bull-Brief/actions/workflows/daily-update.yml/badge.svg)](https://github.com/dhamedian/The-Bull-Brief/actions/workflows/daily-update.yml)
[![Health Check](https://github.com/dhamedian/The-Bull-Brief/actions/workflows/health-check.yml/badge.svg)](https://github.com/dhamedian/The-Bull-Brief/actions/workflows/health-check.yml)

**A free daily finance brief for high school students.** Every weekday morning an
automated pipeline reads that day's real financial headlines, has an LLM explain them in
plain English (with a word of the day and a quiz), snapshots real market data, publishes
it to the website and emails it to subscribers.

**Live site:** https://thebullbrief.pages.dev/

Built and maintained by a high school student. Total running cost: **$0** (all free tiers).

## How it works

```
 weekdays 10:17 UTC (GitHub Actions schedule) or, since GitHub's timer often fires
 hours late, the Cloudflare Worker at 11:00 UTC (~3 AM PT / 6 AM ET) starts it if
 today's brief isn't out yet. Late GitHub runs after midnight Pacific do nothing.
 No brief or email on weekends or stock market holidays (holidays.json).
   │
   ├─ update_content.py
   │    ├─ fetch real headlines (MarketWatch + CNBC RSS), drop anything older than 72h
   │    ├─ ask Groq (openai/gpt-oss-120b) to write the brief FROM those headlines,
   │    │    each story tied to the headline it came from
   │    ├─ validate the JSON, strip unsafe HTML, retry up to 3x
   │    ├─ market_data.py: real quotes + 1-month closes (Finnhub / Yahoo / CoinGecko / ECB)
   │    └─ write content.json + content_history.json + archive/YYYY-MM-DD.json
   │       (on any failure: exit red, leave yesterday's content untouched)
   │
   ├─ git commit + push ──► GitHub Pages redeploys index.html + content.json
   │                   └──► Cloudflare Worker (weekday crons, 11:00-17:00 UTC) sends today's
   │                        brief once as a Brevo campaign ► subscribers' inboxes
   │
   └─ on failure: opens a "Daily update failed" issue (GitHub emails the owner)

 weekdays 16:00 UTC: health-check.yml pings every dependency and fails if the live
 brief is stale, so a silent outage can't last more than a day.
```

| Piece | What it does |
|---|---|
| `index.html` | The whole website. No framework, no build step. Loads `content.json` in the browser and renders it. Contains **no hardcoded news or numbers**. |
| `update_content.py` | The daily generator (headlines → LLM → validated `content.json`). |
| `market_data.py` | Daily market snapshot. Every number carries its source and timestamp. |
| `scripts/health_check.py` | Checks every outside service and the live site's freshness. |
| `email_template.py` | Builds the finished, inline-styled email (HTML + plain text) into `content.json`. |
| `build_pages.py` | Per-story permalink pages, archive, glossary and RSS feed. |
| `strategy_lab.py` + `strategy-lab.html` | Backtests a moving-average strategy vs. buy-and-hold on 10 years of real data; the page runs the same math in JavaScript. |
| `growth/` | Daily Growth Queue: read-only community research, drafts in the owner's voice, a local review page. **Never posts to communities automatically.** |
| `worker/` | Cloudflare Worker: adds subscribers to Brevo without exposing the API key, sends the daily email, restarts a missed daily run, and emails the owner if no email went out by 9 AM PT. |
| `holidays.json` | NYSE holidays: the one list the build, workflow, health check and Worker all read. Add next year's dates each December. |
| `.github/workflows/` | The daily run, the health check, and deploying the Worker. |

## Engineering decisions

- **Honesty over polish.** The "Live" badge is computed from the data's real timestamp and
  can only show "Live" when data is under 2 minutes old. A daily snapshot always says
  "As of <time>". Market rows labeled S&P/Nasdaq/Dow are the ETFs that track them (SPY/QQQ/DIA)
  and say so. Instruments without a reliable free source (VIX, 10-year yield, Fear & Greed)
  were cut rather than faked.
- **Grounded generation.** The model only gets real, recent headlines and must cite which
  one each story came from; the site links that source. No headlines → the run fails
  rather than letting the model "use its knowledge" and invent news.
- **Fail loudly, never publish junk.** If Groq is down or returns bad JSON, `content.json` is
  not touched and an issue is opened. If market data fails, stories still publish.
- **Config, not code, for things that change.** The Groq model ID is an env var
  (`GROQ_MODEL`), because the original model was retired by Groq on Aug 16, 2026 and silently
  broke this pipeline for 3.5 months. That outage is why the health check exists.
- **Secrets stay server-side.** API keys live in GitHub Actions secrets or the Cloudflare
  Worker, never in client JavaScript. (An early version leaked a Brevo key; it was revoked.)
- **Two-pass generation with a numbers check.** Every $ figure and % the model writes is checked
  against the real headlines and market data; a second "editor" pass removes what can't be
  verified and tightens the writing.
- **Growth without astroturfing.** The growth tools research and draft, but a human approves and
  posts everything in other people's communities, and drafts must disclose who built the site.
- **Dependencies are pinned** (`requirements.txt`, Action major versions) and Dependabot
  proposes upgrades monthly, so updates are deliberate.

## Run it locally

Needs Python 3.10+.

```bash
pip install -r requirements.txt
export GROQ_API_KEY=...          # PowerShell: $env:GROQ_API_KEY="..."
export FINNHUB_API_KEY=...       # optional; without it quotes use the Yahoo fallback
python update_content.py         # writes content.json
python -m http.server 8000       # then open http://localhost:8000
python scripts/health_check.py   # check every dependency
```

## Repository secrets and variables

| Name | Kind | Needed for |
|---|---|---|
| `GROQ_API_KEY` | secret | daily run, health check |
| `FINNHUB_API_KEY` | secret | primary stock quotes (optional, falls back to Yahoo) |
| `BREVO_API_KEY` | secret | health check of the Brevo API (optional) |
| `GROQ_MODEL` | variable | override the model without a code change (optional) |

## Disclaimer

AI-generated, for education only. Not financial advice.
