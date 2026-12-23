/**
 * Cloudflare Worker for *.xn--yczenia-vwb.com.pl and customers' custom hostnames.
 *
 *  GET  /w/{token}        card: fetch API → inject data into the template page (one round trip)
 *  GET  /s/{token}        colleagues' signing page
 *  GET  /preview/{token}  HR panel preview (signed token, framed only by the panel)
 *  GET  /t/*              static template assets (published versions: immutable)
 *  GET  /thumbnails/*     template thumbnails for the HR panel gallery
 *  ANY  /api/*            proxied to the backend (same origin, no CORS)
 *
 * Without API_ORIGIN the Worker runs on fixtures (npm run dev, e2e tests).
 * See docs/cards-architektura.md.
 */
import { FIXTURES } from "./generated/fixtures.ts";
import {
  brandStyle,
  createNonce,
  escapeJson,
  FIXTURE_NAME,
  isTemplateRef,
  kvTtl,
  PREVIEW_TOKEN,
  pageHeaders,
  sha256Hex,
  TOKEN,
  templatePagePath,
} from "./security.ts";

export interface Env {
  ASSETS: Fetcher;
  CARD_TEMPLATES?: KVNamespace; // sha256(token) → "slug@version" (no personal data)
  ALIASES?: KVNamespace; // alias host → primary host (301)
  API_ORIGIN?: string;
  WORKER_SHARED_SECRET?: string;
  PANEL_ORIGIN?: string;
  PANEL_HOST?: string; // app.xn--yczenia-vwb.com.pl — passed straight to the origin, never handled here
  DEV?: string;
}

type Json = Record<string, unknown>;
type ApiResult = { status: number; body: Json | null } | { status: "unavailable" };

const API_TIMEOUT_MS = 800;
const WRITE_TIMEOUT_MS = 10_000;
const FALLBACK_PAGE = "/t/_fallback/page.html";
const SIGN_PAGE = "/t/_sign/page.html";
const IMMUTABLE = /^\/t\/[a-z0-9-]+\/v\d+\//;

// --- Backend access --------------------------------------------------------------

function apiHeaders(request: Request, env: Env, host: string): Headers {
  const headers = new Headers(request.headers);
  headers.delete("cookie");
  headers.set("X-Forwarded-Host", host);
  headers.set("X-Forwarded-For", request.headers.get("CF-Connecting-IP") ?? "");
  // The visitor's IP for backend rate limits (trusted only together with the secret).
  headers.set("X-Client-IP", request.headers.get("CF-Connecting-IP") ?? "");
  headers.set("X-Forwarded-Proto", "https");
  headers.set("X-Worker-Secret", env.WORKER_SHARED_SECRET ?? "");
  return headers;
}

async function fetchApi(request: Request, env: Env, path: string): Promise<ApiResult> {
  const host = new URL(request.url).host;
  if (!env.API_ORIGIN) return fixtureApi(path);
  try {
    const response = await fetch(new URL(path, env.API_ORIGIN), {
      headers: apiHeaders(request, env, host),
      signal: AbortSignal.timeout(API_TIMEOUT_MS),
    });
    if (response.status >= 500) return { status: "unavailable" };
    return { status: response.status, body: (await response.json().catch(() => null)) as Json | null };
  } catch {
    return { status: "unavailable" };
  }
}

async function proxyApi(request: Request, env: Env, url: URL): Promise<Response> {
  if (!["GET", "POST"].includes(request.method)) return new Response(null, { status: 405 });
  if (!env.API_ORIGIN) return fixtureApiResponse(request, url);
  try {
    const response = await fetch(new URL(url.pathname + url.search, env.API_ORIGIN), {
      method: request.method,
      headers: apiHeaders(request, env, url.host),
      body: request.method === "POST" ? request.body : null,
      signal: AbortSignal.timeout(WRITE_TIMEOUT_MS),
    });
    const proxied = new Response(response.body, response);
    proxied.headers.set("Cache-Control", "private, no-store");
    return proxied;
  } catch {
    return Response.json({ detail: "" }, { status: 503, headers: { "Cache-Control": "no-store" } });
  }
}

