"""
Builds the daily email's HTML from content.json data.

Email clients are stuck in ~2005: inline styles only, table layouts, no flexbox,
no grid, no external CSS, no web fonts. Everything here follows those rules.
The result goes into content.json as email.html, so Make.com (or
scripts/send_email.py) only has to pass one ready-made field to Brevo.
"""
import html
import re

SITE = "https://dhamedian.github.io/The-Bull-Brief/"
UTM = "utm_source=brevo&amp;utm_medium=email&amp;utm_campaign=daily-brief"
FONT = "font-family:Arial,Helvetica,sans-serif;"
ACCENT = "#00a375"


def link(anchor=""):
    return f"{SITE}?{UTM}{anchor}"


def esc(s):
    return html.escape(str(s or ""), quote=True)


def strip_tags(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def story_block(s, lead=False):
    src = s.get("source") or {}
    src_line = ""
    if src.get("url"):
        src_line = (f'<div style="{FONT}font-size:12px;color:#888888;padding-top:4px;">Source: '
                    f'<a href="{esc(src["url"])}" style="color:#888888;">{esc(src.get("source"))}</a></div>')
    size = "20px" if lead else "16px"
    return (
        f'<tr><td style="padding:14px 0;border-bottom:1px solid #eeeeee;">'
        f'<div style="{FONT}font-size:11px;letter-spacing:1px;text-transform:uppercase;color:{ACCENT};">{esc(s.get("cat"))}</div>'
        f'<div style="{FONT}font-size:{size};font-weight:bold;color:#111111;padding:4px 0 6px;">{esc(s.get("title"))}</div>'
        f'<div style="{FONT}font-size:14px;line-height:22px;color:#333333;">{esc(s.get("summary"))}</div>'
        f'{src_line}</td></tr>')


def build_email_html(data):
    email = data.get("email") or {}
    stories = []
    for section in ("market_stories", "world_stories", "tech_stories", "personal_stories"):
        stories.extend(data.get(section) or [])
    lead, rest = (stories[0], stories[1:]) if stories else ({}, [])
    w = data.get("word_of_day") or {}
    q = data.get("quiz") or {}
    preheader = esc(email.get("preheader", ""))
    market = (data.get("markets") or {}).get("email_html", "")

    wod = ""
    if w.get("word"):
        wod = (f'<tr><td style="padding:18px;background:#f3fbf8;border-left:3px solid {ACCENT};">'
               f'<div style="{FONT}font-size:11px;letter-spacing:1px;text-transform:uppercase;color:{ACCENT};">Word of the Day</div>'
               f'<div style="{FONT}font-size:20px;font-weight:bold;color:#111111;padding:4px 0;">{esc(w["word"])}</div>'
               f'<div style="{FONT}font-size:14px;line-height:22px;color:#333333;">{esc(w.get("definition"))}</div></td></tr>')
    quiz = ""
    if q.get("question"):
        quiz = (f'<tr><td style="padding:18px 0;">'
                f'<div style="{FONT}font-size:11px;letter-spacing:1px;text-transform:uppercase;color:{ACCENT};">Daily Quiz</div>'
                f'<div style="{FONT}font-size:15px;color:#111111;padding:6px 0 10px;">{esc(q["question"])}</div>'
                f'<a href="{link("#today")}" style="{FONT}font-size:14px;color:{ACCENT};font-weight:bold;">Answer it on the site &rarr;</a></td></tr>')

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>The Bull Brief</title></head>
<body style="margin:0;padding:0;background:#f4f5f7;">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;mso-hide:all;">{preheader}&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#f4f5f7;">
<tr><td align="center" style="padding:20px 10px;">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;width:100%;background:#ffffff;">
<tr><td style="background:#060912;padding:22px 28px;">
  <div style="{FONT}font-size:24px;font-weight:bold;color:#ffffff;">The <span style="color:#00e5a0;">Bull</span> Brief</div>
  <div style="{FONT}font-size:12px;color:#8c96af;padding-top:4px;">{esc(data.get("date"))} &middot; Finance for the next generation</div>
</td></tr>
<tr><td style="padding:8px 28px 24px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    {story_block(lead, lead=True) if lead else ""}
    {"".join(story_block(s) for s in rest)}
  </table>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:18px;">
    {wod}{quiz}
  </table>
  {market}
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr><td align="center" style="padding:18px 0 6px;">
      <a href="{link()}" style="{FONT}display:inline-block;background:{ACCENT};color:#ffffff;font-size:15px;font-weight:bold;text-decoration:none;padding:12px 24px;">Read the full brief &rarr;</a>
    </td></tr>
  </table>
</td></tr>
<tr><td style="padding:18px 28px;background:#fafafa;border-top:1px solid #eeeeee;">
  <div style="{FONT}font-size:11px;line-height:18px;color:#888888;">
    Written by AI from that morning's real headlines, each linked to its source. Built by a high school student.
    Not financial advice.<br>
    <a href="{{{{ unsubscribe }}}}" style="color:#888888;">Unsubscribe</a>
  </div>
</td></tr>
</table>
</td></tr></table>
</body></html>"""


def build_email_text(data):
    """Plain-text version (C4): better deliverability and accessibility."""
    lines = [f"THE BULL BRIEF - {data.get('date', '')}", ""]
    for section in ("market_stories", "world_stories", "tech_stories", "personal_stories"):
        for s in data.get(section) or []:
            lines += [s.get("title", "").upper(), strip_tags(s.get("summary", ""))]
            if (s.get("source") or {}).get("url"):
                lines.append(f"Source: {s['source']['source']} {s['source']['url']}")
            lines.append("")
    w = data.get("word_of_day") or {}
    if w.get("word"):
        lines += [f"WORD OF THE DAY: {w['word']}", w.get("definition", ""), ""]
    m = data.get("markets") or {}
    if m.get("instruments"):
        lines.append(f"MARKETS (as of {m.get('as_of', '')}, ETFs shown for indexes)")
        for i in m["instruments"] + m.get("watchlist", []):
            pct = i.get("change_pct")
            lines.append(f"  {i['symbol']}: {i['price']}" + (f" ({pct:+.2f}%)" if pct is not None else ""))
        lines.append("")
    lines += [f"Read the full brief: {SITE}?utm_source=brevo&utm_medium=email&utm_campaign=daily-brief",
              "", "AI-written from real headlines. Not financial advice.", "Unsubscribe: {{ unsubscribe }}"]
    return "\n".join(lines)
