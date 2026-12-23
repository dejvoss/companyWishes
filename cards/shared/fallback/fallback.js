/** Generic card for invalid / expired links and API outages. Never personal data. */
import { $ } from "../dom.js";
import { createTranslator, translateStatic } from "../i18n.js";
import { applyBrand, readCardData, renderBrand } from "../runtime.js";

const TEXTS = {
  invalid: ["invalid_title", "invalid_text"],
  expired: ["expired_title", "expired_text"],
  unavailable: ["unavailable_title", "unavailable_text"],
};

const root = document.getElementById("card-root");
const data = readCardData();
const locale = data.locale === "en" ? "en" : "pl";
const t = createTranslator(locale);
document.documentElement.lang = locale;
translateStatic(document, t);
applyBrand(data.company, "#fffdf8");
renderBrand(root, data.company);
const [title, text] = TEXTS[data.status] || TEXTS.unavailable;
$("[data-fallback-title]").textContent = t(title);
$("[data-fallback-text]").textContent = t(text);
document.title = t(title);
root.removeAttribute("aria-busy");
