# Prilog B — Matrica sledljivosti

Prilog povezuje tri stvari koje se lako razidu: **zahteve mentora**,
**istraživačka pitanja** i **stvarne artefakte u repozitorijumu**. Svaki red
navodi i šta još nedostaje.

## B.1 Zahtevi mentora → poglavlja

| # | Zahtev mentora | Poglavlje | Status | Nedostaje |
|---:|---|---|---|---|
| 1 | Uvod, 1–2 strane | 1 | napisano | — |
| 2 | Problem i teorijske osnove | 2 | napisano | — |
| 3 | Srodni radovi | 3 | napisano | provera novije literature pred predaju |
| 4 | Skup podataka | 4 | napisano | brojevi u tabelama 7.2 i 7.3; podaci o odobrenju |
| 5 | Metod / metodologija | 5 | napisano | veličina operativnog podskupa |
| 6 | Tehnologije | 5.4 | napisano | verzije softvera (`[HW]`) |
| 7 | Modeli | 5.4 | napisano | sažeci i kvantizacija modela |
| 8 | Implementacija sistema | 6.1–6.3 | napisano | — |
| 8a | Proizvodna granica prema uređivaču | 6.6 | napisano | ugradnja adaptera u spoljni prototip |
| 9 | Arhitektura | 6.1, 6.2 | napisano | slika 6.1 (dijagram proizvoda) |
| 10 | Izabrani implementacioni izazovi | 6.4 | napisano, 6 izazova | — |
| 11 | Isečci koda | 6.4, 6.6 | 8 isečaka iz stvarnih datoteka | — |
| 12 | Metodologija testiranja | 5.7–5.10, 6.5 | napisano | — |
| 13 | Merna platforma | 7.1 | struktura spremna | sve `[HW]` vrednosti |
| 14 | Rezultati | 7 | prazne tabele sa definisanim izračunavanjem | sva merenja |
| 15 | Diskusija | 8 | okvir napisan, nalazi prazni | tumačenje rezultata |
| 16 | Način korišćenja sistema | 9.1–9.4 | napisano | — |
| 17 | Studija slučaja | 9.5 | napisano na javnom uzorku | izlazi modela |
| 18 | Snimci ekrana | 9.8, Prilog D | lista definisana | sva 4 snimka |
| 19 | Zaključak | 10.1–10.3 | okvir napisan | odgovori na pitanja |
| 20 | Budući rad | 10.4 | napisano, 10 pravaca | — |
| 21 | 10–15 referenci, redosled citiranja | 11 | 15 referenci, provereno | provera 5 stavki pred predaju |
| 22 | Datumi pristupa za mrežne izvore | 11 | 30. avgusta 2026. | ažurirati na dan predaje |

## B.2 Istraživačka pitanja → dokaz

| Pitanje | Hipoteza | Poglavlje | Konfiguracija | Metrika | Tabela | Nedostaje |
|---|---|---|---|---|---|---|
| IP1 | H1 | 5.1, 7.4 | `primary_matrix.yaml`, pogled RQ1 | mikro/makro F1, uparena razlika | 7.6, 7.7 | izvršavanje |
| IP2 | H2 | 5.1, 7.5 | `primary_matrix.yaml`, pogled RQ2 | isto + prolaz kroz šemu | 7.8, 7.9, 7.13 | izvršavanje, kompaktni primeri iz kalibracije |
| IP3 | H3 | 5.1, 7.6 | `primary_matrix.yaml`, pogled RQ3 | isto + odvojeni P/O | 7.10 | izvršavanje, fiksna verzija `pylint`-a |
| A1 | H4 | 5.1, 7.7 | `ablation_context_reduction.yaml` | F1 + ulazni tokeni | 7.11 | izvršavanje, uzorci `context_stress` |

## B.3 Tvrdnje o sistemu → artefakt u repozitorijumu

Svaka tvrdnja u radu koja opisuje ponašanje sistema mora imati datoteku koja je
dokazuje. Nema tvrdnji o kodu koji ne postoji.

