"""
Daily Growth Queue: components 2 (drafts) and 3 (human review).

    python growth/daily_queue.py          # make today's drafts (needs GROQ_API_KEY)
    python growth/daily_queue.py review   # open the review page at http://127.0.0.1:8780

HARD RULE: this tool NEVER posts anywhere. It writes drafts to a local file and shows
them to you. You approve, edit or reject each one; approved text is copied to your
clipboard and YOU post it from your own account, as yourself. That human step is the
whole point: see HANDOFF.md section 10 for why automated posting is off the table.
"""
import datetime
import http.server
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import webbrowser
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
QUEUE_DIR = os.path.join(HERE, "queue")
RESEARCH_DIR = os.path.join(HERE, "research")
TODAY = datetime.datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
QUEUE_FILE = os.path.join(QUEUE_DIR, f"{TODAY}.json")
DISCLOSURE = re.compile(r"\bI (built|made|created|run|write|started)\b|\bmy (site|newsletter|project)\b", re.I)


def load_config():
    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        return json.load(f)


def load_content(cfg):
    """Today's brief: the live site's copy if reachable, else the local file."""
    try:
        with urllib.request.urlopen(cfg["site"] + "content.json", timeout=15) as r:
            return json.loads(r.read())
    except Exception:
        with open(os.path.join(ROOT, "content.json"), encoding="utf-8") as f:
            return json.load(f)


def utm_link(cfg, sub):
    return (cfg["site"] + "?" + urllib.parse.urlencode({
        "utm_source": "reddit", "utm_medium": "community", "utm_campaign": "daily-brief",
        "utm_content": f"r-{sub.lower()}"}))


