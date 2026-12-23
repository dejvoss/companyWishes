import { el } from "../../dom.js";

const OPEN_DURATION_MS = 900;

/**
 * Envelope opened by tap/click/Enter. Calls `onOpen()` once the letter is out.
 * With reduced motion the envelope is skipped: the final state is shown at once.
 */
export function mountEnvelope(slot, { t, reducedMotion, emoji = "", image = "", onOpen }) {
  if (reducedMotion) {
    slot.hidden = true;
    onOpen({ byUser: false });
    return;
  }
  slot.classList.add("envelope");
  const button = el("button", "envelope__button");
  button.type = "button";
  button.setAttribute("aria-describedby", "envelope-hint");
  const letter = el("span", "envelope__letter", image ? undefined : emoji);
  if (image) {
    const picture = el("img", "envelope__image");
    Object.assign(picture, { src: image, alt: "", decoding: "async" });
    letter.append(picture);
  }
  for (const part of [
    el("span", "envelope__back"),
    letter,
    el("span", "envelope__front"),
    el("span", "envelope__flap"),
    el("span", "envelope__seal"),
  ]) {
    part.setAttribute("aria-hidden", "true");
    button.append(part);
  }
  button.append(el("span", "visually-hidden", t("open_envelope")));
  const hint = el("p", "envelope__hint chip", t("envelope_hint"));
  hint.id = "envelope-hint";
  slot.append(button, hint);

  button.addEventListener(
    "click",
    () => {
      slot.classList.add("is-open");
      setTimeout(() => {
        slot.hidden = true;
        onOpen({ byUser: true });
      }, OPEN_DURATION_MS);
    },
    { once: true },
  );
}
