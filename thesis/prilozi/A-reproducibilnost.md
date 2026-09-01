# Prilog A — Kontrolna lista reproducibilnosti

Ovaj prilog beleži stvarno stanje kanonske akvizicije
`final-20260831-r2`. Oznaka „ispunjeno” znači da je stavka proverena
artefaktom, a ne samo navedena u tekstu.

## A.1 Okruženje

| # | Stavka | Vrednost | Status |
|---:|---|---|---|
| 1 | Izvršno okruženje | RunPod Secure Cloud, `EU-RO-1` | ispunjeno |
| 2 | Procesor | `x86_64`, 32 logička jezgra | ispunjeno |
| 3 | Radna memorija | 187,82 GiB | ispunjeno |
| 4 | GPU | NVIDIA GeForce RTX 4090, 24.564 MiB | ispunjeno |
| 5 | Drajver / CUDA | `580.159.04` / `13.0` | ispunjeno |
| 6 | Operativni sistem | Linux 6.8.0-124, x86_64, glibc 2.39 | ispunjeno |
| 7 | Kontejnerska slika | `runpod/pytorch:1.0.3-cu1281-torch291-ubuntu2404` | ispunjeno |
| 8 | Python / Ollama | `3.12.3` / `0.33.2` | ispunjeno |
| 9 | `pylint` / `pydantic` / `scipy` | `4.0.5` / `2.8.2` / `1.13.1` | ispunjeno |
| 10 | Puni spisak tranzitivnih paketa | `runtime-manifest.json` | ispunjeno, privatni artefakt |

Identifikator mrežnog volumena je sačuvan u privatnom runtime manifestu, ali se
ne objavljuje jer nije potreban za tumačenje rezultata.

## A.2 Modeli

| Slot | Oznaka | SHA-256 | Kvantizacija | Status |
|---|---|---|---|---|
| `model_1` | `qwen2.5-coder:7b` | `dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364` | `Q4_K_M` | ispunjeno |
| `model_2` | `codellama:7b-instruct` | `8fdf8f752f6e80de33e82f381aba784c025982752cd1ae9377add66449d2225f` | `Q4_0` | ispunjeno |
| `model_3` | `llama3.1:8b` | `46e0c10c039e019119339687c3c1757cc81b9da49709a3b3924863ba87ca666e` | `Q4_K_M` | ispunjeno |

Nijedan model nije preuzet tokom merenja. Svaki mereni zapis potvrđuje tačan
digest, kontekst i puni GPU placement.

## A.3 Zamrznuti artefakti

| Stavka | Vrednost | Status |
|---|---|---|
| Git commit zamrznutog izvora | `160446cd2f0858bddf4993d9d4e87f2b95b0fd2a` | ispunjeno |
| SHA-256 Git bundle-a | `ac4186089ce1450e2c8785716125ced02274b452fce6c434407e48ad2d905a7e` | ispunjeno |
| SHA-256 `SHA256SUMS` | `e58e583be80ef355e45848144e510868a68d83de216da3e48361bc9c7928e114` | ispunjeno |
| SHA-256 token census-a | `16fc17f01bc1162e97ea14599876f8eb0b555c0342c4a03a4823c35513c0b7b6` | ispunjeno |
| Ulazni budžet | 6.656 tokena (`8192 - 1536`) | ispunjeno |
| Upit za ocenjivanje | `evaluation-review-v1.0.0` | ispunjeno |
| Šema predviđanja | `review-prediction-v1.0.0` | ispunjeno |
| Šema reference | `reference-annotation-v1.0.0` | ispunjeno |
| Evaluator | `deterministic-matcher-v1.0.0` | ispunjeno |
| Uputstvo za anotaciju | `annotation-guidelines-v1.1.0` | ispunjeno |
| Modeli anotacije | `gpt-5.6-sol`, `claude-opus-5`, `gemini-model-not-recorded` | delimično; tačan Gemini identifikator nije sačuvan |

## A.4 Podaci

