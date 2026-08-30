# Prilog D — Produkciona lista snimaka i slika

Interni radni dokument. Ne prenosi se u zvanični šablon.

## D.1 Opšta pravila snimanja

| Pravilo | Obrazloženje |
|---|---|
| Nikada ne snimati studentski kod | poglavlje 4.10; koristiti isključivo `data/samples/` |
| Nikada ne snimati putanje ka privatnoj arhivi | putanja može otkriti izvor podataka |
| Uvećati font terminala i uređivača pre snimanja | tekst mora biti čitljiv u štampi |
| Koristiti svetlu temu | crna pozadina troši toner i slabije se štampa |
| Snimati u punoj rezoluciji, kadrirati posle | naknadno uvećanje kvari oštrinu |
| Sakriti lične podatke iz naslovne trake i prompta terminala | ime korisnika, ime mašine |
| Sačuvati originale u `docs/figures/` | `[TODO: kreirati direktorijum kada nastanu prve slike]` |
| Imenovati datoteke `slika-NN-kratak-opis.png` | numeracija prati oznake iz rada |

`[PROVERITI: da li šablon propisuje minimalnu rezoluciju ili format slika.]`

## D.2 Lista slika

### Slika 6.1 — Dijagram komponenata proizvoda

| Stavka | Vrednost |
|---|---|
| Tip | vektorski dijagram, ne snimak ekrana |
| Sadržaj | uređivač → pozadinski sloj → Ollama; granica klijent/pozadina; adapter prikaza |
| Poenta | klijent ne sadrži logiku pregleda (poglavlje 6.6) |
| Preduslov | nema |
| Status | `[SLIKA]` |

### Slika 7.1 — Histogram broja defekata po programu

| Stavka | Vrednost |
|---|---|
| Tip | grafik iz podataka |
| Izvor | zamrznuta referenca, agregatno |
| Poenta | pokazuje da li mikro metrike dominiraju mali broj programa |
| Preduslov | završena anotacija 200 programa |
| Status | `[SLIKA]` |

### Slika 7.2 — Raspodela F1-mere po uzorku, tri modela

| Stavka | Vrednost |
|---|---|
| Tip | boxplot, jedan po modelu |
| Izvor | `primary-analysis.json`, pogled `RQ1` |
| Poenta | raspodela, a ne samo srednja vrednost (poglavlje 5.10) |
| Preduslov | izvršen IP1 i razrešena arbitraža |
| Status | `[SLIKA]` |

### Slika 7.3 — Uparene razlike, bez primera → sa primerima

| Stavka | Vrednost |
|---|---|
| Tip | grafik uparenih razlika, po modelu |
| Izvor | `primary-analysis.json`, pogled `RQ2` |
| Poenta | uparenost dizajna je vidljiva, ne samo tvrđena |
| Preduslov | izvršen IP2 |
| Status | `[SLIKA]` |

### Slika 7.4 — Preciznost naspram odziva, sirov ulaz i statička analiza

| Stavka | Vrednost |
|---|---|
| Tip | tačkasti dijagram, po modelu i pripremi ulaza |
| Izvor | `primary-analysis.json`, pogled `RQ3` |
| Poenta | razmena između preciznosti i odziva (poglavlje 7.6) |
| Preduslov | izvršen IP3 |
| Status | `[SLIKA]` |

### Slika 7.5 — Ulazni tokeni naspram F1-mere, pun i redukovan kontekst

| Stavka | Vrednost |
|---|---|
| Tip | tačkasti dijagram |
| Izvor | `ablation_context_reduction.csv`, kolone `prompt_tokens` i `f1` |
| Poenta | cilj ablacije je ušteda konteksta bez gubitka detekcije |
| Preduslov | izvršena ablacija; postoje uzorci `context_stress` |
| Status | `[SLIKA]` |

### Slika 7.6 — Raspodela latencije po modelu

| Stavka | Vrednost |
|---|---|
| Tip | boxplot ili violinski dijagram |
| Izvor | kolona `latency_s` iz svih eksperimenata |
| Poenta | upotrebljivost kao interaktivnog alata (poglavlje 7.9) |
| Preduslov | bilo koje izvršavanje |
| Status | `[SLIKA]` |

### Slika 9.1 — Terminal: pregled jedne datoteke

| Stavka | Vrednost |
|---|---|
| Komanda | `python cli.py review data/samples/binary_search_buggy.py --model qwen2.5-coder:7b --preprocess raw --prompt zero_shot` |
| Kadar | cela komanda, JSON izlaz, poslednji red sa latencijom i tokenima |
| Poenta | strukturiran, validiran izlaz |
| Preduslov | instaliran model |
| Status | `[SLIKA]` |

### Slika 9.2 — Terminal: napredak pokretača eksperimenta

| Stavka | Vrednost |
|---|---|
| Komanda | `python cli.py run experiments/configs/primary_matrix.yaml` |
| Kadar | nekoliko redova napretka `[n/N] varijanta :: uzorak :: repeat k` |
| Poenta | obim merenja i determinisan redosled |
| Oprez | identifikatori uzoraka su privatni — **zamutiti ili koristiti kraći kadar** |
| Status | `[SLIKA]` |

### Slika 9.3 — Uporedni izlazi tri modela na istom programu

| Stavka | Vrednost |
|---|---|
| Tip | tabela ili kolaž tri izlaza |
| Uzorak | `data/samples/binary_search_buggy.py` (javan) |
| Poenta | konkretna razlika između modela, vidljiva bez statistike |
| Preduslov | sva tri modela instalirana |
| Status | `[SLIKA]` |

### Slika 9.4 — Prototip sa ugrađenim adapterom, dijagnostike u uređivaču

| Stavka | Vrednost |
|---|---|
| Kadar | otvoren `binary_search_buggy.py`, podvučene linije 3 i 9, panel sa problemima |
| Poenta | proizvodna vrednost rada |
| Preduslov | spoljni prototip `nDusanN/ai-code-review-extension` sa ugrađenim adapterom iz `apps/vscode-extension/` (poglavlje 6.6) |
| Oprez | u kadru ne sme biti putanje ka privatnoj arhivi ni imena mašine |
| Status | `[SLIKA]` |

## D.3 Rezervni plan

Ako integracija ne bude gotova na vreme, slika 9.4 se **ne izmišlja** i ne
zamenjuje maketom prikazanom kao gotov proizvod. Dozvoljene su dve opcije:

1. Izostaviti sliku i u poglavljima 6.6 i 9.6 jasno navesti da adapter nije
   ugrađen u prototip, uz prikaz ugovora prikaza i primera modela prikaza u JSON
   obliku, i uz izlaz `npm run check` kao dokaz da je granica testirana.
2. Prikazati **označenu maketu** sa eksplicitnim potpisom „predlog izgleda, nije
   ugrađeno”.

Prva opcija je preporučena, jer je doslednija sa ostatkom rada.

## D.4 Kontrolna lista pre umetanja slika

| # | Provera | Status |
|---:|---|---|
| 1 | Nijedna slika ne sadrži studentski kod | ☐ |
| 2 | Nijedna slika ne sadrži privatne putanje ili identifikatore uzoraka | ☐ |
| 3 | Nijedna slika ne sadrži ime korisnika ili mašine | ☐ |
| 4 | Sve slike imaju potpis ispod, sa brojem i opisom | ☐ |
| 5 | Svaka slika je referisana iz teksta („slika 7.2 prikazuje…”) | ☐ |
| 6 | Numeracija slika urađena Word poljima, ne ručno | ☐ |
| 7 | Tekst na slikama je čitljiv pri štampi u sivim tonovima | ☐ |
