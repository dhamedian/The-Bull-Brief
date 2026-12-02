"""
Growth component 5: post today's lead story to the Bull Brief's OWN Bluesky account.

This is self-publishing on a channel the owner controls, clearly attributed (the
account is labeled as an automated feed in its bio), which Bluesky permits. It is
NOT used to post into anyone else's community.

Env: BLUESKY_HANDLE (variable, e.g. bullbrief.bsky.social),
     BLUESKY_APP_PASSWORD (secret: an App Password, never the main password)
Safe to re-run: skips if today's link was already posted; never posts a stale brief.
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


def xrpc(method, body=None, token=None, params=""):
    req = urllib.request.Request(
        f"{PDS}/{method}{params}", method="POST" if body is not None else "GET",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read() or b"{}")


def build_post(data):
    lead = data["market_stories"][0]
    url = SITE + (lead.get("permalink") or "") + ("&" if "?" in (lead.get("permalink") or "") else "?") + UTM
    head = f"Today's Bull Brief: {lead['title']}"
    summary = lead["summary"]
    room = 290 - len(head) - 4
    if len(summary) > room:
        summary = summary[: room - 1].rsplit(" ", 1)[0] + "…"
    text = f"{head}\n\n{summary}"
    return text, url, lead


def main():
    handle = os.environ.get("BLUESKY_HANDLE", "").strip()
    pw = os.environ.get("BLUESKY_APP_PASSWORD", "").strip()
    if not handle or not pw:
        sys.exit("BLUESKY_HANDLE and BLUESKY_APP_PASSWORD are required.")
    with open("content.json", encoding="utf-8") as f:
        data = json.load(f)
    today = datetime.datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
    if data.get("date_iso") != today:
        print(f"Brief is dated {data.get('date_iso')}, not {today}; not posting stale news.")
        return
    text, url, lead = build_post(data)

    session = xrpc("com.atproto.server.createSession", {"identifier": handle, "password": pw})
    tok, did = session["accessJwt"], session["did"]

    feed = xrpc("app.bsky.feed.getAuthorFeed", token=tok, params=f"?actor={did}&limit=10")
    for item in feed.get("feed", []):
        ext = (item.get("post", {}).get("record", {}).get("embed") or {}).get("external") or {}
        if lead.get("permalink") and lead["permalink"] in ext.get("uri", ""):
            print("Already posted today's brief; skipping.")
            return

    record = {
        "$type": "app.bsky.feed.post",
        "text": text,
        "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
        "langs": ["en"],
        # Link card (shows title + description under the post).
        "embed": {"$type": "app.bsky.embed.external",
                  "external": {"uri": url, "title": lead["title"][:300], "description": "The Bull Brief: finance news explained for high schoolers."}},
    }
    try:
        res = xrpc("com.atproto.repo.createRecord", {"repo": did, "collection": "app.bsky.feed.post", "record": record}, token=tok)
    except urllib.error.HTTPError as e:
        sys.exit(f"Bluesky post failed: HTTP {e.code} {e.read().decode('utf-8', 'replace')}")
    print(f"Posted to Bluesky: {res.get('uri')}")


if __name__ == "__main__":
    main()
