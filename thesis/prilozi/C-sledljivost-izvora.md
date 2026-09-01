# Prilog C — Sledljivost izvora do tvrdnji

Tabela povezuje svaku referencu sa konkretnom tvrdnjom koju podupire i sa
statusom provere bibliografskih podataka. Cilj je da se pri odbrani na svako
pitanje „odakle vam ovo” može odgovoriti bez traženja.

**Legenda statusa provere:**
`P` — potvrđeno na primarnom izdavačkom izvoru;
`D` — potvrđeno na zvaničnoj dokumentaciji projekta;

## C.1 Izvor → tvrdnja

| # | Ključ | Vrsta | Podupire tvrdnju | Gde | Status |
|---:|---|---|---|---|---|
| 1 | `bacchelli2013` | konferencija, recenzirano | Pregled koda je vredan ali skup; motivacija za pregled i stvarni ishodi se razilaze, značajan deo komentara nije o defektima. | 1.1, 2.1, 8.2 | P |
| 2 | `hou2024` | časopis, recenzirano | Primena jezičkih modela u softverskom inženjerstvu brzo raste, uz nedoslednu metodologiju evaluacije. | 1.1, 3.3 | P |
| 3 | `ollama` | zvanična dokumentacija | Ollama izvršava jezičke modele lokalno i izlaže ih preko lokalnog servisa; osnov za tvrdnju da kod ne napušta mašinu. | 1.1, 2.4, 5.4, 9.1 | D |
| 4 | `pylint` | zvanična dokumentacija | `pylint` je statički analizator za Python koji prijavljuje greške i odstupanja od konvencija, uz selektivno isključivanje klasa poruka. | 2.2, 5.4 | D |
| 5 | `habib2018` | konferencija, recenzirano | Statički detektori pronalaze samo deo stvarnih defekata i slabo se preklapaju međusobno. | 2.2, 3.1 | P |
| 6 | `brown2020` | konferencija, recenzirano | Model može promeniti ponašanje na osnovu primera u upitu, bez izmene parametara (učenje iz konteksta). | 2.3, 5.6 | P |
| 7 | `roziere2023` | **preprint** | Dokumentacija porodice Code Llama, iz koje potiče `codellama:7b-instruct`. | 3.2, 5.4 | P |
| 8 | `hui2024` | **preprint** | Dokumentacija porodice Qwen2.5-Coder, iz koje potiče `qwen2.5-coder:7b`. | 3.2, 5.4 | P |
| 9 | `grattafiori2024` | **preprint** | Dokumentacija porodice Llama 3, iz koje potiče `llama3.1:8b`. | 3.2, 5.4 | P |
| 10 | `liu2023` | konferencija, recenzirano | Strožija evaluacija menja procenu i poredak modela nad kodom; metodološka pouka za ovaj rad. | 3.3 | P |
| 11 | `li2022` | konferencija, recenzirano | Postojeći pristup automatizaciji pregleda koda zasnovan na velikim skupovima istorijskih pregleda. | 3.4 | P |
| 12 | `efron1993` | monografija | Butstrep procena intervala poverenja. | 5.10, 8.5 | P |
| 13 | `wilcoxon1945` | časopis, recenzirano | Upareni neparametarski test rangova sa znakom. | 5.10, 8.5 | P |
| 14 | `holm1979` | časopis, recenzirano | Silazna korekcija za višestruko testiranje uz kontrolu porodične greške. | 5.10, 8.5 | P |
| 15 | `vscode_api` | zvanična dokumentacija | Programski interfejs za proširenja uređivača, na koji se oslanja spoljni prototip u koji se ugrađuje integracioni adapter. | 6.6 | D |

## C.2 Tvrdnje koje **nemaju** literaturni izvor

Ovo su tvrdnje koje potiču iz sopstvenog rada, iz repozitorijuma ili iz zamrznute
metodologije. Navode se odvojeno da se ne bi pogrešno pripisale literaturi.

| Tvrdnja | Izvor u projektu |
|---|---|
| Podela 200 + 15 i njena konstrukcija | `data/dataset/DATASET_CARD.md`, `scripts/dataset/build_raw_dataset.py` |
| Protokol anotacije u tri uloge | `docs/methodology/reference-annotation.md` |
| Agregatni ishod kalibracionog pilota (24/22/2/0/15/5/5/0, 39 prihvaćenih) | `docs/methodology/calibration-freeze-v1.1.md` |
| Tri zamrznute clarifikacije v1.1.0 | `docs/methodology/calibration-freeze-v1.1.md` |
| Taksonomija i definicije težine | `docs/methodology/reference-annotation.md`, `src/reviewer/schemas/common.py` |
| Pragovi sekundarnih nalaza (6 linija, složenost 10, dužina 60) | `docs/methodology/reference-annotation.md` |
| Status ljudskog porekla u scoring referenci (`human_audit = null` u 200/200) | `data/dataset/adjudicated/reference-v1.jsonl`, agregatna provera metapodataka |
| Pravila uparivanja i izdvajanja dvosmislenih parova | `docs/methodology/evaluation.md`, `src/reviewer/evaluation/metrics.py` |
| Primarne i operativne metrike | `docs/methodology/evaluation.md` |
| Statistički plan (butstrep 10 000, Holm, veličina efekta) | `docs/methodology/evaluation.md`, `src/reviewer/evaluation/statistics.py` |
| Tri zamrznuta modela i dizajn bez punog faktorijala | `docs/methodology/evaluation.md`, `experiments/configs/*.yaml` |
| Ugovori podataka i njihove verzije | `schemas/`, `src/reviewer/schemas/` |
| Ponašanje pri otkazu i zatvoreni otkazi | izvorni kod, naveden u Prilogu B.3 |

## C.3 Završna bibliografska provera

DOI podaci, strane za [11], mesto konferencije za [5], arXiv verzije v3 za
[7]–[9] i dostupnost mrežne dokumentacije provereni su 31. avgusta 2026.
Literatura sadrži 15 stavki, a automatska provera potvrđuje da njihov redosled
odgovara prvom citiranju u tekstu.

## C.4 Pravila korišćenja izvora u ovom radu

1. **Preprint se ne koristi kao dokaz o performansama.** Tehnički izveštaji
   [7]–[9] koriste se isključivo kao dokumentacija ocenjivanih artefakata.
   Tvrdnje o kvalitetu potiču iz sopstvenog merenja (poglavlje 7, tabele
   7.6–7.14).
2. **Konkretan broj iz tuđeg rada se ne navodi bez provere na primarnom izvoru.**
   Zato je u poglavlju 2.2 tvrdnja o pokrivenosti statičkih detektora data
   kvalitativno, bez izdvajanja procenta van konteksta originalne studije.
3. **Dokumentacija alata se citira sa datumom pristupa**, jer se sadržaj menja.
4. **Sopstveni rezultati se ne citiraju kao literatura**, nego kao tabele.
