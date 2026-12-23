/**
 * Freeze a draft version: build it once and store the artifact in published/.
 * From now on build.js copies the artifact instead of rebuilding it, so later
 * changes in shared/ can never alter cards that were already sent.
 *
 *   npm run publish-template -- birthday-confetti@1
 */
import { rmSync } from "node:fs";
import { join } from "node:path";
import {
  buildTemplateVersion,
  hashDir,
  PUBLISHED,
  PUBLISHED_INDEX,
  readPublished,
  templateVersions,
  writeJson,
} from "./lib.js";

const ref = process.argv[2];
if (!ref || !/^[a-z0-9-]+@\d+$/.test(ref)) {
  console.error("Usage: npm run publish-template -- <slug>@<version>");
  process.exit(1);
}
const version = templateVersions().find((v) => v.ref === ref);
if (!version) throw new Error(`${ref}: no such template version`);
const published = readPublished();
if (published[ref]) throw new Error(`${ref} is already published — create a new version instead`);

const outDir = join(PUBLISHED, version.manifest.slug, `v${version.manifest.version}`);
rmSync(outDir, { recursive: true, force: true });
await buildTemplateVersion(version, outDir);
published[ref] = { source: hashDir(version.dir), artifact: hashDir(outDir), published_at: new Date().toISOString() };
writeJson(PUBLISHED_INDEX, Object.fromEntries(Object.entries(published).sort()));
console.log(`Published ${ref} → published/${version.manifest.slug}/v${version.manifest.version}`);
