"""
Static pages built during the daily run (no build tools, just Python writing HTML):

  story/YYYY-MM-DD/<slug>.html   B2: a shareable, indexable page per article
  archive/index.html              E2: every past brief by date (from archive/*.json)
  glossary.json + glossary.html   E1: every Word of the Day, alphabetized
  feed.xml                        B3: RSS 2.0 feed of recent stories

Run on its own to rebuild everything from archive/*.json:  python build_pages.py
"""
import datetime
import email.utils
import glob
import html
import json
import os
import re

SITE = "https://dhamedian.github.io/The-Bull-Brief/"
SECTIONS = ["market_stories", "world_stories", "tech_stories", "personal_stories"]
ROOT = os.path.dirname(os.path.abspath(__file__))


def esc(s):
    return html.escape(str(s or ""), quote=True)


def slugify(title):
    s = re.sub(r"[^a-z0-9]+", "-", (title or "story").lower()).strip("-")
    return (s[:60].rstrip("-") or "story")


def assign_permalinks(data):
    """Give every story a stable relative URL like story/2026-12-02/fed-holds-rates.html."""
    day, used = data["date_iso"], set()
    for section in SECTIONS:
        for s in data.get(section) or []:
            slug = slugify(s.get("title"))
            while slug in used:
                slug += "-2"
            used.add(slug)
            s["permalink"] = f"story/{day}/{slug}.html"


def write(path, text):
    full = os.path.join(ROOT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def page(title, description, url, body, depth, og_type="website"):
    """Shared shell. depth = how many folders down from the site root this page lives."""
    up = "../" * depth
    return f"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"/><meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}"/>
<link rel="canonical" href="{esc(url)}"/>
<link rel="alternate" type="application/rss+xml" title="The Bull Brief" href="{up}feed.xml"/>
<meta property="og:type" content="{og_type}"/><meta property="og:site_name" content="The Bull Brief"/>
<meta property="og:title" content="{esc(title)}"/><meta property="og:description" content="{esc(description)}"/>
<meta property="og:url" content="{esc(url)}"/><meta property="og:image" content="{SITE}og-image.png"/>
<meta name="twitter:card" content="summary_large_image"/><meta name="twitter:image" content="{SITE}og-image.png"/>
<link rel="stylesheet" href="{up}assets/pages.css"/>
<script defer src="{up}assets/pages.js"></script>
</head><body>
<header><a class="logo" href="{up}">The <span>Bull</span> Brief</a>
<nav><a href="{up}#today">Today</a><a href="{up}archive/">Archive</a><a href="{up}glossary.html">Glossary</a><a href="{up}strategy-lab.html">Strategy Lab</a><a class="cta" href="{up}#subscribe">Subscribe Free</a></nav></header>
<main>{body}</main>
<footer>AI-generated from real headlines, each linked to its source · Not financial advice ·
<a href="{up}feed.xml">RSS</a> · <a href="https://github.com/dhamedian/The-Bull-Brief">Source code</a></footer>
<script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon='{{"token": "d927e6db28354bc69d844fdfa5fbe574"}}'></script>
</body></html>
"""


def nice_date(iso):
    d = datetime.date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


# ── B2: STORY PAGES ──────────────────────────────────────────────────────────

def subscribe_box():
    """Story pages are what people share, so each one ends with a way to subscribe."""
    return """<aside class="sub-box" aria-labelledby="sub-h">
<h2 id="sub-h">Get The Bull Brief before school</h2>
<p>Five minutes of real financial news, explained for high schoolers. Free, every weekday morning.</p>
<form class="sub-form" novalidate>
<label class="sr" for="sub-email">Email address</label>
<input id="sub-email" type="email" name="email" placeholder="you@example.com" autocomplete="email" required/>
<input class="hp" type="text" name="website" tabindex="-1" autocomplete="off" aria-hidden="true"/>
<button type="submit">Subscribe free</button>
</form>
<p class="sub-msg" role="status" aria-live="polite"></p>
</aside>"""


def more_from(data, current):
    others = [s for sec in SECTIONS for s in data.get(sec) or []
              if s.get("permalink") and s is not current][:4]
    if not others:
        return ""
    items = "".join(f'<li><a href="../../{esc(o["permalink"])}"><span>{esc(o.get("cat"))}</span>{esc(o["title"])}</a></li>'
                    for o in others)
    return (f'<nav class="more-list" aria-label="More from this brief"><h2>More from the '
            f'{esc(nice_date(data["date_iso"]))} brief</h2><ul>{items}</ul>'
            f'<p class="more"><a href="../../">Read the full brief →</a></p></nav>')


def build_story_pages(data):
    for section in SECTIONS:
        for s in data.get(section) or []:
            if not s.get("permalink"):
                continue
            src = s.get("source") or {}
            src_html = (f'<p class="source">Source: <a href="{esc(src["url"])}" rel="noopener">{esc(src.get("source"))}: '
                        f'{esc(src.get("title"))}</a></p>') if src.get("url") else ""
            body = f"""<article>
