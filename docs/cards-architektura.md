# Architektura — `cards/` (kartki)

Stan na: wrzesień 2026 (wersja 2, po przeglądzie frontendowym — patrz changelog na końcu)
Powiązane: `architektura.md` (backend), `IDEA.md`

## Rola

`cards/` to statyczny frontend kartek serwowany z Cloudflare Workera. Odpowiada za wygląd, animację i interakcję. Nie zna bazy danych ani logiki biznesowej. Z backendem łączy go wyłącznie **kontrakt API** (`schema/card-data.schema.json`) i **`manifest.json`** szablonu (`schema/manifest.schema.json`).

## Zasady

1. **Opublikowane wersje są niezmiennymi artefaktami.** Wersję buduje się raz, przy publikacji; wynik trafia do `published/` i nigdy nie jest przebudowywany. Zmiana szablonu = nowa wersja (`v2`), wysłane kartki zostają na swojej.
2. **Zero frameworka.** Vanilla JS (ES modules), CSS z custom properties. Budżet: JS ≤ 30 KB gz na kartkę; pierwsze wyrenderowanie < 1 s na 4G (p75, przy działającym API).
3. **Branding przez tokeny.** Szablon nie ma na sztywno kolorów firmy, tylko zmienne CSS nadpisywane danymi z API.
4. **Dane osobowe nigdy nie trafiają do cache CDN.** Strony i odpowiedzi z danymi mają `Cache-Control: private, no-store`.
5. **Łagodna degradacja.** Bez API kartka nadal się otwiera, tylko bez personalizacji.

## Struktura repo

```
cards/
├─ schema/
│  ├─ manifest.schema.json    # walidacja manifestów
│  └─ card-data.schema.json   # kontrakt API — ten sam plik waliduje backend i fixtures
├─ templates/
│  └─ birthday-confetti/v1/
│     ├─ manifest.json
│     ├─ index.html           # markup kartki (fragment)
│     ├─ style.css
│     ├─ card.js              # export default { mount }
│     └─ assets/              # SVG, AVIF/WebP, subset fontów
├─ shared/
│  ├─ tokens.css, base.css    # tokeny i style bazowe
│  ├─ runtime.js              # bootstrap: dane, branding, i18n, stany, track
│  ├─ components/             # envelope, signatures, gift-picker, confetti
│  ├─ fonts/, fonts.css       # font display (Fraunces 600), hostowany u nas
│  ├─ fallback/               # kartka ogólna (404 / 410 / awaria)
│  └─ sign/                   # strona podpisów zespołu /s/{token}
├─ thumbnails/                # miniatury szablonów do galerii w panelu HR
├─ published/                 # zamrożone artefakty opublikowanych wersji + published.json (hashe)
├─ worker/
│  ├─ src/index.ts            # routing, proxy /api, składanie strony
│  └─ wrangler.toml           # bez sekretów (sekrety: wrangler secret / .dev.vars)
├─ fixtures/                  # przykładowe odpowiedzi API do dev i testów
├─ scripts/
│  ├─ build.js                # szablony → dist/, walidacja, budżet, registry.json
│  ├─ publish.js              # zamrożenie wersji w published/
│  └─ new-template.js         # scaffold nowego szablonu
└─ tests/                     # node:test (jednostkowe, kontrakt) + Playwright (screenshoty, axe)
```

Akcje RSVP (kalendarz, mapa, telefon) wejdą razem z modułem wydarzeń — backend ich jeszcze nie ma.

## Manifest szablonu

```json
{
  "slug": "birthday-confetti",
  "version": 1,
  "occasion": "birthday",
  "name": "Konfetti",
  "locales": ["pl", "en"],
  "features": {
    "envelope": true,
    "signatures": true,
    "gift_picker": false,
    "actions": []
  },
  "fields": {
    "first_name": { "required": true },
    "years": { "required": false },
    "message": { "required": true, "max_length": 600 }
  },
  "brand": {
    "uses": ["--brand-primary", "--brand-accent", "logo"],
    "backgrounds": ["#fffdf8"],
    "min_contrast": "AA"
  }
}
```

