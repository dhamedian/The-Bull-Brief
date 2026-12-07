"""
The Bull Brief - daily content generator.

Runs every weekday morning from GitHub Actions:
  1. Pull today's real headlines from RSS feeds (with their links).
  2. Ask a Groq-hosted LLM to write the day's brief from those headlines.
  3. Check the result is complete and well-formed.
  4. Write content.json + content_history.json (+ a market snapshot if available).

Design rule: if anything important fails, exit with an error and DO NOT touch
content.json. Yesterday's brief staying up is fine; a broken or invented one is not.
A red X in the Actions tab is how we find out something broke.
"""
import datetime
import email.utils
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Los_Angeles")
NOW_UTC = datetime.datetime.now(datetime.timezone.utc)
NOW_PT = NOW_UTC.astimezone(PT)
TODAY = NOW_PT.strftime("%B %d, %Y")
TODAY_ISO = NOW_PT.date().isoformat()

CONTENT_FILE = "content.json"
HISTORY_FILE = "content_history.json"

# Groq retires models without much warning (llama-3.3-70b-versatile was shut
# down Aug 16, 2026 and broke this pipeline for months). Keeping the model ID in
# an env var means the next swap is a GitHub variable change, not a code change.
GROQ_MODEL = os.environ.get("GROQ_MODEL", "").strip() or "openai/gpt-oss-120b"
GROQ_ATTEMPTS = 3

# Checked 2026-12-01. Yahoo's old topfinstories feed now returns 404, and some
# Dow Jones feeds still answer "200 OK" but stopped updating in 2025 - which is
# why every headline's own date is checked below, not just whether the feed loads.
FEEDS = [
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ("CNBC Finance", "https://www.cnbc.com/id/10000664/device/rss/rss.html"),
    ("CNBC Tech", "https://www.cnbc.com/id/19854910/device/rss/rss.html"),
]
MAX_HEADLINE_AGE_HOURS = 72   # covers Monday runs picking up weekend news
PER_FEED = 8
MAX_HEADLINES = 24
WARN_BELOW = 6

NEWS_SECTIONS = {"market_stories": ("Markets", "tag-market"),
                 "world_stories": ("Economy", "tag-world"),
                 "tech_stories": ("Tech", "tag-tech")}
ALL_SECTIONS = {**NEWS_SECTIONS, "personal_stories": ("Personal Finance", "tag-personal")}


def log(msg):
    print(msg, flush=True)


def fail(msg):
    # "::error::" makes GitHub show the message as a red annotation on the run.
    print(f"::error::{msg}", flush=True)
    sys.exit(1)


# ── HISTORY ──────────────────────────────────────────────────────────────────

def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {"quiz_questions": [], "words_of_day": [], "story_titles": []}


def updated_history(data):
    history = load_history()
    history["quiz_questions"].append(data["quiz"]["question"])
    history["words_of_day"].append(data["word_of_day"]["word"])
    for section in ALL_SECTIONS:
        for story in data.get(section, []):
            history["story_titles"].append(story["title"])
    for key in history:
        history[key] = history[key][-30:]
    return history


