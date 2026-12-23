import { el, setBusy, showError, validateForm } from "../../dom.js";
import { formatDate } from "../../i18n.js";

const ADDRESS_FIELDS = [
  { name: "full_name", autocomplete: "name", minLength: 3, maxLength: 150 },
  { name: "street", autocomplete: "street-address", minLength: 3, maxLength: 200 },
  {
    name: "postal_code",
    autocomplete: "postal-code",
    maxLength: 6,
    pattern: "\\d{2}-\\d{3}",
    inputMode: "numeric",
    placeholder: "00-000",
    row: true,
  },
  { name: "city", autocomplete: "address-level2", minLength: 2, maxLength: 100, row: true },
  { name: "phone", autocomplete: "tel", maxLength: 20, type: "tel", optional: true },
];

function field(spec, t) {
  const wrapper = el("div", "field");
  const id = `gift-${spec.name}`;
  const label = el("label", null, t(spec.name));
  label.htmlFor = id;
  if (spec.optional) label.append(" ", el("span", "optional", t("optional")));
  const input = el("input");
  Object.assign(input, {
    id,
    name: spec.name,
    type: spec.type || "text",
    autocomplete: spec.autocomplete,
    required: !spec.optional,
    maxLength: spec.maxLength,
  });
  if (spec.minLength) input.minLength = spec.minLength;
  if (spec.pattern) input.pattern = spec.pattern;
  if (spec.inputMode) input.inputMode = spec.inputMode;
  if (spec.placeholder) input.placeholder = spec.placeholder;
  wrapper.append(label, input);
  return wrapper;
}

function option(item, checked) {
  const label = el("label", "gift-option");
  const input = el("input");
  Object.assign(input, { type: "radio", name: "option_id", value: item.id, required: true, checked });
  const body = el("span", "gift-option__body");
  let image;
  if (item.image_url) {
    image = el("img", "gift-option__image");
    Object.assign(image, { src: item.image_url, alt: "", loading: "lazy", decoding: "async" });
  } else {
    image = el("span", "gift-option__image", "🎁");
    image.setAttribute("aria-hidden", "true");
  }
  const text = el("span");
  text.append(el("span", "gift-option__name", item.name), el("span", "gift-option__description", item.description));
  body.append(image, text);
  label.append(input, body);
  return label;
}

/**
 * Gift choice + shipping address. Only the city of an existing choice is known
 * (the API never returns the full address), so the form starts empty.
 */
export function mountGiftPicker(slot, gift, { t, locale, api, preview, offline }) {
  if (!gift) {
    slot.hidden = true;
    return;
  }
  slot.classList.add("gift", "paper");
  const title = el("h2", "section-title", t("gift_title"));
  title.id = "gift-title";
  slot.setAttribute("aria-labelledby", title.id);
  const status = el("div", "gift__status form-success");
  status.setAttribute("role", "status");
  status.hidden = true;
  slot.append(title);

  const describeSelected = (selected) =>
    t(selected.is_default ? "gift_default" : "gift_selected", { name: selected.name, city: selected.city });

  if (gift.selected) {
    status.textContent = describeSelected(gift.selected);
    status.hidden = false;
  }

  if (!gift.is_open) {
    slot.append(el("p", "gift__intro", t("gift_closed")), status);
    slot.hidden = false;
    return;
  }

  const deadline = formatDate(locale, gift.deadline);
  slot.append(el("p", "gift__intro", deadline ? t("gift_intro", { deadline }) : t("gift_intro_no_deadline")), status);
  if (preview) slot.append(el("p", "banner", t("gift_preview")));
  if (offline) slot.append(el("p", "banner", t("offline")));

  const form = el("form", "gift__form");
  form.noValidate = true;
  const options = el("fieldset", "gift__options");
  options.append(el("legend", "visually-hidden", t("gift_title")));
  gift.options.forEach((item, index) => {
    options.append(option(item, gift.selected ? gift.selected.option_id === item.id : index === 0));
  });
  const address = el("fieldset", "gift__address");
  address.append(el("legend", null, t("address")));
  const row = el("div", "field-row");
  for (const spec of ADDRESS_FIELDS) (spec.row ? row : address).append(field(spec, t));
  address.insertBefore(row, address.querySelector("#gift-phone").parentElement);
  const error = el("p", "form-error");
  error.setAttribute("role", "alert");
  error.hidden = true;
  const submit = el("button", "button", t("save_choice"));
  submit.type = "submit";
  submit.disabled = Boolean(preview || offline);
  form.append(options, address, error, submit, el("p", "gift__note", t("address_note")));
  slot.append(form);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    showError(error, "");
    if (!validateForm(form)) return showError(error, t("fix_fields"));
    const values = Object.fromEntries(new FormData(form).entries());
    const { option_id: optionId, ...addressValues } = values;
    setBusy(submit, true);
    try {
      const result = await api.select({ product_id: Number(optionId), ...addressValues });
      status.textContent = t("gift_saved", { name: result.name, city: addressValues.city });
      status.hidden = false;
      status.scrollIntoView({ block: "center" });
    } catch (err) {
      const message =
        err.status === 429
          ? t("too_many")
          : err.status && err.status < 500 && err.message
            ? err.message
            : t("save_failed");
      showError(error, message);
    } finally {
      setBusy(submit, Boolean(preview || offline));
    }
  });
  slot.hidden = false;
}
