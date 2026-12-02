"""
Market snapshot for The Bull Brief (Tier A: once a day, server-side).

Every number shown on the site and in the email comes from here, with the
source and timestamp it came from. Nothing is hardcoded. If a source fails, that
instrument is simply left out - never filled with a guess.

Sources (all free; checked 2026-12-01):
  - Finnhub /quote            stocks + ETF proxies. Needs FINNHUB_API_KEY (GitHub secret).
  - Yahoo Finance chart API   no key. Unofficial and undocumented, so it is only the
                              fallback for quotes and the source for 1-month sparklines.
  - CoinGecko                 BTC/ETH, no key.
  - Frankfurter (ECB)         EUR/USD daily reference rate, no key.

Cut on purpose (no reliable free source): VIX, 10-year Treasury yield, Fear & Greed.
"""
import datetime
import json
import os
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ET_TZ = ZoneInfo("America/New_York")
PT_TZ = ZoneInfo("America/Los_Angeles")
UA = {"User-Agent": "Mozilla/5.0 (TheBullBrief daily build)"}

# What we show -> what we fetch. ETF proxies are labeled as ETFs, never as the index.
STOCKS = [
    # key,  display label,       note shown on hover / in footnotes
    ("SPY", "S&P 500 ETF",  "SPY, an ETF that tracks the S&P 500 (not the index level)"),
    ("QQQ", "Nasdaq-100 ETF", "QQQ, an ETF that tracks the Nasdaq-100"),
    ("DIA", "Dow ETF",      "DIA, an ETF that tracks the Dow Jones Industrial Average"),
    ("GLD", "Gold ETF",     "GLD, an ETF that holds gold"),
    ("USO", "Oil ETF",      "USO, an oil-futures ETF; tracks crude prices imperfectly"),
]
WATCHLIST = [("NVDA", "Nvidia"), ("AAPL", "Apple"), ("MSFT", "Microsoft"), ("TSLA", "Tesla"),
             ("META", "Meta"), ("AMZN", "Amazon"), ("GOOGL", "Alphabet")]
CRYPTO = [("bitcoin", "BTC", "Bitcoin"), ("ethereum", "ETH", "Ethereum")]

# NYSE full-day closures. Update every December (the weekly health check warns
# when this list runs out). Source: nyse.com/markets/hours-calendars
NYSE_HOLIDAYS = {
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19",
    "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18",
    "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
}
NYSE_EARLY_CLOSE = {"2026-11-27", "2026-12-24", "2027-11-26"}  # 1:00pm ET


