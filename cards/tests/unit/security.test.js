import assert from "node:assert/strict";
import { test } from "node:test";
import {
  brandStyle,
  contentSecurityPolicy,
  escapeJson,
  kvTtl,
  sha256Hex,
  templatePagePath,
} from "../../worker/src/security.ts";

test("escapeJson cannot break out of <script>", () => {
  const out = escapeJson({ text: "</script><script>alert(1)</script> & <!--  " });
  assert.ok(!out.includes("<") && !out.includes(">") && !out.includes("&"));
  assert.ok(!out.includes(" "));
  assert.deepEqual(JSON.parse(out), { text: "</script><script>alert(1)</script> & <!--  " });
});

test("brandStyle accepts only #RRGGBB", () => {
  assert.equal(
    brandStyle({ colors: { primary: "#0B3D91", accent: "#F2A900" } }),
    ":root{--brand-primary:#0B3D91;--brand-accent:#F2A900}",
  );
  assert.equal(brandStyle({ colors: { primary: "red;}body{display:none", accent: "#fff" } }), "");
  assert.equal(brandStyle(null), "");
});

test("templatePagePath validates the template reference", () => {
  assert.equal(templatePagePath("birthday-confetti@1"), "/t/birthday-confetti/v1/page.html");
  assert.equal(templatePagePath("../../etc@1"), null);
  assert.equal(templatePagePath("x@0"), null);
  assert.equal(templatePagePath(42), null);
});

test("CSP uses the nonce only for styles and blocks framing by default", () => {
  const csp = contentSecurityPolicy("abc");
  assert.match(csp, /style-src 'self' 'nonce-abc'/);
  assert.match(csp, /script-src 'self';/);
  assert.match(csp, /frame-ancestors 'none'/);
  assert.match(
    contentSecurityPolicy("abc", { frameAncestors: "https://app.xn--yczenia-vwb.com.pl" }),
    /frame-ancestors https:\/\/app\.xn--yczenia-vwb\.com\.pl/,
  );
});

test("kvTtl follows link expiry within bounds", () => {
  const now = Date.parse("2026-09-23T00:00:00Z");
  assert.equal(kvTtl("2026-09-24T00:00:00Z", now), 86400);
  assert.equal(kvTtl("2020-01-01T00:00:00Z", now), 60);
  assert.equal(kvTtl(null, now), 365 * 24 * 3600);
});

test("sha256Hex", async () => {
  assert.equal(await sha256Hex("abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
});
