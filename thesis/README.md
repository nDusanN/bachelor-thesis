# Izvor završnog rada (Markdown)

Ovaj direktorijum sadrži verzionisani izvor teksta završnog (diplomskog) rada.
Tekst je pisan na srpskom jeziku, latiničnim pismom. Markdown je radni format;
finalni dokument se prenosi u zvanični šablon `docs/template/thesis-template.dotx`.

Rad se **ne** predaje iz ovog direktorijuma. Ovde se piše, recenzira i prati
istorija izmena; prenos u `.dotx` je poslednji korak (odeljak „Prenos u zvanični
šablon”).

## Status

Tekst uključuje proverenu kanonsku akviziciju `final-20260831-r2`, svih devet
planiranih kontrasta, failure-aware analizu, diskusiju, zaključak i javne
agregatne tabele/slike. Nijedan broj nije prepisan iz starog GPU pokušaja niti
izmišljen. Zamrznuta scoring referenca ima `human_audit = null` u svih 200
zapisa; status `human_audit_status: not_performed` odnosi se na ono što je
predstavljeno u tom artefaktu, ne na beleške van njega.

Sadržajno je pripremljen mentor dokument. Za formalnu predaju još se unose
podaci koje repozitorijum nema: studijski program, kandidat/broj indeksa i
mentor. Kompletan VS Code prototip je uvezen sa zabeleženim poreklom i adapter
je ugrađen u njegovu aktivnu komandu.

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

`src/reviewer/thesis_document.py` automatizuje prenos bez menjanja Markdown
izvora:

1. proverava rezervisana mesta, redosled citata, 15 bibliografskih stavki,
   numeraciju tabela/slika, postojanje slika i privatne identifikatore;
2. uklanja radne ključeve citata i sastavlja poglavlja i priloge A–B;
3. koristi `docs/template/thesis-template.dotx` kao Pandoc reference dokument i
   mapira naslove/telo/priloge na ETF stilove;
4. ugrađuje samo javne agregatne slike;
5. proverava DOCX strukturu i eksplicitnu audit ogradu;
6. izvozi PDF preko headless LibreOffice-a (ili Microsoft Word-a kada njegova
   AppleScript podrška radi) i zapisuje SHA-256 oba artefakta.

```bash
python cli.py check-thesis
python cli.py build-thesis --output-dir /privatna/putanja --pdf
```

Potvrđeni lični podaci su uneti. Opcija `--submission` zahteva i proverava
njihovo prisustvo i generiše zasebno imenovane predajne artefakte.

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
python cli.py check-thesis
```

## Šta ovaj direktorijum ne sme da sadrži

- Izvorni kod studentskih programa, u celini ili u isečcima.
- Identifikatore studenata, imena datoteka iz privatne arhive ili sadržaj
  privatnih anotacija.
- Primere ulaza ili izlaza koji bi omogućili rekonstrukciju privatnog uzorka.

Dozvoljeni su isključivo agregirani brojevi i sintetički, samostalno napisani
primeri koda iz `examples/python-samples/`.
