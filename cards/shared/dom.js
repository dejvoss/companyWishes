export const $ = (selector, root = document) => root.querySelector(selector);

/** Create an element; text is always set with textContent (never innerHTML). */
export function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

export function setBusy(button, busy) {
  button.disabled = busy;
  button.setAttribute("aria-busy", String(busy));
}

export function showError(box, message) {
  box.textContent = message || "";
  box.hidden = !message;
}

/** Flag invalid fields with aria-invalid, focus the first one; true when all valid. */
export function validateForm(form) {
  let first = null;
  for (const field of form.querySelectorAll("input, textarea")) {
    const invalid = !field.checkValidity();
    field.setAttribute("aria-invalid", String(invalid));
    if (invalid && !first) first = field;
  }
  first?.focus();
  return !first;
}
