// Strategy Lab: in-browser backtester. The math mirrors strategy_lab.py exactly,
// so the page and the Python research script always agree (see the cross-check
// in scripts/check_strategy_lab.js).
'use strict';

// ── MATH (keep in sync with strategy_lab.py) ─────────────────────────────────
function sma(values, n){
  const out=new Array(values.length).fill(null); let total=0;
  for(let i=0;i<values.length;i++){
    total+=values[i];
    if(i>=n)total-=values[i-n];
    if(i>=n-1)out[i]=total/n;
  }
  return out;
}
function signalsSmaCross(close, fast, slow){
  const f=sma(close,fast), s=sma(close,slow);
  return close.map((_,i)=>(f[i]!==null&&s[i]!==null&&f[i]>s[i])?1:0);
}
function runBacktest(close, signal){
  const strat=[1], hold=[1]; let trades=0, daysIn=0;
  for(let i=1;i<close.length;i++){
    const r=close[i]/close[i-1]-1, pos=signal[i-1];   // yesterday's signal, today's return
    daysIn+=pos;
    if(i>=2&&signal[i-1]!==signal[i-2])trades++;
    strat.push(strat[strat.length-1]*(1+r*pos));
    hold.push(hold[hold.length-1]*(1+r));
  }
  return {strat, hold, trades, daysIn};
}
function stats(equity, dates){
  const years=Math.max((Date.parse(dates[dates.length-1])-Date.parse(dates[0]))/864e5/365.25,1e-9);
  let peak=equity[0], mdd=0;
  for(const v of equity){peak=Math.max(peak,v);mdd=Math.min(mdd,v/peak-1);}
  const end=equity[equity.length-1]/equity[0];
  return {total:(end-1)*100, cagr:(Math.pow(end,1/years)-1)*100, mdd:mdd*100};
}
function backtest(data, fast, slow, start, end){
  const fullSig=signalsSmaCross(data.close,fast,slow);
  const firstOk=data.dates[slow-1];
  const s=(start&&start>firstOk)?start:firstOk;
  const idx=[];
  data.dates.forEach((d,i)=>{if(d>=s&&(!end||d<=end))idx.push(i);});
  if(idx.length<20)return null;
  const dates=idx.map(i=>data.dates[i]), close=idx.map(i=>data.close[i]), sig=idx.map(i=>fullSig[i]);
  const r=runBacktest(close,sig);
  return {dates, close, sig, ...r, start:dates[0], end:dates[dates.length-1],
          timeIn:r.daysIn/Math.max(close.length-1,1)*100,
          s:stats(r.strat,dates), h:stats(r.hold,dates)};
}
if(typeof module!=='undefined')module.exports={sma,signalsSmaCross,runBacktest,stats,backtest};