def write_json(path, obj):
    """Write to a temp file then rename, so a crash never leaves half a file."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


# ── REAL HEADLINES ───────────────────────────────────────────────────────────

def _text(el, tag):
    found = el.find(tag)
    return (found.text or "").strip() if found is not None and found.text else ""


def _clean(s, limit):
    s = re.sub(r"<[^>]+>", " ", s)          # descriptions sometimes contain HTML
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= limit else s[: limit - 1].rsplit(" ", 1)[0] + "…"


def fetch_feed(name, url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (TheBullBrief daily build)"})
    with urllib.request.urlopen(req, timeout=15) as r:
        root = ET.fromstring(r.read())
    items = []
    cutoff = NOW_UTC - datetime.timedelta(hours=MAX_HEADLINE_AGE_HOURS)
    stale = 0
    for item in root.iter("item"):
        title = _clean(_text(item, "title"), 200)
        link = _text(item, "link")
        if len(title) < 20 or not link.startswith("http"):
            continue
        published = None
        pub = _text(item, "pubDate")
        if pub:
            try:
                published = email.utils.parsedate_to_datetime(pub)
                if published.tzinfo is None:
                    published = published.replace(tzinfo=datetime.timezone.utc)
            except (TypeError, ValueError):
                published = None
        if published is None or published < cutoff:
            stale += 1
            continue
        items.append({
            "source": name,
            "title": title,
            "description": _clean(_text(item, "description"), 280),
            "url": link,
            "published": published.astimezone(datetime.timezone.utc).isoformat(),
        })
        if len(items) >= PER_FEED:
            break
    log(f"  {name}: {len(items)} fresh headlines ({stale} skipped as old/undated)")
    return items


def get_real_headlines():
    log("Fetching headlines...")
    headlines, seen = [], set()
    for name, url in FEEDS:
        try:
            for h in fetch_feed(name, url):
                key = re.sub(r"\W+", "", h["title"].lower())
                if key not in seen:
                    seen.add(key)
                    headlines.append(h)
        except Exception as e:  # one dead feed shouldn't kill the run...
            print(f"::warning::Feed {name} failed: {e}", flush=True)
    headlines = headlines[:MAX_HEADLINES]
    if not headlines:  # ...but zero real headlines must.
        fail("No fresh headlines from ANY feed. Refusing to let the model invent today's news. "
             "Check the FEEDS list in update_content.py.")
    if len(headlines) < WARN_BELOW:
        print(f"::warning::Only {len(headlines)} fresh headlines today - feeds may be failing.", flush=True)
    for i, h in enumerate(headlines, 1):
        h["id"] = f"H{i}"
    return headlines


def headlines_for_prompt(headlines):
    lines = []
    for h in headlines:
        line = f"[{h['id']}] ({h['source']}) {h['title']}"
        if h["description"]:
            line += f"\n      {h['description']}"
        lines.append(line)
    return "\n".join(lines)


# ── PROMPT ───────────────────────────────────────────────────────────────────

STORY_NEWS = """{{
      "source_id": "{sid}",
      "title": "{title}",
      "summary": "3-4 sentences in plain language a high schooler understands. End with why it matters to them personally.",
      "fullContent": "<p>Opening paragraph with the real context from the headline.</p><h4>Subheading</h4><p>Go deeper. Explain any financial term you use.</p><div class='highlight'>One key fact from the headline, pulled out as a callout.</div><h4>What This Means For You</h4><p>Connect it to a high schooler's life, savings, or future.</p>",
      "mins": "3 min read"
    }}"""

STORY_PERSONAL = """{{
      "source_id": null,
      "title": "{title}",
      "summary": "3-4 sentence practical summary a teen can act on.",
      "fullContent": "<p>Opening paragraph.</p><h4>Subheading</h4><p>Deeper explanation with specific steps.</p><div class='highlight'>Key rule, limit, or principle.</div><h4>Action Step</h4><p>One specific thing the student can do this week.</p>",
      "mins": "4 min read"
    }}"""


def build_prompt(headlines, avoid_text):
    def news(n, what):
        return ",\n    ".join(STORY_NEWS.format(sid="H#", title=what) for _ in range(n))

    def personal(n):
        return ",\n    ".join(STORY_PERSONAL.format(
            title="Actionable personal finance topic for teens - different from recent ones") for _ in range(n))

    return f"""
You are the editor of "The Bull Brief," a free daily finance newsletter written for
US high school students (ages 14-18). Today is {TODAY}.

TODAY'S REAL HEADLINES. These are your ONLY source of news. Each has an ID like [H3].
{headlines_for_prompt(headlines)}

{avoid_text}

Return ONE JSON object with exactly this structure:

{{
  "breaking_news": {{ "text": "One sentence summarizing the single biggest headline above", "source_id": "H#" }},
  "market_stories": [
    {news(3, "Market story based on ONE headline above")}
  ],
  "world_stories": [
    {news(3, "Economy or world story based on ONE headline above")}
  ],
  "personal_stories": [
    {personal(2)}
  ],
  "tech_stories": [
    {news(3, "Tech or AI business story based on ONE headline above")}
  ],
  "word_of_day": {{
    "word": "A financial term relevant to today's news, not recently used",
    "type": "noun / finance",
    "definition": "Clear 2-sentence definition a high schooler understands",
    "example": "A realistic sentence using the word in today's news context",
    "tags": ["related", "terms", "here"]
  }},
  "quiz": {{
    "question": "Multiple-choice question about one of today's stories, not a repeat of recent ones",
    "options": [
      {{"text": "A. ...", "correct": false}},
      {{"text": "B. ...", "correct": true}},
      {{"text": "C. ...", "correct": false}},
      {{"text": "D. ...", "correct": false}}
    ],
    "explanation": "2 sentences on why the correct answer is right"
  }},
  "explainer_strip": [
    {{"term": "Today's Context", "def": "One key concept from today's news, explained simply"}},
    {{"term": "Why It Matters", "def": "Why today's news affects students personally"}},
    {{"term": "Key Number", "def": "One number that appears in today's headlines, with context"}},
    {{"term": "Quick Tip", "def": "One actionable personal finance tip tied to today's theme"}}
  ]
}}

Rules:
- Every market, world, and tech story MUST be based on a different headline above, and its
  "source_id" MUST be that headline's ID (for example "H4"). Personal finance stories use null.
