/** Scaffold a new template: npm run new-template -- birthday-minimal [occasion] */
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ROOT, validateManifest, writeJson } from "./lib.js";

const [slug, occasion = "birthday"] = process.argv.slice(2);
if (!slug || !/^[a-z0-9]+(-[a-z0-9]+)*$/.test(slug)) {
  console.error("Usage: npm run new-template -- <slug> [occasion]");
  process.exit(1);
}
const dir = join(ROOT, "templates", slug, "v1");
if (existsSync(dir)) throw new Error(`templates/${slug}/v1 already exists`);

const manifest = {
  slug,
  version: 1,
  occasion,
  name: slug.replace(/-/g, " "),
  locales: ["pl", "en"],
  features: { envelope: true, signatures: true, gift_picker: false, actions: [] },
  fields: {
    first_name: { required: true },
    years: { required: false },
    message: { required: true, max_length: 600 },
  },
  brand: { uses: ["--brand-primary", "--brand-accent", "logo"], backgrounds: ["#fffdf8"], min_contrast: "AA" },
};
validateManifest(manifest, slug);
mkdirSync(join(dir, "assets"), { recursive: true });
writeJson(join(dir, "manifest.json"), manifest);
writeFileSync(
  join(dir, "index.html"),
  `<header data-brand hidden></header>
<section data-envelope></section>
<article class="tpl" data-card hidden tabindex="-1" aria-labelledby="tpl-headline">
  <div class="paper tpl__paper">
    <p class="kicker" data-kicker></p>
    <h1 class="tpl__headline" id="tpl-headline" data-headline></h1>
    <p class="tpl__message" data-message></p>
    <p class="tpl__sender" data-sender></p>
  </div>
  <section data-signatures hidden></section>
</article>
`,
);
writeFileSync(
  join(dir, "style.css"),
  `:root { --card-bg-from: #fde2e4; --card-bg-to: #e2ece9; --card-paper: #fffdf8; }
.tpl { width: 100%; display: grid; gap: var(--space-6); }
.tpl__paper { text-align: center; }
.tpl__headline { font-family: var(--font-display); font-size: clamp(1.75rem, 6vw, 2.4rem); margin: 0 0 var(--space-4); }
.tpl__message { white-space: pre-line; color: var(--card-ink-soft); }
.tpl__sender { font-weight: 700; color: var(--brand-accent-ink); }
`,
);
writeFileSync(
  join(dir, "card.js"),
  `/** ${slug} v1 — content slots and the reveal come from the shared runtime. */
export default {
  mount(root, data, ctx) {
    ctx.fillContent(root, data);
    ctx.reveal(root, { card: root.querySelector("[data-card]"), motif: "confetti" });
  },
  unmount() {},
};
`,
);
console.log(`Created templates/${slug}/v1 — preview: npm run dev, then /preview/${slug}@1?fixture=sample-${occasion}`);
