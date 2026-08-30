# 7. Rezultati

> **Status poglavlja.** Ovo poglavlje je namerno napisano kao **prazna
> struktura**. Sve tabele imaju konačne kolone, potpise i definisan način
> izračunavanja iz izlaznog CSV-a, ali **nijedna ne sadrži brojeve**. Vrednosti
> se popunjavaju tek posle izvršenih eksperimenata. Tekst uz svaku tabelu daje
> uputstvo za tumačenje, ne unapred napisan zaključak.
>
> **Pravilo:** nijedan broj se ne unosi ručno. Sve vrednosti se izvode iz
> `experiments/results/*.csv`, uz obavezno navođenje konfiguracije koja ih je
> proizvela — kolone `config_version`, `experiment`, `variant`, `model`,
> `model_digest`, `prompt_version` i `evaluator_version` — i Git revizije
> repozitorijuma u trenutku merenja.

## 7.0 Preduslovi za popunjavanje

Poglavlje se ne popunjava dok nisu ispunjeni svi uslovi:

1. Anotacija svih 200 programa je završena i zamrznuta.
2. Planirana slepa provera autora nad 30 programa **nije izvršena** i neće se
   izvršiti (poglavlje 4.8). Ovaj uslov je time trajno zatvoren kao izostavljen,
   a ne kao ispunjen; tabela 7.4 se ne popunjava.
3. Sva izvršavanja su gotova i posle arbitraže za svaki red važi
   `ambiguous_candidate_pairs = 0`.
4. Zabeležene su verzije i sažeci modela (tabela 7.1).

Kolona `match_final` je **stroža** od uslova 3: ona je netačna i kada izlaz
modela nije prošao validaciju, bez obzira na to što takav red ima nula
dvosmislenih parova. Neuspešna izvršavanja se ne izostavljaju nego se broje kao
izvršavanja bez predviđanja (poglavlje 6.4.1); zato uslov 3 i kolona
`match_final` nisu ekvivalentni i oba se izveštavaju.

Ako uslov 3 nije ispunjen, tabele 7.6–7.11 se **ne popunjavaju**; umesto njih se
izveštava broj nerazrešenih parova (tabela 7.12).

## 7.1 Merna platforma

**Tabela 7.1.** Hardver, softver i zamrznuti artefakti merne platforme.

| Stavka | Vrednost |
|---|---|
| Procesor | `[HW: model i broj jezgara]` |
| Radna memorija | `[HW: kapacitet]` |
| Grafički procesor / ubrzanje | `[HW: model i memorija, ili „bez GPU ubrzanja”]` |
| Lokacija izvršavanja modela | `[HW: ista mašina ili udaljeni host]` |
| Operativni sistem | `[HW: naziv i verzija]` |
| Ollama | `[HW: verzija]` |
| Python | `[HW: verzija]` |
| `pylint` | `[HW: verzija]` |
| `qwen2.5-coder:7b` — sažetak i kvantizacija | `[HW: digest, kvantizacija]` |
| `codellama:7b-instruct` — sažetak i kvantizacija | `[HW: digest, kvantizacija]` |
| `llama3.1:8b` — sažetak i kvantizacija | `[HW: digest, kvantizacija]` |
| Verzija upita | `evaluation-review-v1.0.0` |
| Verzija evaluatora | `deterministic-matcher-v1.0.0` |
| Verzija šeme reference | `reference-annotation-v1.0.0` |
| Verzija uputstva za anotaciju | `annotation-guidelines-v1.1.0` |
| Temperatura / seme | `0.0` / `42` |
| Datum izvršavanja | `[HW: opseg datuma]` |

> **Tumačenje.** Ova tabela nije formalnost. Latencija i propusnost iz tabele
> 7.13 važe isključivo za ovu konfiguraciju, a kvantizacija utiče i na kvalitet
> izlaza, ne samo na brzinu.

## 7.2 Opis referentnog skupa

**Tabela 7.2.** Struktura referentnog skupa od 200 programa.

| Svojstvo | Kategorija | Broj programa | Udeo |
|---|---|---:|---:|
| Opseg ocenjivanja | `core` | `[REZULTAT]` | `[REZULTAT]` |
| | `context_stress` | `[REZULTAT]` | `[REZULTAT]` |
| | `excluded` | `[REZULTAT]` | `[REZULTAT]` |
| Dužina | kratak (≤100 LOC) | `[REZULTAT]` | `[REZULTAT]` |
| | srednji (101–400) | `[REZULTAT]` | `[REZULTAT]` |
| | dugačak (>400) | `[REZULTAT]` | `[REZULTAT]` |
| Generacija | 2019/20 | `[REZULTAT]` | `[REZULTAT]` |
| | 2020/21 | `[REZULTAT]` | `[REZULTAT]` |
| | 2021/22 | `[REZULTAT]` | `[REZULTAT]` |
| | nepoznata | `[REZULTAT]` | `[REZULTAT]` |
| Dostupnost specifikacije | `available` | `[REZULTAT]` | `[REZULTAT]` |
| | `partial` | `[REZULTAT]` | `[REZULTAT]` |
| | `unavailable` | `[REZULTAT]` | `[REZULTAT]` |