<p class="meta"><span class="tag">{esc(s.get("cat"))}</span> {esc(nice_date(data["date_iso"]))} · {esc(s.get("mins"))}</p>
<h1>{esc(s.get("title"))}</h1>
<p class="lede">{esc(s.get("summary"))}</p>
{s.get("fullContent", "")}
{src_html}
</article>
{subscribe_box()}
{more_from(data, s)}"""
            write(s["permalink"], page(f'{s.get("title")} | The Bull Brief', s.get("summary", ""),
                                       SITE + s["permalink"], body, depth=2, og_type="article"))


# ── E2: ARCHIVE ──────────────────────────────────────────────────────────────

def load_archive():
    days = []
    for path in sorted(glob.glob(os.path.join(ROOT, "archive", "*.json")), reverse=True):
        try:
            with open(path, encoding="utf-8") as f:
                days.append(json.load(f))
        except Exception as e:
            print(f"::warning::Skipping unreadable {path}: {e}")
    return days


def build_archive(days):
    rows = []
    for d in days:
        stories = [s for sec in SECTIONS for s in d.get(sec) or [] if s.get("permalink")]
        links = "".join(f'<li><a href="../{esc(s["permalink"])}">{esc(s["title"])}</a></li>' for s in stories)
        rows.append(f'<section><h2>{esc(nice_date(d["date_iso"]))}</h2><ul>{links}</ul></section>')
    body = "<h1>Archive</h1><p class=\"lede\">Every past Bull Brief, newest first.</p>" + (
        "".join(rows) or "<p>No past briefs yet.</p>")
    write("archive/index.html", page("Archive | The Bull Brief", "Every past edition of The Bull Brief.",
                                     SITE + "archive/", body, depth=1))


# ── E1: GLOSSARY ─────────────────────────────────────────────────────────────

def build_glossary(days):
    path = os.path.join(ROOT, "glossary.json")
    try:
        with open(path, encoding="utf-8") as f:
            terms = {t["word"].lower(): t for t in json.load(f)}
    except FileNotFoundError:
        terms = {}
    for d in sorted(days, key=lambda x: x["date_iso"]):
        w = d.get("word_of_day") or {}
        if w.get("word") and w["word"].lower() not in terms:
            first = next((s for sec in SECTIONS for s in d.get(sec) or [] if s.get("permalink")), None)
            terms[w["word"].lower()] = {"word": w["word"], "definition": w.get("definition", ""),
                                        "example": w.get("example", ""), "date_iso": d["date_iso"],
                                        "brief_url": first["permalink"] if first else ""}
    entries = sorted(terms.values(), key=lambda t: t["word"].lower())
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(entries, f, indent=2, ensure_ascii=False)
        f.write("\n")
    items = "".join(
        f'<dt id="{esc(slugify(t["word"]))}">{esc(t["word"])}</dt><dd>{esc(t["definition"])}'
        + (f' <a href="{esc(t["brief_url"])}">From the {esc(nice_date(t["date_iso"]))} brief →</a>' if t.get("brief_url") else "")
        + "</dd>" for t in entries)
    body = ('<h1>Glossary</h1><p class="lede">Every Word of the Day, explained in plain English.</p>'
            f'<dl>{items or "<p>No words yet.</p>"}</dl>')
    write("glossary.html", page("Finance Glossary for Students | The Bull Brief",
                                "Plain-English definitions of finance terms, one new word every school day.",
                                SITE + "glossary.html", body, depth=0))


# ── B3: RSS FEED ─────────────────────────────────────────────────────────────

def build_feed(days):
    items = []
    for d in days[:10]:
        pub = email.utils.format_datetime(
            datetime.datetime.fromisoformat(d.get("generated_at") or d["date_iso"] + "T13:30:00+00:00"))
        for sec in SECTIONS:
            for s in d.get(sec) or []:
                if not s.get("permalink"):
                    continue
                url = SITE + s["permalink"]
                items.append(f"""  <item>
    <title>{esc(s["title"])}</title>
    <link>{esc(url)}</link>
    <guid isPermaLink="true">{esc(url)}</guid>
    <pubDate>{pub}</pubDate>
    <category>{esc(s.get("cat"))}</category>
    <description>{esc(s.get("summary"))}</description>
  </item>""")
    now = email.utils.format_datetime(datetime.datetime.now(datetime.timezone.utc))
    write("feed.xml", f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>The Bull Brief</title>
  <link>{SITE}</link>
  <atom:link href="{SITE}feed.xml" rel="self" type="application/rss+xml"/>
  <description>Daily finance news explained for high school students. AI-written from real headlines.</description>
  <language>en-us</language>
  <lastBuildDate>{now}</lastBuildDate>
{chr(10).join(items)}
</channel>
</rss>
""")


# ── B4: SITEMAP ──────────────────────────────────────────────────────────────

def build_sitemap(days):
    """sitemap.xml: home, fixed pages, and every story permalink ever published."""
    urls = [(SITE, None), (SITE + "strategy-lab.html", None), (SITE + "glossary.html", None),
            (SITE + "archive/", None)]
    for d in days:
        for sec in SECTIONS:
            for st in d.get(sec) or []:
                if st.get("permalink"):
                    urls.append((SITE + st["permalink"], d.get("date_iso")))
    if days and days[0].get("date_iso"):
        urls[0] = (SITE, days[0]["date_iso"])
    rows = "".join(f"<url><loc>{esc(u)}</loc>" + (f"<lastmod>{esc(m)}</lastmod>" if m else "") + "</url>"
                   for u, m in urls)
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>'
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + rows + "</urlset>")


def build_all(today=None):
    days = load_archive()
    if today:
        build_story_pages(today)
    build_archive(days)
    build_glossary(days)
    build_feed(days)
    build_sitemap(days)
    print(f"Built pages: {len(days)} archived day(s), feed + glossary + archive index + sitemap.")


if __name__ == "__main__":
    for d in load_archive():
        build_story_pages(d)
    build_all()
