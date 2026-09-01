# 7. Rezultati

## 7.0 Status akvizicije i pravilo tumačenja

Konačna akvizicija je izvršena 31. avgusta 2026. pod identifikatorom
`final-20260831-r2`. Prethodni pokušaj `final-20260831`, izvršen na neispravnoj
grafičkoj kartici, ostao je nepromenjen i nijedan njegov zapis nije uključen u
ovu analizu. Kanonski paket sadrži 1.544 datoteke navedene u `SHA256SUMS`; SHA-256
same datoteke sa sažecima je
`e58e583be80ef355e45848144e510868a68d83de216da3e48361bc9c7928e114`.
Zamrznuti izvor ima commit
`160446cd2f0858bddf4993d9d4e87f2b95b0fd2a`, a njegov bundle SHA-256
`ac4186089ce1450e2c8785716125ced02274b452fce6c434407e48ad2d905a7e`.

Sve tri faze imaju zapis za svaki planirani zadatak. Status paketa je ipak
`failed`, jer je zamrznuta politika namerno proglašavala skup nekonačnim čim
postoji makar jedan izlaz modela koji ne prolazi ugovor ili makar jedan
nerazrešen kandidat za uparivanje. Ovaj status zato ne označava infrastrukturni
kvar ni nepotpunu akviziciju. Ukupan ishod je:

| Faza | Planirano | Validno završeno | Planski isključeno | Otkazi modela | Validna zagrevanja | Neuspela zagrevanja |
|---|---:|---:|---:|---:|---:|---:|
| primarna matrica | 1.206 | 978 | 116 | 103 merena | 7 | 2 |
| podskup stabilnosti | 183 | 147 | 27 | 6 merenih | 3 | 0 |
| ablacija konteksta | 136 | 18 | 112 | 4 merena | 2 | 0 |

Nijedan neuspešan zadatak nije ponovljen niti pretvoren u prazan uspešan izlaz.
U primarnoj matrici 97 merenih otkaza su `JSONDecodeError`, jedan je
`PredictionSchemaError`, a pet `SourceCoordinateError`. U stabilnosti i ablaciji
svih deset merenih otkaza su `JSONDecodeError`.

Zamrznuti plan je zahtevao nula otkaza za formalno konačnu analizu. Pošto taj
uslov nije ostvaren, analiza rezultata je eksplicitno označena kao
**postakviziciono odstupanje od prvobitnog plana**, bez izmene akvizicije ili
evaluatora. Izveštavaju se dva komplementarna pogleda:

1. **uslovni kvalitet validnih izlaza**, koji meri slaganje sa referencom samo kada
   je model proizveo validan strukturiran izlaz; ovaj pogled može biti pristrasan
   jer otkazi nisu nužno slučajni;
2. **kvalitet od kraja do kraja**, u kome svaki otkaz na unapred podobnom zahtevu
   dobija F1 vrednost 0. Za svako poređenje dodatno su date identifikacione granice
   dobijene rasponom 0–1 za nepoznat kvalitet neuspelog izlaza.

Za oba pogleda zadržano je istih devet unapred definisanih kontrasta. Holmov
postupak je primenjen odvojeno na svaku porodicu od devet testova, pa se rezultati
ne biraju naknadno prema povoljnijoj *p*-vrednosti. Zbog odstupanja od prvobitnog
uslova potpunosti, zaključci se čitaju kao pažljivo označena analiza raspoloživih
podataka, a ne kao neizmenjena potvrdna analiza.

Deterministički evaluator izdvojio je 671 kandidatski par: 590 u primarnoj
matrici, 71 u stabilnosti i 10 u ablaciji. Parovi su pregledani bez oznake modela
i varijante, samo na osnovu opisa predviđanja i referentnog defekta; izvorni kod
nije bio u paketu za odluku. GitHub Copilot CLI (GPT-5.6 Sol) zabeležio je 40
pozitivnih i 631 negativnu semantičku odluku, uz proveru jedan-prema-jedan. Ovo
je **AI-potpomognuta arbitraža uparivanja, a ne ljudska provera reference**.
Posle primene odluka svih 1.143 validno završenih merenih zapisa ima konačno
uparivanje. Zamrznuta referenca korišćena za scoring ne sadrži predstavljenu
ljudsku proveru i nosi status `human_audit_status: not_performed`.

