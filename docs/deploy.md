# Deploy — runbook pierwszego wdrożenia i kolejnych

Stan na: wrzesień 2026
Powiązane: `architektura.md` (infrastruktura), `cards-architektura.md` (Worker), `../backend/deploy/`, `../.gitea/workflows/`, `../ops/gitea-runner/`

> **Domena `życzenia.com.pl` ma polski znak (IDN).** W DNS, Cloudflare, `.env`, sekretach, `wrangler.toml` i adresach e-mail zawsze wpisuj formę techniczną **`xn--yczenia-vwb.com.pl`** (np. `app.xn--yczenia-vwb.com.pl`). Panel Cloudflare przyjmie też „życzenia.com.pl” przy dodawaniu strefy i sam pokaże formę `xn--`. Wersja z „ż” jest tylko w tekstach dla ludzi. Na MVP; docelowo rozważ domenę bez polskich znaków (część programów pocztowych pokazuje linki IDN jako `xn--…`).

## Jak to jest zbudowane

```
Internet ──► Cloudflare
               ├─ *.xn--yczenia-vwb.com.pl  ──► Worker (kartki, cards/)  ── /api/* ──┐
               └─ app.xn--yczenia-vwb.com.pl ──► Cloudflare Tunnel ◄─────────────────┘
                                          │  (połączenie wychodzące z maszyny)
                                          ▼
                     docker-compose (backend/): cloudflared → web (gunicorn),
                     worker, beat, postgres, redis
                                          ▲
Tailnet (Tailscale) ──────────────────────┘  SSH (deploy), backoffice: admin (tailscale serve),
                                             Gitea (kod) i act_runner (CI/deploy)
```

- **Serwer produkcyjny = wspólna VM z Dockerem na Proxmoxie** (zastępstwo Hetznera, działają na niej też inne aplikacje; sekcja 4a). Wszędzie niżej „serwer” oznacza tę VM.
- **Backend działa w Dockerze na dowolnej maszynie** — VM na Proxmoxie albo laptopie. Ruch wchodzi wyłącznie przez **Cloudflare Tunnel** (kontener `cloudflared`): żadnych otwartych portów, żadnych certyfikatów na maszynie, TLS kończy się w Cloudflare.
- Ten sam `backend/docker-compose.yml` działa tu i tam; środowisko wyznaczają dwa pliki: `backend/.env` (konfiguracja aplikacji) i `backend/tunnel.env` (token tunelu).
- Skrypty obsługują `docker compose` i `docker-compose` (wymagana wersja v2+).
- **Backoffice (Django admin) nie jest dostępny z internetu.** Publiczna usługa `web` zwraca na jego adresie 404; admin działa w osobnej usłudze `admin`, wystawionej tylko na `127.0.0.1` maszyny i udostępnionej w tailnecie przez `tailscale serve`.
- **Administracja przez Tailscale:** SSH do serwera, pobieranie kodu z Gitei i deploy z runnera Gitea Actions idą przez tailnet — serwer nie ma żadnego publicznie otwartego portu.

## Co jest gotowe, a co trzeba zrobić ręcznie

Gotowe w repozytorium: 14 opublikowanych szablonów, Worker z konfiguracją produkcyjną (`npm run deploy`), obraz backendu, `docker-compose.yml` z tunelem i wewnętrzną usługą `admin`, skrypty `deploy.sh`, `backup.sh`, `restore-test.sh`, cron, workflowy Gitea Actions (CI i ręczny deploy) oraz konfiguracja runnera (`ops/gitea-runner/`). Stack był uruchomiony lokalnie end-to-end (build, migracje, `check --deploy`, import szablonów, healthchecki, Celery beat → worker, admin: 404 publicznie, logowanie z 2FA wewnętrznie).

Wymaga Twoich kont (robisz raz): Cloudflare ze strefą `xn--yczenia-vwb.com.pl`, R2, dostawca SMTP (np. Postmark), opcjonalnie Sentry, maszyna z Dockerem.

## 0. Checklista przed startem

