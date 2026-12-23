/** Pure helpers (unit-tested with node:test). No Workers-only APIs here. */

const HEX = /^#[0-9a-fA-F]{6}$/;
const TEMPLATE_REF = /^([a-z0-9]+(?:-[a-z0-9]+)*)@([1-9][0-9]*)$/;

/**
 * JSON safe to place inside <script type="application/json">.
 * Escaping "<" makes "</script>" (and "<!--") impossible; U+2028/2029 are
 * escaped for older JS parsers.
 */
export function escapeJson(data: unknown): string {
  return JSON.stringify(data)
    .replace(/</g, "\\u003c")
    .replace(/>/g, "\\u003e")
    .replace(/&/g, "\\u0026")
    .replaceAll(String.fromCharCode(0x2028), "\\u2028")
    .replaceAll(String.fromCharCode(0x2029), "\\u2029");
}

/** Brand tokens as CSS. Only strict #RRGGBB values pass — nothing else can reach the stylesheet. */
export function brandStyle(company: unknown): string {
  const colors = (company as { colors?: Record<string, unknown> } | null)?.colors ?? {};
  const rules: string[] = [];
  if (typeof colors.primary === "string" && HEX.test(colors.primary)) rules.push(`--brand-primary:${colors.primary}`);
  if (typeof colors.accent === "string" && HEX.test(colors.accent)) rules.push(`--brand-accent:${colors.accent}`);
  return rules.length ? `:root{${rules.join(";")}}` : "";
}

/** "birthday-confetti@1" → "/t/birthday-confetti/v1/page.html"; anything else → null. */
export function templatePagePath(ref: unknown): string | null {
  if (typeof ref !== "string") return null;
  const match = TEMPLATE_REF.exec(ref);
  return match ? `/t/${match[1]}/v${match[2]}/page.html` : null;
}

export function isTemplateRef(value: string): boolean {
  return TEMPLATE_REF.test(value);
}

export const TOKEN = /^[A-Za-z0-9_-]{16,64}$/;
export const PREVIEW_TOKEN = /^[A-Za-z0-9_:.@-]{3,300}$/;
export const FIXTURE_NAME = /^[a-z0-9-]{1,40}$/;

export function contentSecurityPolicy(nonce: string, { frameAncestors = "'none'", dev = false } = {}): string {
  return [
    "default-src 'self'",
    "script-src 'self'",
    `style-src 'self' 'nonce-${nonce}'`,
    `img-src 'self' data: https:${dev ? " http:" : ""}`,
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    `frame-ancestors ${frameAncestors}`,
  ].join("; ");
}

export function pageHeaders(nonce: string, options: { frameAncestors?: string; dev?: boolean } = {}): Headers {
  const headers = new Headers({
    "Content-Type": "text/html; charset=utf-8",
    "Cache-Control": "private, no-store",
    "Content-Security-Policy": contentSecurityPolicy(nonce, options),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "X-Robots-Tag": "noindex, nofollow",
  });
  if (!options.frameAncestors) headers.set("X-Frame-Options", "DENY");
  return headers;
}

/** Seconds until `expiresAt` (ISO), clamped to [60 s, 400 days]; default one year. */
export function kvTtl(expiresAt: unknown, now = Date.now()): number {
  const max = 400 * 24 * 3600;
  if (typeof expiresAt !== "string") return 365 * 24 * 3600;
  const seconds = Math.floor((Date.parse(expiresAt) - now) / 1000);
  return Number.isFinite(seconds) ? Math.min(Math.max(seconds, 60), max) : 365 * 24 * 3600;
}

export async function sha256Hex(value: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export function createNonce(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return btoa(String.fromCharCode(...bytes));
}
