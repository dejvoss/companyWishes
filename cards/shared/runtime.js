/**
 * Card runtime — bundled into every template version (so a published card never
 * changes when shared/ does). Reads #card-data injected by the Worker, applies
 * branding, builds `ctx` and mounts the template.
 */
import { createApi, tokenFromPath } from "./api.js";
import { ensureContrast, isHex } from "./color.js";
import { mountConfetti } from "./components/confetti/mount.js";
import { mountEnvelope } from "./components/envelope/index.js";
import { mountGiftPicker } from "./components/gift-picker/index.js";
import { mountSignatures } from "./components/signatures/index.js";
import { $ } from "./dom.js";
import { createTranslator, formatDate, translateStatic, yearsLabel } from "./i18n.js";

const AUTO_TRACK_DELAY_MS = 2000;

export function readCardData() {
  const node = document.getElementById("card-data");
  if (!node) return { offline: true };
  try {
    return JSON.parse(node.textContent || "{}");
  } catch {
    return { offline: true };
  }
}

/** Company colours → CSS tokens, with contrast-safe "ink" variants for text/buttons. */
export function applyBrand(company, background) {
  const colors = company?.colors;
  if (!colors) return;
  const root = document.documentElement.style;
  if (isHex(colors.primary)) {
    root.setProperty("--brand-primary", colors.primary);
    root.setProperty("--brand-primary-ink", ensureContrast(colors.primary, background));
  }
  if (isHex(colors.accent)) {
    root.setProperty("--brand-accent", colors.accent);
    root.setProperty("--brand-accent-ink", ensureContrast(colors.accent, background));
  }
}

/** Fill [data-brand] with the company logo or name. */
export function renderBrand(root, company) {
  const slot = $("[data-brand]", root);
  if (!slot || !company) return;
  slot.classList.add("brand", "chip");
  slot.textContent = "";
  if (company.logo_url) {
    const logo = document.createElement("img");
    Object.assign(logo, { src: company.logo_url, alt: company.name, decoding: "async" });
    slot.append(logo);
  } else {
    slot.textContent = company.name;
  }
  slot.hidden = false;
}

/**
 * Fill the standard content slots every template shares, so templates only
 * describe their look: [data-kicker] [data-headline] [data-message] [data-sender]
 * [data-years] (+ [data-years-number], [data-years-label]) and [data-signatures].
 */
export function fillContent(root, data, ctx, { occasion } = {}) {
  const recipient = data.recipient;
  const slot = (name) => root.querySelector(`[data-${name}]`);
  const set = (name, text) => {
    const node = slot(name);
    if (!node) return;
    node.textContent = text || "";
    node.hidden = !text;
  };
  if (occasion) set("kicker", ctx.t(`kicker_${occasion}`));
  set("headline", recipient?.headline || ctx.t("generic_headline"));
  set("message", recipient?.message || ctx.t("generic_message"));
  set("sender", recipient?.sender || data.company?.name || "");
  const years = recipient?.years;
  const yearsSlot = slot("years");
  if (yearsSlot) {
    const show = Number.isInteger(years) && years > 0;
    yearsSlot.hidden = !show;
    if (show) {
      set("years-number", String(years));
      set("years-label", ctx.yearsLabel(years).replace(String(years), "").trim());
    }
  }
  const signatures = slot("signatures");
  if (signatures) ctx.signatures(signatures, data.signatures);
}

function createTracker({ api, disabled }) {
  let sent = false;
  return (event) => {
    if (event !== "open" || sent || disabled) return;
    sent = true;
    api.open().catch(() => {});
  };
}

/** Templates without an envelope (or with reduced motion) never get an "open" click:
 *  count the first interaction or 2 s of visibility instead. */
function autoTrack(track) {
  const fire = () => track("open");
  const events = ["pointerdown", "keydown", "scroll", "touchstart"];
  for (const name of events) addEventListener(name, fire, { once: true, passive: true });
  const arm = () => setTimeout(() => !document.hidden && fire(), AUTO_TRACK_DELAY_MS);
  if (document.hidden) document.addEventListener("visibilitychange", arm, { once: true });
  else arm();
}

export function boot(template, manifest) {
  const root = document.getElementById("card-root");
  const data = readCardData();
  const locale = manifest.locales.includes(data.locale) ? data.locale : manifest.locales[0];
  const t = createTranslator(locale);
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const offline = Boolean(data.offline);
  const preview = Boolean(data.preview);
  const api = createApi(tokenFromPath());
  const track = createTracker({ api, disabled: preview || offline });
  const paper = manifest.brand.backgrounds[0];

  document.documentElement.lang = locale;
  translateStatic(document, t);
  applyBrand(data.company, paper);
  renderBrand(root, data.company);
  if (offline) {
    const banner = $("[data-banner]");
    if (banner) {
      banner.textContent = t("offline");
      banner.hidden = false;
    }
  }

  const ctx = {
    t,
    locale,
    reducedMotion,
    preview,
    offline,
    api,
    track,
    formatDate: (iso) => formatDate(locale, iso),
    yearsLabel: (n) => yearsLabel(t, locale, n),
    envelope: (slot, options) => mountEnvelope(slot, { t, reducedMotion, ...options }),
    signatures: (slot, list) => mountSignatures(slot, list, { t }),
    giftPicker: (slot, gift) => mountGiftPicker(slot, gift, { t, locale, api, preview, offline }),
    confetti: (options) => mountConfetti({ reducedMotion, paper, ...options }),
    fillContent: (target, content) => fillContent(target, content, ctx, { occasion: manifest.occasion }),
    /** Standard reveal: envelope (if the template has one) → card, open tracking, motif. */
    reveal: (target, { card, motif, colors, image, emoji } = {}) => {
      const show = ({ byUser }) => {
        card.hidden = false;
        if (byUser) {
          track("open");
          card.classList.add("is-entering");
          card.focus({ preventScroll: true });
        }
        if (motif) ctx.confetti({ motif, colors });
      };
      const slot = target.querySelector("[data-envelope]");
      if (manifest.features.envelope && slot) ctx.envelope(slot, { image, emoji, onOpen: show });
      else show({ byUser: false });
    },
  };

  if (!manifest.features.envelope || reducedMotion) autoTrack(track);

  try {
    template.mount(root, data, ctx);
  } catch (error) {
    // Never leave the recipient with a blank page.
    console.error(error);
    root.textContent = "";
    const heading = document.createElement("h1");
    heading.className = "chip";
    heading.textContent = t("generic_headline");
    root.append(heading);
  }
  root.removeAttribute("aria-busy");
}