## 7.1 Merna platforma

**Tabela 7.1.** Hardver, softver i zamrznuti artefakti merne platforme.

| Stavka | Vrednost |
|---|---|
| Izvršno okruženje | RunPod Secure Cloud, `EU-RO-1` |
| Grafički procesor | NVIDIA GeForce RTX 4090, 24.564 MiB (23,99 GiB) |
| Drajver / CUDA | `580.159.04` / `13.0` |
| Procesor / logička jezgra | `x86_64` / 32 |
| Radna memorija | 187,82 GiB |
| Operativni sistem | Linux 6.8.0-124, x86_64, glibc 2.39 |
| Kontejnerska slika | `runpod/pytorch:1.0.3-cu1281-torch291-ubuntu2404` |
| Ollama / Python | `0.33.2` / `3.12.3` |
| `pylint` / `pydantic` / `scipy` | `4.0.5` / `2.8.2` / `1.13.1` |
| `qwen2.5-coder:7b` | `dae161...f4364`, `Q4_K_M` |
| `codellama:7b-instruct` | `8fdf8...225f`, `Q4_0` |
| `llama3.1:8b` | `46e0c...666e`, `Q4_K_M` |
| Verzija upita / evaluatora | `evaluation-review-v1.0.0` / `deterministic-matcher-v1.0.0` |
| Temperatura / seme | `0.0` / `42` |
| Vreme akvizicije (UTC) | 31. avgust 2026, 07:45:21–09:47:33 |

Puni sažeci modela i sve tranzitivne verzije paketa sačuvani su u privatnom
runtime manifestu. Sve merene inferencije imaju zabeležen `runtime_processor =
gpu`; nije pronađeno delimično prebacivanje na procesor.

## 7.2 Opis referentnog skupa

**Tabela 7.2.** Struktura referentnog skupa od 200 programa.

| Svojstvo | Kategorija | Broj programa | Udeo |
|---|---|---:|---:|
| Opseg ocenjivanja | `core` | 133 | 66,5 % |
| | `context_stress` | 67 | 33,5 % |
| Dužina | kratak (do 100 LOC) | 19 | 9,5 % |
| | srednji (101–400 LOC) | 114 | 57,0 % |
| | dugačak (više od 400 LOC) | 67 | 33,5 % |
| Strukturna složenost | niska | 1 | 0,5 % |
| | umerena | 24 | 12,0 % |
| | visoka | 175 | 87,5 % |
| Generacija | 2019/20 | 44 | 22,0 % |
| | 2020/21 | 44 | 22,0 % |
| | 2021/22 | 44 | 22,0 % |
| | 2023 | 34 | 17,0 % |
| | 2024 | 34 | 17,0 % |
| Dostupnost specifikacije | `unavailable` | 200 | 100,0 % |

**Tabela 7.3.** Popis defekata u zamrznutoj referenci.

| Veličina | Vrednost |
|---|---:|
| Prihvaćenih primarnih defekata | 889 |
| Programa sa statusom `verified_clean` | 7 |
| Programa sa bar jednim prihvaćenim defektom | 193 |
| `correctness` / `runtime` / `performance` / `security` | 514 / 366 / 8 / 1 |
| `low` / `medium` / `high` / `critical` | 55 / 474 / 359 / 1 |
| Defekata nezavisnih od specifikacije | 889 |
| Sekundarnih nalaza održivosti | 341 |

Kategorije `performance` i naročito `security` imaju premalo primera za
samostalno statističko tumačenje. Samo sedam programa je označeno kao
`verified_clean`, pa je i stopa lažnih prijava na tom podskupu vrlo neprecizna.

![Slika 7.1. Raspodela broja prihvaćenih primarnih defekata po programu.](generated/final-20260831-r2/figures/figure-7-1-reference-issue-histogram.png)

