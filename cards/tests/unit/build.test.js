import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { DIST, hashDir, ROOT, readPublished, templateVersions } from "../../scripts/lib.js";

test("every template version is built with page, bundle and manifest", () => {
  for (const { out } of templateVersions()) {
    for (const file of ["page.html", "card.js", "style.css", "manifest.json"]) {
      assert.ok(existsSync(join(DIST, out, file)), `${out}/${file}`);
    }
  }
});

test("built pages contain no data slot content — personal data is injected at the edge only", () => {
  for (const { out } of templateVersions()) {
    const html = readFileSync(join(DIST, out, "page.html"), "utf8");
    assert.ok(!html.includes('id="card-data"'));
    assert.ok(!/<script(?![^>]*\bsrc=)[^>]*>/.test(html), "no inline scripts (CSP)");
    assert.ok(!/<style/.test(html), "no inline styles (CSP)");
  }
});

test("registry lists every template version exactly once", () => {
  const registry = JSON.parse(readFileSync(join(DIST, "registry.json"), "utf8"));
  const refs = [...registry.published, ...registry.drafts].map((m) => `${m.slug}@${m.version}`).sort();
  assert.deepEqual(
    refs,
    templateVersions()
      .map((v) => v.ref)
      .sort(),
  );
});

test("published versions are frozen (sources and artifacts match published.json)", () => {
  const published = readPublished();
  for (const version of templateVersions().filter((v) => published[v.ref])) {
    assert.equal(hashDir(version.dir), published[version.ref].source, `${version.ref} sources changed`);
    const artifact = join(ROOT, "published", version.manifest.slug, `v${version.manifest.version}`);
    assert.equal(hashDir(artifact), published[version.ref].artifact, `${version.ref} artifact changed`);
  }
});
