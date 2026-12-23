# companyWishes — Życzenia (życzenia.com.pl)

B2B product: companies send employees and partners personalised, animated cards by link (birthdays, work anniversaries, welcomes, holidays, thanks, events), optionally with a gift the employee picks. Product idea and business rules: `docs/IDEA.md`. Docs, UI copy and commit-facing texts are in **Polish**; code, identifiers and code comments in English.

## Repo layout

| Path | What | Docs |
|---|---|---|
| `backend/` | Django 6.1 + Postgres + Celery: HR panel (templates + HTMX), backoffice (Django admin), public card API (django-ninja), tasks | `docs/architektura.md`, `backend/README.md` |
| `cards/` | Static card frontend (vanilla JS, no framework) + Cloudflare Worker (TypeScript) | `docs/cards-architektura.md`, `docs/cards-szablony.md`, `cards/README.md` |
| `cards/schema/` | JSON Schemas — **the contract** between backend and cards (API payloads, template manifests). Both sides validate against these files. | |
| `docs/` | Source of truth for architecture decisions and the deploy runbook (`docs/deploy.md`). Update them when a decision changes. | |

## Commands

Backend (`cd backend`, Python 3.14, uv):
- `uv sync` · `uv run python manage.py migrate` · `uv run python manage.py seed_demo` (DEBUG only; prints login, one-time password and card links) · `uv run python manage.py runserver`
- Tests/lint: `uv run pytest` · `uv run ruff check .` · `uv run ruff format .`
- Docker stack (server or laptop, ingress via Cloudflare Tunnel): `backend/deploy/deploy.sh <git-ref>` — needs `backend/.env` and `backend/tunnel.env`; works with `docker compose` and `docker-compose` (v2+). See `docs/deploy.md`.
- Templates from the cards build: `uv run python manage.py sync_templates [path|https-url] [--include-drafts]`

