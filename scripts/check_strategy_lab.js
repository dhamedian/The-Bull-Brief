// Cross-check: the browser's JavaScript backtest must match strategy_lab.py exactly.
// Run: node scripts/check_strategy_lab.js   (after `python strategy_lab.py run`)
const fs = require('fs');
const path = require('path');
const lab = require('../assets/strategy-lab.js');

const root = path.join(__dirname, '..', 'strategy-lab');
const results = JSON.parse(fs.readFileSync(path.join(root, 'results.json'), 'utf8')).results;
let bad = 0;
for (const r of results) {
  const data = JSON.parse(fs.readFileSync(path.join(root, 'data', r.symbol + '.json'), 'utf8'));
  const js = lab.backtest(data, r.fast, r.slow, null, null);
  const pairs = [
    ['strategy CAGR', js.s.cagr, r.strategy.cagr_pct, 0.01],
    ['hold CAGR', js.h.cagr, r.buy_and_hold.cagr_pct, 0.01],
    ['strategy max DD', js.s.mdd, r.strategy.max_drawdown_pct, 0.1],
    ['trades', js.trades, r.trades, 0],
  ];
  for (const [name, a, b, tol] of pairs) {
    if (Math.abs(a - b) > tol + 1e-9) { bad++; console.log(`MISMATCH ${r.symbol} ${name}: js=${a} py=${b}`); }
  }
}
console.log(bad ? `${bad} mismatches` : `JS and Python agree on all ${results.length} tickers.`);
process.exit(bad ? 1 : 0);
