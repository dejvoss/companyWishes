/** UI strings in the card's language. Content (headline, message) comes from the API. */
const STRINGS = {
  pl: {
    skip: "Przejdź do treści kartki",
    open_envelope: "Otwórz kartkę",
    envelope_hint: "Dotknij koperty, aby ją otworzyć",
    signatures_title: "Życzenia od zespołu",
    gift_title: "Wybierz swój prezent",
    gift_intro: "Wybierz jeden prezent i podaj adres. Możesz zmienić decyzję do {deadline}.",
    gift_intro_no_deadline: "Wybierz jeden prezent i podaj adres.",
    gift_closed: "Wybór prezentu jest już zamknięty.",
    gift_selected: "Twój wybór: {name}, wysyłka do: {city}.",
    gift_default: "Otrzymasz: {name} (dostawa do biura).",
    gift_saved: "Zapisano! Twój wybór: {name}, wysyłka do: {city}.",
    gift_preview: "To podgląd — w prawdziwej kartce pracownik zapisze tu swój wybór.",
    address: "Adres wysyłki",
    full_name: "Imię i nazwisko",
    street: "Ulica i numer",
    postal_code: "Kod pocztowy",
    city: "Miejscowość",
    phone: "Telefon dla kuriera",
    optional: "(opcjonalnie)",
    save_choice: "Zapisz wybór",
    address_note: "Adres służy wyłącznie do wysyłki prezentu i zostanie usunięty po doręczeniu.",
    fix_fields: "Uzupełnij zaznaczone pola.",
    save_failed: "Nie udało się zapisać. Spróbuj za chwilę.",
    too_many: "Za dużo prób — odczekaj chwilę.",
    offline: "Część kartki jest chwilowo niedostępna — spróbuj za chwilę.",
    generic_headline: "Dobre słowo dla Ciebie",
    generic_message: "Dziękujemy, że jesteś z nami.",
    years_one: "{n} rok razem",
    years_few: "{n} lata razem",
    years_many: "{n} lat razem",
    invalid_title: "Nie znaleziono kartki",
    invalid_text: "Sprawdź, czy link jest kompletny, albo poproś nadawcę o nowy.",
    expired_title: "Ta kartka już wygasła",
    expired_text: "Link był ważny przez rok. Dziękujemy za wspólne świętowanie!",
    unavailable_title: "Kartka chwilowo niedostępna",
    unavailable_text: "Spróbuj ponownie za kilka minut.",
    sign_title: "Dopisz życzenia dla: {name}",
    sign_title_generic: "Dopisz życzenia",
    sign_count_zero: "Bądź pierwszą osobą, która się podpisze!",
    sign_count: "Życzenia dopisało już: {n}",
    sign_closed: "Tej kartki nie można już podpisać.",
    sign_author: "Twój podpis",
    sign_author_placeholder: "np. Kasia z marketingu",
    sign_message: "Życzenia",
    sign_submit: "Dodaj życzenia",
    sign_done_title: "Dziękujemy!",
    sign_done_text: "Twoje życzenia trafią na kartkę.",
    sign_surprise: "To niespodzianka — nie pokazuj tej strony solenizantowi.",
    noscript: "Aby zobaczyć kartkę, włącz obsługę JavaScript.",
    kicker_birthday: "Urodziny",
    kicker_anniversary: "Jubileusz",
    kicker_welcome: "Witaj w zespole",
    kicker_holiday: "Życzenia świąteczne",
    kicker_thanks: "Podziękowanie",
    kicker_event: "Zaproszenie",
  },
  en: {
    skip: "Skip to card content",
    open_envelope: "Open the card",
    envelope_hint: "Tap the envelope to open it",
    signatures_title: "Wishes from the team",
    gift_title: "Choose your gift",
    gift_intro: "Pick one gift and enter your address. You can change your mind until {deadline}.",
    gift_intro_no_deadline: "Pick one gift and enter your address.",
    gift_closed: "Gift selection is closed.",
    gift_selected: "Your choice: {name}, shipping to: {city}.",
    gift_default: "You will receive: {name} (delivered to the office).",
    gift_saved: "Saved! Your choice: {name}, shipping to: {city}.",
    gift_preview: "This is a preview — employees save their choice here.",
    address: "Shipping address",
    full_name: "Full name",
    street: "Street and number",
    postal_code: "Postal code",
    city: "City",
    phone: "Phone for the courier",
    optional: "(optional)",
    save_choice: "Save my choice",
    address_note: "Your address is used only to ship the gift and is deleted after delivery.",
    fix_fields: "Please complete the highlighted fields.",
    save_failed: "Could not save. Please try again shortly.",
    too_many: "Too many attempts — please wait a moment.",
    offline: "Part of the card is temporarily unavailable — please try again shortly.",
    generic_headline: "A few kind words for you",
    generic_message: "Thank you for being with us.",
    years_one: "{n} year together",
    years_few: "{n} years together",
    years_many: "{n} years together",
    invalid_title: "Card not found",
    invalid_text: "Check that the link is complete or ask the sender for a new one.",
    expired_title: "This card has expired",
    expired_text: "The link was valid for a year. Thank you for celebrating with us!",
    unavailable_title: "Card temporarily unavailable",
    unavailable_text: "Please try again in a few minutes.",
    sign_title: "Add your wishes for {name}",
    sign_title_generic: "Add your wishes",
    sign_count_zero: "Be the first to sign!",
    sign_count: "Colleagues who signed: {n}",
    sign_closed: "This card can no longer be signed.",
    sign_author: "Your name",
    sign_author_placeholder: "e.g. Kate from marketing",
    sign_message: "Your wishes",
    sign_submit: "Add wishes",
    sign_done_title: "Thank you!",
    sign_done_text: "Your wishes will appear on the card.",
    sign_surprise: "It's a surprise — don't show this page to the recipient.",
    noscript: "Please enable JavaScript to see the card.",
    kicker_birthday: "Happy birthday",
    kicker_anniversary: "Anniversary",
    kicker_welcome: "Welcome to the team",
    kicker_holiday: "Season's greetings",
    kicker_thanks: "Thank you",
    kicker_event: "Invitation",
  },
};

export const LOCALES = Object.keys(STRINGS);

export function createTranslator(locale) {
  const dict = STRINGS[locale] || STRINGS.pl;
  return (key, params = {}) => {
    const text = dict[key] ?? STRINGS.pl[key] ?? key;
    return text.replace(/\{(\w+)\}/g, (_, name) => (params[name] ?? "").toString());
  };
}

/** "5 lat razem" with Polish plural rules via Intl. */
export function yearsLabel(t, locale, n) {
  const rule = new Intl.PluralRules(locale).select(n);
  const key = rule === "one" ? "years_one" : rule === "few" ? "years_few" : "years_many";
  return t(key, { n });
}

export function formatDate(locale, isoDate) {
  if (!isoDate) return "";
  return new Date(`${isoDate}T12:00:00`).toLocaleDateString(locale === "en" ? "en-GB" : "pl-PL", {
    day: "numeric",
    month: "long",
  });
}

/** Fill every [data-t] element (and [data-t-placeholder]) in `root`. */
export function translateStatic(root, t) {
  for (const node of root.querySelectorAll("[data-t]")) node.textContent = t(node.dataset.t);
  for (const node of root.querySelectorAll("[data-t-placeholder]")) node.placeholder = t(node.dataset.tPlaceholder);
}