- [ ] Wspólna VM (Debian 13) z Dockerem, Compose v2 i `buildx`; ok. 2 GB RAM wolne dla Życzeń. Sprawdzi to `backend/deploy/prepare-host.sh` (sekcja 4a).
- [ ] Tailscale na serwerze i na maszynie z runnerem; w panelu Tailscale włączone MagicDNS i HTTPS Certificates (potrzebne do `tailscale serve`).
- [ ] Repozytorium w Gitei (dostępnej w tailnecie), Gitea Actions włączone (sekcja 10).
- [ ] Domena `xn--yczenia-vwb.com.pl` w Cloudflare: Cloudflare → **Add a site** → `xn--yczenia-vwb.com.pl` → plan Free; potem u rejestratora domeny podmień nameservery na te dwa, które poda Cloudflare. Aktywacja trwa od kilku minut do 24 h (status „Active” w Cloudflare). Plan Free wystarcza — darmowy certyfikat obejmuje `xn--yczenia-vwb.com.pl` i `*.xn--yczenia-vwb.com.pl`.
- [ ] Cloudflare API token (tylko do Workera): Workers Scripts (Edit), Workers KV Storage (Edit), Workers Routes (Edit) dla strefy `xn--yczenia-vwb.com.pl`.
- [ ] R2: bucket na pliki (`ofnn-wishes-media`, publiczny przez `media.xn--yczenia-vwb.com.pl`) i na backupy (`ofnn-wishes-backups`, prywatny) + klucz API R2.
- [ ] SMTP (Postmark/SES/inny) z rekordami DKIM, SPF i DMARC dla `xn--yczenia-vwb.com.pl`.
- [ ] Sentry (opcjonalnie, zalecane przed pierwszym klientem).
- [ ] Menedżer haseł na sekrety (szczególnie `TOKEN_SIGNING_KEY`).
- [ ] Umowa powierzenia przetwarzania danych (RODO) z pierwszym klientem i polityka prywatności — wymagania z `IDEA.md`.

## 1. Tunel Cloudflare (jeden na środowisko)

Zero Trust → Networks → Tunnels → **Create a tunnel** → typ *Cloudflared*:

1. Nazwa: `ofnn-wishes-production` (na serwer). Dla testów na laptopie utwórz **osobny** tunel, np. `ofnn-wishes-dev`.
2. Skopiuj **token** z polecenia instalacji (długi ciąg po `--token`). Zapisz go w `backend/tunnel.env`:
   ```bash
   cp backend/tunnel.env.example backend/tunnel.env && chmod 600 backend/tunnel.env
   # TUNNEL_TOKEN=<token>
   ```
3. **Public hostname**: `app.xn--yczenia-vwb.com.pl` (dla tunelu dev np. `app-dev.xn--yczenia-vwb.com.pl`) → Service **HTTP** → `web:8000`. Cloudflare sam utworzy rekord DNS (CNAME na tunel).

Zasada: **w danym momencie jeden działający konektor na tunel**. Gdyby ten sam token działał jednocześnie na laptopie i serwerze, Cloudflare rozkładałby ruch między dwie różne bazy danych.

Pozostałe DNS (proxied): `*` → AAAA `100::` (ruch na `*.xn--yczenia-vwb.com.pl` obsługuje Worker, w tym `cards.xn--yczenia-vwb.com.pl` z `registry.json`) i `media` → custom domain bucketu R2. SSL/TLS: „Always Use HTTPS”, minimalny TLS 1.2.

## 2. Sekrety i `backend/.env`

`cp backend/.env.example backend/.env && chmod 600 backend/.env`, potem uzupełnij. Sekrety generuj osobno:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(50))"
```

| Zmienna | Uwagi |
|---|---|
| `DJANGO_SECRET_KEY` | min. 32 znaki (aplikacja odmówi startu przy krótszym) |
| `TOKEN_SIGNING_KEY` | min. 32 znaki; **nigdy nie zmieniaj po wysłaniu pierwszych kartek** — linki przestałyby działać. Kopia w menedżerze haseł. |
| `WORKER_SHARED_SECRET` | min. 32 znaki; ta sama wartość w Workerze (krok 3) |
| `POSTGRES_PASSWORD`, `REDIS_PASSWORD` | wstaw też do `DATABASE_URL`, `REDIS_URL`, `CACHE_URL` |
| `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `PANEL_BASE_URL` | host z publicznego hostname tunelu (`app.xn--yczenia-vwb.com.pl` albo `app-dev.xn--yczenia-vwb.com.pl`) |
| `DJANGO_ADMIN_URL` | nieoczywista ścieżka admina |
| `ADMIN_HOSTS` | nazwa serwera w tailnecie, np. `ofnn-wishes-server.tailnet-name.ts.net` (adres backoffice) |
| `ADMIN_PORT` | port admina na `127.0.0.1` maszyny (domyślnie `8765`) |
| `ADMIN_ALLOWED_IPS` | zostaw puste — admin i tak jest dostępny tylko w tailnecie (2FA działa zawsze) |
| `CLIENT_IP_HEADER` | zostaw `HTTP_CF_CONNECTING_IP` (ruch przychodzi tylko przez tunel) |
| `EMAIL_*`, `DEFAULT_FROM_EMAIL` | dane SMTP |
| `R2_*`, `R2_PUBLIC_DOMAIN`, `CSP_EXTRA_IMG_SRC` | `media.xn--yczenia-vwb.com.pl` i `https://media.xn--yczenia-vwb.com.pl` |
| `SENTRY_DSN` | opcjonalnie |
| `CARDS_REGISTRY` | `https://cards.xn--yczenia-vwb.com.pl/registry.json` |

