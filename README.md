# companyWishes — Życzenia (życzenia.com.pl)

Interaktywne kartki z życzeniami i prezenty dla pracowników — produkt B2B.

| Katalog | Zawartość |
|---|---|
| [`backend/`](backend/README.md) | Django + Postgres + Celery: panel HR, backoffice, publiczne API, zadania |
| [`cards/`](cards/) | statyczny frontend kartek + Cloudflare Worker |
| [`docs/`](docs/) | [pomysł](docs/IDEA.md), [architektura backendu](docs/architektura.md), [architektura kartek](docs/cards-architektura.md) |

Start lokalny (dwa terminale):

```bash
# 1. kartki
cd cards && npm install && cp worker/.dev.vars.example worker/.dev.vars
npm run dev -- --var API_ORIGIN:http://127.0.0.1:8000     # http://{firma}.localhost:8787

# 2. backend
cd backend && uv sync && uv run python manage.py migrate
uv run python manage.py seed_demo                          # wypisze login, hasło i linki do kartek
uv run python manage.py runserver                          # panel: http://localhost:8000/login/
```
