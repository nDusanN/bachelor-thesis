# Prilog A — Kontrolna lista reproducibilnosti

Lista se popunjava **pre** prvog merenja nad referentnim skupom i ponovo se
proverava neposredno pre predaje rada. Stavka bez zabeležene vrednosti smatra se
neispunjenom.

## A.1 Okruženje

| # | Stavka | Vrednost | Status |
|---:|---|---|---|
| 1 | Model procesora i broj jezgara | `[HW]` | ☐ |
| 2 | Radna memorija | `[HW]` | ☐ |
| 3 | Grafički procesor i memorija, ili „bez ubrzanja” | `[HW]` | ☐ |
| 4 | Operativni sistem i verzija | `[HW]` | ☐ |
| 4a | Lokacija izvršavanja modela (ista mašina ili udaljeni host) | `[HW]` | ☐ |
| 5 | Verzija Pythona | `[HW]` | ☐ |
| 6 | Verzija Ollame | `[HW]` | ☐ |
| 7 | Verzija `pylint`-a | `[HW]` | ☐ |
| 8 | Zamrznute verzije zavisnosti (`pip freeze`) | `[HW: sačuvati kao artefakt]` | ☐ |
| 8a | RunPod image, network volume, driver i CUDA verzija | `[HW]` | ☐ |

## A.2 Modeli

| # | Stavka | Vrednost | Status |
|---:|---|---|---|
| 9 | `qwen2.5-coder:7b` — puna oznaka | `[HW]` | ☐ |
| 10 | `qwen2.5-coder:7b` — sažetak (digest) | `[HW]` | ☐ |
| 11 | `codellama:7b-instruct` — puna oznaka i sažetak | `[HW]` | ☐ |
| 12 | `llama3.1:8b` — puna oznaka i sažetak | `[HW]` | ☐ |
| 13 | Nivo kvantizacije za sva tri modela | `[HW]` | ☐ |
| 14 | Potvrda da nijedan model nije preuzet tokom merenja | — | ☐ |

## A.3 Zamrznuti artefakti

| # | Stavka | Vrednost | Status |
|---:|---|---|---|
| 15 | Verzija upita za ocenjivanje | `evaluation-review-v1.0.0` | ☑ |
| 16 | Verzija šeme predviđanja | `review-prediction-v1.0.0` | ☑ |
| 17 | Verzija šeme reference | `reference-annotation-v1.0.0` | ☑ |
| 18 | Verzija algoritma uparivanja | `deterministic-matcher-v1.0.0` | ☑ |
| 19 | Verzija uputstva za anotaciju | `annotation-guidelines-v1.1.0` | ☑ |
| 20 | Verzije upita za anotaciju | `reference-{proposal,critic,adjudicator}-v1.1.0` | ☑ |
| 21 | Identifikator kalibracionog skupa | `private-drive-calibration-15-v1` | ☑ |
| 22 | Identifikatori modela za anotaciju (predlagač, kritičar, arbitar) | `[TODO]` | ☐ |
| 23 | Git commit repozitorijuma u trenutku merenja | `[TODO]` | ☐ |

## A.4 Podaci

| # | Stavka | Status |
|---:|---|---|
| 24 | Referentni skup sadrži tačno 200 zapisa | ☐ |
| 25 | Kalibracioni skup sadrži tačno 15 zapisa | ☐ |
| 26 | Validator potvrdio disjunktnost po `code_sha256` u oba smera | ☐ |
| 27 | Validator potvrdio disjunktnost po identifikatoru uzorka | ☐ |
| 28 | Svi zapisi sintaksno ispravni | ☐ |
| 29 | Svaki uzorak ima zabeležen opseg ocenjivanja | ☐ |
| 30 | SHA-256 datoteke uzoraka i datoteke referenci zabeleženi | ☐ |
| 31 | Nijedan privatni artefakt nije verzionisan (`git status` čist) | ☐ |

## A.5 Parametri izvršavanja