`FULFILLMENT_BACKEND` i `INVOICING_BACKEND` zostają na zaślepkach, dopóki hurtownia i Fakturownia nie są potwierdzone.

## 3. Worker kartek

W `cards/` (komputer deweloperski albo Gitea Actions, sekcja 10):

```bash
npm ci
npx wrangler login                      # albo CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID
npx wrangler kv namespace create CARD_TEMPLATES --env production
npx wrangler kv namespace create ALIASES --env production
# wklej zwrócone id do worker/wrangler.toml (REPLACE_WITH_…), commit — id nie są sekretem
npx wrangler secret put WORKER_SHARED_SECRET --env production   # ta sama wartość co w backend/.env
npm run deploy
```

Weryfikacja:

```bash
curl -s https://cards.xn--yczenia-vwb.com.pl/registry.json | python3 -c "import json,sys; d=json.load(sys.stdin); print(len(d['published']), 'published,', len(d['drafts']), 'drafts')"
# oczekiwane: 14 published, 0 drafts
curl -sI https://test.xn--yczenia-vwb.com.pl/w/AAAAAAAAAAAAAAAAAAAAAA | head -1        # 404 („nie znaleziono kartki”)
```

## 4a. Host: wspólna VM na Proxmoxie

Życzenia działają na **tej samej VM co Twoje pozostałe aplikacje** (zastępstwo Hetznera, Debian 13 z Dockerem). Stack jest od nich odizolowany: własny projekt Compose `ofnn-wishes` (kontenery, wolumeny, sieć z tym prefiksem), własny tunel Cloudflare, żadnych portów publicznych — jedyny port na hoście to backoffice na `127.0.0.1:8765`.

1. **Sprawdź i przygotuj host jednym skryptem** (jako root na VM; skopiuj go `scp` albo pobierz z Gitei):
   ```bash
   sudo bash prepare-host.sh /srv/companyWishes deploy     # albo /opt/companyWishes
   ```
   Skrypt **niczego nie instaluje i nie zmienia w systemie** (pakiety, firewall, konfiguracja Dockera, strefa czasowa należą do hosta, nie do jednej aplikacji). Sprawdza: Docker, Compose v2, `buildx` (wymagany przez obraz), `git`, wolny port backoffice, kolizje nazw wolumenów, rotację logów Dockera. Tworzy tylko użytkownika `deploy` (w grupie `docker`) i katalog aplikacji. Zakończy się błędem, jeśli czegoś brakuje.
2. **Port backoffice zajęty przez inną aplikację?** Ustaw inny w `backend/.env` (`ADMIN_PORT=…`) i używaj go w `tailscale serve` / tunelu SSH, a skrypt uruchom z tą samą wartością: `sudo ADMIN_PORT=… bash prepare-host.sh`.
3. **Zasoby:** stack Życzeń potrzebuje ok. 1,5–2 GB RAM (Postgres, Redis, 3 procesy Django, Celery) i kilku GB dysku na start. Uwzględnij to przy rozmiarze wspólnej VM.
4. **Firewall i dostęp do VM** są wspólne dla wszystkich aplikacji — Życzenia nie wymagają żadnego otwartego portu przychodzącego (tunel łączy się wychodząco). Do deployu z runnera wystarczy SSH z sieci lokalnej albo z tailnetu.
5. **Backup:** backup całej VM w Proxmoxie (Datacenter → Backup, codziennie, tryb snapshot) obejmuje też Życzenia; nie zastępuje codziennego zrzutu bazy do R2 z sekcji 9 (kopia **poza domem**). Przed ryzykowną zmianą — snapshot VM.

