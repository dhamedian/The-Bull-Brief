"""
Growth component 5: post today's lead story to the Bull Brief's OWN Bluesky account.

This is self-publishing on a channel the owner controls, clearly attributed (the
account is labeled as an automated feed in its bio), which Bluesky permits. It is
NOT used to post into anyone else's community.

Env: BLUESKY_HANDLE (variable, e.g. bullbrief.bsky.social),
     BLUESKY_APP_PASSWORD (secret: an App Password, never the main password)
Safe to re-run: skips if today's link was already posted; never posts a stale brief.

    python scripts/post_bluesky.py --dry-run    # show the post, no login, nothing sent
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

PDS = "https://bsky.social/xrpc"
SITE = "https://dhamedian.github.io/The-Bull-Brief/"
UTM = "utm_source=bluesky&utm_medium=social&utm_campaign=daily-brief"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARD_IMAGE = os.path.join(ROOT, "og-image.png")   # 1200x630, shown on the link card


def xrpc(method, body=None, token=None, params="", raw=None, ctype="application/json"):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(
        f"{PDS}/{method}{params}", method="POST" if data is not None else "GET", data=data,
        headers={"Content-Type": ctype, **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read() or b"{}")


def build_post(data):
    lead = data["market_stories"][0]
    url = SITE + (lead.get("permalink") or "") + ("&" if "?" in (lead.get("permalink") or "") else "?") + UTM
    head = f"Today's Bull Brief: {lead['title']}"
    summary = lead["summary"]
    room = 290 - len(head) - 4          # Bluesky allows 300 characters
    if len(summary) > room:
        cut = summary[:room]
        end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        # Prefer ending on a whole sentence; only chop mid-sentence if the first one is too long.
        summary = cut[: end + 1] if end > 60 else cut[: room - 1].rsplit(" ", 1)[0] + "…"
    text = f"{head}\n\n{summary}"
    return text, url, lead


def main():
    dry = "--dry-run" in sys.argv
    with open(os.path.join(ROOT, "content.json"), encoding="utf-8") as f:
        data = json.load(f)
    today = datetime.datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
    text, url, lead = build_post(data)
    if dry:
        print(f"[dry run] brief {data.get('date_iso')} (today {today}); {len(text)} chars\n---\n{text}\n---\n"
              f"link card: {lead['title']}\n{url}\nimage: {os.path.basename(CARD_IMAGE)} "
              f"({os.path.getsize(CARD_IMAGE)} bytes)")
        return
    handle = os.environ.get("BLUESKY_HANDLE", "").strip()
    pw = os.environ.get("BLUESKY_APP_PASSWORD", "").strip()
    if not handle or not pw:
        print("::error::Bluesky not set up: the BLUESKY_HANDLE variable and BLUESKY_APP_PASSWORD secret are both required.")
        sys.exit(1)
    if data.get("date_iso") != today:
        print(f"::notice::Bluesky: brief is dated {data.get('date_iso')}, not {today}; not posting stale news.")
        return

    try:
        session = xrpc("com.atproto.server.createSession", {"identifier": handle, "password": pw})
    except urllib.error.HTTPError as e:
        print(f"::error::Bluesky login failed for {handle}: HTTP {e.code} (check the handle and the app password)")
        sys.exit(1)
    tok, did = session["accessJwt"], session["did"]

    feed = xrpc("app.bsky.feed.getAuthorFeed", token=tok, params=f"?actor={did}&limit=10")
    for item in feed.get("feed", []):
        ext = (item.get("post", {}).get("record", {}).get("embed") or {}).get("external") or {}
        if lead.get("permalink") and lead["permalink"] in ext.get("uri", ""):
            print("::notice::Bluesky: already posted today's brief; skipping.")
            return

    external = {"uri": url, "title": lead["title"][:300],
                "description": "The Bull Brief: finance news explained for high schoolers."}
    try:  # link-card picture; a post without one still goes out
        with open(CARD_IMAGE, "rb") as f:
            external["thumb"] = xrpc("com.atproto.repo.uploadBlob", token=tok, raw=f.read(),
                                     ctype="image/png")["blob"]
    except Exception as e:
        print(f"::warning::Card image upload skipped: {e}")

    record = {
        "$type": "app.bsky.feed.post",
        "text": text,
        "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
        "langs": ["en"],
        "embed": {"$type": "app.bsky.embed.external", "external": external},
    }
    try:
        res = xrpc("com.atproto.repo.createRecord", {"repo": did, "collection": "app.bsky.feed.post", "record": record}, token=tok)
    except urllib.error.HTTPError as e:
        print(f"::error::Bluesky post failed: HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}")
        sys.exit(1)
    print(f"::notice::Posted to Bluesky as {handle}: {res.get('uri')}")


if __name__ == "__main__":
    main()