## 7.3 Kvalitet referentnih anotacija

**Tabela 7.4.** Status nezavisne ljudske provere reference.

| Mera | Vrednost |
|---|---|
| `human_audit` u zamrznutoj referenci | `null` u 200 od 200 zapisa |
| Ljudski događaji u istoriji defekata | 0 |
| Status predstavljen u scoring artefaktu | `human_audit_status: not_performed` |
| Slaganje na nivou pojedinačnog defekta | nije mereno |
| Stopa ispravki | nije merena |
| Slaganje o statusu „bez defekata” | nije mereno |
| Spoljni rad bez sledljivog zapisa u referenci | ne utiče na scoring i ne računa se kao validacija ove verzije |

**Tabela 7.5.** Ishodi faza anotacije nad 200 programa.

| Ishod | Broj |
|---|---:|
| Predlozi predlagača | 703 |
| Potvrde kritičara | 624 |
| Osporeni predlozi | 79 |
| Dopune kritičara | 207 |
| Prihvatanja arbitra | 265 |
| Odbijanja arbitra | 21 |
| Konačno prihvaćeni / odbačeni kandidati | 889 / 21 |

Tabela 7.5 pokazuje unutrašnju doslednost procesa sa tri modela, ali nije dokaz
slaganja sa čovekom. Nijedna vrednost iz ostatka poglavlja zato se ne tumači kao
apsolutna tačnost.

## 7.4 IP1: poređenje modela

**Tabela 7.6.** IP1 — kvalitet na 93 programa sa validnim baseline izlazom sva
tri modela; poslednja kolona prikazuje F1 od kraja do kraja na 120 unapred
podobnih zajedničkih programa, uz vrednost 0 za otkaz.

| Model | Mikro P | Mikro O | Mikro F1 | 95 % IP za mikro F1 | Makro F1 | F1 od kraja do kraja |
|---|---:|---:|---:|---|---:|---:|
| Qwen2.5-Coder 7B | 0,138 | 0,104 | 0,119 | [0,081; 0,158] | 0,120 | 0,103 |
| CodeLlama 7B Instruct | 0,105 | 0,012 | 0,022 | [0,005; 0,045] | 0,060 | 0,057 |
| Llama 3.1 8B | 0,083 | 0,110 | 0,095 | [0,066; 0,125] | 0,099 | 0,085 |

Qwen ima najveći mikro i makro F1 na zajedničkom validnom skupu. CodeLlama ima
izrazito nizak odziv, dok Llama prijavljuje više referentnih defekata, ali uz
nižu preciznost od Qwena.

**Tabela 7.7.** IP1 — uparena poređenja F1 od kraja do kraja (`otkaz = 0`).
Identifikacione granice obuhvataju sve vrednosti 0–1 koje su neuspešni izlazi
mogli imati.

| Poređenje | *n* | Srednja razlika | 95 % IP | Sirovo *p* | Holm *p* | Rang-biserijalno *r* | Identifikacione granice |
|---|---:|---:|---|---:|---:|---:|---|
| Qwen − CodeLlama | 120 | 0,046 | [-0,006; 0,098] | 0,0081 | 0,0732 | 0,486 | [0,021; 0,080] |
| Qwen − Llama | 120 | 0,018 | [-0,021; 0,059] | 0,5691 | 1,0000 | 0,091 | [-0,157; 0,051] |
| CodeLlama − Llama | 120 | -0,028 | [-0,072; 0,020] | 0,0098 | 0,0784 | -0,468 | [-0,203; -0,003] |

Nijedno IP1 poređenje ne prelazi prag `α = 0,05` posle Holmove korekcije.
Uslovni pogled nad 93 validna trostruka izlaza vodi istom zaključku
(`p_Holm = 0,1025`, `1,0000` i `0,0602`). Identifikacione granice mere samo
neizvesnost zbog otkaza, dok butstrep interval uključuje uzoračku varijabilnost;
zato granica koja ne sadrži nulu nije sama po sebi dokaz statističke značajnosti.

