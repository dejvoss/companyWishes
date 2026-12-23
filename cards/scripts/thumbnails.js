/**
 * Template thumbnails for the HR panel gallery: cards/thumbnails/{slug}@{version}.jpg.
 * Starts the Worker in fixtures mode, screenshots every template with the sample
 * content of its occasion (fixtures/sample-{occasion}.json), reduced motion on.
 *
 *   npm run thumbnails            (after npm run build)
 */
import { spawn } from "node:child_process";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "@playwright/test";
import { ROOT, templateVersions } from "./lib.js";

const PORT = 8790;
const BASE = `http://127.0.0.1:${PORT}`;
const OUT = join(ROOT, "thumbnails");

const worker = spawn(
  "npx",
  [
    "wrangler",
    "dev",
    "--config",
    "worker/wrangler.toml",
    "--port",
    String(PORT),
    "--ip",
    "127.0.0.1",
    "--var",
    "DEV:1",
  ],
  { cwd: ROOT, stdio: "ignore", detached: true },
);

async function waitForWorker() {
  for (let i = 0; i < 60; i += 1) {
    try {
      if ((await fetch(`${BASE}/t/_fallback/page.html`)).ok) return;
    } catch {}
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  throw new Error("Worker did not start");
}

try {
  await waitForWorker();
  mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({ channel: process.env.PW_CHANNEL ?? "chrome" });
  const page = await browser.newPage({ viewport: { width: 390, height: 480 }, reducedMotion: "reduce" });
  for (const { ref, manifest } of templateVersions()) {
    await page.goto(`${BASE}/preview/${ref}?fixture=sample-${manifest.occasion}`);
    await page.locator("#card-root:not([aria-busy])").waitFor();
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: join(OUT, `${ref}.jpg`), type: "jpeg", quality: 78 });
    console.log(`  thumbnails/${ref}.jpg`);
  }
  await browser.close();
} finally {
  process.kill(-worker.pid);
}
