# Architektura — interaktywne życzenia dla pracowników

Stan na: wrzesień 2026 (wersja 2, po przeglądzie architektonicznym)
Powiązane: `zyczenia-dla-pracownikow.md`, `zaproszenia.md`

## Widok ogólny

```
*.xn--yczenia-vwb.com.pl (wildcard DNS, Cloudflare)
   │
   ├─ {firma}.xn--yczenia-vwb.com.pl / custom domain ──► Cloudflare Worker
   │      ├─ /w/{token}   → statyczna kartka (assets)
   │      └─ /api/*       → proxy do serwera (ten sam origin, bez CORS)
   │
   └─ app.xn--yczenia-vwb.com.pl ──────────────────────► serwer: panel HR (admin tylko w tailnecie)

Serwer: wspólna VM Debian 13 na Proxmoxie (Docker Compose, projekt ofnn-wishes obok innych aplikacji)
   Cloudflare Tunnel (cloudflared) → Django (gunicorn)
     ├─ Public API (kartki)
     ├─ Panel HR (templates + HTMX)
     └─ Django admin (backoffice)
   Celery worker + Celery beat (1 instancja) ◄──► Redis (AOF)
   Postgres (+ backup poza serwerem)
   Pliki (logo, assety) → Cloudflare R2
        │
        ├─► BaseLinker → hurtownia
        ├─► Faktury: Fakturownia → KSeF
        └─► E-mail (Postmark / SES, DKIM na xn--yczenia-vwb.com.pl)
```

## Kluczowe decyzje

1. **Brak danych osobowych na CDN.** Na CDN leży tylko szablon, a dane odbiorcy przychodzą z API po tokenie. Usunięcie danych to operacja w Postgresie.
2. **Tenant rozwiązywany z tabeli `Domain`, nie z parsowania hosta.** Subdomena, alias i własna domena klienta to jeden mechanizm.
3. **Każda operacja zewnętrzna jest idempotentna.** Zamówienia, maile i faktury mogą zostać ponowione przez Celery bez skutków ubocznych.
4. **Zamówienie przechowuje snapshot produktu i ceny.** Katalog zmienia się co miesiąc, historia zamówień się nie zmienia.
5. **Kampania to jawna maszyna stanów.** Przejścia są wyłącznie przez metody serwisowe, nie przez edycję pola w adminie.

## Moduły Django (apps)

| App | Odpowiada za | Główne modele |
|---|---|---|
| `companies` | multi-tenant, konta, role, domeny, branding | Company, Domain, User, Membership |
| `people` | pracownicy, import CSV (upsert) | Employee |
| `cards` | szablony, kampanie, linki, podpisy | Template, Campaign, Recipient, Signature, OpenEvent |
| `gifts` | katalog w półkach cenowych | PriceTier, Supplier, Product, Selection |
| `fulfillment` | zamówienia u hurtowni | Order, Shipment |
| `billing` | przedpłaty, faktury | Invoice, Payment |
| `notifications` | wysyłka e-mail | Message (outbox) |
| `api` | publiczne endpointy dla kartek (django-ninja) | — |

Logika biznesowa jest w `services.py` każdej aplikacji, a nie w widokach, adminie ani sygnałach. Admin, panel HR, API i taski Celery wołają te same serwisy.

## Multi-tenancy

- Wszystkie modele tenantowe dziedziczą po `TenantModel` (FK `company`, indeks).
- Domyślny manager **nie** filtruje automatycznie, bo to łatwo obejść. Zamiast tego obowiązuje jawne `Model.objects.for_company(company)`.
- Test w CI sprawdza, że żaden widok panelu HR ani API nie zwraca obiektów innej firmy.
- Opcjonalnie w etapie 2: Postgres Row-Level Security jako druga linia obrony.
- Django admin jest cross-tenant i dostępny tylko dla Ciebie (2FA, IP allowlist).

## Domeny firm

```python
class Domain(models.Model):
    host = models.CharField(unique=True)  # "mojafirma.xn--yczenia-vwb.com.pl", "kartki.mojafirma.pl"
    company = models.ForeignKey(Company, ...)
    is_primary = models.BooleanField()  # aliasy → 301 na primary
```

