import { el } from "../../dom.js";

/** Colleagues' wishes. Hidden when there are none (optional section in the contract). */
export function mountSignatures(slot, signatures, { t }) {
  if (!Array.isArray(signatures) || signatures.length === 0) {
    slot.hidden = true;
    return;
  }
  slot.classList.add("signatures");
  const title = el("h2", "section-title chip", t("signatures_title"));
  title.id = "signatures-title";
  slot.setAttribute("aria-labelledby", title.id);
  const list = el("ul", "signatures__list");
  list.setAttribute("role", "list");
  for (const signature of signatures) {
    const item = el("li", "signature");
    item.append(el("p", "signature__text", signature.text), el("p", "signature__author", signature.author));
    list.append(item);
  }
  slot.append(title, list);
  slot.hidden = false;
}
