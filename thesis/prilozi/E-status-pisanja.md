# Prilog E — Status pisanja i preostali posao

Stanje na dan **30. avgusta 2026.**, posle zamrzavanja referentnog skupa i
odluke da se slepa provera ne izvodi. Brojevi se odnose na **poglavlja 00–11**,
odnosno na tekst koji ide u rad; `README.md`, vodič i prilozi su radni dokumenti
i njihovi markeri se ne broje. Brojevi se dobijaju komandom iz
`thesis/README.md` i menjaju se sa svakom izmenom teksta.

## E.1 Zbirno stanje

| Marker | Broj | Značenje |
|---|---:|---|
| `[REZULTAT: …]` | 184 | čeka izvršene eksperimente |
| `[TODO: …]` | 17 | čeka odluku ili rad autora |
| `[HW: …]` | 19 | čeka mernu platformu |
| `[SLIKA: …]` | 15 | čeka slike i snimke |
| `[PROVERITI: …]` | 7 | provera pred predaju |
| **Ukupno** | **242** | |

Sedam `[REZULTAT]` markera je uklonjeno iz tabele 7.4: ta tabela više ne čeka
brojeve nego trajno beleži da slepa provera nije izvršena (poglavlje 4.8).

Od 184 `[REZULTAT]` markera, **gotovo svi su u poglavlju 7**. To je namerno:
rezultati su koncentrisani na jednom mestu i popunjavaju se iz CSV izlaza, a ne
rasuti po tekstu.

## E.2 Stanje po poglavljima

| Poglavlje | Reči | Markera | Stanje | Preostaje |
|---|---:|---:|---|---|
| 00 — naslovna i sažetak | 1232 | 13 | okvir | podaci o kandidatu i mentoru, nalazi u sažetku |
| 01 — uvod | 904 | 0 | **završeno** | jezička redaktura |
| 02 — problem i teorija | 1169 | 1 | **završeno** | jedna provera podatka iz literature |
| 03 — srodni radovi | 852 | 2 | **završeno** | provera novije literature pred predaju |
| 04 — skup podataka | 2490 | 2 | **završeno** | identifikator arbitra, podaci o odobrenju |
| 05 — metodologija | 2594 | 7 | **završeno** | verzije softvera, operativni podskup |
| 06 — implementacija | 2833 | 3 | **završeno** | dijagram, dopuna posle ugradnje adaptera |
| 07 — rezultati | 2403 | 188 | prazna struktura | sva merenja; tabela 7.4 ostaje bez brojeva |
| 08 — diskusija | 1408 | 3 | okvir napisan | tumačenje nalaza (8.1) |
| 09 — korišćenje i studija slučaja | 1297 | 14 | većinom napisano | izlazi modela, snimci, ugradnja adaptera |
| 10 — zaključak | 944 | 6 | okvir napisan | odgovori na pitanja |
| 11 — literatura | 943 | 3 | **završeno**, 15 referenci | 5 provera pred predaju |

Ukupno napisano: oko **19 100 reči** teksta poglavlja, plus oko **11 700 reči**
priloga i vodiča kroz odluke i odbranu.

`[PROVERITI: koliko strana to čini u zvaničnom šablonu; broj strana zavisi od
stilova i ne može se pouzdano proceniti iz Markdowna.]`

## E.3 Redosled preostalog posla

Redosled je vođen zavisnostima: svaka faza otključava sledeću.

### Faza 1 — anotacija (blokira sve ostalo)

| # | Zadatak | Stanje |
|---:|---|---|
| 1 | Zabeležiti tačne identifikatore modela za sve tri uloge | završeno, osim tačnog identifikatora arbitra (`gemini-model-not-recorded`) |
| 2 | Sol predlaže defekte za svih 200 programa | završeno |
| 3 | Opus nezavisno proverava i traži propuštene | završeno |
| 4 | Arbitraža svih spornih slučajeva | završeno, 0 nerazrešenih |
| 5 | Konsolidacija u zamrznutu referencu | završeno, `reference-v1.jsonl` |
| 6 | Slepa provera autora nad 30 programa | **nije izvršeno i neće se izvršiti** |

> **Napomena.** Zadatak 6 je izostavljen zbog vremenskog ograničenja. Paket od
> 30 stavki je napravljen i zamrznut, ali nijedan obrazac nije popunjen, pa
> tabela 7.4 ostaje bez brojeva i izveštava se kao `not_performed`. Nijedan
> prolaz jezičkog modela nije upotrebljen kao zamena. Ako bi se provera ikada
> izvela, mora da se izvrši **pre** uvida u izlaze ocenjivanih modela; inače
> gubi smisao i ne sme se izveštavati kao slepa.

### Faza 2 — merenje

| # | Zadatak | Rezultat |
|---:|---|---|
| 7 | Zabeležiti mernu platformu i sažetke modela | tabela 7.1, Prilog A |
| 8 | Fiksirati verziju `pylint`-a i zabeležiti je | uslov za IP3 |
| 9 | Izabrati i zamrznuti 3 kompaktna few-shot snippet-a (clean/correctness/runtime) | uslov za IP2 |
| 10 | Fiksirati operativni podskup i broj ponavljanja | tabela 7.14 |
| 11 | Izvršiti IP1, IP2, IP3 i ablaciju | CSV i JSONL izlazi |
| 12 | Razrešiti sve dvosmislene parove arbitražom | uslov za tabele 7.6–7.11 |
| 13 | Nezavisno proveriti podskup arbitražnih odluka | Prilog A, stavka 44 |