- Put the correct answer in a random position (A, B, C, or D), not always B. Exactly one is correct.
- ACCURACY IS THE TOP PRIORITY. Only state a specific number (price, percentage, index level,
  dollar amount) if it appears in the headline text above, or is a long-standing rule or fact
  (e.g. a Roth IRA contribution limit). Never guess today's stock prices or index levels.
  If you don't have a number, explain the idea without one.
- Do not invent quotes, people, or events that are not in the headlines. Only name a person
  (analyst, executive, official) if their full name is in that headline's text, and never
  turn a company or firm name into a person ("Rosenblatt analyst" is fine; "Michael
  Rosenblatt" is invented). Every name and quote is checked against the source by code.
- Write at an 8th-10th grade reading level and explain every financial term the first time.
- Sound like a smart older student, not a corporate newsletter.
- fullContent is real article HTML using only <p>, <h4>, <strong>, <em>, <ul>, <li>, and
  <div class='highlight'>. No placeholder text. Any steps or list go in <ol><li>...</li></ol>
  (or <ul>), never as "1. ... 2. ..." inside a <p>.
"""


def build_avoid_text(history):
    lines = []
    recent_q = [q for q in history.get("quiz_questions", [])[-7:] if q]
    if recent_q:
        lines.append("AVOID these recent quiz questions: " + " | ".join(recent_q))
    recent_w = [w for w in history.get("words_of_day", [])[-14:] if w]
    if recent_w:
        lines.append("AVOID these recent words of the day: " + ", ".join(recent_w))
    recent_s = [s for s in history.get("story_titles", [])[-15:] if s]
    if recent_s:
        lines.append("AVOID repeating these recent story angles: " + " | ".join(recent_s))
    return "\n".join(lines)


# ── VALIDATION ───────────────────────────────────────────────────────────────

ALLOWED_TAGS = {"p", "h4", "strong", "em", "b", "i", "ul", "ol", "li", "div", "br"}


def sanitize_html(html):
    """The site inserts fullContent as HTML, so strip anything that could run code."""
    html = re.sub(r"<(script|style|iframe|object|embed)[\s\S]*?</\1\s*>", "", html, flags=re.I)

    def fix_tag(m):
        closing, name = m.group(1), m.group(2).lower()
        if name not in ALLOWED_TAGS:
            return ""
        if name == "div" and not closing and "highlight" in m.group(0):
            return "<div class='highlight'>"
        return f"<{closing}{name}>"

    return re.sub(r"<(/?)([a-zA-Z0-9]+)[^>]*>", fix_tag, html)


class InvalidContent(Exception):
    pass


def require(cond, msg):
    if not cond:
        raise InvalidContent(msg)


def is_text(v, min_len=1):
    return isinstance(v, str) and len(v.strip()) >= min_len


def validate_and_finish(data, headlines):
    """Check the model's JSON has everything the site needs, then attach real sources."""
    by_id = {h["id"]: h for h in headlines}
    require(isinstance(data, dict), "response is not a JSON object")

    used_sources = set()
    for section, (cat, cat_class) in ALL_SECTIONS.items():
        stories = data.get(section)
        require(isinstance(stories, list) and len(stories) >= 1, f"{section} missing or empty")
        for i, s in enumerate(stories):
            where = f"{section}[{i}]"
            require(isinstance(s, dict), f"{where} is not an object")
            require(is_text(s.get("title"), 10), f"{where}.title missing")
            require(is_text(s.get("summary"), 40), f"{where}.summary missing")
            require(is_text(s.get("fullContent"), 100), f"{where}.fullContent missing")
            # Don't trust the model with display fields; set them ourselves.
            s["cat"] = s.get("cat") if section == "world_stories" and s.get("cat") in ("Economy", "Global") else cat
            s["catClass"] = cat_class
            s["mins"] = s.get("mins") if is_text(s.get("mins")) else "3 min read"
            s["featured"] = section == "market_stories" and i == 0
            s["fullContent"] = sanitize_html(s["fullContent"])
            s.pop("time", None)
            if section in NEWS_SECTIONS:
                src = by_id.get(str(s.get("source_id", "")).strip())
                require(src is not None, f"{where} has no valid source_id ({s.get('source_id')!r})")
                used_sources.add(src["id"])
                s["source"] = {k: src[k] for k in ("source", "title", "url", "published")}
            else:
                s["source"] = None
            s.pop("source_id", None)

    news_count = sum(len(data[sec]) for sec in NEWS_SECTIONS)
    if len(used_sources) < news_count:
        print(f"::warning::{news_count} news stories share only {len(used_sources)} headlines.", flush=True)

    bn = data.get("breaking_news")
    require(isinstance(bn, dict) and is_text(bn.get("text"), 15), "breaking_news.text missing")
    src = by_id.get(str(bn.get("source_id", "")).strip())
    data["breaking_news"] = {
        "text": bn["text"].strip(),
        "source": {k: src[k] for k in ("source", "title", "url", "published")} if src else None,
    }

    w = data.get("word_of_day")
    require(isinstance(w, dict) and all(is_text(w.get(k)) for k in ("word", "definition", "example")),
            "word_of_day incomplete")
    w.setdefault("type", "noun / finance")
    w["tags"] = [t for t in w.get("tags", []) if is_text(t)][:6]

    q = data.get("quiz")
    require(isinstance(q, dict) and is_text(q.get("question"), 10), "quiz.question missing")
    opts = q.get("options")
    require(isinstance(opts, list) and len(opts) == 4, "quiz needs exactly 4 options")
    require(all(isinstance(o, dict) and is_text(o.get("text")) for o in opts), "quiz option missing text")
    require(sum(1 for o in opts if o.get("correct") is True) == 1, "quiz needs exactly one correct answer")
    require(is_text(q.get("explanation"), 10), "quiz.explanation missing")

    strip = data.get("explainer_strip")
    require(isinstance(strip, list) and len(strip) >= 4, "explainer_strip needs 4 items")
    for item in strip:
        require(isinstance(item, dict) and is_text(item.get("term")) and is_text(item.get("def")),
                "explainer_strip item incomplete")
        item["def"] = sanitize_html(item["def"])
    data["explainer_strip"] = strip[:4]

    # Fields we control, not the model.
    data["date"] = TODAY
    data["date_iso"] = TODAY_ISO
    data["generated_at"] = NOW_UTC.isoformat(timespec="seconds")
    data["model"] = GROQ_MODEL
    data["headline_count"] = len(headlines)
    return data


# ── D2: NUMBER GROUNDING ─────────────────────────────────────────────────────
# An LLM inventing a stock price is the worst failure a finance brief can have.
# After generation, every $ amount and % in the stories is compared against the
# real headline text and the market snapshot. Anything not found is logged (and
# recorded in content.json "grounding") so the prompt can be tuned. Long-standing
# rules (e.g. the Roth IRA limit) are allowed in personal-finance stories.

NUM_RE = re.compile(r"(\$\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:trillion|billion|million)|[TBMK]\b)?|\d[\d,]*(?:\.\d+)?\s?%)", re.I)


def _norm(tok):
    t = re.sub(r"\s", "", tok.lower()).replace(",", "").replace("$", "")  # \s: also thin/no-break spaces
    return re.sub(r"(trillion|billion|million)$", lambda m: m.group(1)[0], t)


def numeric_core(tok):
    m = re.search(r"\d+(?:\.\d+)?", tok.replace(",", ""))
    return m.group(0) if m else ""


def market_numbers(data):
    """Every price / % change in today's market snapshot, as the strings a story might print."""
    known = set()
    for item in (data.get("markets") or {}).get("instruments", []) + (data.get("markets") or {}).get("watchlist", []):
        for v in (item.get("price"), item.get("change_pct")):
            if isinstance(v, (int, float)):
                known.update({f"{abs(v):.2f}", f"{abs(v):.1f}", f"{abs(v):.0f}"})
    return known


def grounding_report(data, headlines):
    known = set()
    for h in headlines:
        for tok in NUM_RE.findall(h["title"] + " " + h["description"]):
            known.add(_norm(tok))
    known |= market_numbers(data)
    known_cores = {numeric_core(k) for k in known}
    flagged = []
    for section in NEWS_SECTIONS:
        for s in data.get(section, []):
            text = re.sub(r"<[^>]+>", " ", s.get("summary", "") + " " + s.get("fullContent", ""))
            for tok in set(NUM_RE.findall(text)):
                if _norm(tok) not in known and numeric_core(tok) not in known_cores:
                    flagged.append({"story": s["title"], "figure": tok.strip()})
    for f in flagged:
        print(f"::warning::Unverified figure in \"{f['story'][:60]}\": {f['figure']}", flush=True)
    names = (data.get("grounding") or {}).get("names")
    data["grounding"] = {"checked_at": NOW_UTC.isoformat(timespec="seconds"),
                         "unverified_count": len(flagged), "unverified": flagged[:40]}
    if names is not None:
        data["grounding"]["names"] = names
    return flagged


# ── D2b: NAME + QUOTE GROUNDING ──────────────────────────────────────────────
# The numbers check can't see invented PEOPLE. On Dec 2 the model turned the research
# firm "Rosenblatt" into an analyst called "Michael Rosenblatt". So every multi-word
# name and every quote in a news story must be backed by that story's own source
# headline (title + description). Unsupported ones get one targeted rewrite; a news
# story that still has them is dropped rather than published.

# People are the dangerous case: an invented analyst or spokesperson reads as fact.
# A "person" is 2-3 capitalized words right after a role word ("analyst Michael
# Rosenblatt", "CEO Jensen Huang") or right before a speech verb ("... Gu said").
# Every word of that name must appear in the story's source. Quotes of 4+ words
# must appear in the source verbatim. (Well-known background facts like "Google's
# Waymo" are left alone: they're usually right, and flagging them is mostly noise.)
ROLE_WORDS = set("""analyst analysts economist economists strategist ceo cfo cto coo chief executive president
founder co-founder chairman chairwoman chair director secretary senator sen. representative rep. governor gov.
mayor spokesperson spokesman spokeswoman investor manager professor minister officer head partner trader
expert researcher reporter commissioner treasurer adviser advisor""".split())
SPEECH_WORDS = set("""said says believes believed told predicts predicted argues argued warns warned thinks thought
expects expected noted explained added wrote claims claimed stated estimates estimated forecasts forecast""".split())
ORG_WORDS = set("""reserve bank banks street journal times post department commission agency office board
committee council inc corp corporation co company group holdings association institute university college
fund funds index exchange administration congress senate house court ministry government capital securities
partners research news network""".split())
NAME_TOKEN_RE = re.compile(r"^[A-Z][a-zA-Z'’-]+$")


def _person_names(text):
    toks = re.findall(r"[\w'’.&-]+|[^\w\s]", text)
    found, i = [], 0
    while i < len(toks):
        j = i
        while j < len(toks) and NAME_TOKEN_RE.match(re.sub(r"(['’]s)$", "", toks[j])) and len(toks[j]) > 1:
            j += 1
        if j - i >= 2:  # a run of capitalized words: toks[i:j]
            run = [re.sub(r"(['’]s)$", "", t) for t in toks[i:j]]
            roles = [k for k, t in enumerate(run) if t.lower() in ROLE_WORDS]
            after_role = bool(roles)
            if roles:  # "Nvidia CEO Jensen Huang" / "Representative Ro Khanna" -> the name after the role
                run = run[roles[-1] + 1:]
            prev = toks[i - 1].lower() if i else ""
            nxt = toks[j].lower() if j < len(toks) else ""
            is_org = run and (run[0].lower() in ("the", "a", "an") or any(w.lower() in ORG_WORDS for w in run))
            if 2 <= len(run) <= 3 and not is_org and (after_role or prev in ROLE_WORDS or nxt in SPEECH_WORDS):
                found.append(" ".join(run))
        i = max(j, i + 1)
    return found


QUOTE_RE = re.compile(r"[“\"]([^”\"]{12,300})[”\"]")


def _words(text):
    return {re.sub(r"(['’]s)$", "", w.lower().strip(".,;:!?()[]")) for w in re.split(r"[\s/—–-]+", text) if w}


def _story_text(s):
    """Summary + body; headings aren't claims, and the Title Case title adds only noise."""
    html_ = re.sub(r"<h4>.*?</h4>", " ", s.get("fullContent", ""), flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s.get("summary", "") + " " + html_))