| Provera | Ishod |
|---|---|
| Referentni skup | 200 zapisa, svi prolaze šemu |
| Kalibracioni skup | 15 zapisa |
| Disjunktnost podela | potvrđena po identifikatoru i `code_sha256` u oba smera |
| Sintaksna ispravnost | potvrđena za svih 200 programa |
| Opsezi | 133 `core`, 67 `context_stress` |
| SHA-256 sirovog skupa | `78cfb955bf8381dda06c9d3e7f7b6c377b442a0c001b63fef80c388a26d50cb6` |
| SHA-256 reference | `ce406c36bf139c505d816e83dc4827674539a93cb08a444aef4818895f52eeeb` |
| Privatni sadržaj u Git istoriji | nema; privatne putanje su ignorisane |

## A.5 Parametri i raspored

| Stavka | Vrednost |
|---|---|
| Temperatura / seme modela | `0.0` / `42` |
| Butstrep | 10.000 uzoraka, seme `20260820`, nivo 0,95 |
| Primarna matrica | 3 modela × 3 jedinstvena uslova |
| Stabilnost | deterministički izbor 20, posle token preseka 17 programa; 3 ponavljanja |
| Ablacija | 67 dugih programa; 11 staje u oba uslova |
| Politika otkaza | nastaviti kasnije nezavisne zadatke; bez automatskog retry-a |
| Skriveno skraćivanje | zabranjeno, `truncate=false` |

## A.6 Akvizicija i uparivanje

| Faza | Planirano | Validno završeno | Isključeno | Mereni otkazi | Status zapisa |
|---|---:|---:|---:|---:|---|
| primarna matrica | 1.206 | 978 | 116 | 103 | potpuno |
| stabilnost | 183 | 147 | 27 | 6 | potpuno |
| ablacija | 136 | 18 | 112 | 4 | potpuno |

- Svaki planirani zadatak ima tačno jedan trenutni zapis; arhiviranih retry
  pokušaja nema.
- Sirovi model-output otkazi ostali su otkazi i nisu ocenjeni kao uspeh.
- Svih 671 kandidatskih parova ima eksplicitnu odluku: 40 pozitivnih i 631
  negativnu, uz mašinski potvrđeno pravilo jedan-prema-jedan.
- Odluke je doneo GitHub Copilot CLI (GPT-5.6 Sol) nad variant-blinded paketu bez
  izvornog koda. To nije ljudska provera.
- Posle odluka je broj nerazrešenih kandidata 0 u svih 1.143 validna merena
  zapisa.
- Zamrznuta referenca korišćena za scoring ima `human_audit = null` u svih 200
  zapisa i zato predstavlja status `human_audit_status: not_performed`. Ovaj
  status ne opisuje rad van zamrznutog artefakta.

## A.7 Analiza

| Provera | Ishod |
|---|---|
| Devet planiranih kontrasta | izračunato bez dodavanja poređenja posle rezultata |
| Otkazi | uslovni i failure-penalized pogled prikazani odvojeno |
| Identifikacione granice | izračunate rasponom 0–1 za neuspešne izlaze |
| Upareni butstrep | 95 %, 10.000 uzoraka, zabeležena semena |
| Wilcoxon / efekat | sirovo *p*, rang-biserijalno *r* i interval efekta |
| Holm | odvojeno nad devet complete-case i devet failure-penalized testova |
| Ablacija | istraživačka, van Holmove porodice |
| Privatni identifikatori u javnim tabelama | generator ih odbija |
| Manifest javnih rezultata | `thesis/generated/final-20260831-r2/publication-manifest.json` |

## A.8 Završne provere

| Provera | Status |
|---|---|
| Izvezene JSON šeme odgovaraju kodu | ispunjeno, `export_schemas.py --check` |
| Python testovi | 176 prošlo |
| TypeScript adapter | type-check i 5 testova prošli |
| Nema rezervisanih mesta u tekstu i prilozima A–B | ispunjeno |
| Redosled 15 citata odgovara literaturi | ispunjeno, `python cli.py check-thesis` |
| Tabele i slike imaju neprekinutu numeraciju | ispunjeno, `python cli.py check-thesis` |
| Nijedan studentski isečak nije u radu | ispunjeno |
| Mrežni izvori i datum pristupa | provereno 31. avgusta 2026. |

Ova lista obezbeđuje sledljivost postupka, ali ne omogućava nezavisnu replikaciju
nad istim korpusom jer se privatni studentski programi ne objavljuju.
