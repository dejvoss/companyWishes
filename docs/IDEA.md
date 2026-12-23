# Interaktywne życzenia dla pracowników — pomysł na produkt B2B

Stan na: wrzesień 2026
Powiązane: `zaproszenia.md` (moduł wydarzeń), wishes.deos.work (istniejące MVP)

## Pomysł w jednym zdaniu

Firma wysyła pracownikom i kontrahentom spersonalizowane, animowane życzenia przez link zamiast maila z obrazkiem JPG — urodziny, jubileusze, święta, podziękowania, powitanie nowej osoby.

## Dlaczego to, a nie zaproszenia ślubne

| | B2C (śluby, urodziny) | B2B (pracownicy, kontrahenci) |
|---|---|---|
| Częstotliwość zakupu | raz w życiu | co roku, często co miesiąc |
| Konkurencja | nasycona, ceny od 0 do 9 zł | słabo obsadzona |
| Budżet | prywatny, wrażliwy na cenę | firmowy, planowany na rok |
| Pozyskanie klienta | od zera przy każdym | jeden kontakt = lata współpracy |
| Kto decyduje | para pod presją czasu | HR / marketing, decyzja spokojna |

Wniosek: ta sama technologia, ale rynek B2B ma powtarzalność, której B2C nie daje.

## Co już jest

**wishes.deos.work** — MVP z dwoma demami:
- `/w/demo-birthday` — animowane konfetti, pastelowy gradient, personalizowane życzenia
- `/w/demo-coffee` — ciepłe tło, animowany kubek kawy, efekt parallax

Struktura tras `/w/{slug}` działa. Deklarowana pełna wersja: wybór scenariusza, własne teksty, panel firmy, automatyczne linki.

**julia-i-adam.deos.work** — demo zaproszenia ślubnego: koperta otwierana dotknięciem, kartka rozkładana jak książka, personalizacja przez link, przyciski akcji (telefon, mapa, kalendarz). Mechanika otwierania do przeniesienia na kartki firmowe.

## Scenariusze użycia (kolejność wdrażania)

1. **Urodziny pracownika** — najczęstszy, comiesięczny, łatwy do automatyzacji z listy dat.
2. **Jubileusz pracy** — 5, 10, 15 lat. Wysoka wartość emocjonalna, firmy szukają czegoś lepszego niż mail.
3. **Powitanie nowej osoby** — onboarding, kartka od zespołu z podpisami.
4. **Święta (Boże Narodzenie, Wielkanoc)** — wysyłka masowa do pracowników i kontrahentów, sezon listopad–grudzień.
5. **Podziękowanie / gratulacje** — po projekcie, awansie, zamkniętym kwartale.
6. **Zaproszenia na wydarzenia firmowe** — Wigilia, gala, konferencja, integracja. Tu dochodzi RSVP (patrz `zaproszenia.md`).

## Przewaga nad tym, co firmy robią dziś

Dziś standard to: mail z grafiką z Canvy, post na Slacku lub Teams, kartka papierowa.

Przewaga produktu:
- **Doświadczenie otwierania** — koperta, animacja, moment. Grafika w mailu nie ma momentu.
- **Personalizacja przy skali** — 200 pracowników, każdy dostaje swoje imię, swoją datę, swój staż.
- **Podpisy zespołu** — koledzy dopisują życzenia przed wysłaniem. To robi największą różnicę emocjonalną.
- **Zero instalacji dla odbiorcy** — link działa na każdym telefonie.
- **Statystyki dla HR** — kto otworzył, ilu podpisało.

## Model biznesowy

### Wariant A — usługa (start)
Projektowanie kartek na zamówienie, rozliczenie per kampania.
- Pojedyncza kartka firmowa z animacją: 1 200 – 2 500 zł
- Kampania świąteczna z personalizacją listy: 2 500 – 5 000 zł
- Zestaw szablonów dla firmy (urodziny + jubileusz + święta) w jej identyfikacji: 6 000 – 9 000 zł

