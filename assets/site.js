// The Bull Brief front end.
// Rule: nothing on this page is hardcoded news or numbers. Everything comes from
// content.json (written each weekday by update_content.py), and every number is
// shown with the time it is actually from. If data is missing, we say so.

// ── HELPERS ─────────────────────────────────────────────────────────────────
const $=id=>document.getElementById(id);
const esc=v=>String(v==null?'':v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const safeUrl=u=>/^https?:\/\//i.test(String(u||''))?String(u):'';
const tz={timeZone:'America/Los_Angeles'};
function fmtDateTime(iso){
  const d=new Date(iso); if(!iso||isNaN(d))return '';
  return d.toLocaleString('en-US',{...tz,month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})+' PT';
}
function fmtDay(iso){
  const d=new Date(iso); if(!iso||isNaN(d))return '';
  return d.toLocaleDateString('en-US',{...tz,month:'short',day:'numeric'});
}
function fmtPrice(m){
  if(typeof m.price!=='number')return '—';
  if(m.group==='fx')return m.price.toFixed(4);
  return '$'+m.price.toLocaleString('en-US',m.price>=10000?{maximumFractionDigits:0}:{minimumFractionDigits:2,maximumFractionDigits:2});
}
function fmtPct(m){
  return typeof m.change_pct==='number'?(m.change_pct>=0?'+':'')+m.change_pct.toFixed(2)+'%':'';
}
// Most recent weekday in Pacific time, as YYYY-MM-DD.
function latestWeekdayPT(){
  // The newest edition that SHOULD exist by now. The daily run starts 10:30 UTC on weekdays;
  // allow until 12:30 UTC for GitHub's cron delay + Pages deploy, so readers don't see a
  // false "old brief" warning every night before the run.
  const d=new Date(Date.now()-12.5*3600e3);
  d.setUTCHours(12,0,0,0);
  while(d.getUTCDay()===0||d.getUTCDay()===6)d.setUTCDate(d.getUTCDate()-1);
  return d.toISOString().slice(0,10);
}

// ── MODAL ───────────────────────────────────────────────────────────────────
function sourceLine(src,cls){
  const url=src&&safeUrl(src.url);
  if(!url)return '';
  return `<div class="${cls}">Source: <a href="${esc(url)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">${esc(src.source)} ↗</a>${src.published?' · '+esc(fmtDateTime(src.published)):''}</div>`;
}
function openModal(story){
  if(!story)return;
  $('modalTitle').textContent=story.title||'';
  $('modalTime').textContent=[story.time,story.mins].filter(Boolean).join(' · ');
  $('modalMeta').innerHTML=`<span class="card-cat sec-tag ${esc(story.catClass)}">${esc(story.cat)}</span>`;
  // fullContent is sanitized server-side in update_content.py
  $('modalBody').innerHTML=(story.fullContent||`<p>${esc(story.summary)}</p>`)+sourceLine(story.source,'modal-source');
  // Share actions: every story has its own page (B2), so make it one tap to send to a friend.
  const ok=/^story\/[\w-]+\/[\w-]+\.html$/.test(story.permalink||'');
  const url=ok?location.origin+location.pathname.replace(/[^/]*$/,'')+story.permalink:'';
  $('modalActions').innerHTML=ok?`<button type="button" class="modal-btn" id="shareBtn">${navigator.share?'Share':'Copy link'}</button><a class="modal-btn ghost" href="${esc(story.permalink)}">Open page ↗</a>`:'';
  const sb=$('shareBtn');
  if(sb)sb.onclick=async()=>{
    try{
      if(navigator.share){await navigator.share({title:story.title,url});return;}
      await navigator.clipboard.writeText(url);sb.textContent='Link copied ✓';
    }catch(e){if(e&&e.name!=='AbortError'){sb.textContent='Copy failed';}}
  };
  lastFocus=document.activeElement;
  $('articleModal').classList.add('open');
  document.body.style.overflow='hidden';
  const close=document.querySelector('#articleModal .modal-close');
  if(close)close.focus();
}
let lastFocus=null;
function closeModal(){
  const m=$('articleModal');
  if(!m.classList.contains('open'))return;
  m.classList.remove('open');
  document.body.style.overflow='';
  if(lastFocus&&lastFocus.focus)lastFocus.focus(); // return keyboard users to the card they opened
}
// Focus trap: Tab cycles inside the open article instead of escaping behind it.
document.addEventListener('keydown',e=>{
  const m=$('articleModal');
  if(e.key!=='Tab'||!m.classList.contains('open'))return;
  const f=[...m.querySelectorAll('a[href],button:not([disabled]),[tabindex]:not([tabindex="-1"])')].filter(el=>el.offsetParent!==null);
  if(!f.length)return;
  const first=f[0],last=f[f.length-1];
  if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus();}
  else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}
});
function closeModalOnOverlay(e){
  if(e.target===$('articleModal'))closeModal();
}
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeModal();});