// --- Fixtures (dev / tests) -------------------------------------------------------

function fixtureApi(path: string): ApiResult {
  const [, , kind, name, action] = path.split("/"); // "", "api", "r"|"preview", name, action?
  if (kind === "preview") return { status: 200, body: FIXTURES.preview };
  if (name === "invalid") return { status: 404, body: { detail: "Nie znaleziono kartki." } };
  if (name === "offline") return { status: "unavailable" };
  if (name === "expired") {
    const { template, locale, company } = FIXTURES.default;
    return { status: 410, body: { template, locale, company } };
  }
  if (action === "sign") return { status: 200, body: FIXTURES[`sign-${name}`] ?? FIXTURES["sign-default"] };
  const body = FIXTURES[name];
  return body ? { status: 200, body } : { status: 404, body: { detail: "Nie znaleziono kartki." } };
}

async function fixtureApiResponse(request: Request, url: URL): Promise<Response> {
  const action = url.pathname.split("/")[4];
  if (request.method === "POST") {
    if (action === "open") return new Response(null, { status: 204 });
    if (action === "sign") return Response.json({ ok: true }, { status: 201 });
    if (action === "select") {
      const body = (await request.json().catch(() => ({}))) as Json;
      const gift = FIXTURES["gift-open"].gift as { options: { id: string; name: string }[] };
      const option = gift.options.find((o) => o.id === String(body.product_id));
      return option
        ? Response.json({ ok: true, option_id: option.id, name: option.name })
        : Response.json({ detail: "Ten prezent nie jest dostępny." }, { status: 422 });
    }
    return new Response(null, { status: 404 });
  }
  const result = fixtureApi(url.pathname);
  if (result.status === "unavailable") return Response.json({ detail: "" }, { status: 503 });
  return Response.json(result.body, { status: result.status });
}

// --- Page assembly ----------------------------------------------------------------

async function renderPage(
  request: Request,
  env: Env,
  pagePath: string,
  data: Json,
  { status = 200, framed = false } = {},
): Promise<Response | null> {
  const asset = await env.ASSETS.fetch(new URL(pagePath, request.url));
  if (!asset.ok) return null;
  const nonce = createNonce();
  const style = brandStyle(data.company);
  const rewritten = new HTMLRewriter()
    .on("head", {
      element(head) {
        if (style) head.append(`<style nonce="${nonce}">${style}</style>`, { html: true });
      },
    })
    .on("body", {
      element(body) {
        body.prepend(`<script type="application/json" id="card-data">${escapeJson(data)}</script>`, { html: true });
      },
    })
    .transform(asset);
  const frameAncestors = framed ? (env.PANEL_ORIGIN ?? "'none'") : undefined;
  return new Response(rewritten.body, {
    status,
    headers: pageHeaders(nonce, { frameAncestors, dev: env.DEV === "1" }),
  });
}

async function fallback(request: Request, env: Env, status: number, data: Json): Promise<Response> {
  const kind = status === 404 ? "invalid" : status === 410 ? "expired" : "unavailable";
  const page = await renderPage(request, env, FALLBACK_PAGE, { ...data, status: kind }, { status });
  return page ?? new Response("Not found", { status });
}

async function templatePage(request: Request, env: Env, data: Json, options = {}): Promise<Response> {
  const path = templatePagePath(data.template);
  const page = path && (await renderPage(request, env, path, data, options));
  return page || fallback(request, env, 503, { company: data.company, locale: data.locale });
}

