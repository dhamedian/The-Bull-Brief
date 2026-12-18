/**
 * The Bull Brief - Cloudflare Worker
 *
 * POST /subscribe  {"email": "..."}  ->  adds the address to Brevo list 2.
 *
 * Why this exists: the Brevo API key must never be in index.html (Brevo's
 * scanner found it in the public repo and revoked it once). The browser talks
 * to this Worker; only the Worker knows the key, stored as an encrypted secret.
 * Unlike the old no-cors form post, the site gets a real success/failure answer.
 *
 * Secrets / vars (set in the Cloudflare dashboard or with `wrangler secret put`):
 *   BREVO_API_KEY          (secret, required)
 *   ALLOWED_ORIGINS        (var) comma-separated sites allowed to call this
 *   BREVO_LIST_ID          (var) defaults to 2
 *   BREVO_DOI_TEMPLATE_ID  (var, optional) turns on double opt-in
 *   DOI_REDIRECT_URL       (var, optional) where the confirm link lands
 *   BREVO_UTM_ATTRIBUTES   (var, optional) "true" once the UTM_SOURCE / UTM_MEDIUM /
 *                          UTM_CAMPAIGN / UTM_CONTENT contact attributes exist in Brevo
 *   DAILY_EMAIL            (var, optional) "off" stops the daily send below
 *   WELCOME_EMAIL          (var, optional) "off" stops the welcome email
 *
 * Also, on a schedule (cron triggers, weekday mornings UTC), the Worker emails the day's
 * brief to list 2 as a Brevo campaign. It reuses the same Brevo key, so no extra secret.
 * Safety, same rules as scripts/send_email.py:
 *   - only sends a brief dated today (Pacific time); never stale news
 *   - never sends twice: skips if a campaign named "Bull Brief YYYY-MM-DD" already exists
 *     (so it also can't double up with the GitHub Actions sender if that's ever turned on)
 * GET /email-status shows what it would do right now, without sending anything.
 *
 * Backup trigger: GitHub's own cron sometimes doesn't fire. If the brief still isn't today's
 * when this Worker's schedule runs, it starts the GitHub workflow itself. Needs the optional
 * secret GITHUB_TOKEN (fine-grained token, this repo only, "Actions: Read and write").
 */

const SITE = "https://thebullbrief.pages.dev/";
// Bumped whenever the scheduled behaviour changes; the GitHub health check fails until the
// deployed Worker reports at least this version (so a forgotten deploy can't go unnoticed).
const VERSION = 2;

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

function corsHeaders(origin, allowed) {
  return {
    "Access-Control-Allow-Origin": allowed.includes(origin) ? origin : allowed[0],
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Max-Age": "86400",
    Vary: "Origin",
  };
}

function json(body, status, headers) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...headers, "Content-Type": "application/json" },
  });
}

