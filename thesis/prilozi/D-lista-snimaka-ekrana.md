# Prilog D — Evidencija slika i odluke o snimcima ekrana

Ovaj prilog je interni kontrolni artefakt i ne ulazi u konačni DOCX/PDF.

## D.1 Uključene slike

| Oznaka | Sadržaj | Izvor | Status |
|---|---|---|---|
| Slika 6.1 | arhitektura i granice privatnih/javnih podataka | deterministički generator | uključeno |
| Slika 7.1 | histogram referentnih defekata | agregatna referenca | uključeno |
| Slika 7.2 | IP1 mikro F1 i intervali | kanonska analiza | uključeno |
| Slika 7.3 | IP2 uparene razlike | kanonska analiza | uključeno |
| Slika 7.4 | IP3 preciznost/odziv | kanonska analiza | uključeno |
| Slika 7.5 | ablacija konteksta | kanonska analiza | uključeno |
| Slika 7.6 | latencija primarne matrice | kanonska analiza | uključeno |
| Slika 7.7 | stabilnost i otkazi | kanonska analiza | uključeno |

Sve slike se reproduciraju komandom:

```bash
python cli.py generate-publication \
  experiments/results/analysis/final-20260831-r2/analysis.json \
  --output-dir thesis/generated/final-20260831-r2
```

Manifest sadrži SHA-256 svake PNG, CSV i Markdown datoteke.

## D.2 Snimci koji namerno nisu uključeni

| Ranije planirani snimak | Razlog izostavljanja |
|---|---|
| terminal sa novom inferencijom nad javnim primerom | posle kanonske akvizicije nije pokretana dodatna inferencija samo radi slike |
| dnevnik pokretača eksperimenta | privatni dnevnik sadrži interne identifikatore uzoraka |
| tri modela nad sintetičkim primerom | taj primer nije u kanonskom rasporedu; izlazi se ne izmišljaju |
| VS Code panel | integracija postoji, ali snimak nije pravljen bez ručno izvedene demo sesije |

Ova odluka je stroža, ali istinitija od makete ili rekonstruisanog „snimka” koji
bi mogao da se protumači kao stvarno izvršavanje.

## D.3 Provera privatnosti

- Nijedna uključena slika ne sadrži studentski kod.
- Nema identifikatora uzoraka, zadataka, predviđanja ili pojedinačnih
  referentnih defekata.
- Prikazane su samo agregatne vrednosti dozvoljene za objavljivanje.
- Generator pada ako javna tabela sadrži poznati oblik privatnog identifikatora.