// ── STORIES ─────────────────────────────────────────────────────────────────
const CAT_CLASSES=['tag-market','tag-world','tag-personal','tag-tech'];
function normalizeStory(s){
  s=s&&typeof s==='object'?s:{};
  const cls=s.catClass||s.cat_class;
  return {
    ...s,
    title:s.title||'Untitled story',
    summary:s.summary||'',
    cat:s.cat||'News',
    catClass:CAT_CLASSES.includes(cls)?cls:'tag-market',
    mins:s.mins||'',
    time:s.source&&s.source.published?fmtDay(s.source.published):(s.source===null?'Evergreen':''),
  };
}
const STORE={};
function buildStories(elId,stories){
  const el=$(elId); if(!el)return;
  const list=(Array.isArray(stories)?stories:[]).map(normalizeStory);
  STORE[elId]=list;
  if(!list.length){el.innerHTML='<div class="loading-msg">No stories in this section today.</div>';return;}
  el.innerHTML=list.map((s,i)=>`
    <div class="story-card${s.featured?' featured':''}" role="button" tabindex="0"
         onclick="openModal(STORE['${elId}'][${i}])"
         onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();openModal(STORE['${elId}'][${i}])}">
      <div class="card-top">
        <span class="card-cat sec-tag ${esc(s.catClass)}">${esc(s.cat)}</span>
        <span class="card-time">${esc(s.time)}</span>
      </div>
      <div class="card-title">${esc(s.title)}</div>
      <div class="card-summary">${esc(s.summary)}</div>
      ${sourceLine(s.source,'card-source')}
      <div class="card-footer">
        <span class="card-read">Read more →</span>
        <span class="card-mins">${esc(s.mins)}</span>
      </div>
    </div>`).join('');
}

// ── QUIZ ────────────────────────────────────────────────────────────────────
let QUIZ=null;
function buildQuiz(q){
  const box=document.querySelector('.quiz-section');
  if(!q||!q.question||!Array.isArray(q.options)||!q.options.length){if(box)box.hidden=true;return;}
  QUIZ=q;
  $('quizQ').textContent=q.question;
  $('quizOpts').innerHTML=q.options.map((o,i)=>
    `<button class="quiz-opt" onclick="answerQuiz(this,${i})">${esc(o&&o.text)}</button>`).join('');
  $('quizExp').textContent=q.explanation||'';
}
function answerQuiz(btn,i){
  const all=document.querySelectorAll('.quiz-opt');
  const correctIdx=QUIZ.options.findIndex(o=>o&&o.correct===true);
  const right=i===correctIdx;
  all.forEach(b=>b.disabled=true);
  btn.classList.add(right?'correct':'wrong');
  if(!right&&all[correctIdx])all[correctIdx].classList.add('correct'); // used to always highlight B
  $('quizExp').classList.add('show');
  const st=recordStreak(right);
  $('quizScore').textContent=(right?'✓ Correct! Nice work.':'Not quite, but now you know.')+
    (st?`  ·  Streak: ${st.streak} day${st.streak===1?'':'s'} (best ${st.best})`:'');
}