async function cardPage(request: Request, env: Env, ctx: ExecutionContext, token: string): Promise<Response> {
  const tokenKey = `card:${await sha256Hex(token)}`;
  const result = await fetchApi(request, env, `/api/r/${token}`);

  if (result.status === "unavailable") {
    // Degrade at the edge: the right template for this token, without personal data.
    const ref = await env.CARD_TEMPLATES?.get(tokenKey);
    if (ref && isTemplateRef(ref)) return templatePage(request, env, { template: ref, offline: true });
    return fallback(request, env, 503, {});
  }
  if (result.status === 200 && result.body) {
    if (env.CARD_TEMPLATES && typeof result.body.template === "string") {
      ctx.waitUntil(
        env.CARD_TEMPLATES.put(tokenKey, result.body.template, { expirationTtl: kvTtl(result.body.expires_at) }),
      );
    }
    return templatePage(request, env, result.body);
  }
  // 410: branding only; 404/401/anything else: nothing about the company is revealed.
  return fallback(request, env, result.status === 410 ? 410 : 404, result.status === 410 ? (result.body ?? {}) : {});
}

async function signPage(request: Request, env: Env, token: string): Promise<Response> {
  const result = await fetchApi(request, env, `/api/r/${token}/sign`);
  if (result.status === "unavailable") return fallback(request, env, 503, {});
  if (result.status !== 200 || !result.body) return fallback(request, env, 404, {});
  return (await renderPage(request, env, SIGN_PAGE, result.body)) ?? fallback(request, env, 503, {});
}

async function previewPage(request: Request, env: Env, url: URL, token: string): Promise<Response> {
  // Dev-only: /preview/{slug}@{version}?fixture=long-name&brand=dark&lang=en
  if (isTemplateRef(token)) {
    if (env.DEV !== "1") return fallback(request, env, 404, {});
    const fixture = FIXTURES[url.searchParams.get("fixture") ?? "default"] ?? FIXTURES.default;
    const data: Json = structuredClone(fixture);
    data.template = token;
    data.preview = true;
    if (url.searchParams.get("lang") === "en") data.locale = "en";
    if (url.searchParams.get("brand") === "dark") {
      data.company = { ...(data.company as Json), colors: { primary: "#111827", accent: "#1f2937" } };
    }
    return templatePage(request, env, data);
  }
  const result = await fetchApi(request, env, `/api/preview/${token}`);
  if (result.status === "unavailable") return fallback(request, env, 503, {});
  if (result.status !== 200 || !result.body) return fallback(request, env, 404, {});
  return templatePage(request, env, result.body, { framed: true });
}

async function staticAsset(request: Request, env: Env, url: URL): Promise<Response> {
  const asset = await env.ASSETS.fetch(request);
  const response = new Response(asset.body, asset);
  const immutable = IMMUTABLE.test(url.pathname) && asset.ok;
  response.headers.set("Cache-Control", immutable ? "public, max-age=31536000, immutable" : "public, max-age=300");
  response.headers.set("X-Content-Type-Options", "nosniff");
  return response;
}

export default {
  async fetch(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    const url = new URL(request.url);
    // The wildcard route also matches the HR panel host: hand it to the origin untouched.
    if (env.PANEL_HOST && url.hostname === env.PANEL_HOST) return fetch(request);
    const [, section, param] = url.pathname.split("/");

    if (section === "api") return proxyApi(request, env, url);
    if (request.method !== "GET" && request.method !== "HEAD") return new Response(null, { status: 405 });

    const primary = await env.ALIASES?.get(url.host);
    if (primary) return Response.redirect(`https://${primary}${url.pathname}${url.search}`, 301);

    if (section === "t" || section === "thumbnails" || url.pathname === "/registry.json") {
      return staticAsset(request, env, url);
    }
    if (section === "w" && param && TOKEN.test(param)) return cardPage(request, env, ctx, param);
    if (section === "s" && param && TOKEN.test(param)) return signPage(request, env, param);
    if (section === "preview" && param && PREVIEW_TOKEN.test(decodeURIComponent(param))) {
      return previewPage(request, env, url, decodeURIComponent(param));
    }
    // Dev only: /w/{fixture}, /s/{fixture} (incl. "invalid", "expired", "offline").
    if (env.DEV === "1" && param && FIXTURE_NAME.test(param)) {
      if (section === "w") return cardPage(request, env, ctx, param);
      if (section === "s") return signPage(request, env, param);
    }
    return fallback(request, env, 404, {});
  },
} satisfies ExportedHandler<Env>;