### Faza 3 — analiza i pisanje

| # | Zadatak | Poglavlje |
|---:|---|---|
| 14 | Popuniti tabele 7.1–7.14 iz CSV izlaza | 7 |
| 15 | Napraviti slike 7.1–7.6 | 7, Prilog D |
| 16 | Napisati sažetak nalaza | 7.10 |
| 17 | Napisati diskusiju po nalazima | 8.1 |
| 18 | Napisati odgovore na istraživačka pitanja | 10.2 |
| 19 | Napisati sažetak na oba jezika | 00 |
| 20 | Dopuniti studiju slučaja izlazima modela | 9.5 |

### Faza 4 — proizvod (paralelno sa fazama 1–3)

| # | Zadatak | Poglavlje |
|---:|---|---|
| 21 | Ugraditi integracioni adapter iz `apps/vscode-extension/` u spoljni prototip | 6.6 |
| 22 | Dopuniti opis aktivacije i stvarnog ponašanja pri otkazu | 6.6, 9.6 |
| 23 | Snimiti sliku 9.4 ili primeniti rezervni plan | Prilog D.3 |
| 24 | Napraviti dijagram komponenata (slika 6.1) | 6.6 |

> Integracioni adapter, njegovi testovi i uputstvo za ugrađivanje već postoje.
> Ako faza 4 ipak ne bude gotova, rad ostaje potpun kao istraživačka studija sa
> testiranom proizvodnom granicom; u tom slučaju se primenjuje rezervni plan iz
> Priloga D.3 i **ne prikazuje se maketa kao gotov proizvod**.

### Faza 5 — predaja

| # | Zadatak |
|---:|---|
| 25 | Razrešiti svih 14 `[PROVERITI]` markera |
| 26 | Proveriti 5 otvorenih bibliografskih stavki (Prilog C.3) |
| 27 | Ažurirati datume pristupa mrežnim izvorima |
| 28 | Preneti tekst u zvanični šablon, po stilovima |
| 29 | Ukloniti radne ključeve izvora `{…}` |
| 30 | Proveriti da nema nijednog rezervisanog mesta |
| 31 | Generisati sadržaj, popise tabela i slika |
| 32 | Jezička redaktura celog teksta |
| 33 | Uvežbati izlaganje po vodiču kroz odluke, odeljak V.15 |

## E.4 Kritičan put

```text
identifikatori modela → anotacija 200 → konsolidacija → [slepa provera 30: izostavljena]
        → merenje → arbitraža dvosmislenih → tabele → diskusija → zaključak
```

Sve ostalo (proizvod, slike, redaktura, prenos u šablon) može teći paralelno.

Slepa provera je izbačena iz kritičnog puta jer nije izvršena; njeno mesto u
lancu ostaje zabeleženo da se izostanak ne bi izgubio iz vida. Da je izvedena
posle uvida u izlaze modela, to bi bila **nepovratna** greška, jer se sidrenje
ne poništava; zato se sada može izvesti samo u okviru novog protokola i novog
merenja.

## E.5 Šta je već završeno

| Oblast | Stanje |
|---|---|
| Struktura rada, sva poglavlja i prilozi | završeno |
| Stabilan tekst: uvod, teorija, srodni radovi, skup podataka, metodologija, implementacija | završeno |
| Istraživačka pitanja i hipoteze | zamrznuto |
| Eksperimentalni dizajn i konfiguracije | zamrznuto i validirano |
| Struktura svih tabela i slika, sa načinom izračunavanja | završeno |
| Pretnje validnosti i mere ublažavanja | završeno |
| Statistički plan, uključujući porodicu od devet testova | zamrznuto |
| Kontrolna lista reproducibilnosti | završeno |
| Literatura: 15 referenci, bibliografski provereno | završeno |
| Matrice sledljivosti (zahtevi, pitanja, tvrdnje, izvori) | završeno |
| Lista snimaka i produkciona uputstva | završeno |
| Vodič kroz odluke i pripremu odbrane (15 odeljaka, 12 obrazloženih odluka) | završeno |
| Proizvodna granica: ugovor prikaza, Python adapter, integracioni adapter i njegovi testovi | završeno |
| Anotacija 200 programa i konsolidacija u `reference-v1.jsonl` | završeno i zamrznuto |
| Kompaktni few-shot primeri (clean/correctness/runtime) iz kalibracije | izabrani i zamrznuti |
| Slepa provera autora nad 30 programa | **izostavljena**; `human_audit_status: not_performed` |

## E.6 Rizici po rok

| Rizik | Verovatnoća | Posledica | Ublažavanje |
|---|---|---|---|
| Anotacija 200 programa traje duže od plana | visoka | pomera ceo kritičan put | započeti odmah; faza 4 teče paralelno |
| Merenje na lokalnom hardveru traje predugo | srednja | kasne tabele | izmeriti latenciju na 10 uzoraka i ekstrapolirati pre punog pokretanja |
| Veliki broj dvosmislenih parova | srednja | ručna arbitraža postaje usko grlo | pratiti broj po ćeliji već pri probnom pokretanju |
| Integracija adaptera u prototip ne bude gotova | niska | nema slike 9.4 | rezervni plan iz Priloga D.3; adapter je već testiran |
| Otkriva se greška u metodologiji posle merenja | niska | ponavljanje merenja | zamrznute verzije omogućavaju tačno ponavljanje |
| Rezultati su slabi | srednja | — | negativan nalaz je validan nalaz; postupak se ne menja posle uvida u rezultate |