async function brevo(env, path, payload, method = "POST") {
  return fetch(`https://api.brevo.com/v3${path}`, {
    method,
    headers: {
      "api-key": env.BREVO_API_KEY,
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });
}

const todayPT = () =>
  new Intl.DateTimeFormat("en-CA", { timeZone: "America/Los_Angeles" }).format(new Date());

// Is today (Pacific) a brief day? Weekdays that aren't stock market holidays. The Worker's
// cron triggers fire every day on purpose: Cloudflare and GitHub don't number weekdays the same
// way, and "1-5" in Cloudflare silently skipped Fridays. So the code decides, not the cron.
async function briefDay() {
  const today = todayPT();
  const wd = new Intl.DateTimeFormat("en-US", { timeZone: "America/Los_Angeles", weekday: "short" })
    .format(new Date());
  if (wd === "Sat" || wd === "Sun") return { ok: false, reason: `no brief today (${wd}, weekend)` };
  try {
    const r = await fetch(`${SITE}holidays.json?t=${Date.now()}`, { cf: { cacheTtl: 0 } });
    if (r.ok && ((await r.json()).closed || []).includes(today)) {
      return { ok: false, reason: `no brief today (${today} is a stock market holiday)` };
    }
  } catch (e) {
    // Can't read the holiday list: act like a normal weekday rather than miss a real one.
    console.log(`holidays.json unreadable: ${e}`);
  }
  return { ok: true };
}

const clean = (t) => String(t || "").replace(/[<>&"]/g, "");

async function sender(env) {
  const r = await brevo(env, "/senders", undefined, "GET");
  if (!r.ok) return null;
  const list = (await r.json()).senders || [];
  const s = list.find((x) => x.active) || null;
  return s && { name: "The Bull Brief", email: s.email };
}

// Decide whether today's brief should be emailed. With send=true, actually send it.
async function dailyEmail(env, send) {
  if (!env.BREVO_API_KEY) return { send: false, reason: "no Brevo key" };
  if ((env.DAILY_EMAIL || "").toLowerCase() === "off") return { send: false, reason: "DAILY_EMAIL is off" };
  const day = await briefDay();
  if (!day.ok) return { send: false, reason: day.reason };
  const today = todayPT();
  const r = await fetch(`${SITE}content.json?t=${Date.now()}`, { cf: { cacheTtl: 0 } });
  if (!r.ok) return { send: false, reason: `content.json HTTP ${r.status}` };
  const data = await r.json();
  if (data.date_iso !== today) return { send: false, reason: `brief is dated ${data.date_iso}, today is ${today}` };
  const email = data.email || {};
  if (!email.html || !email.subject) return { send: false, reason: "brief has no email.html/subject" };
  const name = `Bull Brief ${today}`;
  const lr = await brevo(env, "/emailCampaigns?limit=50&sort=desc", undefined, "GET");
  if (!lr.ok) return { send: false, reason: `Brevo campaign list HTTP ${lr.status}` };
  if (((await lr.json()).campaigns || []).some((c) => c.name === name)) {
    return { send: false, reason: `'${name}' already exists (already sent)` };
  }
  const from = await sender(env);
  if (!from) return { send: false, reason: "no active verified sender in Brevo" };
  if (!send) return { send: true, reason: "ready (dry run, nothing sent)", subject: email.subject };
  const listId = parseInt(env.BREVO_LIST_ID || "2", 10);
  const cr = await brevo(env, "/emailCampaigns", {
    name, subject: email.subject, previewText: email.preheader || "", sender: from,
    recipients: { listIds: [listId] }, htmlContent: email.html,
  });
  if (cr.status !== 201) return { send: false, reason: `create failed HTTP ${cr.status}: ${await cr.text()}` };
  const { id } = await cr.json();
  const sr = await brevo(env, `/emailCampaigns/${id}/sendNow`, undefined);
  if (sr.status !== 204) return { send: false, reason: `campaign ${id} created, send failed HTTP ${sr.status}` };
  return { send: true, reason: `sent campaign ${id}`, subject: email.subject };
}

// C5: a short welcome email right after someone subscribes, so they don't hear nothing
// until the next weekday morning.
async function welcome(env, to) {
  if ((env.WELCOME_EMAIL || "").toLowerCase() === "off") return;
  const from = await sender(env);
  if (!from) return;
  let lead = "";
  try {
    const d = await (await fetch(`${SITE}content.json`)).json();
    const s = (d.market_stories || [])[0];
    if (s && s.permalink) {
      lead = `<p style="margin:0 0 16px">A taste of the latest edition: <a href="${SITE}${clean(s.permalink)}" style="color:#00a37a">${clean(s.title)}</a></p>`;
    }
  } catch {}
  const html = `<div style="font-family:Arial,Helvetica,sans-serif;max-width:560px;margin:0 auto;color:#111;line-height:1.6">
<h1 style="font-size:22px;margin:0 0 12px">Welcome to The Bull Brief</h1>
<p style="margin:0 0 16px">You're in. Every weekday morning you'll get a five-minute email with the
financial news that matters, explained in plain English, plus a word of the day and a quick quiz.</p>
${lead}
<p style="margin:0 0 16px">Every story links to the real article it's based on, so you can always check the source.</p>
<p style="margin:0 0 24px"><a href="${SITE}?utm_source=brevo&utm_medium=email&utm_campaign=welcome" style="background:#00e5a0;color:#001a0e;padding:12px 20px;border-radius:8px;text-decoration:none;font-weight:bold">Read today's brief</a></p>
<p style="font-size:13px;color:#666;margin:0">Tip: if this landed in Promotions or Spam, move it to your inbox so tomorrow's brief finds you.
Didn't sign up? Just ignore this email. Every daily brief has a one-click unsubscribe link at the bottom. Not financial advice.</p></div>`;
  const text = `Welcome to The Bull Brief!\n\nEvery weekday morning you'll get a five-minute email with the financial news that matters, explained in plain English.\n\nRead today's brief: ${SITE}\n\nDidn't sign up? Just ignore this email. Every daily brief has an unsubscribe link. Not financial advice.`;
  const r = await brevo(env, "/smtp/email", {
    sender: from, to: [{ email: to }], subject: "Welcome to The Bull Brief",
    htmlContent: html, textContent: text, tags: ["welcome"],
  });
  if (!r.ok) console.log(`Welcome email failed ${r.status}: ${await r.text()}`);
}

export default {
  async scheduled(event, env, ctx) {
    let result;
    try {
      result = await dailyEmail(env, true);
    } catch (e) {
      // A network error must not skip the backup trigger and the alarm below.
      result = { send: false, reason: `error: ${e}` };
    }
    console.log(`Daily email (${event.cron}): ${JSON.stringify(result)}`);
    if (env.GITHUB_TOKEN && /^brief is dated /.test(result.reason || "")) {
      // Today's brief is missing: ask GitHub to run the daily workflow now.
      const r = await fetch(
        "https://api.github.com/repos/dhamedian/The-Bull-Brief/actions/workflows/daily-update.yml/dispatches",
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${env.GITHUB_TOKEN}`,
            Accept: "application/vnd.github+json",
            "User-Agent": "bull-brief-worker",
            "X-GitHub-Api-Version": "2022-11-28",
          },
          body: JSON.stringify({ ref: "main" }),
        });
      console.log(`Brief missing, started GitHub workflow: HTTP ${r.status}`);
    }
    // Last email slot of the day and nothing went out: tell the owner, so a missed day
    // can never pass silently again (this alarm doesn't depend on GitHub at all).
    const lastSlot = new Date(event.scheduledTime).getUTCHours() === 17;
    if (lastSlot && !result.send && !/already exists|^no brief today/.test(result.reason || "")) {
      const from = await sender(env);
      if (from) {
        const r = await brevo(env, "/smtp/email", {
          sender: from, to: [{ email: from.email }], tags: ["alarm"],
          subject: `Bull Brief alarm: no email went out today (${todayPT()})`,
          textContent: `Today's daily email was not sent.

Reason: ${result.reason}

` +
            `If today is a stock market holiday, ignore this. Otherwise: to publish today's brief now, ` +
            `open https://github.com/dhamedian/The-Bull-Brief/actions/workflows/daily-update.yml and click ` +
            `"Run workflow". Worker status: https://bull-brief.dhamedian1.workers.dev/health`,
        });
        console.log(`Owner alarm email: HTTP ${r.status}`);
      }
    }
  },

  async fetch(request, env, ctx) {
    const allowed = (env.ALLOWED_ORIGINS || "https://dhamedian.github.io")
      .split(",").map((s) => s.trim()).filter(Boolean);
    const origin = request.headers.get("Origin") || "";
    const cors = corsHeaders(origin, allowed);
    const { pathname } = new URL(request.url);

    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
    if (pathname === "/health") {
      // Also confirms the Brevo key works (the GitHub health check reads this).
      const r = env.BREVO_API_KEY ? await brevo(env, "/account", undefined, "GET") : null;
      // And that the backup trigger is allowed to start the daily GitHub run. We ask GitHub to
      // run it on a branch that doesn't exist: 422 ("no such ref") proves the key has permission,
      // and nothing actually runs. 401/403 means the key is wrong or missing the Actions permission.
      let gh = "no token";
      if (env.GITHUB_TOKEN) {
        const g = await fetch(
          "https://api.github.com/repos/dhamedian/The-Bull-Brief/actions/workflows/daily-update.yml/dispatches",
          { method: "POST", body: JSON.stringify({ ref: "health-check-no-such-branch" }),
            headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`, Accept: "application/vnd.github+json",
                       "User-Agent": "bull-brief-worker", "X-GitHub-Api-Version": "2022-11-28" } });
        gh = g.status === 422 ? true : `HTTP ${g.status}`;
      }
      return json({ ok: true, version: VERSION, brevo: r ? r.ok : "no key", github_backup: gh }, 200, cors);
    }
    if (pathname === "/email-status" && request.method === "GET") {
      return json(await dailyEmail(env, false), 200, cors);
    }
    if (pathname !== "/subscribe" || request.method !== "POST") {
      return json({ ok: false, error: "not_found" }, 404, cors);
    }
    if (!allowed.includes(origin)) return json({ ok: false, error: "forbidden" }, 403, cors);
    if (!env.BREVO_API_KEY) return json({ ok: false, error: "not_configured" }, 500, cors);

    let body;
    try {
      body = await request.json();
    } catch {
      return json({ ok: false, error: "bad_request" }, 400, cors);
    }
    // Honeypot: real people never fill the hidden "website" field; bots do.
    if (body.website) return json({ ok: true }, 200, cors);

    const email = String(body.email || "").trim().toLowerCase();
    if (email.length > 254 || !EMAIL_RE.test(email)) {
      return json({ ok: false, error: "invalid_email" }, 400, cors);
    }

    const listId = parseInt(env.BREVO_LIST_ID || "2", 10);
    // Which post brought this subscriber (only stored if the attributes exist in Brevo).
    const attributes = {};
    if (env.BREVO_UTM_ATTRIBUTES === "true" && body.utm && typeof body.utm === "object") {
      for (const k of ["utm_source", "utm_medium", "utm_campaign", "utm_content"]) {
        const v = String(body.utm[k] || "").replace(/[^\w.-]/g, "").slice(0, 60);
        if (v) attributes[k.toUpperCase()] = v;
      }
    }
    const extra = Object.keys(attributes).length ? { attributes } : {};
    const doiTemplate = parseInt(env.BREVO_DOI_TEMPLATE_ID || "", 10);

    let res;
    if (doiTemplate) {
      // Double opt-in: Brevo emails a confirm link; the contact joins the list on click.
      res = await brevo(env, "/contacts/doubleOptinConfirmation", {
        email,
        includeListIds: [listId],
        ...extra,
        templateId: doiTemplate,
        redirectionUrl: env.DOI_REDIRECT_URL || allowed[0],
      });
    } else {
      // listIds must be a real JSON array of integers, e.g. [2].
      res = await brevo(env, "/contacts", { email, listIds: [listId], updateEnabled: true, ...extra });
    }

    if (res.status === 201 && !doiTemplate) ctx.waitUntil(welcome(env, email)); // brand-new subscriber only
    if (res.status === 201 || res.status === 204) {
      return json({ ok: true, confirm: Boolean(doiTemplate) }, 200, cors);
    }
    const detail = await res.text();
    console.log(`Brevo ${res.status}: ${detail}`); // visible in the Worker's logs
    if (res.status === 400 && detail.includes("duplicate_parameter")) {
      return json({ ok: true, already: true }, 200, cors);
    }
    return json({ ok: false, error: "upstream" }, 502, cors);
  },
};