- **Tenant z hosta:** middleware wykonuje `Domain.objects.get(host=request_host)`, z cache w Redis.
- **Zmiana nazwy firmy nie psuje linków.** Stara subdomena zostaje jako alias z przekierowaniem 301 i musi działać co najmniej przez czas życia linków.
- **Zarezerwowane nazwy:** `www`, `app`, `api`, `admin`, `mail`, `static`, `demo`.
- **Walidacja nazwy:** `[a-z0-9-]{3,40}`.
- **Routing:** Worker z route `*.xn--yczenia-vwb.com.pl/*` obsługuje wildcard (Pages nie). Własne domeny klientów przez Cloudflare for SaaS (Custom Hostnames).
- **Zaufanie do hosta:** Worker przekazuje oryginalny host w `X-Forwarded-Host` wraz z sekretnym nagłówkiem. Django odrzuca żądania na `/api/*` bez tego nagłówka.
- **Walidacja tokenu:** API sprawdza `recipient.campaign.company_id == request.company.id`. Token firmy A nie zadziała na domenie firmy B.

## Model danych — kluczowe szczegóły

- **Employee:** `(company, external_id)` unique, gdzie `external_id` to e-mail lub ID z HR. Ponowny import CSV robi upsert, nie tworzy duplikatów. Data urodzin przechowywana jako dzień i miesiąc, bez roku.
- **Recipient:** `(campaign, employee)` unique. Dla kartek automatycznych `(employee, occasion, year)` unique, więc powtórne uruchomienie beatu nie wyśle drugiej kartki.
- **Token:** `secrets.token_urlsafe(16)` (128 bitów), osobny token do podpisów. Tokeny przechowywane jako hash, wystarcza lookup po hashu.
- **Product:** wersjonowany. Zmiana ceny lub dostawcy tworzy nową wersję, stara jest archiwizowana.
- **Selection i Order:** snapshot nazwy, SKU, ceny zakupu, ceny sprzedaży i dostawcy w momencie zamówienia.
- **Kwoty:** `DecimalField` lub grosze w `BigIntegerField`, nigdy `float`.

## Maszyna stanów kampanii

```
draft → awaiting_payment → paid → sending → selection_open
      → selection_closed → fulfilling → delivered → archived
```

- Przejścia przez `CampaignService.transition()` z walidacją i logiem audytowym. Warto użyć `django-fsm-2` lub prostego własnego mechanizmu.
- Bez statusu `paid` system nie generuje linków ani zamówień (zasada przedpłaty w kodzie, nie tylko w umowie).

## Public API (dla kartek)

| Endpoint | Działanie |
|---|---|
| `GET /api/company` | branding firmy z hosta |
| `GET /api/r/{token}` | dane do personalizacji i podpisy |
| `POST /api/r/{token}/open` | rejestracja otwarcia (tylko z JS, nie przy GET) |
| `POST /api/r/{token}/sign` | podpis kolegi (token do podpisu) |
| `POST /api/r/{token}/select` | wybór prezentu i adres |

Zasady:
- Rate limit na Cloudflare i w Django.
- **Otwarcia liczone tylko z POST wywołanego przez JS.** Skanery linków (Outlook Safe Links, podglądy Slacka) wykonują GET i zawyżałyby statystyki.
- **`select` można zmieniać do deadline’u**, potem wybór jest zablokowany. Każda zmiana adresu wysyła powiadomienie na e-mail pracownika, bo link mógł zostać przekazany dalej.
- **Łagodna degradacja.** Gdy API nie odpowiada, kartka renderuje się bez personalizacji i wybór prezentu pokazuje komunikat „spróbuj za chwilę”. Worker cache’uje `GET /api/company` na krótki czas.

## Zadania asynchroniczne

Zasady ogólne:
- `acks_late=True` i idempotencja każdego taska, bo Redis nie gwarantuje dostarczenia.
- Taski odpalane przez `transaction.on_commit`, nigdy wewnątrz otwartej transakcji.
- Wywołania zewnętrzne (BaseLinker, e-mail, faktury) przez **outbox**: najpierw rekord w bazie ze statusem, potem task. Klucz idempotencji = ID rekordu, przekazywany do systemu zewnętrznego jako `external_id`.
- Celery beat w jednej instancji, strefa czasowa `Europe/Warsaw`.

| Zadanie | Wyzwalacz | Idempotencja |
|---|---|---|
| Kartki urodzinowe i jubileuszowe | beat, codziennie 7:00 | unique `(employee, occasion, year)` |
| Wysyłka linków e-mailem | przejście do `sending` | Message outbox, status per wiadomość |
| Domyślny prezent | beat, dzień deadline’u | tylko Recipient bez Selection |
| Eksport zamówień do BaseLinkera | przejście do `fulfilling` | `Order.external_id`, stany `pending → sent → confirmed / failed` |
| Synchronizacja przesyłek | beat, co godzinę | nadpisanie statusu |
| Retencja danych | beat, codziennie | patrz niżej |

