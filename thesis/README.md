# Izvor završnog rada (Markdown)

Ovaj direktorijum sadrži verzionisani izvor teksta završnog (diplomskog) rada.
Tekst je pisan na srpskom jeziku, latiničnim pismom. Markdown je radni format;
finalni dokument se prenosi u zvanični šablon `docs/template/thesis-template.dotx`.

Rad se **ne** predaje iz ovog direktorijuma. Ovde se piše, recenzira i prati
istorija izmena; prenos u `.dotx` je poslednji korak (odeljak „Prenos u zvanični
šablon”).

## Status

Ovo je **temeljni nacrt (draft foundation)**. Poglavlja koja opisuju motivaciju,
problem, teorijske osnove, konstrukciju skupa podataka, protokol anotacije,
kontrolu curenja podataka, evaluacioni protokol, arhitekturu sistema i dizajn
proizvoda napisana su kao stabilan tekst. Sva mesta koja zavise od još
neizvršenih eksperimenata, nedostupnog hardvera, snimaka ekrana ili odluka
autora obeležena su eksplicitnim rezervisanim mestima.

**Nijedan numerički rezultat u ovom nacrtu nije izmišljen.** Tabele rezultata
postoje kao prazne strukture sa definisanim kolonama, potpisima i uputstvima za
tumačenje.

## Konvencija rezervisanih mesta

Svi nedostajući podaci označavaju se jednim od sledećih markera. Marker je uvek
u uglastim zagradama, velikim slovima, i sadrži kratak opis onoga što nedostaje.

| Marker | Značenje | Ko ga popunjava |
|---|---|---|
| `[TODO: ...]` | Tekst koji autor tek treba da napiše ili odluči | autor |
| `[REZULTAT: ...]` | Numerička vrednost koja dolazi iz eksperimenta | automatski, iz CSV izlaza |
| `[SLIKA: ...]` | Slika, dijagram ili snimak ekrana koji ne postoji | autor |
| `[HW: ...]` | Činjenica o hardveru ili verziji softvera merne platforme | autor, sa merne mašine |
| `[PROVERITI: ...]` | Tvrdnja koju treba proveriti pre predaje | autor |

Pre predaje rada u tekstu ne sme ostati nijedan marker. Provera se odnosi na
poglavlja `00`–`11`; `README.md`, vodič i prilozi su radni dokumenti i u njima
markeri ostaju:

```bash
grep -rnE "\[(TODO|REZULTAT|SLIKA|HW|PROVERITI):" thesis/[0-9]*.md
```

Brojanje preostalih markera po kategoriji (za praćenje napretka):

```bash
for k in TODO REZULTAT SLIKA HW PROVERITI; do
  printf "%-10s %s\n" "$k" "$(grep -rohE "\[$k(:|\])" thesis/ | wc -l | tr -d ' ')"
done
```

## Mapa datoteka

| Datoteka | Poglavlje | Zahtev mentora |
|---|---|---|
| `00-naslovna-i-sazetak.md` | naslovna strana, sažetak, ključne reči, sadržaj | prednji deo rada |
| `01-uvod.md` | 1. Uvod | uvod 1–2 strane |
| `02-problem-i-teorijske-osnove.md` | 2. Problem i teorijske osnove | problem / teorija |
| `03-srodni-radovi.md` | 3. Srodni radovi | pregled srodnih radova |
| `04-skup-podataka-i-referentne-anotacije.md` | 4. Skup podataka i referentne anotacije | skup podataka |
| `05-metodologija-i-eksperimentalni-protokol.md` | 5. Metodologija, tehnologije i modeli | metod / tehnologije / modeli |
| `06-implementacija-sistema.md` | 6. Implementacija i arhitektura sistema | implementacija, arhitektura, izabrani izazovi, isečci koda |
| `07-rezultati.md` | 7. Rezultati | metodologija testiranja, platforma, rezultati |
| `08-diskusija-i-pretnje-validnosti.md` | 8. Diskusija i pretnje validnosti | diskusija |
| `09-uputstvo-za-koriscenje-i-studija-slucaja.md` | 9. Korišćenje sistema i studija slučaja | način korišćenja, studija slučaja, snimci ekrana |
| `10-zakljucak-i-buduci-rad.md` | 10. Zaključak i budući rad | zaključak + budući rad |
| `11-literatura.md` | Literatura | 10–15 referenci, redosled citiranja, datumi pristupa |
| `vodic-kroz-odluke-i-odbranu.md` | *nije deo rada* | obrazloženje svake veće odluke i priprema odbrane |
| `prilozi/A-reproducibilnost.md` | Prilog A | kontrolna lista reproducibilnosti |
| `prilozi/B-matrica-sledljivosti.md` | Prilog B | zahtevi i istraživačka pitanja → poglavlja i artefakti |
| `prilozi/C-sledljivost-izvora.md` | Prilog C | tvrdnja → izvor |
| `prilozi/D-lista-snimaka-ekrana.md` | Prilog D | produkciona lista snimaka ekrana |
| `prilozi/E-status-pisanja.md` | Prilog E | kontrolna lista preostalog posla |