def research_for(sub):
    path = os.path.join(RESEARCH_DIR, f"{sub}.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


PROMPT = """You help {owner} share his work honestly on Reddit. You write DRAFTS that he will
read, edit, and post himself from his own account. Today's brief (real content):

{brief}

Target community: r/{sub}
Research on what works there (from public data):
{research}

Write ONE draft for r/{sub} as JSON:
{{"type": "post" or "comment-idea", "title": "...", "body": "...", "include_link": true/false,
  "why_it_fits": "one sentence", "risk_note": "anything in the rules he should double-check"}}

Non-negotiable rules:
- Write in his voice as exactly what he is: {owner}. Never pretend to be a regular member,
  a reader, a customer, or anyone else. Never invent experiences, results, numbers of users,
  feedback, or stories he hasn't told you.
- If a link to the site is included, the body MUST plainly say he built it (e.g. "I built this").
- If the community's rules ban or restrict self-promotion, set include_link to false and make it a
  "comment-idea": a genuinely helpful answer to the kind of question people ask there, with no link
  and no mention of the site, or skip-worthy advice if nothing fits.
- Match the community's formats and title length from the research, but write clearly and plainly;
  the goal is to be useful, not to blend in.
- Ground everything in today's brief. No financial advice. No hype, no clickbait.
"""


def draft_one(client, model, cfg, content, sub):
    r = research_for(sub["name"])
    research = json.dumps({k: r[k] for k in ("rules", "self_promotion_rules", "what_works", "when_to_post")},
                          ensure_ascii=False)[:5000] if r else "(not researched yet: treat self-promotion as banned)"
    stories = [s for sec in ("market_stories", "world_stories", "tech_stories") for s in content.get(sec, [])][:5]
    brief = "\n".join(f"- {s['title']}: {s['summary']}" for s in stories)
    w = content.get("word_of_day") or {}
    if w.get("word"):
        brief += f"\n- Word of the day: {w['word']}: {w.get('definition', '')}"
    resp = client.chat.completions.create(
        model=model, temperature=0.7, max_completion_tokens=4000, response_format={"type": "json_object"},
        messages=[{"role": "user", "content": PROMPT.format(owner=cfg["owner_description"], brief=brief,
                                                             sub=sub["name"], research=research)}])
    d = json.loads(resp.choices[0].message.content or "{}")
    body, link = str(d.get("body", "")).strip(), None
    promo_banned = (not r) or bool(r.get("self_promotion_rules"))
    if d.get("include_link") and not promo_banned:
        link = utm_link(cfg, sub["name"])
        if not DISCLOSURE.search(body):  # enforce honesty in code, not just in the prompt
            body = "I built this as a high school student. " + body
        body += f"\n\n{link}"
    return {
        "id": f"{TODAY}-{sub['name']}", "subreddit": sub["name"],
        "type": d.get("type", "comment-idea"), "title": str(d.get("title", "")).strip(), "body": body,
        "link": link, "why_it_fits": d.get("why_it_fits", ""), "risk_note": d.get("risk_note", ""),
        "self_promotion_rules": (r or {}).get("self_promotion_rules", ["(not researched yet)"]),
        "when_to_post": (r or {}).get("when_to_post", []),
        "researched_at": (r or {}).get("researched_at"),
        "status": "pending",
    }


def make_drafts():
    from groq import Groq
    sys.path.insert(0, ROOT)
    from update_content import GROQ_MODEL
    cfg = load_config()
    content = load_content(cfg)
    client = Groq(api_key=os.environ["GROQ_API_KEY"])
    subs = cfg["subreddits"][: cfg.get("drafts_per_day", 3)]
    drafts = []
    for sub in subs:
        try:
            drafts.append(draft_one(client, GROQ_MODEL, cfg, content, sub))
            print(f"  drafted for r/{sub['name']}")
        except Exception as e:
            print(f"  r/{sub['name']}: draft failed ({e})")
    os.makedirs(QUEUE_DIR, exist_ok=True)
    with open(QUEUE_FILE, "w", encoding="utf-8") as f:
        json.dump({"date": TODAY, "brief_date": content.get("date"), "drafts": drafts}, f, indent=2, ensure_ascii=False)
    print(f"{len(drafts)} drafts saved to {QUEUE_FILE}\nNext: python growth/daily_queue.py review")


# ── REVIEW PAGE (local only) ─────────────────────────────────────────────────

PAGE = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Growth Queue</title>
<style>body{font:15px/1.6 system-ui,sans-serif;background:#0b0f1e;color:#e8ecf6;max-width:860px;margin:0 auto;padding:24px}
.card{background:#141a2e;border:1px solid #273050;border-radius:10px;padding:16px;margin:16px 0}
.card.approved{border-color:#00e5a0}.card.rejected{opacity:.45}
input,textarea{width:100%;background:#0b0f1e;color:#e8ecf6;border:1px solid #273050;border-radius:6px;padding:8px;font:inherit}
textarea{min-height:160px}button{border:0;border-radius:6px;padding:8px 12px;font-weight:600;cursor:pointer;margin-right:6px}
.ok{background:#00e5a0}.no{background:#ff4d6d;color:#fff}.meta{font-size:12px;color:#8c96af}.warn{color:#ffc857;font-size:13px}
a{color:#00e5a0}</style></head><body>
<h1>Today's Growth Queue</h1>
<p class="meta">Nothing here is posted automatically. Approve copies the text to your clipboard and opens the
subreddit; you post it yourself, as yourself. Read each community's rules first.</p><div id="list"></div>
<script>
const esc=s=>String(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function load(){
  const q=await (await fetch('/api/drafts')).json();
  document.getElementById('list').innerHTML=q.drafts.length?q.drafts.map(d=>`
  <div class="card ${d.status}" id="c-${d.id}">
    <div class="meta">r/${esc(d.subreddit)} · ${esc(d.type)} · status: <b>${esc(d.status)}</b>
      · <a href="https://www.reddit.com/r/${esc(d.subreddit)}/about/rules" target="_blank">rules</a></div>
    ${d.self_promotion_rules.length?`<div class="warn">Self-promotion rules: ${esc(d.self_promotion_rules.join(' | '))}</div>`:''}
    ${d.risk_note?`<div class="warn">Check: ${esc(d.risk_note)}</div>`:''}
    <div class="meta">Best posting times (from research): ${esc((d.when_to_post||[]).map(x=>x[0]).join(', ')||'unknown')}</div>
    <p><input id="t-${d.id}" value="${esc(d.title)}"></p>
    <p><textarea id="b-${d.id}">${esc(d.body)}</textarea></p>
    <div class="meta">${esc(d.why_it_fits)}</div><p>
    <button class="ok" onclick="decide('${d.id}','approved','${esc(d.subreddit)}')">Approve + copy</button>
    <button class="no" onclick="decide('${d.id}','rejected')">Reject</button></p>
  </div>`).join(''):'<p>No drafts for today. Run <code>python growth/daily_queue.py</code> first.</p>';
}
async function decide(id,status,sub){
  const title=document.getElementById('t-'+id).value, body=document.getElementById('b-'+id).value;
  await fetch('/api/decide',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id,status,title,body})});
  if(status==='approved'){
    try{await navigator.clipboard.writeText(title?title+'\n\n'+body:body);}catch(e){}
    window.open('https://www.reddit.com/r/'+sub+'/submit','_blank');
  }
  load();
}
load();
</script></body></html>"""


def review():
    if not os.path.exists(QUEUE_FILE):
        sys.exit(f"No drafts for {TODAY}. Run: python growth/daily_queue.py")

    class H(http.server.BaseHTTPRequestHandler):
        def _send(self, code, body, ctype="application/json"):
            data = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/":
                return self._send(200, PAGE, "text/html; charset=utf-8")
            if self.path == "/api/drafts":
                with open(QUEUE_FILE, encoding="utf-8") as f:
                    return self._send(200, f.read())
            self._send(404, "{}")

        def do_POST(self):
            if self.path != "/api/decide":
                return self._send(404, "{}")
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            with open(QUEUE_FILE, encoding="utf-8") as f:
                q = json.load(f)
            for d in q["drafts"]:
                if d["id"] == req.get("id") and req.get("status") in ("approved", "rejected"):
                    d.update(status=req["status"], title=req.get("title", d["title"]), body=req.get("body", d["body"]),
                             decided_at=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"))
            with open(QUEUE_FILE, "w", encoding="utf-8") as f:
                json.dump(q, f, indent=2, ensure_ascii=False)
            self._send(200, '{"ok":true}')

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 8780), H)  # localhost only, never exposed
    print("Review page: http://127.0.0.1:8780  (Ctrl+C to stop)")
    webbrowser.open("http://127.0.0.1:8780")
    srv.serve_forever()


if __name__ == "__main__":
    review() if (len(sys.argv) > 1 and sys.argv[1] == "review") else make_drafts()
