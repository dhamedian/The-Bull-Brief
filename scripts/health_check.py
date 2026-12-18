"""
Health check: pings every outside service The Bull Brief depends on, and checks
the live site's brief is fresh. Exits non-zero if anything is broken, which turns
the GitHub Actions run red and opens an issue (= an email to the owner).

This is the check that would have caught the Groq model shutdown on Aug 16, 2026
the same day, instead of 3.5 months later.

Run locally:  python scripts/health_check.py
Optional env: GROQ_API_KEY, GROQ_MODEL, FINNHUB_API_KEY, BREVO_API_KEY
              (checks needing a missing key are skipped with a warning)
"""
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import market_data  # noqa: E402
import update_content  # noqa: E402

SITE = "https://dhamedian.github.io/The-Bull-Brief/"
UA = {"User-Agent": "Mozilla/5.0 (TheBullBrief health check)"}
results = []  # (status, name, detail)  status: OK / WARN / FAIL


def record(status, name, detail=""):
    results.append((status, name, detail))
    prefix = {"FAIL": "::error::", "WARN": "::warning::"}.get(status, "")
    print(f"{prefix}[{status}] {name}{' - ' + detail if detail else ''}", flush=True)


def get(url, headers=None, timeout=20):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def check(name, fn):
    try:
        out = fn()
        if isinstance(out, tuple):
            record(*out)
        else:
            record("OK", name, out or "")
    except urllib.error.HTTPError as e:
        record("FAIL", name, f"HTTP {e.code}")
    except Exception as e:
        record("FAIL", name, f"{type(e).__name__}: {e}")


# ── CHECKS ───────────────────────────────────────────────────────────────────

def groq_model():
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        return ("WARN", "Groq model", "GROQ_API_KEY not set, skipped")
    _, body = get("https://api.groq.com/openai/v1/models", {"Authorization": f"Bearer {key}"})
    ids = {m["id"] for m in json.loads(body)["data"]}
    model = update_content.GROQ_MODEL
    if model not in ids:
        return ("FAIL", "Groq model", f"'{model}' is NOT in Groq's model list. It was probably retired. "
                                      f"Set the GROQ_MODEL repo variable to a current model.")
    return ("OK", "Groq model", f"'{model}' is live")


def feeds():
    for name, url in update_content.FEEDS:
        def one(name=name, url=url):
            items = update_content.fetch_feed(name, url)
            if not items:
                return ("FAIL", f"RSS {name}", "responds but has no headlines from the last 72h")
            return ("OK", f"RSS {name}", f"{len(items)} fresh headlines")
        check(f"RSS {name}", one)


def finnhub():
    key = os.environ.get("FINNHUB_API_KEY", "").strip()
    if not key:
        return ("WARN", "Finnhub", "FINNHUB_API_KEY not set; stock quotes use the Yahoo fallback")
    q = market_data.finnhub_quote("SPY", key)
    return ("OK", "Finnhub", f"SPY {q['price']}")


def yahoo():
    q = market_data.yahoo_chart("SPY")
    return f"SPY {q['quote']['price']}, {len(q['spark'])} daily closes"


def coingecko():
    rows = market_data.coingecko()
    if len(rows) < len(market_data.CRYPTO):
        return ("FAIL", "CoinGecko", f"only {len(rows)} coins returned")
    return f"BTC ${rows[0]['price']:,.0f}"


def frankfurter():
    fx = market_data.eurusd()
    return f"EUR/USD {fx['price']} ({fx['quote_time'][:10]})"


def brevo():
    # The Cloudflare Worker sends the emails with its own Brevo key, so test that key.
    _, body = get("https://bull-brief.dhamedian1.workers.dev/health")
    ok = json.loads(body).get("brevo")
    if ok is None:
        return ("WARN", "Brevo API", "worker is an older version without the Brevo check")
    if ok is not True:
        return ("FAIL", "Brevo API", f"the worker's Brevo key does not work ({ok})")
    return "worker's Brevo key OK"


def github_backup():
    # The Cloudflare Worker starts the daily run when GitHub's own timer is late. Its key expires
    # eventually (GitHub fine-grained tokens): this check is what tells you to renew it.
    _, body = get("https://bull-brief.dhamedian1.workers.dev/health")
    ok = json.loads(body).get("github_backup")
    if ok is not True:
        return ("FAIL", "Backup trigger", f"the worker's GITHUB_TOKEN can't start runs ({ok}); make a new one")
    return "worker can start the daily run"