Prilozi A–E su radni artefakti. Prilog A (reproducibilnost) i Prilog B
(sledljivost) predviđeni su za predaju kao prilozi rada; prilozi C, D i E su
interni i ne prenose se u `.dotx`. Vodič kroz odluke i odbranu
(`vodic-kroz-odluke-i-odbranu.md`) **nije deo rada**: on obrazlaže svaku veću
metodološku i projektnu odluku i služi za pripremu usmene odbrane. Njegove
tvrdnje moraju uvek da odgovaraju stanju rada i repozitorijuma — ako se
metodologija promeni, prvo se menja rad, pa vodič.

## Konvencija citiranja

Citiranje je numeričko, u IEEE stilu, redosledom prvog pojavljivanja u tekstu:
`[1]`, `[2]`, `[3]`, `[1], [4]`, `[5]–[7]`.

U Markdown izvoru pored broja stoji i stabilan ključ izvora radi lakše kontrole,
u obliku `[1]{bacchelli2013}`. Ključ je **samo radni** i briše se pri prenosu u
`.dotx`. Uklanjanje ključeva:

```bash
grep -rn "\]{[a-z0-9]*}" thesis/    # pregled pre brisanja
```

Numeracija u `11-literatura.md` mora odgovarati redosledu prvog citiranja u
tekstu. Kad se tekst poglavlja preuredi, redosled se mora ponovo proveriti.

## Terminološki rečnik

Terminologija je namerno ujednačena kroz ceo rad. Engleski original navodi se u
zagradi pri prvom pojavljivanju termina.

| Srpski | Engleski |
|---|---|
| veliki jezički model | large language model (LLM) |
| lokalna inferencija | local inference |
| pregled koda | code review |
| statička analiza | static analysis |
| referentni skup, benčmark | benchmark |
| kalibracioni skup | calibration pool |
| referentna anotacija | reference annotation |
| referentna istina | ground truth |
| curenje podataka | data leakage |
| preciznost / odziv / F1-mera | precision / recall / F1 |
| tačno pozitivan (TP), lažno pozitivan (FP), lažno negativan (FN) | TP / FP / FN |
| arbitraža | adjudication |
| predlagač / kritičar / arbitar | proposer / critic / adjudicator |
| ablaciona studija | ablation study |
| pretnje validnosti | threats to validity |
| šablonski kod | boilerplate |
| propusnost / latencija | throughput / latency |
| šema, ugovor šeme | schema, schema contract |
| upit bez primera (zero-shot) | zero-shot prompting |
| upit sa nekoliko primera (few-shot) | few-shot prompting |

Skraćenice `IP1`–`IP3` označavaju istraživačka pitanja, `H1`–`H4` hipoteze.
U kodu i konfiguracijama ista pitanja nose oznake `RQ1`–`RQ3`; ova veza je
eksplicitno navedena u poglavlju 5 da bi rad i repozitorijum ostali sledljivi.

## Prenos u zvanični šablon

1. Otvoriti `docs/template/thesis-template.dotx` i sačuvati kao `.docx`.
2. Prenositi poglavlje po poglavlje, koristeći **stilove šablona**, a ne ručno
   formatiranje. Markdown naslovi `#`/`##`/`###` mapiraju se na stilove naslova
   prvog, drugog i trećeg nivoa.
3. Tabele preneti kao Word tabele; potpis tabele ide **iznad** tabele, potpis
   slike **ispod** slike, u skladu sa uputstvom šablona.
   `[PROVERITI: potvrditi poziciju potpisa u konkretnom ETF šablonu.]`
4. Numeraciju tabela i slika prepustiti Word poljima (`Insert Caption`), a ne
   ručnim brojevima.
5. Ukloniti radne ključeve izvora `{...}` i sve markere iz tabele iznad.
6. Ubaciti literaturu iz `11-literatura.md` ručno, u istom redosledu.
7. Generisati sadržaj (`Table of Contents`) na kraju, nakon što su svi stilovi
   primenjeni.

Automatska konverzija (npr. `pandoc`) je dozvoljena kao prvi korak, ali izlaz
uvek zahteva ručno usklađivanje sa stilovima šablona; šablon je merodavan.

## Provere pre predaje

```bash
# nema preostalih rezervisanih mesta
grep -rnE "\[(TODO|REZULTAT|SLIKA|HW|PROVERITI):" thesis/[0-9]*.md ; echo "---"
# nema radnih ključeva izvora
grep -rn "\]{[a-z0-9]*}" thesis/ ; echo "---"
# postojeće provere repozitorijuma
python scripts/export_schemas.py --check
python -m pytest -q
(cd apps/vscode-extension && npm run check)
```

## Šta ovaj direktorijum ne sme da sadrži

- Izvorni kod studentskih programa, u celini ili u isečcima.
- Identifikatore studenata, imena datoteka iz privatne arhive ili sadržaj
  privatnih anotacija.
- Primere ulaza ili izlaza koji bi omogućili rekonstrukciju privatnog uzorka.

Dozvoljeni su isključivo agregirani brojevi i sintetički, samostalno napisani
primeri koda iz `data/samples/`.