- **Build** waliduje manifest (JSON Schema) i publikuje zbiorczy `registry.json`.
- **Django** importuje `registry.json` (`manage.py sync_templates`) do `Template`/`TemplateVersion`, więc panel HR wie, jakie szablony i funkcje są dostępne. Zmiana manifestu opublikowanej wersji jest odrzucana.
- **Kampania** może wybrać tylko szablon, którego `features` pokrywają jej potrzeby (prezent wymaga `gift_picker`), a treść musi mieścić się w `fields.message.max_length`.
- `brand.backgrounds` to kolory tła, na których szablon kładzie kolory firmy — backend na ich podstawie ostrzega o słabym kontraście przy tworzeniu kampanii.

## Przepływ żądania

```
GET mojafirma.xn--yczenia-vwb.com.pl/w/{token}
  │
  ▼ Worker
  1. fetch VPS /api/r/{token}          (sekretny nagłówek + X-Forwarded-Host, timeout 800 ms)
  2. odpowiedź → { template: "birthday-confetti@1", company: {...}, recipient: {...} }
  3. zapis KV: sha256(token) → "birthday-confetti@1" (TTL = ważność linku, bez danych osobowych)
  4. HTMLRewriter na /t/birthday-confetti/v1/page.html (pełna strona z builda wersji):
       - <style nonce> z tokenami brandingu firmy
       - <script type="application/json" id="card-data"> z danymi (znak `<` escapowany jako `\u003c`)
       - CSP z nonce generowanym per odpowiedź
  5. Cache-Control: private, no-store
  │
  ▼ Przeglądarka
  card.js (runtime + komponenty + szablon w jednym bundlu wersji) → czyta #card-data → mount(root, data, ctx)
```

Dlaczego Worker wstrzykuje dane zamiast pozwolić przeglądarce je pobrać:
- jeden round trip zamiast dwóch, bez „mignięcia” pustej kartki;
- Worker wie, który szablon załadować, zanim wyśle HTML;
- degradacja jest obsługiwana na krawędzi, w jednym miejscu.

### Odpowiedzi awaryjne

| Sytuacja | Zachowanie |
|---|---|
| API 404 (zły token lub nieznana domena) | `fallback/` z komunikatem „link nieprawidłowy”, status 404 |
| API 410 (link wygasł) | `fallback/` z ogólną kartką firmy (body 410 zawiera tylko branding), status 410 |
| API timeout lub 5xx | szablon z KV dla tego tokenu, bez personalizacji, baner „spróbuj za chwilę” przy funkcjach wymagających API; bez wpisu w KV — `fallback/` ogólny, status 503 |

## Kontrakt API (odczyt)

Źródło prawdy: `schema/card-data.schema.json`.

```json
{
  "template": "birthday-confetti@1",
  "locale": "pl",
  "company": {
    "name": "Moja Firma",
    "logo_url": "https://…r2…/logo.png",
    "colors": { "primary": "#0B3D91", "accent": "#F2A900" }
  },
  "recipient": {
    "first_name": "Anna",
    "years": 5,
    "headline": "Wszystkiego najlepszego, Anna!",
    "message": "…",
    "sender": "Zespół HR"
  },
  "signatures": [{ "author": "Tomek", "text": "…" }],
  "gift": {
    "deadline": "2026-12-10",
    "is_open": true,
    "selected": null,
    "options": [{ "id": "12", "name": "…", "description": "…", "image_url": "…" }]
  },
  "expires_at": "2027-12-01T00:00:00+01:00"
}
```

- Sekcje `signatures` i `gift` są obecne tylko, gdy szablon i kampania je obsługują. Szablon **musi** działać, gdy pole opcjonalne jest puste.
- `gift.selected` zwraca tylko `{ option_id, name, city, is_default }` — nigdy pełnego adresu (link mógł zostać przekazany).
- Odpowiedź 410 zawiera wyłącznie `{ template, locale, company }`.
- Strona podpisów `GET /api/r/{sign_token}/sign` zwraca `{ template, locale, company, recipient: { first_name }, signature_count, can_sign }`.

Zapisy idą z przeglądarki przez `/api/*` proxowane przez Workera: `open`, `sign`, `select` (patrz `architektura.md`).

## Interfejs szablonu (JS)