## 4. Backend — na laptopie albo na VM

Tak samo na obu maszynach (repozytorium sklonowane, `backend/.env` i `backend/tunnel.env` uzupełnione):

```bash
cd backend
deploy/deploy.sh current         # laptop: bieżący kod, git bez zmian
deploy/deploy.sh origin/main     # serwer: pobiera i przełącza na wskazaną wersję
```

`deploy.sh` sprawdza pliki konfiguracyjne, buduje obraz, uruchamia migracje jako osobny krok, `check --deploy`, startuje usługi (z tunelem), importuje szablony z `CARDS_REGISTRY` i sprawdza `/healthz`. Po chwili panel jest pod `https://<hostname tunelu>`.

Użytkownik `deploy` i katalog aplikacji są już z sekcji 4a.

Katalog aplikacji: domyślnie `/srv/companyWishes`; jeśli trzymasz aplikacje w `/opt`, użyj `/opt/companyWishes` (w poleceniach poniżej i w zmiennej `DEPLOY_PATH`, sekcja 10.5).

Kod z Gitei przez tailnet (jako `deploy`):

```bash
ssh-keygen -t ed25519 -f ~/.ssh/gitea_deploy -N ""      # klucz publiczny → Gitea: repo → Settings → Deploy Keys (tylko odczyt)
cat >> ~/.ssh/config <<'CFG'
Host gitea.tailnet-name.ts.net
  IdentityFile ~/.ssh/gitea_deploy
CFG
git clone ssh://git@gitea.tailnet-name.ts.net/<właściciel>/companyWishes.git /srv/companyWishes
```

Backoffice — nigdy nie jest wystawiony do internetu ani do sieci lokalnej (tylko `127.0.0.1` VM). Dwa sposoby dostępu:

- **Przez sieć lokalną — tunel SSH** (bez Tailscale, nic nie konfigurujesz na VM):
  ```bash
  ssh -p <port-ssh> -L 8765:127.0.0.1:8765 <twój-użytkownik>@<IP VM>
  # w przeglądarce, póki sesja SSH jest otwarta: http://localhost:8765/<DJANGO_ADMIN_URL>
  ```
  `ADMIN_HOSTS` zostaw puste.
- **Przez Tailscale** (także spoza domu; jako root na VM, jednorazowo):
  ```bash
  tailscale serve --bg --https=443 http://127.0.0.1:8765
  # backoffice: https://<ADMIN_HOSTS>/<DJANGO_ADMIN_URL>
  ```

Konto backoffice z 2FA (admin bez 2FA się nie otworzy; logowanie: e-mail, hasło i kod z aplikacji w jednym kroku):

```bash
docker-compose run --rm admin python manage.py createsuperuser
docker-compose run --rm admin python manage.py setup_admin_2fa ty@xn--yczenia-vwb.com.pl   # URL otpauth:// → aplikacja uwierzytelniająca
```

Na laptopie backoffice jest pod `http://localhost:8765/<DJANGO_ADMIN_URL>` (bez Tailscale).

### Test na laptopie, potem przeniesienie na serwer

- **Osobne środowisko dev** (zalecane): tunel `ofnn-wishes-dev` → `app-dev.xn--yczenia-vwb.com.pl`, własny `.env` (inne sekrety, osobna baza). Kartki z lokalnego backendu otwierasz przez `npm run dev -- --var API_ORIGIN:https://app-dev.xn--yczenia-vwb.com.pl` w `cards/` (z tym samym `WORKER_SHARED_SECRET` w `worker/.dev.vars`), bo produkcyjny Worker rozmawia z `app.xn--yczenia-vwb.com.pl`. W `.env` dev ustaw `BASE_DOMAIN=localhost:8787` i `CARD_URL_SCHEME=http` — wtedy linki do kartek z e-maili i eksportu prowadzą do lokalnego Workera (`http://{firma}.localhost:8787/w/…`).
- **Przeniesienie produkcji z laptopa na serwer** (ten sam tunel): na laptopie `backend/deploy/backup.sh`, zatrzymaj stack (`docker-compose down`), na serwerze odtwórz bazę z backupu, skopiuj `.env` i `tunnel.env`, uruchom `deploy/deploy.sh`. Nigdy nie uruchamiaj obu naraz.