def _evidence(s, by_url, markets):
    src = by_url.get((s.get("source") or {}).get("url"))
    text = (src["title"] + " " + src["description"]) if src else ""
    names = " ".join(str(i.get("name", "")) + " " + str(i.get("symbol", "")) for i in markets)
    return text, _words(text + " " + names)


def names_report(data, headlines):
    """Return [{section, index, story, item, kind}] for unsupported names, quotes and numbers in news stories.

    Strict: a $ amount or % in a story must appear in THAT story's own source headline or in today's
    market snapshot. Made-up examples ("if you borrow $10,000...") count as unsupported too."""
    by_url = {h["url"]: h for h in headlines}
    m = data.get("markets") or {}
    markets = (m.get("instruments") or []) + (m.get("watchlist") or [])
    market_known = market_numbers(data)
    flagged = []
    for section in NEWS_SECTIONS:
        for i, s in enumerate(data.get(section, [])):
            ev_text, ev_words = _evidence(s, by_url, markets)
            text = _story_text(s)
            for name in set(_person_names(text)):
                if any(w not in ev_words for w in _words(name)):
                    flagged.append({"section": section, "index": i, "story": s["title"], "item": name, "kind": "person"})
            norm_ev = re.sub(r"\W+", " ", ev_text.lower())
            for q in QUOTE_RE.findall(text):
                if len(q.split()) >= 4 and re.sub(r"\W+", " ", q.lower()).strip() not in norm_ev:
                    flagged.append({"section": section, "index": i, "story": s["title"], "item": q, "kind": "quote"})
            known = {_norm(t) for t in NUM_RE.findall(ev_text)} | market_known
            cores = {numeric_core(k) for k in known}
            full = re.sub(r"<[^>]+>", " ", s.get("title", "") + " " + s.get("summary", "") + " " + s.get("fullContent", ""))
            for tok in sorted(set(t.strip() for t in NUM_RE.findall(full))):
                if _norm(tok) not in known and numeric_core(tok) not in cores:
                    flagged.append({"section": section, "index": i, "story": s["title"], "item": tok, "kind": "number"})
    return flagged


