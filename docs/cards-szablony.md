# Szablony kartek — katalog i instrukcja

Stan na: wrzesień 2026
Powiązane: `cards-architektura.md` (architektura), `../cards/README.md` (polecenia)

## Katalog

14 szablonów, co najmniej dwa na każdą okazję. Wszystkie są **opublikowane** (zamrożone w `cards/published/`) — zmiana któregokolwiek oznacza nową wersję (`v2`).

| Szablon | Okazja | Koperta | Podpisy zespołu | Wybór prezentu | Uwagi |
|---|---|---|---|---|---|
| `birthday-confetti@1` | urodziny | tak | tak | — | tort, konfetti |
| `birthday-balloons@1` | urodziny | tak | tak | tak | balony, pastelowe tło |
| `birthday-minimal@1` | urodziny | — | tak | — | typograficzny, bez animacji |
| `jubilee-stars@1` | jubileusz | — | tak | — | duża liczba lat, gwiazdy |
| `anniversary-laurel@1` | jubileusz | tak | tak | tak | wieniec laurowy z liczbą lat |
| `welcome-sunrise@1` | powitanie | tak | tak | — | wschód słońca |
| `welcome-team@1` | powitanie | — | tak | — | odznaka „zespół” |
| `holiday-snow@1` | święta | tak | tak | tak | Boże Narodzenie, śnieg |
| `holiday-winter-night@1` | święta | tak | tak | tak | zimowa noc, księżyc |
| `holiday-easter@1` | święta | tak | tak | tak | Wielkanoc, pisanki |
| `thanks-hearts@1` | podziękowanie | tak | tak | — | serca |
| `thanks-kudos@1` | podziękowanie | — | tak | — | odznaka „brawo” |
| `event-gala@1` | wydarzenie | tak | — | — | zaproszenie, ciemne tło, złoto |
| `event-summer@1` | wydarzenie | — | — | — | integracja letnia |

Szablony wydarzeń nie mają jeszcze przycisków RSVP (kalendarz, mapa, telefon) — wejdą razem z modułem zaproszeń. Datę i miejsce wpisuje się w treść kampanii.

Projekty nowych szablonów (plansze 390 px, kolory firmy w Tweaks) są na kanwie Claude Design „Życzenia — szablony kartek”. Kanwa jest prywatna — żeby inni ją otworzyli, trzeba ją udostępnić z menu Share.

## Podział na okazje

- Każdy szablon ma w `manifest.json` pole `occasion`: `birthday`, `anniversary`, `welcome`, `holiday`, `thanks`, `event`.
- W panelu HR okazja **wynika z szablonu**: HR wybiera szablon w galerii (miniatury, filtr okazji, oznaczenia funkcji, podgląd na żywo z logo i kolorami firmy), a okazja kampanii ustawia się sama.
- Kampanie automatyczne (wysyłka codziennie rano) działają tylko dla urodzin i jubileuszy.
- Kampania z prezentem może użyć tylko szablonu z `gift_picker`, treść musi zmieścić się w `fields.message.max_length`, a język musi być w `locales` — pilnuje tego walidacja kampanii.

## Jak dodać nowy szablon

Technicznie to kilkadziesiąt linii; najwięcej pracy to projekt graficzny.

1. **Projekt.** Plansza 390 px w Claude Design: zamknięta koperta, otwarcie, otwarta kartka. Tło i ilustracja należą do szablonu; kolory firmy to tylko akcenty (tokeny `--brand-*`).
2. **Scaffold.** `npm run new-template -- welcome-team welcome` (w `cards/`) tworzy działający szablon: `manifest.json`, `index.html` (fragment), `style.css`, `card.js`.
3. **Implementacja.** Tylko HTML i CSS szablonu plus kilka linii JS. Wspólne elementy dostajesz gotowe przez `ctx` i włączasz flagami w manifeście:

   ```js
   export default {
     mount(root, data, ctx) {
       ctx.fillContent(root, data);                                   // nagłówek, treść, podpis, lata, podpisy zespołu
       ctx.giftPicker(root.querySelector("[data-gift]"), data.gift);  // tylko gdy features.gift_picker
       ctx.reveal(root, { card: root.querySelector("[data-card]"), motif: "confetti" }); // koperta → kartka
     },
   };
   ```

   Koperta, podpisy, wybór prezentu z adresem, animacje (`confetti`, `snow`, `stars`, `hearts`), tłumaczenia PL/EN, korekta kontrastu kolorów firmy i liczenie otwarć działają bez dodatkowego kodu. Sloty w HTML: `data-kicker`, `data-headline`, `data-message`, `data-sender`, `data-years`, `data-signatures`, `data-gift`, `data-envelope`, `data-card`.
4. **Sprawdzenie.** `npm run dev`, potem `/preview/welcome-team@1?fixture=long-name&brand=dark&lang=en` — przypadki brzegowe są w `fixtures/`. `npm run thumbnails` robi miniaturę do galerii w panelu, `npm run test:e2e:update` dodaje wzorcowe zrzuty i test dostępności (axe, WCAG AA). Build sam sprawdza manifest (JSON Schema) i budżet rozmiaru.
5. **Publikacja.** `npm run publish-template -- welcome-team@1` zamraża wersję w `published/`. Potem commit, deploy Workera i na backendzie `python manage.py sync_templates https://{host}/registry.json`. Od tej chwili szablon jest w galerii panelu.

## Na co uważać

- **Poprawka opublikowanego szablonu to nowa wersja** (`v2`), nie edycja — wysłane kartki nie mogą się zmieniać. CI odrzuci zmianę źródeł opublikowanej wersji.
- **Szablon dedykowany jednej firmie:** backend to wspiera (`Template.company`), ale manifest i `registry.json` nie mają takiego pola — dziś przypisuje się go ręcznie w backoffice. Jeśli zestawy szablonów w identyfikacji klienta mają być stałą ofertą, warto dodać pole `company` do manifestu.
- **Kolory firmy na tle szablonu:** `brand.backgrounds` w manifeście musi zawierać kolor papieru kartki — na jego podstawie panel ostrzega o niskim kontraście, a runtime dobiera czytelny wariant koloru.
- **Tekst tylko przez sloty i `textContent`** — nigdy `innerHTML` z danymi z API.
- **Budżet:** JS ≤ 30 KB gz na kartkę (obecnie ~7,3 KB), CSS ≤ 20 KB gz; font display (Fraunces 600, ~35 KB) jest hostowany u nas, tekst podstawowy korzysta z fontów systemowych.