*Izvor: metapodaci privatnog skupa; agregatno, bez identifikatora uzoraka.*

**Tabela 7.3.** Popis defekata u zamrznutoj referenci.

| Veličina | Vrednost |
|---|---:|
| Ukupno prihvaćenih primarnih defekata | `[REZULTAT]` |
| Programa sa statusom `verified_clean` | `[REZULTAT]` |
| Srednji broj defekata po programu (`core`) | `[REZULTAT]` |
| Medijana broja defekata po programu | `[REZULTAT]` |
| `correctness` / `runtime` / `performance` / `security` | `[REZULTAT]` |
| `low` / `medium` / `high` / `critical` | `[REZULTAT]` |
| Defekata zavisnih od specifikacije | `[REZULTAT]` |
| Defekata prihvaćenih po pravilu internog ugovora | `[REZULTAT]` |
| Sekundarnih nalaza održivosti | `[REZULTAT]` |

> **Tumačenje.** Raspodela po kategorijama određuje šta se uopšte može izmeriti.
> Ako je, na primer, `security` zastupljen sa vrlo malim brojem defekata, odziv u
> toj kategoriji nema statističku snagu i to se mora navesti umesto tumačenja.
> Udeo `verified_clean` programa određuje da li je stopa lažnih prijava iz tabele
> 7.12 uopšte smislena.

`[SLIKA: histogram broja defekata po programu — slika 7.1.]`

## 7.3 Kvalitet referentnih anotacija

**Tabela 7.4.** Status nezavisne ljudske provere reference.

| Mera | Vrednost |
|---|---|
| Planirana slepa provera autora | 30 programa |
| Izvršeno | **nije izvršeno** (`human_audit_status: not_performed`) |
| Razlog | vremensko ograničenje pred predaju rada |
| Popunjenih obrazaca | 0 od 30 |
| Slaganje na nivou pojedinačnog defekta | nije mereno |
| Stopa ispravki | nije merena |
| Slaganje o statusu „bez defekata” | nije mereno |
| Zamena drugim postupkom | nema; nijedan model nije korišćen kao zamena |

*Tabela 7.4 se ne popunjava brojevima ni u finalnoj verziji rada. Ona postoji da
bi izostanak provere bio eksplicitan, a ne prećutan.*

**Tabela 7.5.** Ishodi faza anotacije nad 200 programa (agregatno).

| Ishod faze | Broj |
|---|---:|
| Predloženih defekata (predlagač) | `[REZULTAT]` |
| Potvrđenih (kritičar) | `[REZULTAT]` |
| Izmenjenih (kritičar) | `[REZULTAT]` |
| Odbačenih (kritičar) | `[REZULTAT]` |
| Dopuna kritičara | `[REZULTAT]` |
| Slučajeva prosleđenih arbitraži | `[REZULTAT]` |
| Prihvaćenih / odbačenih (arbitar) | `[REZULTAT]` |

> **Tumačenje.** Pošto tabela 7.4 nema brojeve, **ne postoji nijedan
> kvantitativni dokaz o pouzdanosti reference u odnosu na ljudsku procenu**.
> Jedina raspoloživa evidencija je tabela 7.5: slaganje i neslaganje tri
> odvojena modela u fazama predloga, kritike i arbitraže. To je dokaz o
> unutrašnjoj doslednosti protokola, a ne o poklapanju sa ljudskim recenzentom.
> Zato se rezultati modela iz poglavlja 7.4–7.6 nikada ne smeju tumačiti kao
> „tačnost”, nego isključivo kao slaganje sa ovom referencom pod ovim
> protokolom (poglavlja 4.11 i 8.2).

## 7.4 IP1: poređenje modela

**Tabela 7.6.** IP1 — detekcija primarnih defekata pod sirovim ulazom i upitom
bez primera (uzorci opsega `core`).

| Model | Mikro P | Mikro O | Mikro F1 | Makro P | Makro O | Makro F1 | Uzoraka |
|---|---:|---:|---:|---:|---:|---:|---:|
| `qwen2.5-coder:7b` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| `codellama:7b-instruct` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| `llama3.1:8b` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |

*Izračunavanje: iz `primary-analysis.json`, pogled `RQ1`; mikro iz suma `tp`, `fp`, `fn` po
varijanti; makro kao aritmetička sredina kolona `precision`, `recall`, `f1`.*

**Tabela 7.7.** IP1 — uparena poređenja F1-mere po uzorku.

| Poređenje | Srednja razlika | 95 % IP (donja) | 95 % IP (gornja) | Wilcoxon *p* | Holm *p* | Veličina efekta | *n* nenultih parova |
|---|---:|---:|---:|---:|---:|---:|---:|
| qwen − codellama | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| qwen − llama3.1 | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| codellama − llama3.1 | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |

*Izračunavanje: `paired_bootstrap_mean_difference`, `paired_wilcoxon` i
`holm_adjust` iz `src/reviewer/evaluation/statistics.py`; Holmova korekcija se
primenjuje na svih devet potvrdnih testova zajedno (poglavlje 5.10), a ne po
tabeli.*

`[SLIKA: raspodela F1-mere po uzorku za tri modela (boxplot) — slika 7.2.]`

> **Tumačenje.** Prvo se proverava da li se mikro i makro poredak modela
> poklapaju. Ako se ne poklapaju, razlog je raspodela broja defekata po programu i
> to se mora navesti eksplicitno. Zatim se čita interval poverenja: ako sadrži
> nulu, zaključak je izostanak dokaza o razlici, a ne dokaz o jednakosti
> (poglavlje 5.10). Tek na kraju se komentariše hipoteza H1 — i to sa naznakom
> da li je razlika između specijalizovanih i opšteg modela ili između porodica.

## 7.5 IP2: bez primera naspram sa nekoliko primera

**Tabela 7.8.** IP2 — uticaj primera u upitu, po modelu.

| Model | Strategija | Mikro P | Mikro O | Mikro F1 | Makro F1 |
|---|---|---:|---:|---:|---:|
| `qwen2.5-coder:7b` | bez primera | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| `qwen2.5-coder:7b` | sa primerima | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| `codellama:7b-instruct` | bez primera | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| `codellama:7b-instruct` | sa primerima | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| `llama3.1:8b` | bez primera | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| `llama3.1:8b` | sa primerima | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |

**Tabela 7.9.** IP2 — uparena poređenja (isti format kolona kao tabela 7.7), po
modelu: `few_shot − zero_shot`.

| Model | Srednja razlika | 95 % IP | Wilcoxon *p* | Holm *p* | Veličina efekta |
|---|---:|---|---:|---:|---:|
| `qwen2.5-coder:7b` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| `codellama:7b-instruct` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| `llama3.1:8b` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |

`[SLIKA: uparene razlike F1-mere po uzorku, bez primera → sa primerima — slika 7.3.]`

> **Tumačenje.** Uz F1-meru obavezno se izveštava i promena udela izlaza koji
> prolazi šemu (tabela 7.13). Moguć je ishod u kome primeri poboljšavaju
> poštovanje formata a ne menjaju detekciju; to je koristan praktičan nalaz i
> mora se razlikovati od poboljšanja detekcije. Takođe se proverava smer promene
> preciznosti i odziva odvojeno: primeri mogu suziti raspon prijava, što podiže
> preciznost a snižava odziv.

## 7.6 IP3: sirov ulaz naspram statičke analize

**Tabela 7.10.** IP3 — uticaj obogaćivanja ulaza statičkom analizom, po modelu.
Tabela objedinjuje agregatne vrednosti (kao tabela 7.8) i uparena poređenja (kao
tabela 7.9); poređenje je `static_analysis − raw`.

| Model | Mikro F1 (sirov) | Mikro F1 (statička) | Srednja razlika | 95 % IP | Wilcoxon *p* | Holm *p* | Veličina efekta |
|---|---:|---:|---:|---|---:|---:|---:|
| `qwen2.5-coder:7b` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| `codellama:7b-instruct` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| `llama3.1:8b` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |

`[SLIKA: preciznost naspram odziva, sirov ulaz i statička analiza, po modelu — slika 7.4.]`

> **Tumačenje.** Ovde je razdvajanje preciznosti i odziva važnije nego kod IP1.
> Očekivani obrazac je porast odziva uz pad preciznosti; ako se to dogodi,
> zaključak nije „statička analiza pomaže” ili „ne pomaže”, nego opis razmene
> između te dve veličine, uz naznaku šta je poželjnije za nastavnu upotrebu.
> Dodatno se proverava da li porast odziva dolazi iz kategorija koje `pylint`
> uopšte može da vidi; ako da, nalaz je ograničen na te kategorije.

## 7.7 Ablacija A1: redukcija konteksta