NAMES_FIX_PROMPT = """You are the fact-checker of "The Bull Brief", a finance newsletter for US high
school students. The story below contains names, quotes, or numbers ($ amounts, percentages) that
do NOT appear in its only source, the headline below. Rewrite the story so it no longer contains
any of the listed items: drop the name (e.g. "an analyst at Rosenblatt Securities" becomes "an
analyst" only if the firm is in the source, otherwise "analysts"), turn a quote into a plain
summary of what the source says, and replace a number with words that make no numeric claim
("a big jump", "a few thousand dollars", "a small fee"). Do not make up example numbers. Do not
add any new names, quotes, or numbers. Keep the topic, length,
structure, and HTML rules (only <p>, <h4>, <strong>, <em>, <ul>, <ol>, <li>, <div class='highlight'>).

SOURCE HEADLINE:
{source}

REMOVE THESE (not in the source):
{items}

STORY (JSON):
{story}

Return JSON: {{"title": "...", "summary": "...", "fullContent": "..."}}"""


def _groq_json(client, prompt, max_tokens=3000, wait_first=True):
    """One Groq JSON call that waits out the free tier's per-minute token limit."""
    for attempt in range(3):
        if wait_first or attempt:
            time.sleep(61)
        try:
            resp = client.chat.completions.create(
                model=GROQ_MODEL, messages=[{"role": "user", "content": prompt}], temperature=0.2,
                max_completion_tokens=max_tokens, response_format={"type": "json_object"})
            return json.loads(resp.choices[0].message.content or "{}")
        except Exception as e:
            if not any(k in str(e) for k in ("rate_limit", "413", "429")):
                print(f"::warning::Fact-check call failed: {e}", flush=True)
                return None
    return None