### Co gdzie leży na serwerze

| Co | Gdzie |
|---|---|
| kod (klon repozytorium, przełączany na wdrażany commit) | katalog aplikacji, np. `/srv/companyWishes` |
| konfiguracja i sekrety (poza gitem, deploy ich nie nadpisuje) | `<katalog aplikacji>/backend/.env`, `backend/tunnel.env` |
| kontenery | `ofnn-wishes-web-1`, `ofnn-wishes-admin-1`, `ofnn-wishes-worker-1`, `ofnn-wishes-beat-1`, `ofnn-wishes-postgres-1`, `ofnn-wishes-redis-1`, `ofnn-wishes-cloudflared-1` |
| baza danych | wolumen Dockera `ofnn-wishes_postgres_data` (`/var/lib/docker/volumes/…`) — **nigdy `docker-compose down -v` na produkcji** |
| kolejka zadań | wolumen `ofnn-wishes_redis_data` |
| obraz aplikacji | `ofnn-wishes-app:latest`, budowany na serwerze przy każdym deployu |
| logi | `docker-compose logs <usługa>` w `<katalog aplikacji>/backend` |
| pliki (logo, zdjęcia) i backupy bazy | R2 — nie na dysku serwera |

## 5. Pierwsza firma

1. Backoffice (`https://<ADMIN_HOSTS>/<DJANGO_ADMIN_URL>`, z tailnetu) → Firmy → Dodaj: nazwa, subdomena (np. `mojafirma` → `mojafirma.xn--yczenia-vwb.com.pl`), adres biura, dane do faktur. Domena główna tworzy się automatycznie.
2. Użytkownicy → Dodaj: e-mail osoby z HR, w sekcji członkostw rola „Właściciel”.
3. Osoba z HR ustawia hasło przez „Nie pamiętasz hasła?” na `https://app.xn--yczenia-vwb.com.pl/login/`.
4. Katalog prezentów (tylko gdy moduł prezentowy startuje): półki cenowe, dostawcy, produkty (jeden domyślny na półkę).

## 6. Test dymny (przed pierwszym klientem)

Na firmie testowej, np. `demo-test.xn--yczenia-vwb.com.pl`:

- [ ] Import CSV pracowników (2–3 osoby z Twoimi adresami e-mail).
- [ ] Kampania: galeria pokazuje 14 szablonów z miniaturami, „Podgląd na żywo” otwiera kartkę z logo firmy.
- [ ] Wyślij do rozliczenia → w backoffice „Oznacz jako opłaconą (z powodem)” → „Rozpocznij wysyłkę”.
- [ ] E-mail z linkiem dochodzi (SPF/DKIM w nagłówkach), kartka otwiera się na telefonie, otwarcie widać w panelu.
- [ ] Link do podpisów działa; ukrycie podpisu w panelu działa.
- [ ] Kampania z prezentem: wybór i zmiana adresu (drugi e-mail z powiadomieniem).
- [ ] Token z firmy testowej na innej subdomenie → 404.
- [ ] Sentry dostaje zdarzenia (jeśli skonfigurowany).

## 7. Kolejne deploye

- **Gitea → Actions → „Deploy (manual)” → Run workflow** (`target`: cards / backend / both) — sekcja 10.
- Albo ręcznie: `cd cards && npm run deploy`, potem na serwerze `backend/deploy/deploy.sh <sha>`.
- **Kolejność: najpierw kartki, potem backend** — `sync_templates` musi widzieć nowy `registry.json`.
- Migracje muszą być wstecznie zgodne z poprzednią wersją kodu (najpierw dodaj pole, usuń w kolejnym wydaniu) — wtedy rollback kodu jest bezpieczny.

## 8. Rollback

- Worker: `npx wrangler rollback --env production` — opublikowane szablony są niezmienne, wysłane kartki się nie zmieniają.
- Backend: `backend/deploy/deploy.sh <poprzedni-sha>`. Migracji nie cofamy automatycznie; przy migracji niezgodnej wstecz — odtworzenie z backupu (krok 9).