![Slika 7.2. Mikro F1 i 95 % butstrep intervali na zajedničkom validnom skupu za IP1.](generated/final-20260831-r2/figures/figure-7-2-rq1-quality.png)

## 7.5 IP2: bez primera naspram sa nekoliko primera

**Tabela 7.8.** IP2 — kvalitet na zajedničkom validnom skupu svakog modela.
Poslednja kolona je F1 od kraja do kraja na celom podobnom uparenom skupu.

| Model | Strategija | *n* validnih parova | Mikro P | Mikro O | Mikro F1 | Makro F1 | F1 od kraja do kraja |
|---|---|---:|---:|---:|---:|---:|---:|
| Qwen | bez primera | 111 | 0,135 | 0,098 | 0,113 | 0,109 | 0,105 |
| Qwen | sa primerima | 111 | 0,151 | 0,080 | 0,105 | 0,108 | 0,105 |
| CodeLlama | bez primera | 85 | 0,095 | 0,014 | 0,024 | 0,050 | 0,052 |
| CodeLlama | sa primerima | 85 | 0,163 | 0,071 | 0,099 | 0,091 | 0,080 |
| Llama | bez primera | 93 | 0,095 | 0,120 | 0,106 | 0,109 | 0,084 |
| Llama | sa primerima | 93 | 0,148 | 0,111 | 0,127 | 0,120 | 0,102 |

**Tabela 7.9.** IP2 — uparena razlika `few-shot − baseline`, sa otkazom
vrednovanim kao 0.

| Model | *n* | Srednja razlika | 95 % IP | Sirovo *p* | Holm *p* | Rang-biserijalno *r* |
|---|---:|---:|---|---:|---:|---:|
| Qwen | 118 | 0,000 | [-0,041; 0,042] | 0,9388 | 1,0000 | -0,014 |
| CodeLlama | 101 | 0,028 | [-0,026; 0,080] | 0,0869 | 0,6084 | 0,391 |
| Llama | 124 | 0,018 | [-0,021; 0,057] | 0,3686 | 1,0000 | 0,142 |

Za CodeLlamu je uslovna razlika na validnim izlazima pozitivna 0,041 i sirova
*p*-vrednost 0,0428, ali posle korekcije iznosi 0,2993, a interval
[-0,020; 0,099] obuhvata nulu. Ni za jedan model zato nema dovoljno dokaza da
nekoliko primera menja F1. Primeri su povećali preciznost sva tri modela, ali su
kod Qwena i Llame smanjili odziv; taj obrazac nije dovoljan za opštu tvrdnju o
poboljšanju.

![Slika 7.3. Uparene razlike F1 za IP2 u uslovnom i failure-penalized pogledu.](generated/final-20260831-r2/figures/figure-7-3-paired-differences.png)

## 7.6 IP3: sirov ulaz naspram statičke analize

**Tabela 7.10.** IP3 — uticaj obogaćivanja ulaza statičkom analizom. Mikro
vrednosti su na zajedničkom validnom skupu; razlika i test su od kraja do kraja.

| Model | *n* validnih | Mikro F1 sirov | Mikro F1 statički | *n* podobnih | Srednja razlika | 95 % IP | Holm *p* | Rang-biserijalno *r* |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| Qwen | 109 | 0,109 | 0,083 | 121 | -0,032 | [-0,068; 0,003] | 0,6399 | -0,282 |
| CodeLlama | 96 | 0,021 | 0,032 | 109 | -0,005 | [-0,025; 0,012] | 1,0000 | -0,164 |
| Llama | 91 | 0,101 | 0,101 | 128 | -0,006 | [-0,036; 0,024] | 1,0000 | -0,056 |

Statička analiza nije dala statistički potkrepljeno poboljšanje ni kod jednog
modela. Kod Qwena je tačkasta procena čak negativna; kod CodeLlame je uslovni
mikro F1 porastao sa 0,021 na 0,032, ali je promena mala i neizvesna. Nalaz važi
za `pylint 4.0.5` i način serijalizacije upozorenja korišćen u ovom radu.

