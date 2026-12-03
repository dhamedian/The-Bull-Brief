/**
 * thebullbrief.pages.dev: the site's clean public address (Cloudflare Pages, free).
 *
 * GitHub Pages still builds and hosts everything; this tiny Pages Function just
 * serves https://dhamedian.github.io/The-Bull-Brief/* at the root of the nicer
 * address, so it is always exactly as up to date as the GitHub site. Nothing to
 * redeploy when the daily brief changes.
 *
 * Deploy (only when this file changes): Cloudflare Pages project "thebullbrief",
 * direct upload of this single file. See docs/OWNER_STEPS.md.
 */
const ORIGIN = "https://dhamedian.github.io/The-Bull-Brief";

export default {
  async fetch(request) {
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("Method not allowed", { status: 405 });
    }
    const url = new URL(request.url);
    // content.json changes every morning: never let an edge cache hold it long.
    const fresh = /\.json$/.test(url.pathname);
    const upstream = await fetch(ORIGIN + url.pathname + url.search, {
      method: request.method,
      headers: { "User-Agent": request.headers.get("User-Agent") || "bull-brief-proxy" },
      redirect: "manual",
      cf: { cacheTtl: fresh ? 0 : 120, cacheEverything: !fresh },
    });

    // GitHub Pages redirects like /archive -> /The-Bull-Brief/archive/: keep them on this address.
    if (upstream.status >= 300 && upstream.status < 400) {
      const loc = (upstream.headers.get("Location") || "/")
        .replace(/^https?:\/\/dhamedian\.github\.io/, "")
        .replace(/^\/The-Bull-Brief/, "");
      return new Response(null, { status: upstream.status, headers: { Location: loc || "/" } });
    }

    const headers = new Headers(upstream.headers);
    headers.delete("x-github-request-id");
    if (fresh) headers.set("Cache-Control", "no-store");
    return new Response(upstream.body, { status: upstream.status, headers });
  },
};