```js
// templates/birthday-confetti/v1/card.js
export default {
  mount(root, data, ctx) {
    // root: element kontenera
    // data: #card-data (lub { offline: true } przy awarii API)
    // ctx:  { fillContent, reveal, envelope, signatures, giftPicker, confetti, t, reducedMotion, track, api, preview }
  },
  unmount() {}
};
```

- `ctx.t(key)` zwraca teksty UI w języku kartki.
- `ctx.reducedMotion` jest `true`, gdy użytkownik ma włączone `prefers-reduced-motion`. Szablon pokazuje wtedy stan końcowy bez animacji.
- **Liczenie otwarć:** `ctx.track('open')` wysyła POST `/api/r/{token}/open` **po interakcji użytkownika** (otwarcie koperty). Gdy szablon nie ma koperty albo jest włączone reduced motion, runtime sam liczy otwarcie przy pierwszej interakcji (klik, klawisz, scroll) lub po 2 s widoczności strony. Skanery linków nie wykonują JS, więc nie zawyżają statystyk. W podglądzie `track` nic nie wysyła.
- Komponenty są przekazywane przez `ctx` (szablon ich nie importuje), ale **wiązane w buildzie**: bundle wersji zawiera runtime, komponenty i szablon. Dzięki temu zmiana w `shared/` nie dotyka opublikowanych kartek (zasada 1).

## Branding i tokeny

```css
/* shared/tokens.css */
:root {
  --brand-primary: #333;      /* nadpisywane przez Workera */
  --brand-accent:  #999;
  --card-radius:   16px;
  --font-display:  "Card Display", serif;
  --font-body:     system-ui, sans-serif;
}
```

- Worker wstrzykuje `:root { --brand-primary: …; }` z `company.colors` (tylko wartości `#RRGGBB`, reszta odrzucana).
- **Kontrast:** backend ostrzega przy tworzeniu kampanii (kolory firmy vs `brand.backgrounds` szablonu). Runtime zawsze sprawdza kontrast i, gdy jest za niski, używa wariantu przyciemnionego lub rozjaśnionego (`--brand-accent-ink`) zamiast łamać czytelność.
- **Logo:** PNG lub WebP z R2 (SVG nie jest przyjmowany — ryzyko XSS przy uploadzie), `alt` z nazwy firmy.

## Build, publikacja i deploy

1. `build.js` dla każdego `templates/*/v*`:
   - wersja **opublikowana** (jest w `published/published.json`) — kopiuje zamrożony artefakt z `published/`, nie buduje;
   - wersja **robocza** — waliduje manifest, bundluje runtime + komponenty + `card.js` (esbuild), składa CSS, generuje `page.html`;
   - sprawdza budżet rozmiaru (build kończy się błędem po przekroczeniu);
   - generuje `registry.json`.
2. `publish.js slug@version` buduje wersję roboczą raz i zapisuje artefakt w `published/` razem z hashem źródeł i artefaktu.
3. **Ochrona niezmienności:** CI kończy się błędem, gdy źródła opublikowanej wersji albo jej artefakt mają inny hash niż w `published.json`. Nie porównujemy przebudowanych bajtów — build nie musi być reprodukowalny.
4. Wynik trafia do `dist/t/{slug}/v{n}/` z `Cache-Control: public, max-age=31536000, immutable`.
5. `wrangler deploy` publikuje Workera z assetami. Route: `*.xn--yczenia-vwb.com.pl/*` (z wyłączeniem `app.xn--yczenia-vwb.com.pl`) plus Custom Hostnames.
6. Po deployu `registry.json` jest importowany przez Django (`manage.py sync_templates`).

## Dev i podgląd

- `npm run dev` buduje i uruchamia `wrangler dev`. Bez `API_ORIGIN` Worker odpowiada danymi z `fixtures/` (`/w/{fixture}`); z `API_ORIGIN=http://localhost:8000` łączy się z lokalnym Django.
- **Podgląd deweloperski** (tylko `DEV=1`): `/preview/{slug}@{version}?fixture=long-name&brand=dark&lang=en`.
- **Fixtures** obejmują przypadki brzegowe: długie imiona, brak podpisów, 40 podpisów, brak `years`, ciemne kolory firmy, kontrast na granicy, język angielski, prezent otwarty/wybrany.
- **Podgląd w panelu HR:** panel prosi backend o krótko żyjący (10 min), podpisany token podglądu kampanii i osadza `https://{domena-firmy}/preview/{token}` w iframe. Worker pobiera `/api/preview/{token}` (dane kampanii z przykładową osobą), `track` jest wyłączony, a CSP `frame-ancestors` dopuszcza tylko `app.xn--yczenia-vwb.com.pl`.