WORKER_VERSION = 2  # must match VERSION in worker/src/index.js


def worker_version():
    # Worker changes only take effect once deployed to Cloudflare. Fail until they are, so a
    # fix sitting undeployed in git (like the Friday cron bug) can't be mistaken for a fix.
    _, body = get("https://bull-brief.dhamedian1.workers.dev/health")
    v = json.loads(body).get("version") or 1
    if v < WORKER_VERSION:
        return ("FAIL", "Worker deployed", f"Cloudflare is running worker v{v}, the repo has v{WORKER_VERSION}. "
                "Deploy it: Actions > Deploy Cloudflare Worker > Run workflow (see docs/OWNER_STEPS.md)")
    return f"worker v{v} is live"


def site_assets():
    html = get(SITE)[1].decode("utf-8", "replace")
    fonts = re.findall(r'href="(https://fonts\.googleapis\.com/css2\?[^"]+)"', html)
    for url in fonts:
        status, css = get(url.replace("&amp;", "&"))
        if b"@font-face" not in css:
            return ("FAIL", "Google Fonts", "font CSS has no @font-face rules")
    form = re.search(r'action="(https://[^"]*sibforms\.com[^"]+)"', html)
    if form:
        try:
            get(form.group(1))
        except urllib.error.HTTPError as e:
            if e.code >= 500 or e.code == 404:
                return ("FAIL", "Site assets", f"Brevo hosted form URL returned HTTP {e.code}")
    return f"{len(fonts)} font stylesheet(s) OK" + (", Brevo form URL reachable" if form else "")


def freshness():
    """F4: is the brief on the live site from the latest weekday?"""
    _, body = get(SITE + "content.json?nocache=" + str(datetime.datetime.now().timestamp()))
    data = json.loads(body)
    iso = data.get("date_iso")
    if not iso:
        try:
            iso = datetime.datetime.strptime(data["date"], "%B %d, %Y").date().isoformat()
        except Exception:
            return ("FAIL", "Content freshness", f"can't read date from content.json: {data.get('date')!r}")
    now = datetime.datetime.now(market_data.PT_TZ)
    today = now.date()
    # GitHub often starts this check many hours late. Before 5 AM Pacific today's brief isn't due
    # yet (the Worker starts it around 3 AM PT), so expect the previous weekday's instead.
    if now.hour < 5:
        today -= datetime.timedelta(days=1)
    latest = today
    # The newest day that should have a brief: skip weekends and market holidays.
    while latest.weekday() >= 5 or latest.isoformat() in market_data.NYSE_HOLIDAYS:
        latest -= datetime.timedelta(days=1)
    age = (latest - datetime.date.fromisoformat(iso)).days
    if age > 0:
        return ("FAIL", "Content freshness", f"live brief is dated {iso}, latest weekday is {latest} "
                                             f"({age} day(s) stale). The daily run is broken or paused.")
    markets = data.get("markets") or {}
    if not markets.get("instruments"):
        return ("WARN", "Content freshness", f"brief is current ({iso}) but has no market snapshot")
    return f"live brief is dated {iso}"


def holiday_calendar():
    next_year = str(datetime.date.today().year + 1)
    if not any(d.startswith(next_year) for d in market_data.NYSE_HOLIDAYS):
        return ("WARN", "NYSE holidays", f"no {next_year} holidays listed in market_data.py - add them")
    return f"{next_year} holidays listed"


def main():
    check("Groq model", groq_model)
    feeds()
    check("Finnhub", finnhub)
    check("Yahoo chart (fallback + sparklines)", yahoo)
    check("CoinGecko", coingecko)
    check("Frankfurter (ECB)", frankfurter)
    check("Brevo API", brevo)
    check("Backup trigger", github_backup)
    check("Worker deployed", worker_version)
    check("Site assets", site_assets)
    check("Content freshness", freshness)
    check("NYSE holidays", holiday_calendar)

    fails = [r for r in results if r[0] == "FAIL"]
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("| Status | Check | Detail |\n|---|---|---|\n")
            for s, n, d in results:
                f.write(f"| {'✅' if s == 'OK' else '⚠️' if s == 'WARN' else '❌'} {s} | {n} | {d} |\n")
    print(f"\n{len(results) - len(fails)}/{len(results)} checks passed.")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
