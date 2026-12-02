"""
Optional replacement for the Make.com scenario: create + send today's Brevo
campaign straight from GitHub Actions.

Only runs when the repo variable EMAIL_VIA_ACTIONS is "true" (see the daily
workflow), so it can't double-send while Make.com is still switched on.

Safety:
  - refuses to send if content.json isn't today's brief (never email stale news)
  - refuses to send twice: skips if a campaign named "Bull Brief YYYY-MM-DD" exists
Env: BREVO_API_KEY (secret), BREVO_SENDER_EMAIL (variable), BREVO_SENDER_NAME,
     BREVO_LIST_ID (default 2)
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

API = "https://api.brevo.com/v3"


def call(method, path, key, body=None):
    req = urllib.request.Request(
        API + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"api-key": key, "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode("utf-8", "replace")}


def fail(msg):
    print(f"::error::{msg}", flush=True)
    sys.exit(1)


def main():
    key = os.environ.get("BREVO_API_KEY", "").strip()
    sender = os.environ.get("BREVO_SENDER_EMAIL", "").strip()
    if not key or not sender:
        fail("BREVO_API_KEY secret and BREVO_SENDER_EMAIL variable are both required.")
    list_id = int(os.environ.get("BREVO_LIST_ID", "2") or 2)

    with open("content.json", encoding="utf-8") as f:
        data = json.load(f)
    today = datetime.datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
    if data.get("date_iso") != today:
        fail(f"content.json is dated {data.get('date_iso')}, not today ({today}). Not emailing stale news.")
    email = data.get("email") or {}
    if not email.get("html") or not email.get("subject"):
        fail("content.json has no email.html / email.subject.")

    name = f"Bull Brief {today}"
    status, existing = call("GET", "/emailCampaigns?limit=50&sort=desc", key)
    if status != 200:
        fail(f"Brevo campaign list failed: HTTP {status} {existing}")
    if any(c.get("name") == name for c in existing.get("campaigns", [])):
        print(f"Campaign '{name}' already exists; not sending twice.")
        return

    status, created = call("POST", "/emailCampaigns", key, {
        "name": name,
        "subject": email["subject"],
        "previewText": email.get("preheader", ""),
        "sender": {"name": os.environ.get("BREVO_SENDER_NAME", "The Bull Brief"), "email": sender},
        "recipients": {"listIds": [list_id]},   # a real JSON array of integers
        "htmlContent": email["html"],
    })
    if status != 201:
        fail(f"Creating the campaign failed: HTTP {status} {created}")
    cid = created["id"]
    status, sent = call("POST", f"/emailCampaigns/{cid}/sendNow", key)
    if status != 204:
        fail(f"Campaign {cid} was created but sending failed: HTTP {status} {sent}")
    print(f"Sent campaign {cid} ('{email['subject']}') to list {list_id}.")


if __name__ == "__main__":
    main()