| Tvrdnja | Poglavlje | Datoteka | Test |
|---|---|---|---|
| Izlaz je ograničen šemom na nivou izvršne sredine | 6.4.1 | `src/reviewer/ollama_client.py` | — |
| JSON i šema validnost se razdvajaju | 6.4.1 | `src/reviewer/reviewer.py` | — |
| Dvosmisleni parovi se ne prihvataju automatski | 6.4.2 | `src/reviewer/evaluation/metrics.py` | `tests/test_evaluation.py` |
| Simbol se izvodi iz AST, ne od modela | 5.7, 6.4.2 | `src/reviewer/evaluation/metrics.py` | `tests/test_evaluation.py` |
| Redukcija konteksta čuva koordinate | 5.5, 6.4.3 | `src/reviewer/preprocessing/context_reduction.py` | `tests/test_preprocessing_and_config.py` |
| Few-shot primeri samo iz kalibracije | 4.9, 6.4.4 | `src/reviewer/prompting/few_shot.py` | — |
| Model se ne preuzima tiho | 5.11, 6.4.5 | `src/reviewer/ollama_client.py` | — |
| Zamrznut plan se validira | 5.3, 6.4.6 | `src/reviewer/config.py` | `tests/test_preprocessing_and_config.py` |
| Konsolidacija pada bez arbitraže | 4.6, 6.4.6 | `src/reviewer/annotation/consolidation.py` | `tests/test_consolidation.py` |
| Verdikt je izveden, ne generisan | 2.5, 6.6 | `src/reviewer/schemas/product.py` | `tests/test_schema.py` |
| Statistika: butstrep, Wilcoxon, Holm, veličina efekta | 5.10 | `src/reviewer/evaluation/statistics.py` | `tests/test_statistics.py` |
| Ponovljivost preko Žakarove sličnosti | 5.9 | `src/reviewer/evaluation/operational.py` | `tests/test_statistics.py` |
| Podele su disjunktne po SHA-256 | 4.2, 4.9 | `scripts/dataset/build_raw_dataset.py`, `validate_jsonl.py` | `tests/test_dataset.py` |
| Zamrznute verzije uputstva i upita | 4.7 | `prompts/reference/*_v1_1.txt` | `tests/test_methodology_freeze.py` |
| Izvezene šeme su aktuelne | 6.3 | `scripts/export_schemas.py`, `schemas/` | `tests/test_preprocessing_and_config.py` |
| Ugovor prikaza za uređivač | 6.6 | `schemas/vscode-review-view-v1.schema.json` | `tests/test_schema.py` |
| Integracioni adapter za spoljni prototip | 6.6 | `apps/vscode-extension/src/reviewAdapter.ts` | `apps/vscode-extension/test/reviewAdapter.test.ts` |
| **Duplirani klijent uređivača (VSIX)** | 6.6 | **ne postoji, i namerno** | — |

Poslednji red je namerno u tabeli. Radni prototip proširenja postoji **izvan**
ovog repozitorijuma (`nDusanN/ai-code-review-extension`); ovde se čuva samo
minimalan integracioni sloj, a ne druga kopija klijenta (poglavlje 6.6). Ako se
ta granica ikada promeni, red se ažurira.

## B.4 Metodološke odluke → mesto obrazloženja

| Odluka | Obrazloženje u radu | Detaljno obrazloženje |
|---|---|---|
| Podela 200 + 15 | 4.2 | vodič, odeljak V.1 |
| Mašinski potpomognuta referenca | 4.11 | vodič, V.2 |
| Tri uloge u anotaciji | 4.6 | vodič, V.3 |
| Izostanak slepe provere 30 programa | 4.8 | vodič, V.4 |
| Razdvajanje primarnog i održivosti | 4.4, 4.5 | vodič, V.5 |
| Pravilo internog ugovora | 4.3 | vodič, V.6 |
| Tri istraživačka pitanja, bez punog faktorijala | 5.1, 5.3 | vodič, V.7 |
| Izbor tri modela | 5.4 | vodič, V.8 |
| Determinističko uparivanje + ograničena arbitraža | 5.7 | vodič, V.9 |
| Metrike i statistički plan | 5.8–5.10 | vodič, V.10 |
| Lokalno pokretanje modela i zamrzavanje verzije | 2.4, 5.4 | vodič, V.11 |
| Razdvajanje pozadinskog sloja i uređivača | 6.6 | vodič, V.12 |

Pun tekst se nalazi u `thesis/vodic-kroz-odluke-i-odbranu.md`.

## B.5 Šta nedostaje, zbirno

| Kategorija | Broj otvorenih stavki | Blokira |
|---|---:|---|
| Merenja (`[REZULTAT]`) | vidi Prilog E | poglavlja 7, 8.1, 10.2 |
| Hardver i verzije (`[HW]`) | vidi Prilog E | tabela 7.1, Prilog A |
| Slike i snimci (`[SLIKA]`) | 6 | poglavlja 6.6, 7, 9 |
| Odluke autora (`[TODO]`) | vidi Prilog E | razno |
| Provere pred predaju (`[PROVERITI]`) | vidi Prilog E | literatura, formatiranje |

Tačan broj po kategoriji dobija se komandom iz `thesis/README.md`.