// E3: quiz streak, stored only in this browser. Private browsing or blocked
// storage throws, so every access is wrapped: the quiz must work without it.
let BRIEF_DATE='';
const STREAK_KEY='bullbrief.quiz.v1';
function prevWeekday(iso){
  const d=new Date(iso+'T12:00:00Z');
  do{d.setUTCDate(d.getUTCDate()-1);}while(d.getUTCDay()===0||d.getUTCDay()===6);
  return d.toISOString().slice(0,10);
}
function recordStreak(right){
  if(!BRIEF_DATE)return null;
  try{
    const st=JSON.parse(localStorage.getItem(STREAK_KEY)||'null')||{streak:0,best:0,last:'',history:[]};
    if(st.last!==BRIEF_DATE){ // one answer per brief counts
      st.streak=right?(st.last===prevWeekday(BRIEF_DATE)&&st.streak>0?st.streak+1:1):0;
      st.best=Math.max(st.best||0,st.streak);
      st.last=BRIEF_DATE;
      st.history=(st.history||[]).concat({date:BRIEF_DATE,correct:right}).slice(-60);
      localStorage.setItem(STREAK_KEY,JSON.stringify(st));
    }
    return st;
  }catch(e){return null;}
}

// ── MARKETS (Tier A: daily snapshot from content.json) ──────────────────────
// The badge can only say "Live" if (a) the data comes from a live feed (m.live,
// set only by the future Tier B poller, never by the daily snapshot) AND (b) it is
// under 2 minutes old. Fetch time alone isn't enough: a snapshot taken at 5:30am
// holds yesterday's closing prices, so it must never be called live.
const LIVE_MAX_AGE_SEC=120;
function renderBadge(m){
  const b=$('mktBadge'); if(!b)return;
  const t=m&&Date.parse(m.as_of);
  if(!t){b.className='live-badge off';b.textContent='No data';return;}
  const age=(Date.now()-t)/1000;
  if(m.live===true&&age>=0&&age<=LIVE_MAX_AGE_SEC){b.className='live-badge';b.textContent='Live';}
  else{b.className='live-badge off';b.textContent='As of '+fmtDateTime(m.as_of);}
}
const GRID_ORDER=['SPY','QQQ','DIA','BTC','ETH','GLD'];
function renderMarkets(m){
  renderBadge(m);
  const grid=$('mktGrid'),note=$('mktNote');
  const inst=m&&Array.isArray(m.instruments)?m.instruments.filter(x=>x&&typeof x.price==='number'):[];
  const watch=m&&Array.isArray(m.watchlist)?m.watchlist.filter(x=>x&&typeof x.price==='number'):[];
  if(!inst.length){
    grid.innerHTML='<div class="mkt-empty">Market data is unavailable right now.</div>';
    note.textContent='';
  }else{
    const pick=GRID_ORDER.map(s=>inst.find(x=>x.symbol===s)).filter(Boolean).slice(0,6);
    grid.innerHTML=pick.map((x,i)=>`
      ${i===3?'<div class="mkt-divider"></div>':''}
      <div class="mkt-item" title="${esc(x.note)} · ${esc(x.source)} · ${esc(fmtDateTime(x.quote_time))}">
        <div class="mkt-item-name">${esc(x.label)} <span class="mkt-sym">${esc(x.symbol)}</span></div>
        <div class="mkt-item-val">${fmtPrice(x)}</div>
        <div class="mkt-item-chg ${x.change_pct>=0?'up':'dn'}">${fmtPct(x)}</div>
      </div>`).join('');
    const stock=inst.find(x=>x.group==='etf');
    const sources=[...new Set(inst.concat(watch).map(x=>x.source).filter(Boolean))];
    note.textContent=
      (stock?`Stocks & ETFs: latest regular-session price as of ${fmtDateTime(stock.quote_time)}. `:'')+
      'Crypto: 24h change at snapshot time. Index rows are ETFs that track the index, not index levels. '+
      'Sources: '+sources.join(', ')+'.';
  }
  // Ticker: real numbers only. Hidden entirely if there are none.
  const all=inst.concat(watch);
  const bar=$('tickerBar');
  if(all.length&&bar){
    $('ticker').innerHTML=all.concat(all).map(x=>`
      <div class="tick"><span class="tick-sym">${esc(x.symbol)}</span>
      <span class="tick-val">${fmtPrice(x)}</span>
      <span class="${x.change_pct>=0?'tick-up':'tick-dn'}">${fmtPct(x)}</span></div>
      <div class="tick-sep"></div>`).join('');
    bar.hidden=false;
  }
  renderWatchlist(watch);
}
function renderWatchlist(watch){
  const el=$('watchlist'),note=$('watchNote');
  if(!watch.length){el.innerHTML='<div class="mkt-empty">Watchlist data is unavailable right now.</div>';note.textContent='';return;}
  el.innerHTML=watch.map(w=>{
    let svg='';
    if(Array.isArray(w.spark)&&w.spark.length>1){
      const mn=Math.min(...w.spark),mx=Math.max(...w.spark),span=(mx-mn)||1;
      const pts=w.spark.map((v,i)=>`${(i/(w.spark.length-1))*100},${100-((v-mn)/span)*100}`).join(' ');
      const upTrend=w.spark[w.spark.length-1]>=w.spark[0];
      svg=`<div class="sparkline" title="Daily closes, last ${w.spark.length} trading days">
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <polyline points="${pts}" fill="none" stroke="${upTrend?'#00e5a0':'#ff4d6d'}" stroke-width="3"
          stroke-linecap="round" stroke-linejoin="round"/></svg></div>`;
    }
    return `<div class="port-item" title="${esc(w.source)} · ${esc(fmtDateTime(w.quote_time))}">
      <div class="port-sym">${esc(w.symbol)}</div>
      <div class="port-name">${esc(w.label)}</div>
      <div class="port-price ${w.change_pct>=0?'up':'dn'}">${fmtPrice(w)}</div>
      <div class="port-chg ${w.change_pct>=0?'up':'dn'}">${fmtPct(w)}</div>${svg}</div>`;
  }).join('');
  note.textContent=`Prices as of ${fmtDateTime(watch[0].quote_time)}. Lines show about one month of daily closes. Not investment advice.`;
}

