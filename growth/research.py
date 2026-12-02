"""
Component 1 of the Daily Growth Queue: audience research (read-only).

Reads PUBLIC data about each target subreddit through Reddit's official API with a
read-only app: top posts of the last month, their formats and title lengths, when
successful posts went up, and the subreddit's own rules, including whether
self-promotion is allowed. It never posts, votes, comments or logs into a user account.

Setup (once): see docs/GROWTH.md to create a Reddit "script" app, then set:
  REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET   (environment variables, never committed)
Run (weekly is plenty):  python growth/research.py
Output: growth/research/<subreddit>.json  (git-ignored, local only)
"""
import base64
import collections
import datetime
import json
import os
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "research")
# Reddit asks for a unique, descriptive user agent.
UA = "script:the-bull-brief-research:v1.0 (read-only audience research)"
PROMO_WORDS = re.compile(r"self[- ]?promo|promotion|advertis|spam|your own (site|blog|content)|links? to", re.I)


def token():
    cid, secret = os.environ.get("REDDIT_CLIENT_ID"), os.environ.get("REDDIT_CLIENT_SECRET")
    if not cid or not secret:
        sys.exit("Set REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET first (see docs/GROWTH.md).")
    req = urllib.request.Request(
        "https://www.reddit.com/api/v1/access_token",
        data=b"grant_type=client_credentials",  # app-only, read-only: no user account
        headers={"User-Agent": UA,
                 "Authorization": "Basic " + base64.b64encode(f"{cid}:{secret}".encode()).decode()})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())["access_token"]


def api(path, tok, **params):
    url = f"https://oauth.reddit.com{path}?" + urllib.parse.urlencode({"raw_json": 1, **params})
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Authorization": f"bearer {tok}"})
    with urllib.request.urlopen(req, timeout=20) as r:
        remaining = float(r.headers.get("x-ratelimit-remaining", "60"))
        data = json.loads(r.read())
    time.sleep(1.0 if remaining > 10 else 6.0)  # stay well inside Reddit's rate limit
    return data


def post_format(p):
    if p.get("is_self"):
        return "text"
    hint = p.get("post_hint") or ""
    if hint in ("image", "hosted:video", "rich:video"):
        return hint.split(":")[-1]
    return "link"


def research(sub, tok):
    about = api(f"/r/{sub}/about", tok)["data"]
    rules = api(f"/r/{sub}/about/rules", tok).get("rules", [])
    posts = [c["data"] for c in api(f"/r/{sub}/top", tok, t="month", limit=100)["data"]["children"]]
    rising = [c["data"] for c in api(f"/r/{sub}/rising", tok, limit=25)["data"]["children"]]

    scores = sorted((p["score"] for p in posts), reverse=True)
    top = [p for p in posts if p["score"] >= (scores[len(scores) // 4] if scores else 0)]  # top quartile
    hours = collections.Counter(
        datetime.datetime.fromtimestamp(p["created_utc"], datetime.timezone.utc).strftime("%a %H:00 UTC") for p in top)
    formats = collections.Counter(post_format(p) for p in top)
    flairs = collections.Counter(p.get("link_flair_text") or "(none)" for p in top)
    rule_text = [f"{r.get('short_name', '')}: {r.get('description', '')}".strip() for r in rules]
    promo_rules = [t for t in rule_text if PROMO_WORDS.search(t)]

    return {
        "subreddit": sub,
        "researched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "subscribers": about.get("subscribers"),
        "description": about.get("public_description", ""),
        "rules": rule_text,
        "self_promotion_rules": promo_rules,
        "what_works": {
            "top_formats": formats.most_common(),
            "median_title_words": statistics.median([len(p["title"].split()) for p in top]) if top else None,
            "question_titles_pct": round(100 * sum(p["title"].strip().endswith("?") for p in top) / max(len(top), 1)),
            "common_flairs": flairs.most_common(5),
            "example_top_titles": [p["title"] for p in top[:12]],
            "rising_titles": [p["title"] for p in rising[:8]],
        },
        "when_to_post": hours.most_common(6),
        "removed_or_locked_share_pct": round(100 * sum(bool(p.get("removed_by_category") or p.get("locked")) for p in posts) / max(len(posts), 1)),
    }


def main():
    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    os.makedirs(OUT, exist_ok=True)
    tok = token()
    for s in cfg["subreddits"]:
        try:
            brief = research(s["name"], tok)
            with open(os.path.join(OUT, f"{s['name']}.json"), "w", encoding="utf-8") as f:
                json.dump(brief, f, indent=2, ensure_ascii=False)
            flag = " (HAS SELF-PROMOTION RULES - read them)" if brief["self_promotion_rules"] else ""
            print(f"r/{s['name']}: {brief['subscribers']:,} members, best formats "
                  f"{brief['what_works']['top_formats'][:2]}{flag}")
        except Exception as e:
            print(f"r/{s['name']}: research failed ({e})")


if __name__ == "__main__":
    main()