![Slika 7.4. Mikro preciznost i odziv sirovog i statički obogaćenog ulaza na uparenim validnim skupovima.](generated/final-20260831-r2/figures/figure-7-4-static-precision-recall.png)

## 7.7 Ablacija A1: redukcija konteksta

Token census je pokazao da puni kontekst staje u budžet kod 11 od 67 dugih
programa, a redukovani kod 40 od 67. Operativni dobitak podobnosti je zato 29
programa, ali poređenje kvaliteta ostaje upareno na 11 programa koji staju u oba
uslova.

**Tabela 7.11.** Ablacija redukcije konteksta za Qwen2.5-Coder 7B.

| Uslov | Validnih zajedničkih | Mikro F1 | Makro F1 | F1 od kraja do kraja | Srednji ulazni tokeni | p50 latencija | Otkazi |
|---|---:|---:|---:|---:|---:|---:|---:|
| pun kontekst | 8 | 0,079 | 0,126 | 0,092 | 6.178 | 5,13 s | 2/11 |
| redukovan kontekst | 8 | 0,145 | 0,108 | 0,079 | 3.993 | 2,94 s | 2/11 |

Failure-penalized srednja razlika `redukovan − pun` iznosi -0,013, sa 95 %
intervalom [-0,136; 0,104], `p = 0,7150` i rang-biserijalnim efektom -0,200.
Identifikacione granice [-0,195; 0,169] su široke. Redukcija je smanjila srednji
broj ulaznih tokena za 35,4 % i medijanu latencije za 42,8 %, ali nema dovoljno
dokaza da menja kvalitet detekcije. Ablacija je istraživačka i njena
*p*-vrednost nije deo Holmove porodice.

![Slika 7.5. Kvalitet validnih izlaza i veličina ulaza u ablaciji redukcije konteksta.](generated/final-20260831-r2/figures/figure-7-5-context-ablation.png)

## 7.8 Sekundarne metrike

**Tabela 7.12.** Sekundarne mere nad validnim izlazima primarne matrice.

| Varijanta | Slaganje težine | Tačna lokalizacija | Lažna prijava na `verified_clean` |
|---|---:|---:|---:|
| Qwen baseline | 0,500 | 0,024 | 1,000 |
| Qwen few-shot | 0,514 | 0,000 | 1,000 |
| Qwen static | 0,541 | 0,027 | 1,000 |
| CodeLlama baseline | 0,400 | 0,000 | 0,167 |
| CodeLlama few-shot | 0,364 | 0,000 | 1,000 |
| CodeLlama static | 0,429 | 0,000 | 0,200 |
| Llama baseline | 0,378 | 0,000 | 1,000 |
| Llama few-shot | 0,543 | 0,022 | 1,000 |
| Llama static | 0,378 | 0,022 | 1,000 |

Tačna lokalizacija je u svim uslovima između 0 i 2,7 %, čak i među semantički
uparеним tačno pozitivnim nalazima. To pokazuje da model često identifikuje širi
region ili funkciju, ali ne isti opseg linija kao referenca. Stopa lažnih prijava
se tumači samo opisno zbog svega sedam `verified_clean` programa.

## 7.9 Operativne metrike i ponovljivost

**Tabela 7.13.** Operativno ponašanje u primarnoj matrici. Stopa uspeha zahteva
i ispravan format i važeće koordinate.