### Wariant B — abonament (docelowy)
Firma wykupuje dostęp i wysyła sama.
- Mała firma (do 50 osób): ~150 zł/mies.
- Średnia (do 250 osób): ~400 zł/mies.
- Powyżej: wycena indywidualna + wdrożenie identyfikacji
- Kampania świąteczna jako jednorazowy dodatek

Rekomendacja: zacząć od A, przejść do B po 5–10 zrealizowanych kampaniach — wtedy znasz realne potrzeby i masz portfolio.

## Moduł prezentowy (paczki świąteczne)

Rozszerzenie: firma kupuje N paczek prezentowych, pracownik dostaje kartkę z życzeniami i pod nią wybiera prezent z katalogu oraz podaje adres wysyłki. Ja jestem sprzedawcą paczek, produkty kupuję przez dropshipping.

### Dlaczego to działa

Sprzedaż idzie do **firmy**, nie do pracownika. Transakcja B2B, więc brak konsumenckiego prawa odstąpienia w 14 dni. Pracownik dostaje prezent od pracodawcy, nie kupuje niczego — nie ma wobec mnie roszczeń. Reklamacje idą jedną drogą, przez firmę.

Argument dla klienta: **jedna faktura zamiast dwustu paragonów**. Firma, która dziś kupuje 200 prezentów, ma 200 dokumentów, ręczną listę adresów i office managera pakującego przez tydzień.

### Czego NIE mówić w ofercie

Nie ma wariantu „firma odliczy i pracownik nic nie zapłaci". Dwa źródła finansowania wykluczają się nawzajem:

| | ZFŚS | Środki obrotowe |
|---|---|---|
| Koszt podatkowy firmy | nie (kosztem jest odpis na fundusz) | tak, przy opisie „prezenty dla pracowników" |
| Odliczenie VAT | nie | sporne, organy często podważają |
| PIT pracownika | zwolniony do 1 000 zł/rok | przychód ze stosunku pracy |

Formuła do oferty: *„Sposób rozliczenia (ZFŚS albo środki obrotowe) ustala Państwa księgowość. Wystawiamy fakturę za paczki prezentowe."*

Bony i kody do wymiany na towar są wprost wyłączone ze zwolnienia z PIT (art. 21 ust. 1 pkt 67 ustawy o PIT). Dlatego produkt to **rzecz wysłana do pracownika**, nigdy bon ani kod do realizacji.

### Zasady konstrukcyjne

- **Jedna paczka = jedna hurtownia.** Zestaw z trzech źródeł to trzy przesyłki i zerowa marża. Każda pozycja katalogu to kompletny prezent od jednego dostawcy.
- **Widełki budżetowe, nie ceny.** Firma kupuje „paczkę 250 zł", nie konkretny produkt. Katalog w półce przepinam co miesiąc według cen hurtowych. W umowie prawo do zamiany na produkt równoważny — w grudniu połowa asortymentu będzie niedostępna.
- **Przedpłata 100% (minimum 50%).** Firma zamawia w listopadzie, zakup jest w grudniu. Bez przedpłaty finansuję cudze święta w najgorszym możliwym momencie roku.
- **Deadline wyboru** (np. 10 grudnia). Kto nie wybrał, dostaje pozycję domyślną.

### Przepływ

1. Firma kupuje N paczek w wybranej półce → faktura, przedpłata.
2. Panel generuje N unikalnych linków, firma importuje listę pracowników (CSV).
3. Pracownik otwiera kartkę z życzeniami, pod nią wybiera prezent i podaje adres.
4. Deadline → domyślna pozycja dla tych, którzy nie wybrali.
5. Eksport zamówień → BaseLinker → hurtownia z API wysyła pod adres pracownika.
6. Panel HR: kto wybrał, kto nie, co poszło, numery przesyłek.

BaseLinker: 279 zł/mies. + 0,99 zł za zamówienie. Przy 200 paczkach ~480 zł na kampanię. Integracje z hurtowniami i automat zamówień z pudełka zamiast własnego łączenia z każdym dostawcą.

### Wąskie gardło