## Testy

- **Jednostkowe (node:test):** escapowanie danych, kontrast, walidacja manifestów, niezmienność `published/`.
- **Kontrakt:** fixtures walidowane `card-data.schema.json`; backend waliduje swoje odpowiedzi tym samym plikiem. Zmiana API bez aktualizacji schematu kończy się błędem CI.
- **Playwright:** screenshot każdego szablonu × fixture × 390 px i 1280 px, porównanie z wzorcem.
- **axe:** zero błędów WCAG AA.
- **Reduced motion:** stan końcowy renderuje się bez animacji.
- **Budżet:** rozmiar JS/CSS w buildzie; LCP w Lighthouse CI (do dodania przy pierwszym deployu).

## Workflow nowego szablonu

Pełna instrukcja i katalog szablonów: [`cards-szablony.md`](cards-szablony.md).

1. Projekt w Claude Design: 3 stany (zamknięta koperta, otwarcie, otwarta kartka), 390 px.
2. `npm run new-template -- birthday-minimal` tworzy scaffold z manifestem.
3. Implementacja na tokenach i komponentach `shared/` (`ctx.fillContent`, `ctx.reveal`, `ctx.giftPicker`).
4. Sprawdzenie w podglądzie na wszystkich fixtures, `npm run thumbnails`, testy.
5. `npm run publish-template -- birthday-minimal@1`, merge i deploy, potem `sync_templates`. Szablon jest dostępny w galerii panelu.

## Wybór szablonu w panelu HR

- Formularz kampanii pokazuje galerię: miniatura (`/thumbnails/{slug}@{v}.jpg`, generowana przez `npm run thumbnails`), okazja, języki, funkcje (koperta, podpisy, prezent) i filtr okazji.
- „Podgląd na żywo” otwiera szablon z przykładową treścią i brandingiem firmy: podpisany token (10 min) z `{ t: template_version, co: company }`, obsługiwany przez `/api/preview/{token}` tak jak podgląd kampanii.

---

## Changelog v1 → v2

| # | Problem w v1 | Poprawka |
|---|---|---|
| 1 | Przebudowa v1 wciągała nowe `shared/`; porównanie buildów w CI dawało fałszywe alarmy | Artefakt budowany raz i zamrażany w `published/`; CI porównuje hashe źródeł i artefaktu |
| 2 | Awaria API pokazywała „ostatni szablon domeny” (np. świąteczny zamiast urodzinowego) | KV: hash tokenu → szablon; bez wpisu — kartka ogólna |
| 3 | Wstrzykiwany `<style>` i JSON łamały CSP / groziły XSS (`</script>`) | Nonce per odpowiedź, escapowanie `<` w JSON |
| 4 | Timeout 1,5 s przy budżecie < 1 s | Timeout 800 ms, budżet liczony jako p75 |
| 5 | Kontrakt API niezgodny z backendem, brak nagłówka/nadawcy/języka, 410 i 404 niespójne | Wspólny JSON Schema, backend dostosowany |
| 6 | Brak modelu szablonów w Django | `sync_templates`, `features`/`fields`/`locales`, `Campaign.locale` |
| 7 | Logo SVG | PNG/WebP (SVG odrzucany) |
| 8 | Kontrast „przy zapisie kolorów firmy” — tło szablonu nieznane | `brand.backgrounds` w manifeście, ostrzeżenie przy kampanii, korekta w runtime |
| 9 | Brak strony podpisów | `shared/sign/`, `/s/{token}` |
| 10 | Szablon bez koperty nigdy nie liczył otwarć | Auto-track: interakcja lub 2 s widoczności |
| 11 | Podgląd w panelu — brak autoryzacji i `frame-ancestors` | Podpisany token podglądu, `/api/preview`, iframe tylko z panelu |
| 12 | Drobne rozjazdy (`message` 600/2000, typ `id`, RSVP) | Limit z manifestu, `id` jako string, RSVP odłożone |