// ── PAGE ────────────────────────────────────────────────────────────────────
function toggleNav(){ $('nav').classList.toggle('open'); }

function applyContent(data){
  // Date: show the brief's own date, and flag it if it isn't the latest weekday's.
  $('hero-date').textContent=data.date||'Date unknown';
  BRIEF_DATE=data.date_iso||'';
  let iso=data.date_iso||'';
  if(!iso&&data.date){const d=new Date(data.date+' 12:00 UTC');if(!isNaN(d))iso=d.toISOString().slice(0,10);}
  if(iso&&iso<latestWeekdayPT()){
    const n=$('staleNote');
    n.textContent=`Heads up: this is the brief from ${data.date}. A newer edition hasn't been published yet.`;
    n.classList.add('show');
  }
  const bn=data.breaking_news;
  if(bn&&bn.text){
    document.querySelector('.breaking-text').innerHTML=`<strong>${esc(bn.text)}</strong>`;
    $('breaking').hidden=false;
  }
  const strip=Array.isArray(data.explainer_strip)?data.explainer_strip:[];
  if(strip.length){
    document.querySelectorAll('.explain-item').forEach((el,i)=>{
      const it=strip[i];
      if(it&&it.term&&it.def){
        el.querySelector('.explain-term').textContent=it.term;
        el.querySelector('.explain-def').innerHTML=it.def; // sanitized server-side
      }else el.hidden=true;
    });
  }else{const s=document.querySelector('.explainer-strip');if(s)s.hidden=true;}
  buildStories('marketStories',data.market_stories);
  buildStories('worldStories',data.world_stories);
  buildStories('personalStories',data.personal_stories);
  buildStories('techStories',data.tech_stories);
  const w=data.word_of_day;
  if(w&&w.word){
    $('wodWord').textContent=w.word;
    $('wodType').textContent=w.type||'';
    $('wodDef').textContent=w.definition||'';
    $('wodExample').textContent=w.example||'';
    $('wodTags').innerHTML=(Array.isArray(w.tags)?w.tags:[]).map(t=>`<span class="wod-tag">${esc(t)}</span>`).join('');
  }else{const c=document.querySelector('.wod-card');if(c)c.hidden=true;}
  buildQuiz(data.quiz);
  renderMarkets(data.markets);
}

