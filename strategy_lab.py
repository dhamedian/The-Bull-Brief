"""
Strategy Lab (handoff 11.3, phase 1): backtest simple strategies on real history.

  python strategy_lab.py fetch      # download ~10 years of daily prices -> strategy-lab/data/
  python strategy_lab.py run        # backtest every ticker -> strategy-lab/results.json

The website's interactive lab (strategy-lab.html) runs the SAME math in JavaScript
on the same data files, so a visitor can change ticker, dates and settings.

Why not Pyodide + yfinance in the browser? yfinance can't make network calls from
inside a browser, and Pyodide takes seconds to load. Moving averages are a few
lines of JavaScript that run in milliseconds.

Honesty rules for every result:
  - Uses dividend-adjusted closes (total return), from Yahoo Finance's chart API.
  - A signal seen at today's close is traded at the NEXT day's close (no peeking).
  - No trading costs, taxes, or slippage are modeled. Past results don't predict
    future ones. Not investment advice.
"""
import datetime
import json
import math
import os
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "strategy-lab", "data")
TICKERS = {
    "SPY": "S&P 500 ETF", "QQQ": "Nasdaq-100 ETF", "DIA": "Dow ETF", "GLD": "Gold ETF",
    "AAPL": "Apple", "MSFT": "Microsoft", "NVDA": "Nvidia", "AMZN": "Amazon",
    "GOOGL": "Alphabet", "META": "Meta", "TSLA": "Tesla",
}
UA = {"User-Agent": "Mozilla/5.0 (TheBullBrief strategy lab)"}


# ── DATA ─────────────────────────────────────────────────────────────────────

def fetch(symbol, years=10):
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}"
           f"?range={years}y&interval=1d&events=div%2Csplit")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        res = json.loads(r.read())["chart"]["result"][0]
    adj = res["indicators"]["adjclose"][0]["adjclose"]
    dates, closes = [], []
    for ts, c in zip(res["timestamp"], adj):
        if c is None:
            continue
        dates.append(datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).date().isoformat())
        closes.append(round(c, 4))
    if len(closes) < 300:
        raise ValueError(f"only {len(closes)} days for {symbol}")
    return {"symbol": symbol, "name": TICKERS.get(symbol, symbol),
            "source": "Yahoo Finance (dividend-adjusted daily close)",
            "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "dates": dates, "close": closes}


def fetch_all():
    os.makedirs(DATA_DIR, exist_ok=True)
    ok = []
    for sym in TICKERS:
        try:
            d = fetch(sym)
            with open(os.path.join(DATA_DIR, f"{sym}.json"), "w", encoding="utf-8", newline="\n") as f:
                json.dump(d, f, separators=(",", ":"))
            ok.append(sym)
            print(f"  {sym}: {len(d['close'])} days, {d['dates'][0]} to {d['dates'][-1]}")
        except Exception as e:
            print(f"::warning::Could not fetch {sym}: {e}")
    with open(os.path.join(DATA_DIR, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump([{"symbol": s, "name": TICKERS[s]} for s in ok], f, indent=1)
    if not ok:
        sys.exit("No price data fetched.")


def load(symbol):
    with open(os.path.join(DATA_DIR, f"{symbol}.json"), encoding="utf-8") as f:
        return json.load(f)


# ── BACKTEST (mirrored line-for-line in assets/strategy-lab.js) ──────────────

def sma(values, n):
    out, total = [None] * len(values), 0.0
    for i, v in enumerate(values):
        total += v
        if i >= n:
            total -= values[i - n]
        if i >= n - 1:
            out[i] = total / n
    return out


def signals_sma_cross(close, fast, slow):
    """1 = hold the stock, 0 = hold cash. Decided at each day's close."""
    f, s = sma(close, fast), sma(close, slow)
    return [1 if (f[i] is not None and s[i] is not None and f[i] > s[i]) else 0 for i in range(len(close))]


def run_backtest(close, signal):
    """Equity curves starting at 1.0. Today's return is earned only if yesterday's
    signal said 'hold' (no look-ahead)."""
    strat, hold = [1.0], [1.0]
    trades, days_in = 0, 0
    for i in range(1, len(close)):
        r = close[i] / close[i - 1] - 1
        pos = signal[i - 1]
        days_in += pos
        if i >= 2 and signal[i - 1] != signal[i - 2]:
            trades += 1
        strat.append(strat[-1] * (1 + r * pos))
        hold.append(hold[-1] * (1 + r))
    return strat, hold, trades, days_in


def stats(equity, dates):
    years = max((datetime.date.fromisoformat(dates[-1]) - datetime.date.fromisoformat(dates[0])).days / 365.25, 1e-9)
    peak, mdd = equity[0], 0.0
    for v in equity:
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
    total = equity[-1] / equity[0] - 1
    return {"total_return_pct": round(total * 100, 1),
            "cagr_pct": round((math.pow(equity[-1] / equity[0], 1 / years) - 1) * 100, 2),
            "max_drawdown_pct": round(mdd * 100, 1)}


def backtest(symbol, fast=50, slow=200, start=None, end=None):
    d = load(symbol)
    # Signals use the FULL history, so the moving averages are already "warmed up"
    # on day one of the chosen range. The range can't start before the slow
    # average exists, so both strategies start on the same day, on equal terms.
    full_sig = signals_sma_cross(d["close"], fast, slow)
    first_ok = d["dates"][slow - 1]
    start = max(start or first_ok, first_ok)
    idx = [i for i, day in enumerate(d["dates"]) if day >= start and (not end or day <= end)]
    dates = [d["dates"][i] for i in idx]
    close = [d["close"][i] for i in idx]
    sig = [full_sig[i] for i in idx]
    strat, hold, trades, days_in = run_backtest(close, sig)
    return {"symbol": symbol, "name": d["name"], "start": dates[0], "end": dates[-1],
            "fast": fast, "slow": slow, "trades": trades,
            "time_in_market_pct": round(days_in / max(len(close) - 1, 1) * 100, 1),
            "strategy": stats(strat, dates), "buy_and_hold": stats(hold, dates)}


def run_all():
    with open(os.path.join(DATA_DIR, "index.json"), encoding="utf-8") as f:
        symbols = [x["symbol"] for x in json.load(f)]
    results = [backtest(s) for s in symbols]
    out = {"generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "strategy": "50/200-day SMA crossover vs. buy-and-hold",
           "assumptions": "Dividend-adjusted closes. Trade at the next close after a signal. "
                          "No costs, taxes or slippage. Not investment advice.",
           "results": results}
    with open(os.path.join(ROOT, "strategy-lab", "results.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=1)
    for r in results:
        s, b = r["strategy"], r["buy_and_hold"]
        print(f"  {r['symbol']:5} SMA {s['cagr_pct']:6.2f}%/yr (max DD {s['max_drawdown_pct']}%)  "
              f"vs hold {b['cagr_pct']:6.2f}%/yr (max DD {b['max_drawdown_pct']}%)  trades={r['trades']}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "fetch":
        fetch_all()
    elif cmd == "run":
        run_all()
    else:
        sys.exit("usage: python strategy_lab.py [fetch|run]")