## 9. Backupy i monitoring

- Cron (`backend/deploy/crontab.example`): codzienny `backup.sh` (pg_dump → R2), comiesięczny `restore-test.sh`. Wymaga `aws` CLI.
- Monitoring: Sentry (web, Celery, beat), zewnętrzny uptime na `https://app.xn--yczenia-vwb.com.pl/healthz`, healthcheck kontenera `beat` (`check_health`: heartbeat beat → worker, zalegający outbox), status tunelu w Zero Trust → Tunnels. Alert przy zamówieniach w kolejce ręcznej — backoffice → Zamówienia → status „Błąd”.

## 10. Gitea Actions i runner (`act_runner`)

**O co chodzi.** Gitea sama nie uruchamia testów ani deployu — robi to *runner*: mały program w kontenerze Dockera, który łączy się z Gitą, pobiera zadania i wykonuje je w kontenerach. W repozytorium są dwa workflowy (`.gitea/workflows/`):

- `ci.yml` — przy każdym pushu: testy backendu i kartek (w tym e2e w przeglądarce);
- `deploy.yml` — uruchamiany ręcznie: wgrywa Workera kartek do Cloudflare, potem łączy się przez Tailscale z serwerem i odpala `backend/deploy/deploy.sh`.

**Gdzie uruchomić runner:** na maszynie z Dockerem i Tailscale — najprościej tam, gdzie stoi Gitea. **Nie na serwerze produkcyjnym** (runner ma pełną władzę nad Dockerem maszyny, a CI buduje obrazy i uruchamia przeglądarki).

### 10.1. Włącz Actions w repozytorium

Gitea → repozytorium `companyWishes` → **Settings** → **Repository** (ustawienia ogólne) → sekcja *Advanced settings* → zaznacz **Actions** → **Update settings**. W menu repozytorium pojawi się zakładka **Actions**.

### 10.2. Utwórz runner w Gitei i skopiuj token

Repozytorium → **Settings** → **Actions** → **Runners** → przycisk **Create new Runner**. Gitea pokaże **registration token** — skopiuj go (służy tylko do pierwszej rejestracji).

> Runner dodany tutaj obsługuje tylko to repozytorium. Jeśli chcesz jednego runnera dla wszystkich swoich repozytoriów, zrób to samo w ustawieniach użytkownika (awatar → Settings → Actions → Runners).

### 10.3. Uruchom runner

Na maszynie, na której ma działać (w katalogu repozytorium):

```bash
cd ops/gitea-runner
cp runner.env.example runner.env
chmod 600 runner.env
nano runner.env
```

Uzupełnij dwie linie:

```
GITEA_INSTANCE_URL=http://localhost:3000        # adres, pod którym otwierasz Gitę w przeglądarce
GITEA_RUNNER_REGISTRATION_TOKEN=<token z 10.2>
```

`GITEA_INSTANCE_URL` to adres **strony** Gitei (ten z paska przeglądarki, np. `http://localhost:3000` gdy runner stoi na tej samej maszynie co Gitea, albo `http://ironblaze:3000` z tailnetu) — nie adres SSH z portem 2222. Musi zgadzać się z `ROOT_URL` w konfiguracji Gitei, bo z niego zadania pobierają kod.

Start:

```bash
docker-compose up -d
docker-compose logs -f runner
```

W logach szukaj `Runner registered successfully`, a potem `declare successfully`. Wyjście z logów: `Ctrl+C` (runner działa dalej w tle).

### 10.4. Sprawdź, że działa

1. Gitea → repozytorium → Settings → Actions → Runners: runner `ofnn-wishes-runner` ze statusem **Idle**.
2. Wypchnij kod: `git push -u origin main`.
3. Zakładka **Actions** w repozytorium: workflow **CI** zmienia stan na *Running*, potem *Success*. Pierwsze uruchomienie trwa dłużej (pobieranie obrazów, m.in. Playwright ~2 GB).

### 10.5. Sekrety dla ręcznego deployu

Potrzebne dopiero do workflowu **Deploy (manual)**. Repozytorium → **Settings** → **Actions** → **Secrets** → **Add Secret**:

