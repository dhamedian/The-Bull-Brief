"""
Growth component 4: which posts actually produced subscribers?

Pulls list-2 contacts from Brevo (with the UTM_* attributes the Worker stores on
signup), groups new subscribers by where they came from, and lines that up with the
drafts you approved in the Growth Queue. Feed what you learn back into
growth/config.json (drop communities that never convert, try more like the ones
that do).

    BREVO_API_KEY=... python growth/attribution.py [days]     (default: last 30 days)

Needs the Worker's BREVO_UTM_ATTRIBUTES=true (see docs/GROWTH.md); signups from
before that, or with no tagged link, show up as "(untagged)".
"""
import collections
import datetime
import glob
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def contacts(key, list_id=2):
    out, offset = [], 0
    while True:
        req = urllib.request.Request(
            f"https://api.brevo.com/v3/contacts/lists/{list_id}/contacts?limit=500&offset={offset}",
            headers={"api-key": key, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            page = json.loads(r.read()).get("contacts", [])
        out += page
        if len(page) < 500:
            return out
        offset += 500


def main():
    key = os.environ.get("BREVO_API_KEY") or sys.exit("Set BREVO_API_KEY first.")
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)
    new = [c for c in contacts(key)
           if datetime.datetime.fromisoformat(c["createdAt"].replace("Z", "+00:00")) >= since]

    by_source = collections.Counter()
    for c in new:
        a = c.get("attributes") or {}
        src = a.get("UTM_SOURCE") or "(untagged)"
        detail = a.get("UTM_CONTENT") or a.get("UTM_CAMPAIGN") or ""
        by_source[f"{src} {detail}".strip()] += 1

    approved = collections.Counter()
    for path in glob.glob(os.path.join(HERE, "queue", "*.json")):
        with open(path, encoding="utf-8") as f:
            for d in json.load(f).get("drafts", []):
                if d.get("status") == "approved":
                    approved[f"reddit r-{d['subreddit'].lower()}"] += 1

    print(f"New subscribers in the last {days} days: {len(new)}\n")
    print(f"{'Source':40} {'Signups':>8} {'Posts approved':>15}")
    for src in sorted(set(by_source) | set(approved), key=lambda s: -by_source[s]):
        print(f"{src:40} {by_source[src]:>8} {approved.get(src, 0):>15}")
    print("\nTip: a community with posts but zero signups after a few tries is a signal to stop "
          "posting there; put that effort into the ones that convert.")


if __name__ == "__main__":
    main()