Cards (`cd cards`, Node ≥ 22):
- `npm install` · `npm run build` · `npm run dev` (Worker on fixtures, http://localhost:8787/w/default)
- With local Django: `cp worker/.dev.vars.example worker/.dev.vars && npm run dev -- --var API_ORIGIN:http://127.0.0.1:8000`, cards at `http://{company}.localhost:8787/w/{token}`
- `npm test` (build + node:test + Worker typecheck) · `npm run lint` (Biome)
- `npm run test:e2e` runs Playwright **in the official Docker image** (same as CI); `npm run test:e2e:update` refreshes screenshot baselines there; `npm run test:e2e:local` skips screenshot comparison
- `npm run new-template -- <slug> [occasion]` · `npm run thumbnails` · `npm run publish-template -- <slug>@<n>`
- `npm run build:production` (published templates only, no fixtures) · `npm run deploy` (Worker, production)

Before finishing any change, run the checks for every side you touched (backend: ruff + pytest; cards: lint + `npm test` + e2e). CI runs both on Gitea Actions (`.gitea/workflows/ci.yml`, self-hosted `act_runner` from `ops/gitea-runner/`).

## Invariants — do not break

Security and privacy
- No secrets in the repo. Settings read env (`backend/.env.example`); dev placeholders live only in `settings/dev.py` / `test.py`. Worker secrets via `wrangler secret` / `worker/.dev.vars` (gitignored).
- Card link tokens are HMAC-derived from `TOKEN_SIGNING_KEY`; the DB stores only SHA-256 hashes. That key must never change once links are sent.
- Multi-tenancy is explicit: read tenant data with `Model.objects.for_company(company)`, never an auto-filtering manager. Panel views go through `PanelMixin` (`get_queryset` / `get_tenant_object`). Add a cross-tenant test for every new panel view or API endpoint.
- Public API: tenant comes from the host (`Domain` table) and only with the Worker secret; 404 for a bad token or unknown domain, 410 (branding only) for an expired link; personal data responses are `Cache-Control: private, no-store`.
- Opens are counted only by POST from the card's JS, after user interaction (or 2 s visible without an envelope). Never on GET.
- No birth year is stored or shown. GDPR retention lives in `apps/core/retention.py`.
- Strict CSP everywhere (nonce, no inline JS/CSS). Card code inserts API data with `textContent` only; the Worker escapes `<` in injected JSON.

Architecture
- Business logic lives in each app's `services.py`. Views, admin, API and Celery tasks call services; no logic in signals or views.
- `Campaign.status` changes only via `apps.cards.services.transition()` (audited state machine). Links are issued only after `paid` → `sending`.
- External calls (e-mail, BaseLinker, Fakturownia) go through an outbox record + idempotent task started with `transaction.on_commit`; an unknown outcome goes to the manual queue, never a blind retry.
- Orders and selections snapshot product and price; products are versioned, never edited in place.
- Money is `Decimal`, never float.

Cards
- A published template version is a frozen artifact in `cards/published/` (hashes in `published.json`); build and CI fail if its sources or artifact change. A change means a new version (`v2`).
- Changing an API payload means updating `cards/schema/card-data.schema.json`, the fixtures and the backend presenters (`backend/apps/api/presenters.py`) together — tests on both sides validate against the schema.
- Templates only describe their look: use `ctx.fillContent`, `ctx.reveal`, `ctx.giftPicker` and the shared slots (`data-headline`, `data-message`, …). Company colours only via `--brand-*` tokens.
- Budgets: JS ≤ 30 KB gz, CSS ≤ 20 KB gz per card; WCAG AA (axe must pass) and `prefers-reduced-motion` support.

## Current state (September 2026)

- Pre-production: no production database yet. Migrations were regenerated once; from now on add migrations normally, never rewrite them.
- 14 card templates, all **published** (frozen in `cards/published/`). Changing any of them means a new version.
- Code lives on a self-hosted Gitea 1.27.3 (no GitHub). Server administration (SSH, git fetch, deploys from the runner) goes over Tailscale; the server has no public ports.
- The backoffice (Django admin) is served only by the internal `admin` compose service (host loopback, exposed with `tailscale serve`); the public `web` service runs with `ADMIN_ENABLED=false` and answers 404 there.
- Domain (MVP): `życzenia.com.pl`, an IDN — every technical setting uses the punycode form `xn--yczenia-vwb.com.pl`; the Unicode form appears only in human-readable text. A non-IDN domain may replace it later (all occurrences are plain config strings).
- Production target: the shared Debian 13 Docker VM on a home Proxmox VE 9 host that replaces Hetzner (other apps run there too). The stack is isolated by the `ofnn-wishes` compose project and its own tunnel; `backend/deploy/prepare-host.sh` only checks prerequisites and creates the deploy user and app dir — never touch host-wide settings (packages, firewall, Docker daemon) from this repo. Runbook section 4a.
- First deploy is prepared but not executed: runbook `docs/deploy.md`, scripts in `backend/deploy/`, manual workflow `.gitea/workflows/deploy.yml`. The Docker stack was run end to end locally (without a real tunnel token). KV namespace ids in `cards/worker/wrangler.toml` are still placeholders.
- Ingress is a Cloudflare Tunnel (`cloudflared` service); one running connector per tunnel — laptop and server use different tunnels unless production is being moved.
- BaseLinker and Fakturownia clients exist, but dummy backends are the default (`FULFILLMENT_BACKEND`, `INVOICING_BACKEND`).
- Designs of the new templates: Claude Design canvas "Życzenia — szablony kartek" (https://claude.ai/artifact/5g1FA3qtP53gLD8jsiZVC6, private until shared).

## Next steps

Ranked by what blocks selling the product first.

1. **Execute the first deploy** following `docs/deploy.md` (needs Cloudflare tunnel + Worker, R2, SMTP; Sentry optional), then run its smoke test.
2. **Custom domains / aliases**: sync `Domain` aliases to the `ALIASES` KV namespace (today the namespace exists but nothing writes to it).
3. **Confirm the supplier** (see "Wąskie gardło" in `docs/IDEA.md`), then enable BaseLinker and verify the shipment status mapping in `backend/apps/fulfillment/clients.py`.
4. **HR panel gaps**: inviting users from the panel (today via backoffice), a campaign preview button in the form (the card detail page already has one), dedicated per-company templates (`company` field in the manifest → `Template.company`).
5. **Events module**: RSVP actions (`features.actions` is reserved in the manifest schema), plus backend models.
6. **Stage 3 integrations**: Slack / Teams / Google Workspace (HR dates), custom domains via Cloudflare for SaaS.
7. **Performance**: Lighthouse CI for LCP on card pages.

When you implement one of these, update the relevant doc in `docs/` and this list.