**Tabela 7.11.** Ablacija — pun naspram redukovanog konteksta, sidrišni model
`qwen2.5-coder:7b`, uzorci opsega `context_stress`.

| Varijanta | Mikro F1 | Makro F1 | Srednji broj ulaznih tokena | Srednja latencija (s) | Uzoraka |
|---|---:|---:|---:|---:|---:|
| pun kontekst | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| redukovan kontekst | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| razlika | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` | — |

*Izračunavanje: iz `ablation_context_reduction.csv`; ulazni tokeni iz kolone
`prompt_tokens`.*

> **Napomena uz tabelu.** Ovo je **istraživački**, a ne potvrdni nalaz. Test nije
> uključen u Holmovu porodicu iz poglavlja 5.10 i njegova *p*-vrednost se ne
> koristi za odbacivanje hipoteze. Broj uzoraka u opsegu `context_stress` je mali,
> pa se rezultat tumači opisno.

`[SLIKA: broj ulaznih tokena naspram F1-mere po uzorku, pun i redukovan kontekst — slika 7.5.]`

## 7.8 Sekundarne metrike

**Tabela 7.12.** Sekundarne mere kvaliteta, po varijanti.

| Varijanta | Slaganje težine | Tačnost lokalizacije | Stopa lažnih prijava na `verified_clean` | Nerazrešenih dvosmislenih parova |
|---|---:|---:|---:|---:|
| `[REZULTAT: jedan red po varijanti iz sva tri eksperimenta]` | | | | |

*Izračunavanje: kolone `severity_accuracy`, `localization_accuracy` i
`ambiguous_candidate_pairs`. Stopa lažnih prijava na ispravnim programima računa
se kao udeo redova sa `verified_clean_control = true` i `n_pred > 0` u ukupnom
broju redova sa `verified_clean_control = true`.*

> **Tumačenje.** Poslednja kolona mora biti nula u svakom redu. Ako nije, tabele
> 7.6–7.11 nisu konačne i to se navodi na početku poglavlja. Tačnost lokalizacije
> pokazuje da li model „pogađa u pravu funkciju ali ne u pravu liniju”, što je za
> praktičnu upotrebu bitna razlika u odnosu na promašaj.

## 7.9 Operativne metrike i ponovljivost

**Tabela 7.13.** Operativno ponašanje, po modelu i varijanti.

| Varijanta | Ispravan JSON | Prolaz kroz šemu | Medijana latencije (s) | Srednji broj ulaznih tokena | Srednji broj izlaznih tokena | Izlaznih tokena/s | Otkaza |
|---|---:|---:|---:|---:|---:|---:|---:|
| `[REZULTAT: jedan red po varijanti]` | | | | | | | |

*Izračunavanje: kolone `json_valid`, `schema_valid`, `latency_s`,
`prompt_tokens`, `completion_tokens`, `completion_tokens_per_second`, `error`.*

**Tabela 7.14.** Ponovljivost na unapred određenom operativnom podskupu.

| Model | Ponavljanja | Srednja parna Žakarova sličnost | Raspon broja prijavljenih defekata |
|---|---:|---:|---|
| `qwen2.5-coder:7b` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| `codellama:7b-instruct` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |
| `llama3.1:8b` | `[REZULTAT]` | `[REZULTAT]` | `[REZULTAT]` |

`[SLIKA: raspodela latencije po modelu — slika 7.6.]`

> **Tumačenje.** Ove mere određuju da li je alat upotrebljiv, nezavisno od
> kvaliteta detekcije. Model sa najboljom F1-merom i medijanom latencije koja
> prelazi prihvatljiv prag nije upotrebljiv kao interaktivni alat, i to se mora
> navesti u poglavlju 9. Žakarova sličnost manja od 1 pri temperaturi 0 znači da
> determinizam nije postignut na nivou izvršne sredine; ta činjenica se izveštava
> kao ograničenje, a ne prećutkuje.

## 7.10 Sažetak nalaza

`[REZULTAT: sažetak od 5–8 rečenica, po jedan nalaz za IP1, IP2, IP3 i ablaciju,
plus operativni nalaz. Piše se tek nakon popunjavanja svih tabela. Svaka tvrdnja
mora da upućuje na konkretnu tabelu i da navede da li je razlika statistički
značajna posle korekcije.]`

**Zabranjene formulacije u ovom odeljku:**

- „model razume kod” — ne meri se razumevanje nego slaganje sa referencom;
- „model je tačan u X %” bez navođenja da je referenca mašinski potpomognuta;
- „nema razlike” umesto „nema dovoljno dokaza za razliku”;
- bilo koja tvrdnja o modelima ili postavkama koje nisu merene.