def _get_json(url, timeout=15):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _iso(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat(timespec="seconds")


def _num(x, nd=2):
    return None if x is None else round(float(x), nd)


def market_status(now=None):
    """Is the US stock market open right now? (regular hours only)"""
    now = (now or datetime.datetime.now(datetime.timezone.utc)).astimezone(ET_TZ)
    day = now.date().isoformat()
    if now.weekday() >= 5:
        return {"open": False, "label": "Market closed (weekend)"}
    if day in NYSE_HOLIDAYS:
        return {"open": False, "label": "Market closed (holiday)"}
    close_h = 13 if day in NYSE_EARLY_CLOSE else 16
    minutes = now.hour * 60 + now.minute
    if minutes < 9 * 60 + 30:
        return {"open": False, "label": "Pre-market"}
    if minutes >= close_h * 60:
        return {"open": False, "label": "Market closed"}
    return {"open": True, "label": "Market open"}


# ── SOURCES ──────────────────────────────────────────────────────────────────

def finnhub_quote(symbol, key):
    q = _get_json("https://finnhub.io/api/v1/quote?" + urllib.parse.urlencode({"symbol": symbol, "token": key}))
    if not q or not q.get("c") or not q.get("t"):
        raise ValueError(f"Finnhub returned no data for {symbol}: {q}")
    return {"price": _num(q["c"]), "change": _num(q.get("d")), "change_pct": _num(q.get("dp")),
            "prev_close": _num(q.get("pc")), "quote_time": _iso(q["t"]), "source": "Finnhub"}


def yahoo_chart(symbol):
    """Daily bars for the last month: gives a fallback quote and the sparkline."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?range=1mo&interval=1d"
    res = _get_json(url)["chart"]["result"][0]
    meta = res["meta"]
    price, mkt_time = meta.get("regularMarketPrice"), meta.get("regularMarketTime")
    if not price or not mkt_time:
        raise ValueError(f"Yahoo returned no price for {symbol}")
    quote_day = datetime.datetime.fromtimestamp(mkt_time, ET_TZ).date()
    # Pair each daily close with its trading date. Yahoo often leaves the newest
    # bar's close empty, so "second-to-last close" is NOT reliably yesterday -
    # match by date instead. (Caught GOOGL showing +9.1% instead of +1.6%.)
    daily = {}
    for ts, c in zip(res.get("timestamp", []), res["indicators"]["quote"][0]["close"]):
        if c is not None:
            daily[datetime.datetime.fromtimestamp(ts, ET_TZ).date()] = c
    earlier = [d for d in daily if d < quote_day]
    if not earlier:
        raise ValueError(f"Yahoo returned no previous close for {symbol}")
    prev = daily[max(earlier)]
    daily[quote_day] = price
    spark = [daily[d] for d in sorted(daily)][-22:]
    return {
        "quote": {"price": _num(price), "change": _num(price - prev), "change_pct": _num((price - prev) / prev * 100),
                  "prev_close": _num(prev), "quote_time": _iso(mkt_time), "source": "Yahoo Finance"},
        "spark": [_num(c) for c in spark],
    }


def coingecko():
    ids = ",".join(c[0] for c in CRYPTO)
    data = _get_json("https://api.coingecko.com/api/v3/simple/price?" + urllib.parse.urlencode({
        "ids": ids, "vs_currencies": "usd", "include_24hr_change": "true", "include_last_updated_at": "true"}))
    out = []
    for cg_id, sym, name in CRYPTO:
        d = data.get(cg_id)
        if not d or not d.get("usd"):
            continue
        price, pct = d["usd"], d.get("usd_24h_change")
        out.append({"symbol": sym, "label": name, "group": "crypto", "price": _num(price, 2),
                    "change_pct": _num(pct), "change": _num(price - price / (1 + pct / 100)) if pct is not None else None,
                    "quote_time": _iso(d["last_updated_at"]), "source": "CoinGecko",
                    "note": f"{name} price in USD; change is over the last 24 hours (crypto trades 24/7)"})
    return out


def eurusd():
    latest = _get_json("https://api.frankfurter.dev/v1/latest?base=EUR&symbols=USD")
    day = datetime.date.fromisoformat(latest["date"])
    prev = _get_json(f"https://api.frankfurter.dev/v1/{(day - datetime.timedelta(days=7)).isoformat()}..{(day - datetime.timedelta(days=1)).isoformat()}?base=EUR&symbols=USD")
    prev_rate = prev["rates"][max(prev["rates"])]["USD"] if prev.get("rates") else None
    rate = latest["rates"]["USD"]
    # ECB publishes around 16:00 CET; treat that as the timestamp.
    stamp = datetime.datetime.combine(day, datetime.time(16, 0), ZoneInfo("Europe/Berlin"))
    return {"symbol": "EUR/USD", "label": "Euro in USD", "group": "fx", "price": _num(rate, 4),
            "change": _num(rate - prev_rate, 4) if prev_rate else None,
            "change_pct": _num((rate - prev_rate) / prev_rate * 100) if prev_rate else None,
            "quote_time": stamp.isoformat(timespec="seconds"), "source": "European Central Bank (via Frankfurter)",
            "note": "Official ECB reference rate, published once per business day"}


# ── BUILD ────────────────────────────────────────────────────────────────────

def stock_entry(symbol, key, errors):
    """Finnhub first (if we have a key), Yahoo as fallback. Sparkline from Yahoo."""
    quote, spark = None, None
    try:
        yc = yahoo_chart(symbol)
        spark, quote = yc["spark"], yc["quote"]
    except Exception as e:
        errors.append(f"Yahoo {symbol}: {e}")
    if key:
        try:
            quote = finnhub_quote(symbol, key)
        except Exception as e:
            errors.append(f"Finnhub {symbol}: {e}")
    return quote, spark


def build_snapshot():
    key = os.environ.get("FINNHUB_API_KEY", "").strip()
    now = datetime.datetime.now(datetime.timezone.utc)
    errors = []
    instruments, watchlist = [], []

    for sym, label, note in STOCKS:
        quote, _ = stock_entry(sym, key, errors)
        if quote:
            instruments.append({"symbol": sym, "label": label, "group": "etf", "note": note, **quote})

    try:
        instruments.extend(coingecko())
    except Exception as e:
        errors.append(f"CoinGecko: {e}")
    try:
        instruments.append(eurusd())
    except Exception as e:
        errors.append(f"Frankfurter: {e}")

    for sym, name in WATCHLIST:
        quote, spark = stock_entry(sym, key, errors)
        if quote:
            watchlist.append({"symbol": sym, "label": name, "group": "stock", **quote,
                              "spark": spark if spark and len(spark) >= 5 else None})

    for e in errors:
        print(f"::warning::Market data: {e}", flush=True)
    if not key:
        print("::warning::FINNHUB_API_KEY not set - stock quotes came from the Yahoo fallback.", flush=True)

    snap = {
        "as_of": now.isoformat(timespec="seconds"),
        "market_status_at_snapshot": market_status(now),
        "instruments": instruments,
        "watchlist": watchlist,
        "errors": len(errors),
    }
    snap["email_html"] = email_html(snap)
    return snap if instruments or watchlist else None


# ── EMAIL BLOCK ──────────────────────────────────────────────────────────────

def fmt_price(item):
    p = item["price"]
    if item["group"] == "fx":
        return f"{p:.4f}"
    return f"${p:,.0f}" if p >= 10000 else f"${p:,.2f}"


def fmt_pct(item):
    pct = item.get("change_pct")
    return "" if pct is None else f"{'+' if pct >= 0 else ''}{pct:.2f}%"


def email_html(snap):
    """Table-only, inline-styled block for the Brevo email (no CSS classes, no flexbox)."""
    as_of = datetime.datetime.fromisoformat(snap["as_of"]).astimezone(PT_TZ)
    stamp = f"{as_of:%-I:%M %p} PT, {as_of:%B} {as_of.day}" if os.name != "nt" else \
        f"{as_of.strftime('%I:%M %p').lstrip('0')} PT, {as_of:%B} {as_of.day}"
    rows = []
    for item in snap["instruments"] + snap["watchlist"]:
        pct = item.get("change_pct")
        color = "#00a375" if (pct or 0) >= 0 else "#d6335a"
        rows.append(
            f'<tr><td style="padding:6px 0;font-family:Arial,sans-serif;font-size:14px;color:#111111;">'
            f'<strong>{item["label"]}</strong> <span style="color:#777777;font-size:12px;">{item["symbol"]}</span></td>'
            f'<td align="right" style="padding:6px 0;font-family:Arial,sans-serif;font-size:14px;color:#111111;">{fmt_price(item)}</td>'
            f'<td align="right" style="padding:6px 0 6px 12px;font-family:Arial,sans-serif;font-size:14px;color:{color};">{fmt_pct(item)}</td></tr>')
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="border-collapse:collapse;border-top:2px solid #00a375;margin:16px 0;">'
        '<tr><td colspan="3" style="padding:10px 0 4px;font-family:Arial,sans-serif;font-size:16px;font-weight:bold;color:#111111;">Market Snapshot</td></tr>'
        f'<tr><td colspan="3" style="padding:0 0 8px;font-family:Arial,sans-serif;font-size:12px;color:#777777;">'
        f'As of {stamp}. Stocks and ETFs show their latest regular-session price (before 9:30am ET that is the previous close); crypto is live at that moment. '
        f'Index rows are ETFs that track the index, not the index itself.</td></tr>'
        + "".join(rows) +
        '<tr><td colspan="3" style="padding:10px 0 0;font-family:Arial,sans-serif;font-size:13px;">'
        '<a href="https://dhamedian.github.io/The-Bull-Brief/?utm_source=brevo&amp;utm_medium=email&amp;utm_campaign=daily-brief#markets" style="color:#00a375;">See the latest numbers on the site &rarr;</a></td></tr>'
        '</table>')


if __name__ == "__main__":
    print(json.dumps(build_snapshot(), indent=2))
