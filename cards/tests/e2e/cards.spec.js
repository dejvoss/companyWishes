import { readdirSync, readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

// Every template version in the repo, rendered with its occasion's sample content.
const TEMPLATES = readdirSync("templates").flatMap((slug) =>
  readdirSync(`templates/${slug}`).map((version) => {
    const manifest = JSON.parse(readFileSync(`templates/${slug}/${version}/manifest.json`, "utf8"));
    return { ref: `${slug}@${manifest.version}`, occasion: manifest.occasion, envelope: manifest.features.envelope };
  }),
);

// Fixtures × viewports (projects). Reduced motion makes renders deterministic and
// exercises the "final state without animation" path required by the spec.
const VISUAL = [
  "default",
  "long-name",
  "no-signatures",
  "many-signatures",
  "no-years",
  "dark-brand",
  "borderline-contrast",
  "en",
  "jubilee",
  "gift-open",
  "gift-selected",
  "gift-closed",
];

test.describe("templates × fixtures", () => {
  test.use({ reducedMotion: "reduce" });

  for (const fixture of VISUAL) {
    test(`${fixture}: renders final state, passes axe, matches screenshot`, async ({ page }) => {
      await page.goto(`/w/${fixture}`);
      await expect(page.locator("[data-card]")).toBeVisible();
      await expect(page.locator(".envelope__button")).toHaveCount(0);
      await expect(page.locator("#card-root")).not.toHaveAttribute("aria-busy", "true");

      const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
      expect(axe.violations.map((v) => `${v.id}: ${v.nodes.length}`)).toEqual([]);

      await expect(page).toHaveScreenshot(`${fixture}.png`, { fullPage: true });
    });
  }

  for (const [path, name] of [
    ["/w/invalid", "fallback-invalid"],
    ["/w/expired", "fallback-expired"],
    ["/s/default", "sign"],
  ]) {
    test(`${name}: axe + screenshot`, async ({ page }) => {
      await page.goto(path);
      const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
      expect(axe.violations.map((v) => `${v.id}: ${v.nodes.length}`)).toEqual([]);
      await expect(page).toHaveScreenshot(`${name}.png`, { fullPage: true });
    });
  }
});

test.describe("every template", () => {
  test.use({ reducedMotion: "reduce" });

  for (const { ref, occasion } of TEMPLATES) {
    test(`${ref}: final state, axe, screenshot`, async ({ page }) => {
      await page.goto(`/preview/${ref}?fixture=sample-${occasion}`);
      await expect(page.locator("[data-card]")).toBeVisible();
      await expect(page.locator("#card-root")).not.toHaveAttribute("aria-busy", "true");
      await page.evaluate(() => document.fonts.ready);
      const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
      expect(axe.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" ")}`)).toEqual([]);
      await expect(page).toHaveScreenshot(`template-${ref}.png`, { fullPage: true });
    });
  }

  test("thumbnails exist for every template (HR gallery)", async ({ request }) => {
    for (const { ref } of TEMPLATES) {
      const response = await request.get(`/thumbnails/${ref}.jpg`);
      expect(response.status(), ref).toBe(200);
    }
  });
});

test.describe("behaviour", () => {
  test("envelope: open is tracked only after the click, never on load", async ({ page }) => {
    const opens = [];
    page.on("request", (r) => r.method() === "POST" && r.url().endsWith("/open") && opens.push(r.url()));
    await page.goto("/w/default");
    await page.waitForTimeout(2500);
    expect(opens).toHaveLength(0);
    await page.locator(".envelope__button").click({ force: true });
    await expect(page.locator("[data-card]")).toBeVisible();
    await expect.poll(() => opens.length).toBe(1);
  });

  test("template without envelope counts the open after 2 s of visibility", async ({ page }) => {
    const opens = [];
    page.on("request", (r) => r.method() === "POST" && r.url().endsWith("/open") && opens.push(r.url()));
    await page.goto("/w/jubilee");
    await expect.poll(() => opens.length, { timeout: 5000 }).toBe(1);
  });

  test("preview never tracks and cannot save a gift", async ({ page }) => {
    const posts = [];
    page.on("request", (r) => r.method() === "POST" && posts.push(r.url()));
    await page.goto("/preview/holiday-snow@1?fixture=gift-open");
    await page.locator(".envelope__button").click({ force: true });
    await expect(page.locator(".gift__form button[type=submit]")).toBeDisabled();
    await page.waitForTimeout(2500);
    expect(posts).toHaveLength(0);
  });

  test("injected content is text, never markup", async ({ page }) => {
    let dialog = false;
    page.on("dialog", async (d) => {
      dialog = true;
      await d.dismiss();
    });
    await page.goto("/w/xss");
    await page.locator(".envelope__button").click({ force: true });
    await expect(page.locator(".signature__text")).toHaveText("</script><script>alert('xss')</script>");
    await expect(page.locator("img[src=x]")).toHaveCount(0);
    expect(dialog).toBe(false);
  });

  test("gift picker validates and saves", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/w/gift-open");
    const form = page.locator(".gift__form");
    await form.getByRole("button", { name: "Zapisz wybór" }).click();
    await expect(form.locator(".form-error")).toBeVisible();
    await expect(page.locator("#gift-full_name")).toHaveAttribute("aria-invalid", "true");

    await page.getByLabel("Zestaw kosmetyków naturalnych").check({ force: true });
    await page.getByLabel("Imię i nazwisko").fill("Anna Nowak");
    await page.getByLabel("Ulica i numer").fill("ul. Długa 5");
    await page.getByLabel("Kod pocztowy").fill("00-950");
    await page.getByLabel("Miejscowość").fill("Warszawa");
    await form.getByRole("button", { name: "Zapisz wybór" }).click();
    await expect(page.locator(".gift__status")).toContainText("Zestaw kosmetyków naturalnych");
  });

  test("colleagues can sign", async ({ page }) => {
    await page.goto("/s/default");
    await page.getByLabel("Twój podpis").fill("Kasia");
    await page.getByLabel("Życzenia").fill("Sto lat!");
    await page.getByRole("button", { name: "Dodaj życzenia" }).click();
    await expect(page.getByText("Dziękujemy!")).toBeVisible();
  });

  test("closed card cannot be signed", async ({ page }) => {
    await page.goto("/s/closed");
    await expect(page.locator("[data-sign-form]")).toBeHidden();
    await expect(page.getByText("Tej kartki nie można już podpisać.")).toBeVisible();
  });

  test("statuses and security headers", async ({ page, request }) => {
    for (const [path, status] of [
      ["/w/invalid", 404],
      ["/w/expired", 410],
      ["/w/offline", 503],
    ]) {
      expect((await request.get(path)).status(), path).toBe(status);
    }
    const response = await request.get("/w/default");
    const headers = response.headers();
    expect(headers["cache-control"]).toBe("private, no-store");
    expect(headers["x-frame-options"]).toBe("DENY");
    expect(headers["content-security-policy"]).toMatch(/style-src 'self' 'nonce-[^']+'/);
    expect(headers["content-security-policy"]).not.toContain("unsafe-inline");

    const asset = await request.get("/t/birthday-confetti/v1/card.js");
    expect(asset.headers()["cache-control"]).toContain("immutable");
    await page.goto("/w/offline");
    await expect(page.getByText("Kartka chwilowo niedostępna")).toBeVisible();
  });

  test("english locale", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/w/en");
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.getByRole("heading", { name: "Wishes from the team" })).toBeVisible();
  });
});