| # | Stavka | Vrednost | Status |
|---:|---|---|---|
| 32 | Temperatura | `0.0` | ☑ |
| 33 | Seme modela | `42` | ☑ |
| 34 | Seme butstrepa | zabeleženo u pozivu, podrazumevano `20260820` | ☑ |
| 35 | Broj butstrep uzoraka | `10 000` | ☑ |
| 36 | Nivo poverenja | `0,95` | ☑ |
| 37 | Broj ponavljanja za merenje ponovljivosti | `[TODO]` | ☐ |
| 38 | Sastav operativnog podskupa za ponovljivost | `[TODO]` | ☐ |
| 38a | `continue_after_task_failure=true`; bez automatskog schema retry-a | konfiguracija + lock | ☑ |
| 38b | Ollama `truncate=false`; census probe `16384/1` primary, `32768/1` ablation i final `8192/1536` | konfiguracija + lock | ☑ |
| 38c | SHA-256 token census-a, 6.656-token eligibility i coverage po uslovu | `[HW: pre-freeze artefakt]` | ☐ |

## A.6 Izvršavanje i rezultati

| # | Stavka | Status |
|---:|---|---|
| 39 | Sve četiri konfiguracije izvršene bez izmene posle zamrzavanja | ☐ |
| 40 | Sačuvani CSV izlazi za sva četiri eksperimenta | ☐ |
| 41 | Sačuvani JSONL izlazi sa sirovim odgovorima i dvosmislenim parovima | ☐ |
| 42 | Sve dvosmislene parove razrešila zabeležena arbitraža | ☐ |
| 43 | `ambiguous_candidate_pairs = 0` u svim redovima konačnih tabela | ☐ |
| 43a | Redovi sa `match_final = false` posebno prijavljeni (neuspela izvršavanja) | ☐ |
| 44 | Stratifikovan podskup arbitražnih odluka nezavisno proveren | ☐ |
| 44a | Slepa provera autora nad 30 programa | ✗ nije izvršena; `human_audit_status: not_performed` (poglavlje 4.8) |
| 45 | Datum i trajanje svakog izvršavanja zabeleženi | ☐ |

## A.7 Analiza

| # | Stavka | Status |
|---:|---|---|
| 46 | Potvrdna porodica od devet testova definisana **pre** uvida u rezultate | ☑ (poglavlje 5.10) |
| 47 | Holmova korekcija primenjena na svih devet zajedno, ne po tabeli | ☐ |
| 48 | Ablacija izveštana izvan porodice i tako označena | ☐ |
| 49 | Za svako poređenje izveštani interval poverenja i veličina efekta | ☐ |
| 50 | Nijedno poređenje nije dodato posle uvida u podatke | ☐ |
| 51 | Sveska za analizu koristi tačne nazive izlaznih datoteka iz konfiguracija | ☐ |

## A.8 Provere pre predaje

```bash
python -m pip install -r requirements.txt
python scripts/export_schemas.py --check     # izvezene šeme su aktuelne
python -m pytest -q                          # svi testovi prolaze
git status --short                           # nema neverzionisanih privatnih artefakata
grep -rnE "\[(TODO|REZULTAT|SLIKA|HW|PROVERITI):" thesis/   # nema rezervisanih mesta
```

| # | Stavka | Status |
|---:|---|---|
| 52 | `export_schemas.py --check` prolazi | ☐ |
| 53 | Svi testovi prolaze; broj testova zabeležen | ☐ |
| 54 | U tekstu rada nema rezervisanih mesta | ☐ |
| 55 | U tekstu rada nema radnih ključeva izvora | ☐ |
| 56 | Nijedan isečak studentskog koda nije u radu ni u prilozima | ☐ |
| 57 | Svi mrežni izvori provereni i datum pristupa ažuriran | ☐ |

## A.9 Šta ova lista ne pokriva

Lista obezbeđuje da se **isti postupak** može ponoviti. Ona ne obezbeđuje da
treće lice može da ponovi merenje nad **istim podacima**, jer se skup podataka ne
objavljuje (poglavlje 8.6). Ovo ograničenje je svesno i navedeno je u radu.
