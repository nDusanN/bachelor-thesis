# Prilog B — Matrica sledljivosti

Prilog povezuje tri stvari koje se lako razidu: **zahteve mentora**,
**istraživačka pitanja** i **stvarne artefakte u repozitorijumu**. Svaki red
navodi i šta još nedostaje.

## B.1 Zahtevi mentora → poglavlja

| # | Zahtev mentora | Poglavlje | Status | Nedostaje |
|---:|---|---|---|---|
| 1 | Uvod, 1–2 strane | 1 | napisano | — |
| 2 | Problem i teorijske osnove | 2 | napisano | — |
| 3 | Srodni radovi | 3 | završeno | pretraga ažurirana 31. avgusta 2026. |
| 4 | Skup podataka | 4 | završeno uz ograničenje | odobrenje je izjava autora bez pratećeg dokumenta |
| 5 | Metod / metodologija | 5 | završeno | postakviziciono odstupanje eksplicitno opisano |
| 6 | Tehnologije | 5.4 | završeno | verzije preuzete iz zamrznutog runtime manifesta |
| 7 | Modeli | 5.4 | završeno | puni sažeci i kvantizacije zabeleženi |
| 8 | Implementacija sistema | 6.1–6.3 | napisano | — |
| 8a | Proizvodna granica prema uređivaču | 6.6 | napisano | ugradnja adaptera u spoljni prototip |
| 9 | Arhitektura | 6.1, 6.2 | završeno | slika 6.1 generisana iz javne specifikacije |
| 10 | Izabrani implementacioni izazovi | 6.4 | napisano, 6 izazova | — |
| 11 | Isečci koda | 6.4, 6.6 | 8 isečaka iz stvarnih datoteka | — |
| 12 | Metodologija testiranja | 5.7–5.10, 6.5 | napisano | — |
| 13 | Merna platforma | 7.1 | završeno | proverena prema runtime manifestu |
| 14 | Rezultati | 7 | završeno | kanonski run, statistika, tabele i sedam grafikona |
| 15 | Diskusija | 8 | završeno | nalazi i pretnje tumačeni bez preuveličavanja |
| 16 | Način korišćenja sistema | 9.1–9.4 | napisano | — |
| 17 | Studija slučaja | 9.5 | završeno na javnom uzorku | bez nove inferencije i izmišljenih izlaza |
| 18 | Slike | 6.6, 7 | završeno | arhitektura i sedam reproduktivnih grafikona; lažni UI snimci nisu dodati |
| 19 | Zaključak | 10.1–10.3 | završeno | odgovori na sva pitanja |
| 20 | Budući rad | 10.4 | napisano, 10 pravaca | — |
| 21 | 10–15 referenci, redosled citiranja | 11 | 15 referenci, provereno | automatska kontrola redosleda |
| 22 | Datumi pristupa za mrežne izvore | 11 | 31. avgusta 2026. | završeno |

## B.2 Istraživačka pitanja → dokaz

| Pitanje | Hipoteza | Poglavlje | Konfiguracija | Metrika | Tabela | Nedostaje |
|---|---|---|---|---|---|---|
| IP1 | H1 | 5.1, 7.4 | `primary_matrix.yaml`, pogled RQ1 | mikro/makro F1, uparena razlika | 7.6, 7.7 | završeno; H1 nije potvrđena |
| IP2 | H2 | 5.1, 7.5 | `primary_matrix.yaml`, pogled RQ2 | isto + prolaz kroz šemu | 7.8, 7.9, 7.13 | završeno; H2 nije potvrđena |
| IP3 | H3 | 5.1, 7.6 | `primary_matrix.yaml`, pogled RQ3 | isto + odvojeni P/O | 7.10 | završeno; H3 nije potvrđena |
| A1 | H4 | 5.1, 7.7 | `ablation_context_reduction.yaml` | F1 + ulazni tokeni | 7.11 | završeno; operativna korist, kvalitet neodređen |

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
| Verifikacija zapečaćenog paketa | 6.4.7 | `src/reviewer/result_bundle.py` | `tests/test_result_bundle.py` |
| Analiza sa očuvanim otkazima | 5.10, 6.4.7, 7 | `src/reviewer/posthoc_analysis.py` | `tests/test_posthoc_analysis.py` |
| Javne tabele i slike bez privatnih ID-jeva | 7 | `src/reviewer/publication.py` | `tests/test_publication.py` |
| ETF DOCX/PDF build i provera | Prilog A | `src/reviewer/thesis_document.py` | `tests/test_thesis_document.py` |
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

## B.5 Preostale granice završne verzije

| Stavka | Status | Posledica |
|---|---|---|
| Ime kandidata, broj indeksa, studijski program i mentor | potvrđeni i uneti | `--submission` režim proverava njihovo prisustvo |
| Ugradnja adaptera u spoljni VS Code prototip | nije izvršena | ne prikazuje se lažni snimak ekrana; adapter i ugovor su testirani zasebno |
| Ljudski audit reference | nije predstavljen u zamrznutoj scoring referenci | `human_audit_status: not_performed`; nema tvrdnje o slaganju sa čovekom |
| Nezavisna provera AI arbitraže uparivanja | nije izvršena | eksplicitna pretnja validnosti u poglavlju 8 |
