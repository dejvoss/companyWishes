/* Progressive enhancement only — every page works without JS. */
(function () {
  "use strict";

  document.addEventListener("click", (event) => {
    const toggle = event.target.closest("[data-menu-toggle]");
    if (toggle) {
      const sidebar = document.querySelector(".sidebar");
      const open = sidebar.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", String(open));
      return;
    }

    const copy = event.target.closest("[data-copy]");
    if (copy) {
      const input = document.getElementById(copy.dataset.copy);
      if (!input || !navigator.clipboard) return;
      navigator.clipboard.writeText(input.value).then(() => {
        const label = copy.textContent;
        copy.textContent = "Skopiowano ✓";
        setTimeout(() => { copy.textContent = label; }, 1800);
      });
    }
  });

  // Confirmation for destructive / irreversible actions: <form data-confirm="...">
  document.addEventListener("submit", (event) => {
    const message = event.target.dataset.confirm;
    if (message && !window.confirm(message)) event.preventDefault();
  });

  // Company switcher submits on change (a visible button is kept for no-JS users).
  document.addEventListener("change", (event) => {
    if (event.target.matches("[data-autosubmit]")) event.target.form.requestSubmit();
  });

  // Template picker: filter the gallery by occasion (progressive enhancement —
  // without JS every template is listed).
  for (const filter of document.querySelectorAll("[data-template-filter]")) {
    filter.hidden = false;
    filter.addEventListener("click", (event) => {
      const button = event.target.closest("[data-filter]");
      if (!button) return;
      for (const item of filter.querySelectorAll("[data-filter]")) {
        item.setAttribute("aria-pressed", String(item === button));
      }
      const occasion = button.dataset.filter;
      for (const card of filter.parentElement.querySelectorAll(".template-card")) {
        const checked = card.querySelector("input:checked");
        card.hidden = Boolean(occasion) && card.dataset.occasion !== occasion && !checked;
      }
    });
  }

  // Show/hide conditional fields: <div data-show-when="mode=department">
  function syncConditional(form) {
    for (const block of form.querySelectorAll("[data-show-when]")) {
      const [name, value] = block.dataset.showWhen.split("=");
      const checked = form.querySelector(`[name="${name}"]:checked`) || form.querySelector(`[name="${name}"]`);
      const current = checked && (checked.type === "checkbox" ? String(checked.checked) : checked.value);
      block.hidden = current !== value;
    }
  }
  document.addEventListener("change", (event) => {
    if (event.target.form) syncConditional(event.target.form);
  });
  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("form").forEach(syncConditional);
  });
})();