| Varijanta | Uspeh | JSON | Šema | p50 / p90 latencija | Ulazni / izlazni tokeni | Tokena/s | Otkazi |
|---|---:|---:|---:|---|---|---:|---:|
| Qwen baseline | 96,9 % | 96,9 % | 96,9 % | 2,73 / 7,50 s | 3.297 / 444 | 127,8 | 4 |
| Qwen few-shot | 97,5 % | 98,3 % | 98,3 % | 2,94 / 6,06 s | 4.211 / 385 | 126,1 | 3 |
| Qwen static | 92,6 % | 92,6 % | 92,6 % | 3,94 / 12,06 s | 3.638 / 620 | 126,6 | 9 |
| CodeLlama baseline | 97,5 % | 97,5 % | 97,5 % | 1,64 / 3,72 s | 3.493 / 214 | 116,4 | 3 |
| CodeLlama few-shot | 86,1 % | 89,1 % | 89,1 % | 4,60 / 14,17 s | 4.339 / 532 | 108,9 | 14 |
| CodeLlama static | 90,8 % | 91,7 % | 91,7 % | 3,24 / 12,56 s | 3.720 / 411 | 115,0 | 10 |
| Llama baseline | 81,2 % | 81,2 % | 81,2 % | 7,39 / 13,42 s | 3.126 / 880 | 119,3 | 25 |
| Llama few-shot | 90,3 % | 91,1 % | 90,3 % | 5,00 / 12,92 s | 3.977 / 642 | 118,4 | 12 |
| Llama static | 82,0 % | 82,0 % | 82,0 % | 7,22 / 13,34 s | 3.463 / 896 | 118,3 | 23 |

Razlika između JSON/šema validnosti i ukupnog uspeha potiče od pet izlaza sa
koordinatama van izvornog programa. Llama baseline ima najveći udeo otkaza
(18,8 %) i najvišu medijanu latencije, dok CodeLlama baseline ima najnižu
medijanu latencije. Ovi ishodi su deo sposobnosti sistema od kraja do kraja, a ne
tehnička fusnota.

![Slika 7.6. Medijana i 90. percentil latencije u primarnoj matrici.](generated/final-20260831-r2/figures/figure-7-6-primary-latency.png)

**Tabela 7.14.** Ponovljivost na unapred određenom podskupu od 17 podobnih
programa po modelu, sa po tri ponavljanja.

| Model | Validna / planirana ponavljanja | Srednja parna Žakarova sličnost | Srednja SD broja nalaza | Raspon broja nalaza |
|---|---:|---:|---:|---|
| Qwen | 51 / 51 | 0,919 | 0,111 | 1–11 |
| CodeLlama | 51 / 51 | 1,000 | 0,000 | 0–1 |
| Llama | 45 / 51 | 0,847 | 0,088 | 1–8 |

Žakarova sličnost je uslovljena validnim izlazima. Vrednost 1,000 za CodeLlamu
ne znači visok kvalitet: na ovom podskupu njen mikro F1 je 0,000, pa savršena
ponovljivost uglavnom znači dosledno odsustvo tačnih nalaza. Llama ima šest
nevalidnih ponavljanja, koja se ne pretvaraju u prazne skupove pri računanju
Žakarove mere.

![Slika 7.7. Ponovljivost validnih izlaza i udeo operativnih otkaza.](generated/final-20260831-r2/figures/figure-7-7-stability.png)

## 7.10 Sažetak nalaza

Qwen2.5-Coder ima najveći tačkasti mikro F1 na zajedničkom validnom baseline
skupu (0,119), ali nijedno poređenje modela nije značajno posle Holmove korekcije
(tabele 7.6 i 7.7). Few-shot primeri nisu dali potkrepljenu promenu F1 ni za jedan
model; najveća tačkasta dobit je kod CodeLlame, ali njen korigovani
`p = 0,6084` u analizi od kraja do kraja (tabele 7.8 i 7.9). Dodavanje
`pylint` konteksta takođe nije poboljšalo nijedan model na statistički
potkrepljen način (tabela 7.10). Redukcija konteksta je povećala broj podobnih
dugih programa sa 11 na 40 i smanjila tokene i latenciju, bez dokaza o promeni
kvaliteta (tabela 7.11). Operativna pouzdanost je snažno zavisila od modela i
uslova: stopa uspeha u primarnoj matrici kreće se od 81,2 % do 97,5 %
(tabela 7.13). Najvažnije ograničenje ostaje referentni skup bez nezavisne
ljudske provere; sva merenja predstavljaju slaganje sa tom mašinski
potpomognutom referencom, ne apsolutnu tačnost.