def enforce_names(data, headlines, client=None):
    """Find unsupported names/quotes/numbers, ask Groq to fix those stories, drop what still fails."""
    flagged = names_report(data, headlines)
    fixed = dropped = 0
    if flagged:
        for f in flagged:
            print(f"::warning::Unsupported {f['kind']} in \"{f['story'][:60]}\": {f['item'][:80]}", flush=True)
        by_url = {h["url"]: h for h in headlines}
        try:
            if client is None:
                from groq import Groq
                client = Groq(api_key=os.environ["GROQ_API_KEY"])
        except Exception as e:
            print(f"::warning::Fact-check fixes skipped: {e}", flush=True)
            client = None
        stories = sorted({(f["section"], f["index"]) for f in flagged})
        for n, (section, idx) in enumerate(stories):
            if client is None:
                break
            s = data[section][idx]
            src = by_url.get((s.get("source") or {}).get("url"))
            items = [f["item"] for f in flagged if (f["section"], f["index"]) == (section, idx)]
            log(f"Fact-check: rewriting \"{s['title'][:60]}\" without {items}")
            r = _groq_json(client, NAMES_FIX_PROMPT.format(
                source=(src["title"] + " - " + src["description"]) if src else "(none)",
                items="\n".join(f"- {i}" for i in items),
                story=json.dumps({k: s[k] for k in ("title", "summary", "fullContent")}, ensure_ascii=False)),
                wait_first=True)
            if (isinstance(r, dict) and is_text(r.get("title"), 10) and is_text(r.get("summary"), 40)
                    and is_text(r.get("fullContent"), 100) and len(r["fullContent"]) >= 0.5 * len(s["fullContent"])):
                s["title"], s["summary"] = r["title"].strip(), r["summary"].strip()
                s["fullContent"] = sanitize_html(r["fullContent"])
        # Anything still unsupported: drop the story (keep at least one per section).
        still = names_report(data, headlines)
        fixed = len(set(stories) - {(f["section"], f["index"]) for f in still})
        for section in NEWS_SECTIONS:
            bad = sorted({f["index"] for f in still if f["section"] == section}, reverse=True)
            for idx in bad:
                if len(data[section]) > 1:
                    gone = data[section].pop(idx)
                    dropped += 1
                    print(f"::warning::Dropped \"{gone['title'][:60]}\": still had unsupported names/quotes/numbers.",
                          flush=True)
            for i, s in enumerate(data[section]):
                s["featured"] = section == "market_stories" and i == 0
        flagged = names_report(data, headlines)
    data.setdefault("grounding", {})["names"] = {
        "fixed_stories": fixed, "dropped_stories": dropped,
        "unverified": [{"story": f["story"], "item": f["item"], "kind": f["kind"]} for f in flagged][:20]}
    return data

