import { defineConfig } from "@playwright/test";

const PORT = 8789;

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 30_000,
  fullyParallel: true,
  reporter: [["list"]],
  // Screenshot baselines are produced in the official Playwright image (npm run test:e2e:update),
  // the same environment CI uses, so fonts and rendering match exactly.
  snapshotPathTemplate: "{testDir}/__screenshots__/{projectName}/{arg}{ext}",
  expect: { toHaveScreenshot: { maxDiffPixelRatio: 0.01, animations: "disabled" } },
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    channel: process.env.PW_CHANNEL ?? "chrome",
  },
  // The Worker in fixtures mode (no API_ORIGIN) — the same code that runs in production.
  webServer: {
    command: `npx wrangler dev --config worker/wrangler.toml --port ${PORT} --ip 127.0.0.1 --var DEV:1`,
    url: `http://127.0.0.1:${PORT}/w/default`,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
  projects: [
    { name: "mobile", use: { viewport: { width: 390, height: 844 } } },
    { name: "desktop", use: { viewport: { width: 1280, height: 800 } } },
  ],
});
