# cards — kartki (frontend + Cloudflare Worker)

Statyczne kartki bez frameworka, serwowane przez Workera, który w jednym żądaniu pobiera dane z API
i wstrzykuje je do strony. Architektura i decyzje: [`../docs/cards-architektura.md`](../docs/cards-architektura.md).

## Start

```bash
npm install
npm run dev            # build + wrangler dev na fixtures: http://localhost:8787/w/default
```

Przydatne adresy w trybie dev:

- `/w/{fixture}` — kartka z `fixtures/{fixture}.json` (np. `gift-open`, `jubilee`, `long-name`, `xss`),
  oraz `/w/invalid` (404), `/w/expired` (410), `/w/offline` (awaria API → 503)
- `/s/default`, `/s/closed` — strona podpisów
- `/preview/{slug}@{version}?fixture=long-name&brand=dark&lang=en` — podgląd szablonu

Z lokalnym Django (`../backend`):

```bash
cp worker/.dev.vars.example worker/.dev.vars          # sekret zgodny z backendem
npm run dev -- --var API_ORIGIN:http://127.0.0.1:8000
# kartki: http://{firma}.localhost:8787/w/{token}  (linki wypisuje manage.py seed_demo)
```

## Polecenia

| Polecenie | Co robi |
|---|---|
| `npm run build` | `dist/`: walidacja manifestów i fixtures (JSON Schema), bundle, budżet (JS ≤ 30 KB gz), `registry.json` |
| `npm test` | build + testy jednostkowe (`node:test`) + typecheck Workera |
| `npm run test:e2e` | Playwright w oficjalnym obrazie Docker: screenshoty × 390/1280 px, axe (WCAG AA), zachowanie |
| `npm run test:e2e:update` | aktualizacja wzorców screenshotów (w tym samym obrazie co CI) |
| `npm run test:e2e:local` | e2e na lokalnym Chrome, bez porównywania screenshotów |
| `npm run new-template -- nazwa [okazja]` | scaffold nowego szablonu |
| `npm run thumbnails` | miniatury szablonów do galerii w panelu HR |
| `npm run publish-template -- slug@1` | zamrożenie wersji w `published/` |
| `npm run lint` | Biome |
| `npm run build:production` | build do deployu: tylko opublikowane szablony, bez fixtures |
| `npm run deploy` | build produkcyjny + typecheck + `wrangler deploy --env production` |

## Szablon

`templates/{slug}/v{n}/`: `manifest.json`, `index.html` (fragment), `style.css`, `card.js`:

```js
export default {
  mount(root, data, ctx) {
    ctx.fillContent(root, data);                                        // wspólne sloty treści
    ctx.reveal(root, { card: root.querySelector("[data-card]"), motif: "confetti" });
    // też: ctx.giftPicker, ctx.signatures, ctx.envelope, ctx.confetti, ctx.t, ctx.track, ctx.reducedMotion, ctx.preview
  },
};
```

Zasady: teksty zawsze przez `textContent`, kolory firmy tylko przez tokeny (`--brand-*`, `--brand-*-ink`),
szablon musi działać bez opcjonalnych sekcji i bez danych (`data.offline`).

## Publikacja

1. `npm run publish-template -- birthday-confetti@1` — artefakt trafia do `published/` i nie będzie już przebudowywany.
2. Commit, deploy: `npm run build && npx wrangler deploy --config worker/wrangler.toml --env production`.
3. Backend: `python manage.py sync_templates https://{host}/registry.json`.

Katalog 14 szablonów i instrukcja dodawania nowych: [`../docs/cards-szablony.md`](../docs/cards-szablony.md).
Wszystkie są **opublikowane** (zamrożone w `published/`); zmiana = nowa wersja. Deploy: [`../docs/deploy.md`](../docs/deploy.md).
