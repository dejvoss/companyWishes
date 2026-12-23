import { createHash } from "node:crypto";
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";
import Ajv2020 from "ajv/dist/2020.js";
import addFormats from "ajv-formats";
import * as esbuild from "esbuild";

export const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
export const DIST = join(ROOT, "dist");
export const PUBLISHED = join(ROOT, "published");
export const PUBLISHED_INDEX = join(PUBLISHED, "published.json");
export const SHARED = join(ROOT, "shared");

export const BUDGET = { js: 30 * 1024, css: 20 * 1024 }; // gzip bytes

export const readJson = (path) => JSON.parse(readFileSync(path, "utf8"));
export const writeJson = (path, data) => {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, `${JSON.stringify(data, null, 2)}\n`);
};

// --- Schemas ---------------------------------------------------------------------

const ajv = new Ajv2020({ allErrors: true, strict: false });
addFormats(ajv);
const cardSchema = readJson(join(ROOT, "schema/card-data.schema.json"));
ajv.addSchema(cardSchema);
const validateManifestFn = ajv.compile(readJson(join(ROOT, "schema/manifest.schema.json")));
export const validators = {
  card: ajv.getSchema(cardSchema.$id),
  expired: ajv.compile({ $ref: `${cardSchema.$id}#/$defs/expired` }),
  signContext: ajv.compile({ $ref: `${cardSchema.$id}#/$defs/signContext` }),
};

const formatErrors = (errors) => errors.map((e) => `${e.instancePath || "/"} ${e.message}`).join("; ");

export function validateManifest(manifest, where) {
  if (!validateManifestFn(manifest))
    throw new Error(`${where}: invalid manifest — ${formatErrors(validateManifestFn.errors)}`);
}

export function validateWith(kind, data, where) {
  const fn = validators[kind];
  if (!fn(data)) throw new Error(`${where}: does not match the API contract (${kind}) — ${formatErrors(fn.errors)}`);
}

// --- Files & hashes -------------------------------------------------------------

export function listFiles(dir) {
  const out = [];
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) out.push(...listFiles(path));
    else out.push(path);
  }
  return out.sort();
}

/** Stable hash of a directory tree: relative paths + contents. */
export function hashDir(dir) {
  const hash = createHash("sha256");
  for (const file of listFiles(dir)) {
    hash.update(relative(dir, file).split("\\").join("/"));
    hash.update("\0");
    hash.update(readFileSync(file));
    hash.update("\0");
  }
  return hash.digest("hex");
}

export function templateVersions() {
  const base = join(ROOT, "templates");
  const versions = [];
  for (const slug of readdirSync(base).sort()) {
    for (const v of readdirSync(join(base, slug)).sort()) {
      const dir = join(base, slug, v);
      const manifest = readJson(join(dir, "manifest.json"));
      validateManifest(manifest, `templates/${slug}/${v}`);
      if (manifest.slug !== slug || `v${manifest.version}` !== v) {
        throw new Error(`templates/${slug}/${v}: manifest slug/version must match the directory`);
      }
      versions.push({ dir, manifest, ref: `${slug}@${manifest.version}`, out: `t/${slug}/${v}` });
    }
  }
  return versions;
}

export const readPublished = () => (existsSync(PUBLISHED_INDEX) ? readJson(PUBLISHED_INDEX) : {});

// --- Bundling -----------------------------------------------------------------------

const COMPONENT_CSS = {
  envelope: "components/envelope/envelope.css",
  signatures: "components/signatures/signatures.css",
  gift_picker: "components/gift-picker/gift-picker.css",
};

function renderShell({ base, body, lang, title }) {
  const shell = readFileSync(join(SHARED, "page.html"), "utf8");
  const indented = body
    .trim()
    .split("\n")
    .map((line) => `    ${line}`)
    .join("\n");
  return shell
    .replaceAll("{{base}}", base)
    .replaceAll("{{lang}}", lang)
    .replaceAll("{{title}}", title)
    .replace("{{body}}", indented);
}

