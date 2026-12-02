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
 */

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

async function brevo(env, path, payload) {
  return fetch(`https://api.brevo.com/v3${path}`, {
    method: "POST",
    headers: {
      "api-key": env.BREVO_API_KEY,
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(payload),
  });
}

export default {
  async fetch(request, env) {
    const allowed = (env.ALLOWED_ORIGINS || "https://dhamedian.github.io")
      .split(",").map((s) => s.trim()).filter(Boolean);
    const origin = request.headers.get("Origin") || "";
    const cors = corsHeaders(origin, allowed);
    const { pathname } = new URL(request.url);

    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
    if (pathname === "/health") return json({ ok: true }, 200, cors);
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
