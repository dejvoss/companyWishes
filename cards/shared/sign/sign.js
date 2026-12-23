/** Colleagues' signing page (/s/{sign_token}). Data: signContext from #card-data. */
import { createApi, tokenFromPath } from "../api.js";
import { startMotif } from "../components/confetti/index.js";
import { $, setBusy, showError, validateForm } from "../dom.js";
import { createTranslator, translateStatic } from "../i18n.js";
import { applyBrand, readCardData, renderBrand } from "../runtime.js";

const root = document.getElementById("card-root");
const data = readCardData();
const locale = data.locale === "en" ? "en" : "pl";
const t = createTranslator(locale);
const api = createApi(tokenFromPath());
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

document.documentElement.lang = locale;
translateStatic(document, t);
applyBrand(data.company, "#fffdf8");
renderBrand(root, data.company);

const name = data.recipient?.first_name;
$("[data-sign-title]").textContent = name ? t("sign_title", { name }) : t("sign_title_generic");
document.title = $("[data-sign-title]").textContent;
const count = $("[data-sign-count]");
count.textContent = data.signature_count ? t("sign_count", { n: data.signature_count }) : t("sign_count_zero");

const form = $("[data-sign-form]");
const error = $("[data-sign-error]");
if (data.offline || !data.can_sign) {
  form.hidden = true;
  count.textContent = data.offline ? t("offline") : t("sign_closed");
}

const textarea = $("#sign-message");
const counter = $("#sign-message-count");
textarea.addEventListener("input", () => {
  counter.textContent = `${textarea.value.length} / 500`;
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  showError(error, "");
  if (!validateForm(form)) return showError(error, t("fix_fields"));
  const button = $("button[type=submit]", form);
  setBusy(button, true);
  try {
    await api.sign(Object.fromEntries(new FormData(form).entries()));
    form.hidden = true;
    count.hidden = true;
    const done = $("[data-sign-done]");
    done.hidden = false;
    done.focus();
    startMotif({ motif: "confetti", reducedMotion });
  } catch (err) {
    showError(
      error,
      err.status === 429
        ? t("too_many")
        : err.status && err.status < 500 && err.message
          ? err.message
          : t("save_failed"),
    );
  } finally {
    setBusy(button, false);
  }
});
root.removeAttribute("aria-busy");