# ── GROQ ─────────────────────────────────────────────────────────────────────

def generate(prompt, headlines):
    from groq import Groq  # imported here so the rest of the file is testable without it

    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        fail("GROQ_API_KEY is not set.")
    client = Groq(api_key=key)

    last_error = None
    for attempt in range(1, GROQ_ATTEMPTS + 1):
        try:
            log(f"Calling Groq ({GROQ_MODEL}), attempt {attempt}/{GROQ_ATTEMPTS}...")
            response = client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.8,
                # gpt-oss is a reasoning model: its hidden "thinking" tokens count
                # against this limit too, so it needs more room than llama did.
                max_completion_tokens=16000,
                # JSON mode: Groq guarantees syntactically valid JSON back.
                response_format={"type": "json_object"},
            )
            raw = (response.choices[0].message.content or "").strip()
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
            return validate_and_finish(json.loads(raw), headlines)
        except InvalidContent as e:
            last_error = f"model returned incomplete content: {e}"
        except json.JSONDecodeError as e:
            last_error = f"model returned invalid JSON: {e}"
        except Exception as e:  # network errors, rate limits, decommissioned model...
            last_error = f"{type(e).__name__}: {e}"
            if "decommissioned" in str(e) or "model_not_found" in str(e):
                fail(f"Groq model '{GROQ_MODEL}' is no longer available. Set the GROQ_MODEL "
                     f"repository variable to a current model. Details: {e}")
        print(f"::warning::Attempt {attempt} failed - {last_error}", flush=True)
        if attempt < GROQ_ATTEMPTS:
            time.sleep(10 * attempt)
    fail(f"All {GROQ_ATTEMPTS} Groq attempts failed. Last error: {last_error}. "
         f"content.json was NOT changed.")


# ── MAIN ─────────────────────────────────────────────────────────────────────

def add_market_snapshot(data):
    """Markets data is a bonus: if it fails, the stories still publish."""
    try:
        import market_data
        snap = market_data.build_snapshot()
    except Exception as e:
        print(f"::warning::Market snapshot failed, keeping previous one: {e}", flush=True)
        snap = None
    if not snap or not snap.get("instruments"):
        # Keep the last good snapshot (with its real, older timestamp) rather than nothing.
        try:
            with open(CONTENT_FILE, encoding="utf-8") as f:
                snap = json.load(f).get("markets")
        except Exception:
            snap = None
    if snap:
        data["markets"] = snap


def add_email_fields(data):
    """Ready-made fields for the Make.com -> Brevo email (subject, preheader, market block)."""
    lead = data["market_stories"][0]["title"].strip()
    subject = lead if len(lead) <= 50 else lead[:49].rsplit(" ", 1)[0].rstrip(",:;-") + "…"
    preheader = data["market_stories"][0]["summary"].strip()
    preheader = preheader if len(preheader) <= 110 else preheader[:109].rsplit(" ", 1)[0] + "…"
    markets = data.get("markets") or {}
    data["email"] = {
        "subject": subject,
        "preheader": preheader,
        "market_html": markets.get("email_html", ""),
    }
    try:
        import email_template
        data["email"]["html"] = email_template.build_email_html(data)
        data["email"]["text"] = email_template.build_email_text(data)
    except Exception as e:  # the website matters more than the email
        print(f"::warning::Email HTML build failed: {e}", flush=True)


# ── D4: SECOND-PASS CRITIQUE ─────────────────────────────────────────────────

CRITIQUE_PROMPT = """You are the copy editor of "The Bull Brief", a finance newsletter for US high
school students. Below are today's draft stories and the real headlines they were written from.

Improve each story's title, summary, and fullContent:
- Clarity and an 8th-10th grade reading level. Short sentences. Define jargon once.
- Factual coherence: nothing may contradict its source headline. Remove any claim, quote,
  person, or event that is not supported by the headlines. Never add a person's name or a quote.
- REMOVE every figure listed under UNVERIFIED FIGURES (rephrase without the number),
  and do not add any new numbers.
- Keep the same HTML rules: only <p>, <h4>, <strong>, <em>, <ul>, <li>, <div class='highlight'>.
- Keep roughly the same length and structure. Do not change the topic.

Return JSON: {{"stories": [{{"key": "...", "title": "...", "summary": "...", "fullContent": "..."}}]}}
with exactly one entry per input key.

HEADLINES:
{headlines}

UNVERIFIED FIGURES (remove these):
{flagged}

DRAFT STORIES:
{stories}
"""