async function bundle({ outDir, jsEntry, cssFiles }) {
  mkdirSync(outDir, { recursive: true });
  await esbuild.build({
    stdin: { contents: jsEntry, resolveDir: ROOT, loader: "js", sourcefile: "entry.js" },
    bundle: true,
    format: "esm",
    minify: true,
    target: ["es2020"],
    legalComments: "none",
    outfile: join(outDir, "card.js"),
    logLevel: "warning",
  });
  await esbuild.build({
    loader: { ".woff2": "file", ".svg": "file" },
    assetNames: "assets/[name]-[hash]",
    stdin: {
      contents: cssFiles.map((file) => `@import ${JSON.stringify(file)};`).join("\n"),
      resolveDir: ROOT,
      loader: "css",
      sourcefile: "entry.css",
    },
    bundle: true,
    minify: true,
    external: ["/t/*"],
    outfile: join(outDir, "style.css"),
    logLevel: "warning",
  });
}

export function checkBudget(outDir, label) {
  const sizes = {
    js: gzipSync(readFileSync(join(outDir, "card.js"))).length,
    css: gzipSync(readFileSync(join(outDir, "style.css"))).length,
  };
  for (const kind of ["js", "css"]) {
    if (sizes[kind] > BUDGET[kind]) {
      throw new Error(`${label}: ${kind} is ${sizes[kind]} B gz, budget ${BUDGET[kind]} B`);
    }
  }
  return sizes;
}

/** Build one template version: runtime + components + template in one frozen bundle. */
export async function buildTemplateVersion({ dir, manifest }, outDir) {
  const js = (p) => JSON.stringify(p);
  const cssFiles = [
    join(SHARED, "fonts.css"),
    join(SHARED, "tokens.css"),
    join(SHARED, "base.css"),
    ...Object.entries(COMPONENT_CSS)
      .filter(([feature]) => manifest.features[feature])
      .map(([, file]) => join(SHARED, file)),
    join(dir, "style.css"),
  ];
  await bundle({
    outDir,
    jsEntry: [
      `import template from ${js(join(dir, "card.js"))};`,
      `import manifest from ${js(join(dir, "manifest.json"))};`,
      `import { boot } from ${js(join(SHARED, "runtime.js"))};`,
      "boot(template, manifest);",
    ].join("\n"),
    cssFiles,
  });
  if (existsSync(join(dir, "assets"))) cpSync(join(dir, "assets"), join(outDir, "assets"), { recursive: true });
  cpSync(join(dir, "manifest.json"), join(outDir, "manifest.json"));
  const base = `/t/${manifest.slug}/v${manifest.version}/`;
  writeFileSync(
    join(outDir, "page.html"),
    renderShell({
      base,
      body: readFileSync(join(dir, "index.html"), "utf8"),
      lang: manifest.locales[0],
      title: manifest.name,
    }),
  );
  return checkBudget(outDir, `${manifest.slug}@${manifest.version}`);
}

/** Non-versioned system pages (fallback, sign). Contain no personal data. */
export async function buildSystemPage(name, { title, css = [] }) {
  const src = join(SHARED, name);
  const outDir = join(DIST, "t", `_${name}`);
  await bundle({
    outDir,
    jsEntry: `import ${JSON.stringify(join(src, `${name}.js`))};`,
    cssFiles: [
      join(SHARED, "fonts.css"),
      join(SHARED, "tokens.css"),
      join(SHARED, "base.css"),
      ...css,
      join(src, `${name}.css`),
    ],
  });
  writeFileSync(
    join(outDir, "page.html"),
    renderShell({ base: `/t/_${name}/`, body: readFileSync(join(src, "index.html"), "utf8"), lang: "pl", title }),
  );
  return checkBudget(outDir, `_${name}`);
}