Nie kod, tylko dostawca. Przed napisaniem czegokolwiek: znaleźć jedną hurtownię z API i sensownym asortymentem prezentowym (kawa, kosmetyki, akcesoria domowe) i sprawdzić, **czy wyśle pod 200 różnych adresów z moim listem przewozowym**. Jeśli nie wyśle, model się nie domyka. Lepiej wiedzieć w październiku niż w grudniu.

### Alternatywy, gdyby dropshipping nie wyszedł

| Wariant | Kto kupuje | Ryzyko | Start |
|---|---|---|---|
| Panel wyboru, zamówienia kupuje firma (eksport CSV) | firma-klient | zero | od razu |
| Odsprzedaż gotowych voucherów przez API (Pluxee, Edenred) | dostawca vouchera | niskie | 2–3 mies. na umowę |
| Dropshipping na siebie | ja | średnie | zależy od hurtowni |

**Allegro odpada.** Allegro REST API jest wyłącznie dla sprzedawców — moderator Allegro potwierdza, że funkcji dla kupującego nie udostępniają (ze starego WebAPI ich nie przeniesiono). Automatyzacja zakupów przez bota łamie regulamin i pada przy pierwszej zmianie layoutu.

## Funkcje produktu (etapami)

### Etap 1 — to, co potrzebne do sprzedaży usługi
- 3–4 szablony w identyfikacji klienta (urodziny, jubileusz, święta, podziękowanie)
- Personalizacja z listy: imię, data, staż, stanowisko
- Hurtowe generowanie linków (skrypt: arkusz → linki)
- Panel: lista wysyłek, kto otworzył

### Etap 2 — samoobsługa dla firmy
- Konto firmy, logowanie
- Kreator: wybór szablonu, wpisanie treści, wgranie logo
- Import listy pracowników (CSV lub integracja)
- Harmonogram: automatyczna wysyłka w dniu urodzin
- Statystyki otwarć

### Etap 3 — rozszerzenia
- Podpisy zespołu (kartka współtworzona)
- Integracja Slack / Teams / Google Workspace (daty z kalendarza HR)
- Zaproszenia na wydarzenia z RSVP (patrz `zaproszenia.md`)
- Voucher lub prezent dołączany do kartki

## Wymagania techniczne

- **Linki:** losowy, niezgadywalny identyfikator na odbiorcę. Nie imię w adresie.
- **RODO:** imiona, daty urodzin i stanowiska to dane osobowe pracowników. Umowa powierzenia z firmą-klientem, retencja, usuwanie po kampanii. Data urodzin ujawnia wiek — nie pokazywać roku bez zgody.
- **Dostępność:** kartki trafiają do wszystkich pracowników, w tym starszych i z niepełnosprawnościami. WCAG AA, działanie przy `prefers-reduced-motion`.
- **Wydajność:** kartka musi otworzyć się natychmiast na telefonie. Statyczne strony, brak ciężkich bibliotek.
- **Trwałość:** link musi działać co najmniej rok po wysłaniu.
- **Stack:** patrz rozdział niżej.

## Stack techniczny

Decyzja: **Django + Postgres + Celery w Dockerze na własnym VPS-ie, kartki jako statyki na CDN.** Nie Next/Vercel, mimo że obecne MVP wishes.deos.work tam stoi.

### Dlaczego nie Next

Po dołożeniu modułu prezentowego proporcje pracy się odwracają:

| Część | Udział pracy | Czego wymaga |
|---|---|---|
| Kartki (animacja, otwieranie) | ~15% | statyczny HTML/CSS/JS, zero frameworka |
| Panel HR dla klienta | ~20% | CRUD, import CSV, tabele |
| Własny backoffice | ~25% | kampanie, katalog, marże, zamówienia, reklamacje |
| Silnik operacyjny | ~40% | harmonogram, kolejki, API hurtowni, retry, faktury |

65% to logika biznesowa i operacje. Next jest zoptymalizowany pod te 15%, które i tak nie potrzebują Reacta.

Dwa konkretne problemy:

