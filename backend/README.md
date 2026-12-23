# Backend — Django (Życzenia)

Implementacja pomysłu z `../docs/IDEA.md` według `../docs/architektura.md` (v2):
Django + Postgres + Celery (Docker na wspólnej VM z Debianem 13 na Proxmoxie, obok innych aplikacji), kartki jako statyki na Cloudflare Workerze.

## Szybki start (lokalnie)

```bash
uv sync                                   # zależności (Python 3.14)
uv run python manage.py migrate           # SQLite lokalnie
(cd ../cards && npm install && npm run build)   # szablony kartek → ../cards/dist/registry.json
uv run python manage.py seed_demo         # firma demo + dane (importuje szablony); hasło wypisywane jednorazowo
uv run python manage.py runserver
```

- Panel HR: http://localhost:8000/login/
- Kartka / strona podpisów: linki wypisuje `seed_demo` (`http://demo-firma.localhost:8787/w/<token>`),
  serwowane przez Workera z `../cards` (`npm run dev -- --var API_ORIGIN:http://127.0.0.1:8000`)
- Backoffice: http://localhost:8000/admin/ (`createsuperuser`; w produkcji 2FA + allowlista IP)

Lokalnie zadania Celery wykonują się synchronicznie (`CELERY_TASK_ALWAYS_EAGER`), e-maile trafiają na konsolę.

```bash
uv run pytest            # 58 testów, w tym izolacja tenantów
uv run ruff check . && uv run ruff format --check .
```

## Struktura

| App | Odpowiada za |
|---|---|
| `core` | `TenantModel` + jawne `for_company()`, tokeny, retencja RODO, healthcheck, `seed_demo` |
| `companies` | firmy, `Domain` (aliasy + 301), użytkownicy (login e-mailem), role |
| `people` | pracownicy, import CSV (upsert, all-or-nothing), daty bez roku urodzenia |
| `cards` | szablony wersjonowane, kampania = maszyna stanów, odbiorcy, podpisy, otwarcia, beat urodzinowy |
| `gifts` | półki cenowe, produkty wersjonowane, wybór prezentu ze snapshotem |
| `fulfillment` | zamówienia (outbox, BaseLinker), przesyłki, kolejka ręczna |
| `billing` | faktura zaliczkowa (Fakturownia → KSeF), wpłaty, reguła przedpłaty |
| `notifications` | outbox e-maili (treść renderowana przy wysyłce, bez tokenów w bazie) |
| `api` | publiczne API kartek (django-ninja) |
| `panel` | panel HR (Django templates + HTMX) |

Logika biznesowa jest wyłącznie w `services.py`; widoki, admin, API i taski tylko je wołają.

## Kluczowe decyzje i zabezpieczenia

- **Tokeny linków**: `HMAC(TOKEN_SIGNING_KEY, public_id)`, 128 bitów; w bazie tylko `SHA-256(token)`.
  Link można odtworzyć (e-mail, eksport CSV), ale zrzut bazy go nie ujawnia. `TOKEN_SIGNING_KEY` nie wolno zmieniać.
- **Linki dopiero po opłaceniu**: hash tokenu powstaje przy przejściu do `sending`, które wymaga `paid`
  (przedpłata sprawdzana w kodzie; backoffice może ją pominąć tylko z zapisanym powodem).
- **Multi-tenancy**: tenant API z tabeli `Domain` (host z `X-Forwarded-Host` akceptowany tylko z sekretem Workera);
  token firmy A nie działa na domenie firmy B. Panel: firma z członkostwa, nigdy z parametru.
- **Otwarcia** liczone tylko z `POST` wywołanego przez JS kartki (skanery linków robią `GET`).
- **Zmiana adresu** wysyłki → e-mail do pracownika; API nigdy nie zwraca pełnego adresu.
- **Idempotencja**: outbox dla e-maili/zamówień/faktur, `unique (employee, occasion, year)` dla beatu,
  stan `submitting` zapisywany przed wywołaniem hurtowni — niepewny wynik trafia do kolejki ręcznej, bez ślepych retry.
- **Nagłówki**: CSP z nonce (bez inline JS/CSS), HSTS, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` na kartkach.
- **Formularze/CSV**: limity rozmiaru, walidacja per wiersz, ochrona przed CSV injection w eksportach,
  blokada logowania po 5 nieudanych próbach, Argon2, logo bez SVG.
- **RODO**: brak roku urodzenia; retencja per typ danych (`apps/core/retention.py`); usunięcie pracownika czyści kartki.
- **Dostępność**: WCAG AA (kontrast, focus, etykiety, `aria-*`), `prefers-reduced-motion`, działanie bez JS w panelu.

## Produkcja

1. `cp .env.example .env` i uzupełnij sekrety (nic nie jest w repo).
2. `docker compose build && docker compose run --rm web python manage.py migrate && docker compose up -d`
   (migracje to osobny krok deployu).
3. Kartki: patrz `../cards/` (przebudowa wg `../docs/cards-architektura.md`).
4. Backup: `deploy/backup.sh` z crona (pg_dump → R2); test odtworzenia raz w miesiącu.
5. Monitoring: `SENTRY_DSN`, `manage.py check_health` (heartbeat beatu, zalegający outbox).

## Co wymaga decyzji przed uruchomieniem etapu 3

Integracje BaseLinker i Fakturownia są zaimplementowane, ale domyślnie działają zaślepki
(`FULFILLMENT_BACKEND`, `INVOICING_BACKEND`). Zgodnie z `../docs/IDEA.md` najpierw trzeba potwierdzić hurtownię
z API — wtedy zweryfikować mapowanie statusów przesyłek w `apps/fulfillment/clients.py`.
Zapraszanie kolejnych użytkowników panelu odbywa się na razie przez backoffice.