Nieudane zamówienia (brak towaru) trafiają do kolejki ręcznej w adminie z akcją „podmień na równoważny”. Brak nieskończonych retry.

## Retencja danych (RODO)

Link musi działać rok, więc nie można usunąć wszystkiego „po kampanii”. Retencja jest rozdzielona per typ danych:

| Dane | Okres przechowywania |
|---|---|
| Adres wysyłki | 60 dni od doręczenia (okres reklamacji), potem anonimizacja |
| Personalizacja kartki (imię, staż, podpisy) | do wygaśnięcia linku (12 mies.) |
| Statystyki otwarć | agregat per kampania, zdarzenia surowe 90 dni |
| Employee | do usunięcia przez firmę lub końca umowy |
| Faktury, zamówienia (bez adresu) | 5 lat (obowiązek podatkowy) |

Po wygaśnięciu link pokazuje ogólną kartkę bez danych osobowych.

## Kartki (frontend)

- Statyczny HTML/CSS/JS, bez frameworka.
- Repo `cards/` z builderem: szablon + config → statyki → deploy na Workera.
- **Szablony wersjonowane:** kampania wskazuje konkretną wersję, więc zmiana szablonu nie zmienia wysłanych kartek.
- WCAG AA, obsługa `prefers-reduced-motion`, natychmiastowe ładowanie na telefonie.

## Infrastruktura

- **Docker Compose:** `cloudflared` (Cloudflare Tunnel — jedyne wejście, bez otwartych portów), `web`, `worker`, `beat`, `postgres`, `redis` (AOF włączony). Ten sam stack działa na serwerze i na laptopie (`docs/deploy.md`).
- **Pliki:** Cloudflare R2 (`django-storages`), nie dysk serwera
- **Monitoring:** Sentry, healthcheck beatu i kolejki, alert przy nieprzetworzonym outboxie
- **Backup:** codzienny `pg_dump` do R2 plus comiesięczny test odtworzenia
- **Sekrety:** `.env`, osobno dla dev i prod
- **Migracje:** `migrate` jako osobny krok deployu, nie przy starcie kontenera

## Kolejność budowy

1. `cards` + `api` + `companies.Domain` + builder statyk + Worker + skrypt CSV → linki (etap 1, usługa)
2. `people` (upsert) + panel HR na HTMX + beat urodzinowy + outbox e-mail (etap 2)
3. `gifts` + `fulfillment` + `billing` (KSeF przez Fakturownię), dopiero po potwierdzeniu hurtowni z API
4. Podpisy zespołu, integracje Slack i Teams, własne domeny klientów

---

## Changelog v1 → v2

| # | Problem w v1 | Poprawka |
|---|---|---|
| 1 | Tenant z `host.split(".")[0]` nie działa dla custom domen, a zmiana subdomeny psuje linki | Tabela `Domain` z aliasami i przekierowaniem 301 |
| 2 | Retry Celery mogło zdublować zamówienia u hurtowni | Outbox, `external_id`, maszyna stanów Order, `acks_late` |
| 3 | Beat urodzinowy mógł wysłać kartkę dwa razy | Unique `(employee, occasion, year)` |
| 4 | Katalog zmienia się co miesiąc, więc historyczne zamówienia zmieniały ceny | Wersjonowany Product i snapshot w Order |
| 5 | Sprzeczność: link działa rok, a dane usuwane po kampanii | Retencja per typ danych |
| 6 | Automatyczny filtr w managerze łatwo obejść (admin, `_base_manager`, raw SQL) | Jawne `for_company()`, test izolacji w CI, opcjonalnie RLS |
| 7 | Status kampanii edytowalny ręcznie, przedpłata tylko w umowie | Maszyna stanów, linki dopiero po `paid` |
| 8 | Ponowny import CSV tworzył duplikaty | Upsert po `(company, external_id)` |
| 9 | Skanery linków zawyżały otwarcia | Otwarcia tylko z POST z JS |
| 10 | Przekazany link pozwalał po cichu zmienić adres wysyłki | Blokada po deadlinie i powiadomienie o zmianie |
| 11 | Awaria VPS = martwe kartki | Łagodna degradacja i cache brandingu w Workerze |
| 12 | Zmiana szablonu zmieniała wysłane kartki | Wersjonowanie szablonów |
| 13 | Logo na dysku VPS, brak testu backupu | R2 i comiesięczny test odtworzenia |
| 14 | Faktury B2B w 2026 muszą iść przez KSeF | Fakturownia z integracją KSeF |
| 15 | Logika rozproszona między admin, widoki i taski | Warstwa `services.py` |