| Nazwa | Skąd wziąć |
|---|---|
| `CLOUDFLARE_API_TOKEN` | Cloudflare → My Profile → API Tokens (uprawnienia z sekcji 0) |
| `CLOUDFLARE_ACCOUNT_ID` | panel Cloudflare, prawa kolumna na stronie konta |
| `DEPLOY_SSH_KEY` | klucz prywatny — krok 2 poniżej |
| `DEPLOY_KNOWN_HOSTS` | odcisk serwera z `ssh-keyscan` — krok 4 poniżej |
| `DEPLOY_TARGET` | `deploy@<adres serwera w tailnecie>` (nazwa lub IP 100.x) |
| `DEPLOY_PORT` | port SSH serwera — tylko jeśli inny niż 22 |

Oraz **zmienna** (Settings → Actions → **Variables**, nie sekret): `DEPLOY_PATH` — katalog aplikacji na serwerze, np. `/opt/companyWishes`. Bez niej: `/srv/companyWishes`.

Klucz do deployu — jednorazowo, na dowolnej maszynie. **Każde polecenie daje coś innego i trafia w inne miejsce:**

1. Wygeneruj parę kluczy (prywatny + publiczny):
   ```bash
   ssh-keygen -t ed25519 -f ofnn_wishes_deploy -N "" -C "gitea-runner-deploy"
   ```
2. **Klucz prywatny → sekret `DEPLOY_SSH_KEY`** (całość, razem z liniami `-----BEGIN…` i `-----END…`):
   ```bash
   cat ofnn_wishes_deploy
   ```
3. **Klucz publiczny → na serwer**, do `/home/deploy/.ssh/authorized_keys` (to nie jest sekret Gitei):
   ```bash
   cat ofnn_wishes_deploy.pub          # jedna linia: ssh-ed25519 AAAA… gitea-runner-deploy
   ```
4. **Odcisk serwera → sekret `DEPLOY_KNOWN_HOSTS`** — runner sprawdza nim, że łączy się z właściwym serwerem. Ten sam adres co w `DEPLOY_TARGET`; `-p` tylko gdy SSH nie stoi na porcie 22:
   ```bash
   ssh-keyscan -p <port> -t ed25519 <adres serwera>
   # jedna linia, np.: [100.x.y.z]:2222 ssh-ed25519 AAAA…  (bez -t: kilka linii, też poprawne)
   ```
   Pusty wynik = brak połączenia z SSH: sprawdź adres (`tailscale status` — IP 100.x działa zawsze, nazwa tylko z MagicDNS), port i czy działa zwykłe `ssh -p <port> <użytkownik>@<adres>`.
5. **Port → sekret `DEPLOY_PORT`** — tylko jeśli SSH serwera nie jest na porcie 22.
6. Usuń pliki kluczy z dysku — prywatny zostaje tylko w sekretach Gitei:
   ```bash
   rm ofnn_wishes_deploy ofnn_wishes_deploy.pub
   ```

### 10.6. Ręczny deploy

Repozytorium → **Actions** → po lewej **Deploy (manual)** → **Run workflow** → wybierz `cards`, `backend` albo `both` → **Run**.

### Gdy coś nie działa

| Objaw | Przyczyna i rozwiązanie |
|---|---|
| W logach runnera `registration failed` / `unauthenticated` | token użyty lub skopiowany z błędem — wygeneruj nowy (10.2), usuń wolumen: `docker-compose down -v`, uruchom ponownie |
| Runner *Offline* w Gitei | `docker-compose ps` / `logs runner`; sprawdź `GITEA_INSTANCE_URL` (musi otwierać się z tej maszyny: `curl -I <adres>`) |
| Zadanie wisi na *Waiting* | brak runnera z etykietą `ubuntu-latest` albo Actions wyłączone w repozytorium (10.1) |
| `actions/checkout` nie może pobrać repozytorium | `ROOT_URL` Gitei wskazuje adres niedostępny z maszyny runnera — ustaw go na adres z przeglądarki/tailnetu |
| Deploy backendu: `Permission denied (publickey)` | klucz publiczny nie trafił do `authorized_keys` użytkownika `deploy` albo zła nazwa w `DEPLOY_TARGET` |

**Uprawnienia:** Gitea nie ma „chronionych środowisk” — deploy może uruchomić każdy z prawem zapisu do repozytorium. **Aktualizacja runnera:** zmień tag obrazu w `ops/gitea-runner/docker-compose.yml`, potem `docker-compose pull && docker-compose up -d`.