function showLoadError(){
  $('hero-date').textContent="Couldn't load today's brief";
  ['marketStories','worldStories','personalStories','techStories'].forEach(id=>{
    const el=$(id); if(el)el.innerHTML='<div class="loading-msg">Couldn\'t load today\'s brief. Please refresh in a minute.</div>';
  });
  ['.explainer-strip','.wod-card','.quiz-section'].forEach(sel=>{const e=document.querySelector(sel);if(e)e.hidden=true;});
  renderMarkets(null);
}

// ── SUBSCRIBE ───────────────────────────────────────────────────────────────
// After deploying worker/ to Cloudflare, paste its URL here, e.g.
// 'https://bull-brief.YOUR-NAME.workers.dev/subscribe'. Until then the form
// falls back to Brevo's hosted form, whose reply the browser cannot read, so we
// never claim a confirmed signup in that mode.
const SUBSCRIBE_ENDPOINT='https://bull-brief.dhamedian1.workers.dev/subscribe';

// Remember which tagged link (utm_*) brought this visitor, so a signup can be
// credited to the post that earned it (growth attribution). Session only, no cookies.
const UTM=(()=>{
  const keys=['utm_source','utm_medium','utm_campaign','utm_content'];
  let u={};
  try{
    const p=new URLSearchParams(location.search);
    keys.forEach(k=>{const v=p.get(k);if(v)u[k]=v.slice(0,60);});
    if(Object.keys(u).length)sessionStorage.setItem('bb_utm',JSON.stringify(u));
    else u=JSON.parse(sessionStorage.getItem('bb_utm')||'{}');
  }catch(e){}
  return u;
})();

(function setupSubscribe(){
  const form=document.getElementById('sib-form');
  if(!form)return; // a missing form must never stop the rest of the page's JS
  const msg=document.getElementById('sub-success');
  const btn=form.querySelector('button[type="submit"]');
  const show=(text,ok)=>{
    if(!msg)return;
    msg.textContent=text;
    msg.style.color=ok?'var(--accent)':'var(--red)';
    msg.style.display='block';
  };
  form.addEventListener('submit',async function(e){
    e.preventDefault();
    const input=form.querySelector('input[name="EMAIL"]');
    const email=(input&&input.value||'').trim();
    if(!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)){show('Please enter a valid email address.',false);return;}
    if(btn){btn.disabled=true;btn.textContent='Subscribing…';}
    try{
      let r=null,d={};
      if(SUBSCRIBE_ENDPOINT){
        const hp=form.querySelector('input[name="email_address_check"]');
        try{
          r=await fetch(SUBSCRIBE_ENDPOINT,{method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({email,website:hp?hp.value:'',utm:UTM})});
          d=await r.json().catch(()=>({}));
        }catch(_){r=null;}
      }
      // Worker unreachable or not set up yet (no Brevo key): use Brevo's own form instead.
      if(r&&d.error!=='not_configured'){
        if(r.ok&&d.ok){
          form.style.display='none';
          show(d.confirm?'Almost done: check your inbox and click the confirm link.'
            :d.already?"You're already on the list. See you next school morning!"
            :"✓ You're subscribed! See you next school morning.",true);
        }else{
          show(d.error==='invalid_email'?"That email address doesn't look right.":'Something went wrong on our end. Please try again later.',false);
        }
      }else{
        await fetch(form.action,{method:'POST',body:new FormData(form),mode:'no-cors'});
        form.style.display='none';
        show("Thanks, your signup was sent. If no Bull Brief arrives by the next school morning, check spam or try again.",true);
      }
    }catch(err){
      show("Couldn't reach the signup service. Check your connection and try again.",false);
    }finally{
      if(btn){btn.disabled=false;btn.textContent='Subscribe Free →';}
    }
  });
})();

// ── INIT ────────────────────────────────────────────────────────────────────
// cache:'no-store' so a returning visitor never sees yesterday's cached file.
fetch('content.json',{cache:'no-store'})
  .then(r=>{if(!r.ok)throw new Error('HTTP '+r.status);return r.json();})
  .then(data=>{
    if(!data||typeof data!=='object')throw new Error('empty content.json');
    try{applyContent(data);}catch(err){console.error('Render error',err);}
  })
  .catch(err=>{console.error('Could not load content.json',err);showLoadError();});