def critique(data, headlines, client=None):
    """Second Groq call that tightens the draft. Never fatal: on any problem, keep the draft."""
    if os.environ.get("CRITIQUE", "on").lower() in ("0", "off", "false", "no"):
        return data
    # Groq's free tier allows 8,000 tokens PER MINUTE, and sending all 11 stories at
    # once was ~8,500 (Dec 1 run: "Request too large"). So: one section per call,
    # only the headlines that section cites, and wait out the per-minute window.
    try:
        if client is None:
            from groq import Groq
            client = Groq(api_key=os.environ["GROQ_API_KEY"])
    except Exception as e:
        print(f"::warning::Second-pass critique skipped: {e}", flush=True)
        return data
    by_url = {h["url"]: h for h in headlines}
    flagged_all = data.get("grounding", {}).get("unverified", [])
    changed = total = 0
    for n, section in enumerate(ALL_SECTIONS):
        stories = data.get(section, [])
        if not stories:
            continue
        drafts = [{"key": f"{section}.{i}", "title": st["title"], "summary": st["summary"],
                   "fullContent": st["fullContent"]} for i, st in enumerate(stories)]
        total += len(drafts)
        cited = [by_url[s["source"]["url"]] for s in stories
                 if s.get("source") and s["source"].get("url") in by_url]
        titles = {s["title"] for s in stories}
        flagged = [f for f in flagged_all if f["story"] in titles]
        prompt = CRITIQUE_PROMPT.format(
            headlines=headlines_for_prompt(cited) if cited else "(personal finance: no news headline)",
            flagged="\n".join(f"- {f['figure']} (in \"{f['story']}\")" for f in flagged) or "(none)",
            stories=json.dumps(drafts, ensure_ascii=False, indent=1))
        revised = None
        for attempt in range(3):
            if n or attempt:
                time.sleep(61)  # let the 1-minute token window reset
            try:
                log(f"Second pass: editing {section} ({len(drafts)} stories)...")
                resp = client.chat.completions.create(
                    model=GROQ_MODEL, messages=[{"role": "user", "content": prompt}],
                    temperature=0.3, max_completion_tokens=6000, response_format={"type": "json_object"})
                revised = json.loads(resp.choices[0].message.content or "{}").get("stories", [])
                break
            except Exception as e:
                limited = "rate_limit" in str(e) or "413" in str(e) or "429" in str(e)
                print(f"::warning::Second pass on {section} failed ({'rate limit, will retry' if limited and attempt < 2 else e})",
                      flush=True)
                if not limited:
                    break
        by_key = {r.get("key"): r for r in (revised or []) if isinstance(r, dict)}
        for d in drafts:
            r = by_key.get(d["key"])
            if not r:
                continue
            story = data[section][int(d["key"].rsplit(".", 1)[1])]
            # Only accept a revision that is complete and not drastically shorter.
            if (is_text(r.get("title"), 10) and is_text(r.get("summary"), 40) and is_text(r.get("fullContent"), 100)
                    and len(r["fullContent"]) >= 0.6 * len(d["fullContent"])):
                story["title"] = r["title"].strip()
                story["summary"] = r["summary"].strip()
                story["fullContent"] = sanitize_html(r["fullContent"])
                changed += 1
    log(f"Second pass revised {changed}/{total} stories.")
    data["critique"] = {"revised": changed, "of": total}
    return data


def update():
    log(f"Generating The Bull Brief for {TODAY}")
    headlines = get_real_headlines()
    history = load_history()
    prompt = build_prompt(headlines, build_avoid_text(history))
    data = generate(prompt, headlines)
    add_market_snapshot(data)
    grounding_report(data, headlines)   # D2: find numbers not backed by a source...
    critique(data, headlines)           # D4: ...an editor pass tightens and removes them
    enforce_names(data, headlines)      # D2b: no invented people or quotes (fix, else drop)
    grounding_report(data, headlines)   # final numbers check on what will be published
    try:
        import build_pages
        build_pages.assign_permalinks(data)
    except Exception as e:
        build_pages = None
        print(f"::warning::Permalinks failed: {e}", flush=True)
    add_email_fields(data)

    # Only now, with a complete and valid brief in hand, touch the files.
    write_json(CONTENT_FILE, data)
    write_json(HISTORY_FILE, updated_history(data))
    write_json(os.path.join("archive", f"{TODAY_ISO}.json"), data)
    if build_pages:
        try:  # story pages, archive index, glossary, RSS feed: nice to have, never fatal
            build_pages.build_all(today=data)
        except Exception as e:
            print(f"::warning::Building static pages failed: {e}", flush=True)

    log(f"Done! content.json written for {TODAY}")
    log(f"  Word of the day: {data['word_of_day']['word']}")
    log(f"  Quiz: {data['quiz']['question'][:80]}")
    log(f"  Market snapshot: {'yes' if data.get('markets') else 'none'}")


if __name__ == "__main__":
    update()