- **Backoffice piszesz ręcznie.** Django admin daje go z pudełka — lista kampanii, katalog, zamówienia, filtry, eksport. W Next to 3–4 tygodnie formularzy dla panelu, który widzi tylko jedna osoba.
- **Zamawianie 200 paczek to nie funkcja serverless.** To zadanie w kolejce: API hurtowni, część pozycji odpada, retry, podmiana produktu, zapis numerów przesyłek. Na Vercelu obchodzi się to Inngestem/QStashem i limitami czasu wykonania. W Celery to zadanie z retry i tyle.

### Podział

- **Kartki** — statyczne HTML/CSS/JS generowane z szablonu + JSON, serwowane z CDN (Vercel albo Cloudflare Pages). Bez frameworka, jak demo ślubne.
- **Aplikacja** — Django + Postgres + Celery, Docker, własny VPS. Admin za darmo, integracje w Pythonie (BaseLinker, hurtownie, Stripe, faktury), harmonogram urodzinowy jako periodic task.
- **Panel HR** — Django templates + HTMX na start. Import CSV, lista pracowników, statusy wyboru, eksport. Gdy zacznie przeszkadzać, przepisać sam panel na React — API już będzie.

Jedno repo, jeden deploy, jedna baza. Hosting na VPS-ie, który i tak jest opłacony.

### Kiedy Next byłby lepszy

Gdyby produkt kończył się na abonamencie za kartki, bez modułu prezentowego. Wtedy to cienka aplikacja nad Stripe'em i Vercel wygrywa prostotą. Moduł prezentowy to nie feature, tylko drugi produkt sklejony z pierwszym — i to on dyktuje stack.

### Migracja z obecnego MVP

Nic się nie traci. Kartki wyjmuje się jako statyczne pliki niezależnie od tego, w czym są napisane. Poza kartkami MVP nie ma kont, płatności ani danych — nie ma czego przenosić.

## Sprzedaż — gdzie szukać klientów

- **Useme:** zlecenia na kartki świąteczne dla firm, życzenia dla pracowników, materiały HR. Sezon: wrzesień–listopad.
- **LinkedIn:** odbiorca to HR Business Partner, Employer Branding, Office Manager. Treść: dlaczego mail z grafiką nie działa.
- **Istniejący klienci:** każda firma, dla której robisz stronę, jest potencjalnym klientem na kartki. Dosprzedaż w listopadzie.
- **Agencje:** agencje employer brandingu podzlecają takie rzeczy.

## Sezonowość

| Okres | Co sprzedawać |
|---|---|
| wrzesień–listopad | kampanie świąteczne (główny sezon) |
| grudzień | wysyłki, podsumowania roku |
| styczeń–marzec | abonamenty urodzinowe, jubileusze |
| kwiecień–czerwiec | Wielkanoc, Dzień Matki/Ojca dla kontrahentów, integracje |
| lipiec–sierpień | martwy sezon — budowa produktu |

## Ryzyka

- Firmy tną budżety na „miękkie" wydatki w pierwszej kolejności.
- Decyzja rozproszona (HR + marketing + zarząd) wydłuża sprzedaż.
- Szablon łatwo skopiować — wartość musi być w wykonaniu i obsłudze.
- Sezonowość: 60–70% przychodu w IV kwartale.

## Następne kroki

1. Dokończyć wishes.deos.work do stanu pokazowego: trzy dema zamiast dwóch, dołożyć mechanikę otwierania koperty z demo ślubnego.
2. Przygotować jedną kartkę urodzinową w identyfikacji przykładowej firmy jako portfolio.
3. Wrzesień–październik: aktywnie szukać zleceń na kartki świąteczne (Useme + LinkedIn + istniejący klienci).
4. Po 3–5 kampaniach zdecydować o etapie 2 (samoobsługa).

## Otwarte pytania

- Osobna marka czy pod deos/oftionn?
- Czy sprzedawać też kartki B2C (urodzinowe dla osób prywatnych), czy trzymać się wyłącznie firm?
- Czy podpisy zespołu to etap 1 (wyróżnik od startu), czy etap 3?