// ── PAGE ─────────────────────────────────────────────────────────────────────
if(typeof document!=='undefined'){
  const $=id=>document.getElementById(id);
  const esc=v=>String(v==null?'':v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const pct=(v,d=1)=>(v>=0?'+':'')+v.toFixed(d)+'%';
  const cache={};

  async function loadTicker(sym){
    if(!cache[sym]){
      const r=await fetch(`strategy-lab/data/${encodeURIComponent(sym)}.json`);
      if(!r.ok)throw new Error('HTTP '+r.status);
      cache[sym]=await r.json();
    }
    return cache[sym];
  }

  function chart(res){
    const W=720,H=300,P={l:56,r:12,t:12,b:28};
    const all=res.strat.concat(res.hold).map(v=>v*1000);
    const lo=Math.log(Math.min(...all)), hi=Math.log(Math.max(...all));
    const x=i=>P.l+(i/(res.dates.length-1))*(W-P.l-P.r);
    const y=v=>P.t+(1-(Math.log(v*1000)-lo)/((hi-lo)||1))*(H-P.t-P.b);
    const line=arr=>arr.map((v,i)=>`${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
    // shade the days the strategy was in cash
    let shade='',runStart=null;
    res.sig.forEach((s,i)=>{
      if(s===0&&runStart===null)runStart=i;
      if((s!==0||i===res.sig.length-1)&&runStart!==null){
        shade+=`<rect x="${x(runStart)}" y="${P.t}" width="${Math.max(x(i)-x(runStart),1)}" height="${H-P.t-P.b}" fill="rgba(255,255,255,0.05)"/>`;
        runStart=null;
      }
    });
    const ticks=[Math.min(...all),Math.exp((lo+hi)/2),Math.max(...all)];
    const yl=ticks.map(t=>`<text x="${P.l-8}" y="${y(t/1000)+4}" text-anchor="end">$${Math.round(t).toLocaleString()}</text>`).join('');
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Growth of $1,000: strategy versus buy and hold (log scale)">
      ${shade}${yl}
      <text x="${P.l}" y="${H-8}">${esc(res.start)}</text><text x="${W-P.r}" y="${H-8}" text-anchor="end">${esc(res.end)}</text>
      <polyline points="${line(res.hold)}" fill="none" stroke="#8c96af" stroke-width="1.6"/>
      <polyline points="${line(res.strat)}" fill="none" stroke="#00e5a0" stroke-width="2"/>
    </svg>`;
  }

  async function run(){
    const out=$('labOut'), sym=$('ticker').value;
    const fast=parseInt($('fast').value,10), slow=parseInt($('slow').value,10);
    if(!(fast>=2&&slow>fast&&slow<=400)){out.innerHTML='<p class="err">Pick a fast average of at least 2 days and a slower one that is longer (up to 400).</p>';return;}
    out.innerHTML='<p class="meta">Running…</p>';
    try{
      const data=await loadTicker(sym);
      const res=backtest(data,fast,slow,$('start').value,$('end').value);
      if(!res){out.innerHTML='<p class="err">Not enough data in that date range. Try a wider range.</p>';return;}
      const better=res.s.cagr>res.h.cagr;
      out.innerHTML=`
        <div class="legend"><span class="sw strat"></span>${fast}/${slow}-day crossover
          <span class="sw hold"></span>Buy and hold <span class="sw cash"></span>In cash</div>
        ${chart(res)}
        <table class="lab-table">
          <tr><th></th><th>${fast}/${slow} crossover</th><th>Buy &amp; hold</th></tr>
          <tr><td>$1,000 became</td><td>$${Math.round(res.strat.at(-1)*1000).toLocaleString()}</td><td>$${Math.round(res.hold.at(-1)*1000).toLocaleString()}</td></tr>
          <tr><td>Per year (CAGR)</td><td>${pct(res.s.cagr,2)}</td><td>${pct(res.h.cagr,2)}</td></tr>
          <tr><td>Worst drop (max drawdown)</td><td>${res.s.mdd.toFixed(1)}%</td><td>${res.h.mdd.toFixed(1)}%</td></tr>
          <tr><td>Trades / time invested</td><td>${res.trades} / ${res.timeIn.toFixed(0)}%</td><td>0 / 100%</td></tr>
        </table>
        <p class="takeaway">${esc(data.name)} from ${esc(res.start)} to ${esc(res.end)}: the crossover
          ${better?'beat':'trailed'} buying and holding by ${Math.abs(res.s.cagr-res.h.cagr).toFixed(2)} percentage points a year,
          ${Math.abs(res.s.mdd-res.h.mdd)<0.05?'with about the same':res.s.mdd>res.h.mdd?'with a smaller':'with a bigger'} worst drop.
          ${better?'':'Missing a few big up-days while in cash usually costs more than the crashes it avoids.'}</p>
        <p class="meta">Data: ${esc(data.source)}, updated ${esc(data.fetched_at.slice(0,10))}.</p>`;
    }catch(e){
      out.innerHTML='<p class="err">Couldn\'t load price data. Please try again.</p>';
    }
  }

  async function init(){
    try{
      const list=await (await fetch('strategy-lab/data/index.json')).json();
      $('ticker').innerHTML=list.map(t=>`<option value="${esc(t.symbol)}">${esc(t.symbol)}: ${esc(t.name)}</option>`).join('');
    }catch(e){$('labOut').innerHTML='<p class="err">Price data is unavailable right now.</p>';return;}
    $('labForm').addEventListener('submit',e=>{e.preventDefault();run();});
    run();
    // Results table across all tickers (precomputed by strategy_lab.py)
    try{
      const r=await (await fetch('strategy-lab/results.json')).json();
      $('allResults').innerHTML=`<table class="lab-table"><tr><th>Ticker</th><th>50/200 per year</th><th>Hold per year</th><th>50/200 worst drop</th><th>Hold worst drop</th></tr>`+
        r.results.map(x=>`<tr><td>${esc(x.symbol)}</td><td>${pct(x.strategy.cagr_pct,2)}</td><td>${pct(x.buy_and_hold.cagr_pct,2)}</td><td>${x.strategy.max_drawdown_pct}%</td><td>${x.buy_and_hold.max_drawdown_pct}%</td></tr>`).join('')+
        `</table><p class="meta">${esc(r.results[0].start)} to ${esc(r.results[0].end)}. ${esc(r.assumptions)}</p>`;
    }catch(e){}
    try{
      const w=await (await fetch('strategy-lab/writeups.json')).json();
      $('writeups').innerHTML=w.length?w.map(x=>`<details class="writeup"><summary><strong>${esc(x.title)}</strong> <span class="meta">${esc(x.date)}</span></summary>${x.html||''}</details>`).join('')
        :'<p class="meta">The first monthly write-up is coming soon.</p>';
    }catch(e){}
  }
  init();
}
