# 5. Metodologija i eksperimentalni protokol

Ovo poglavlje definiše šta se meri, čime se meri i kako se iz izmerenog izvodi
zaključak. Potvrdni deo protokola — istraživačka pitanja, hipoteze,
eksperimentalni dizajn, modeli, priprema ulaza, upiti, algoritam uparivanja,
metrike i statistički plan — **zamrznut je pre** izvršavanja eksperimenata nad
referentnim skupom; naknadne izmene bilo kog od tih elemenata zahtevale bi
ponavljanje merenja.

Jedan element još nije zamrznut: sastav operativnog podskupa i broj ponavljanja
za merenje ponovljivosti (poglavlje 5.9). Sve četiri zamrznute konfiguracije
trenutno koriste `repetitions: 1`, pa se ponovljivost meri zasebnim, još
nedefinisanim pokretanjem. To se mora fiksirati pre prvog merenja.

## 5.1 Istraživačka pitanja

Rad postavlja tri istraživačka pitanja i jednu ablacionu studiju. Oznake
`IP1`–`IP3` koriste se u tekstu; u repozitorijumu i konfiguracionim datotekama
ista pitanja nose oznake `RQ1`–`RQ3`, radi doslednosti sa kodom.

**IP1 (RQ1) — Poređenje modela.** Kako se tri lokalno pokrenuta modela razlikuju
po sposobnosti da detektuju primarne defekte u studentskim Python programima, pod
fiksiranim uslovima (sirov ulaz, upit bez primera)?

**IP2 (RQ2) — Bez primera naspram sa nekoliko primera.** Da li dodavanje
demonstracija iz disjunktnog kalibracionog skupa u upit menja detekciju primarnih
defekata u odnosu na upit bez primera, za isti model?

**IP3 (RQ3) — Sirov ulaz naspram statičke analize.** Da li obogaćivanje ulaza
sažetkom apstraktnog sintaksnog stabla i upozorenjima statičkog analizatora menja
detekciju primarnih defekata u odnosu na sirov izvorni kod, za isti model?

**Ablacija A1 — Redukcija konteksta.** Kako se detekcija i potrošnja tokena
menjaju kada se ulaz redukuje uklanjanjem šablonskog koda uz očuvanje originalnih
koordinata linija, na programima iz opsega `context_stress`?

Ablacija je namerno **uža** od istraživačkog pitanja: izvršava se samo sidrišnim
modelom i samo nad podskupom uzoraka. Ona nije četvrta dimenzija punog
faktorijalnog plana i njeni rezultati se izveštavaju odvojeno, kao istraživački
nalaz, a ne kao potvrdni test (poglavlje 5.10).

## 5.2 Hipoteze

Hipoteze su formulisane sa očekivanim smerom, ali se **testiraju dvostrano**.
Ovaj izbor je namerni kompromis: očekivanje se iskazuje pošteno, a test ne
privileguje očekivani ishod. Odbacivanje nulte hipoteze u suprotnom smeru je
jednako validan nalaz i tako se i izveštava.

| Oznaka | Nulta hipoteza | Očekivanje autora | Vezano za |
|---|---|---|---|
| **H1** | Nema razlike u srednjoj F1-meri po uzorku između tri modela. | Modeli specijalizovani za kod nadmašuju opšti model. | IP1 |
| **H2** | Nema razlike u srednjoj F1-meri po uzorku između upita bez primera i upita sa nekoliko primera, za isti model. | Smer nije unapred određen: primeri mogu povećati doslednost forme, ali i suziti raspon prijavljenih defekata. | IP2 |
| **H3** | Nema razlike u srednjoj F1-meri po uzorku između sirovog ulaza i ulaza obogaćenog statičkom analizom, za isti model. | Odziv raste, preciznost može da opadne; neto efekat na F1 nije unapred određen. | IP3 |
| **H4** | Nema razlike u srednjoj F1-meri po uzorku između punog i redukovanog konteksta na uzorcima `context_stress`. | Redukcija smanjuje broj ulaznih tokena; očekuje se da detekcija ostane neizmenjena ili se popravi. | A1 |

Dodatno se izveštavaju, ali se **ne testiraju** kao deo potvrdne porodice testova
(poglavlje 5.10): udeo sintaksno ispravnog JSON izlaza, udeo izlaza koji prolazi
šemu, latencija, potrošnja tokena i ponovljivost. Ove veličine služe za opis
operativne upotrebljivosti, ne za dokazivanje hipoteze.

## 5.3 Eksperimentalni dizajn i zamrznuti faktori

Dizajn je namerno **nije** pun faktorijalni plan. Puna kombinacija tri modela ×
dve strategije upita × dve pripreme ulaza × dva režima konteksta dala bi 24
ćelije, što bi uz 200 programa bilo neizvodljivo na lokalnom hardveru i
metodološki neopravdano, jer bi porodica testova postala prevelika za smislenu
korekciju.

Umesto toga, svako pitanje menja **tačno jedan faktor**, dok su ostali zamrznuti:

| Pitanje | Šta se menja | Šta je zamrznuto | Broj ćelija u pogledu |
|---|---|---|---:|
| IP1 | model | sirov ulaz, upit bez primera | 3 |
| IP2 | strategija upita | sva tri modela, sirov ulaz | 6 |
| IP3 | priprema ulaza | sva tri modela, upit bez primera | 6 |
| A1 | redukcija konteksta | sidrišni model, upit bez primera, uzorci `context_stress` | 2 |

IP1–IP3 nisu tri fizički odvojena run-a. Jedna verzionisana konfiguracija
`experiments/configs/primary_matrix.yaml` izvršava samo devet jedinstvenih
uslova: po modelu jedan zajednički `raw/zero_shot` baseline, jedan
`raw/few_shot` i jedan `static_analysis/zero_shot`. IP1 čita tri baseline-a;
IP2 i IP3 ponovo koriste iste baseline zapise i uparuju ih sa svojim tretmanom
na preseku eligible uzoraka. Time se šest identičnih baseline ćelija ne izvršava
ponovo. A1 ostaje u `ablation_context_reduction.yaml`.

Opseg ocenjivanja je zamrznut po pitanju: IP1–IP3 koriste isključivo uzorke
opsega `core`, a ablacija isključivo `context_stress`. Uzorci opsega `excluded`
se ne ocenjuju ni u jednom pitanju.

## 5.4 Modeli i tehnologije

### Ocenjivani modeli

| Oznaka u Ollama registru | Porodica | Uloga u dizajnu | Izvor |
|---|---|---|---|
| `qwen2.5-coder:7b` | Qwen2.5-Coder | model specijalizovan za kod; sidrišni model ablacije | [8]{hui2024} |
| `codellama:7b-instruct` | Code Llama | model specijalizovan za kod, druga porodica | [7]{roziere2023} |
| `llama3.1:8b` | Llama 3.1 | opšti model, kontrola „nije specijalizovan za kod” | [9]{grattafiori2024} |

Modeli su izabrani tako da pokriju dve nezavisne porodice specijalizovane za kod
i jednu opštu porodicu uporedive veličine, uz ograničenje da svi moraju da se
izvršavaju na jednoj potrošačkoj mašini.

Zamrznuti runtime je zabeležio pune SHA-256 sažetke:
`dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364`
(`Q4_K_M`) za Qwen,
`8fdf8f752f6e80de33e82f381aba784c025982752cd1ae9377add66449d2225f`
(`Q4_0`) za CodeLlamu i
`46e0c10c039e019119339687c3c1757cc81b9da49709a3b3924863ba87ca666e`
(`Q4_K_M`) za Llamu.

### Izvršna sredina i pomoćni alati

| Komponenta | Uloga | Verzija |
|---|---|---|
| Ollama [3]{ollama} | lokalno izvršavanje modela, HTTP interfejs | `0.33.2` |
| Python | jezik implementacije i predmet analize | `3.12.3` |
| `pylint` [4]{pylint} | statička analiza za IP3 | `4.0.5` |
| `pydantic` | validacija ugovora podataka | `2.8.2` |
| `scipy` | statistički testovi | `1.13.1` |

Verzija `pylint`-a se posebno beleži: skup pravila se menja između verzija, pa bi
promena verzije izmenila ulaz u IP3 i obesmislila poređenje.

Ollama se pokreće na adresi zadatoj promenljivom `OLLAMA_HOST`; to može biti ista
mašina ili udaljeni host. Izbor ne menja ugovore podataka ni evaluaciju, ali
menja latenciju i propusnost, pa se lokacija izvršavanja upisuje u tabelu 7.1 i
navodi uz svaku operativnu meru.

### Parametri generisanja

Temperatura je postavljena na `0.0`, a seme na `42`, za sva izvršavanja. Ovo ne
garantuje potpuni determinizam na nivou izvršne sredine, pa se stvarna
ponovljivost meri, a ne pretpostavlja (poglavlje 5.9).

## 5.5 Priprema ulaza

Definisane su tri pripreme ulaza. Sve tri zadržavaju **originalne brojeve
linija**, jer su lokacije defekata osnovna jedinica uparivanja.

**`raw` — sirov ulaz.** Izvorni kod se prosleđuje doslovno, sa svakom linijom
prefiksovanom njenim originalnim rednim brojem.

**`static_analysis` — obogaćen ulaz.** Sirovom ulazu se dodaju: sažetak
apstraktnog sintaksnog stabla sa funkcijama, njihovim parametrima, klasama i
linijama definicije; i lista upozorenja `pylint`-a. Konvencije su zamrznute:
poruke kategorija konvencije i refaktorisanja se isključuju, a lista upozorenja se
ograničava na prvih 30 stavki kako duga lista ne bi potisnula sam kod.
Nedostupan ili neuspešan `pylint` ne obara izvršavanje nego se beleži kao
eksplicitna napomena u ulazu, čime se izbegava tiha promena eksperimentalnog
uslova.

**`context_reduction` — redukovan ulaz.** Iz izvornog koda se zadržavaju samo
definicije funkcija i klasa, `import` naredbe i dodele konstanti na najvišem
nivou; ostatak se izostavlja. Ključno svojstvo je da se **numeracija linija ne
menja**: zadržane linije nose svoje originalne brojeve, pa su lokacije koje model
prijavi i dalje direktno uporedive sa referencom. Ako se kod ne može parsirati,
priprema se vraća na `raw`.

## 5.6 Strategije upita

Sistemski upit je isti za obe strategije i zamrznut je pod oznakom
`evaluation-review-v1.0.0`. On definiše taksonomiju, definicije težine, obavezan
oblik JSON izlaza i tri ograničenja koja proističu iz metodologije: da se ne
prijavljuju stil, imenovanje i dokumentacija; da je granični slučaj okidač a ne
kategorija; i da se ne smeju izvoditi zahtevi zadatka kojih nema u ulazu.

**Upit bez primera (`zero_shot`).** Korisnička poruka sadrži samo uputstvo i
pripremljeni kod, uz eksplicitnu napomenu da specifikacija zadatka nije data, pa
se smeju prijaviti samo defekti nezavisni od specifikacije.

**Upit sa nekoliko primera (`few_shot`).** Isti sistemski upit, uz demonstracije
parova ulaz–izlaz ispred zadatka [6]{brown2020}. Primeri smeju da potiču
**isključivo** iz disjunktnog kalibracionog skupa; ovo se ne sprovodi
dogovorom nego proverom sažetaka pri svakom sastavljanju upita (poglavlje 6.4.4).
Pošto je svih 15 celih kalibracionih programa označeno kao defektno, prompt ne
koristi cele programe: zamrzava tačno tri kompaktna isečka iz tri roditelja —
clean, correctness i runtime. Provera isečaka je **kalibraciona i
višemodelska** (zamrznuti prolaz predlagač–kritičar–arbitar) uz skriptovano
ponovno izvršavanje; nije reč o ljudskoj proveri. Clean oznaka važi samo za
izolovani opseg, ne za ceo roditeljski program.

Model ni u jednoj strategiji ne proizvodi verdikt niti ocenu programa; proizvodi
samo listu defekata i listu sekundarnih nalaza.

## 5.7 Deterministički algoritam uparivanja

Uparivanje je najosetljiviji deo merenja, jer određuje šta uopšte znači „model je
našao ovaj defekt”. Postupak je verzionisan kao `deterministic-matcher-v1.0.0`.

Koraci:

1. **Normalizacija kategorije.** Kategorija predviđanja i kategorija reference se
   svode na zajednički oblik; prihvaćeni sinonimi (npr. `runtime_reliability`) se
   preslikavaju na kanonsku kategoriju.
2. **Poređenje lokacije.** Porede se originalni opsezi linija (numeracija od 1).
3. **Izvođenje simbola.** Kada je izvorni kod dostupan, iz apstraktnog sintaksnog
   stabla se izvodi najuži obuhvatajući simbol funkcije ili klase. Ocenjivani
   model **ne** generiše simbol; simbol se izvodi iz koda, čime se izbegava
   nagrađivanje modela za pogađanje imena.
4. **Formiranje kandidata.** Par predviđanje–referenca postaje kandidat samo ako
   se kategorije poklapaju **i** ako se opsezi linija preklapaju ili se simboli
   poklapaju.
5. **Automatsko prihvatanje.** Automatski se prihvataju isključivo kandidati koji
   su jedan-na-jedan, imaju preklapanje linija i nemaju konflikt simbola.
6. **Izdvajanje dvosmislenih.** Kandidati koji se poklapaju samo po simbolu,
   kandidati sa konfliktnim simbolima i povezane komponente tipa više-na-više
   **ne postaju tačno pozitivni**; izdvajaju se kao dvosmisleni parovi.

Do razrešenja, predviđanja i referentni defekti iz dvosmislenih parova ostaju
neupareni, pa u međurezultatu privremeno ulaze u lažno pozitivne odnosno lažno
negativne. Vrednosti u redu sa nenultim brojem dvosmislenih parova zato **nisu
konačne** i ne smeju se izveštavati.

Dvosmisleni parovi razrešavaju se zabeleženom semantičkom arbitražom koja sme
samo da prihvati ili odbije već formirane parove i mora da očuva uparivanje
jedan-na-jedan. Stratifikovan podskup tih odluka autor nezavisno proverava.

Dva pravila su neizostavna i navode se izričito:

- **Konačna tabela rezultata zahteva nula nerazrešenih dvosmislenih parova.**
  Broj nerazrešenih parova je kolona u izlazu i deo izveštaja (tabela 7.12).
- **Nijedan neproziran model-sudija nije jedini mehanizam uparivanja.** Odluka je
  ili deterministička, ili ljudska i zabeležena.

## 5.8 Primarne metrike

Za uzorak `i` neka su `TP_i`, `FP_i` i `FN_i` konačni brojevi posle uparivanja i
arbitraže.

Mikro metrike (dominiraju programi sa više defekata):

```text
mikro preciznost = ΣTP / (ΣTP + ΣFP)
mikro odziv      = ΣTP / (ΣTP + ΣFN)
mikro F1         = harmonijska sredina mikro preciznosti i mikro odziva
```

Makro metrike su aritmetičke sredine vrednosti po uzorku, pa svaki program ima
jednaku težinu bez obzira na broj defekata.

Konvencija po uzorku:

| Situacija | Preciznost | Odziv | F1 |
|---|---|---|---|
| nema predviđanja i nema referentnih defekata | 1 | 1 | 1 |
| ima predviđanja, nema referentnih defekata | 0 | 0 | 0 |
| nema predviđanja, ima referentnih defekata | 0 | 0 | 0 |

**Mikro F1 je glavna mera detekcije.** Makro F1 se izveštava uporedo, jer
otkriva da li je dobar mikro rezultat posledica uspeha na malom broju programa sa
mnogo defekata.

Ako u zamrznutoj referenci postoje programi sa statusom `verified_clean`,
izveštava se i **stopa lažnih prijava na ispravnim programima**: udeo takvih
programa na kojima je model prijavio bar jedan primarni defekt. Ova mera je
posebno važna za praktičnu upotrebljivost alata: recenzent koji stalno prijavljuje
nepostojeće probleme gubi poverenje korisnika bez obzira na odziv.

## 5.9 Sekundarne i operativne metrike

### Sekundarne metrike kvaliteta

- **Slaganje težine**: udeo tačno pozitivnih parova sa identičnom težinom.
- **Tačnost lokalizacije**: udeo tačno pozitivnih parova sa identičnim opsegom
  linija.
- **Broj nerazrešenih dvosmislenih parova**, koji za konačnu tabelu mora biti 0.

Podtipovi defekata analiziraju se samo na strani reference; kompaktno predviđanje
ne sadrži podtip, pa bi njegovo izvođenje bilo pretpostavka, ne merenje.

Sekundarni nalazi održivosti se prebrojavaju, ali po konstrukciji zaobilaze
primarni evaluator i ne ulaze ni u jednu od gornjih mera.

### Operativne metrike

Za svako izvršavanje beleže se: sintaksna ispravnost JSON izlaza; prolaz kroz
šemu; latencija; broj ulaznih i izlaznih tokena; propusnost generisanja izražena
brojem izlaznih tokena u sekundi; i tip greške ako je došlo do otkaza.

Ollama po podrazumevanom ponašanju može tiho skratiti predug chat ulaz, pa svaki
poziv eksplicitno koristi top-level `truncate=false`. Pre prvog scored poziva
izvršava se model-specifičan token census nad tačno renderovanim zahtevima:
privremeni kontekst je 16.384 za primary i 32.768 za duže ablacije, izlaz je
ograničen na jedan token, a isti JSON schema envelope ostaje u zahtevu. Census
artefakt ne čuva kod, tekst prompta ni
izlaz modela, već samo identitet eksperimenta/zahteva/uzorka/uslova/modela,
hash-eve prompta, broj tokena i eligibility. Konačan ulazni budžet je
`8192 - 1536 = 6656` tokena. Zahtev iznad budžeta isključuje se pre inferencije;
u primarnoj matrici po uslovu, uz presek za svaki kontrast, a u stability i
ablacionom run-u upareno kroz sve varijante. Isključenje je planirana
dispozicija, ne neuspešan zadatak, i coverage se posebno izveštava.

Grubo isključenje po broju karaktera ne menja census ulaz u prazan placeholder.
Svaki izabrani zahtev najpre se potpuno preprocess-uje i renderuje istim prompt
builder-om; zatim ostaje označen kao isključen i ne šalje se u scored
akviziciji, dok census broji upravo taj puni prompt i verifikuje njegove
system/user hash-eve.

Kada su kompletan census i identiteti zahteva validirani, njegova tačna
token-podobnost postaje autoritativna: coarse-only isključen zahtev koji staje u
6.656 tokena postaje sendable bez promene ID-a/hash-eva/veličina, dok
token-ineligible zahtev zadržava frozen token razlog. Bez census-a coarse guard
ostaje fail-safe.

Pre-results census primarne matrice obuhvatio je 1.197 jedinstvenih zahteva:
1.081 je eligible, a 116 isključeno. Min/p50/p90/max iznosili su
1.045/3.712/6.617,8/9.340 tokena, bez overflow-a ili greške na privremenom
kontekstu 16.384. Po ćelijama baseline/few-shot/static ostalo je 127/118/121
uzoraka za Qwen, 120/101/109 za CodeLlama i 133/124/128 za Llama. Svih 19
kratkih uzoraka staje u svaku ćeliju; sva token isključenja su srednje dužine.
Zajednički preseci su 120 za baseline sva tri modela, 118/101/124 za RQ2 i
121/109/128 za RQ3. To su zamrznute činjenice o podobnosti ulaza, ne rezultat
kvaliteta modela. Stability poduzorak ponovo koristi hash-identične primary
baseline činjenice, dok se zasebno broje 134 ablaciona zahteva.

U ablaciji konačan budžet zadovoljava 11/67 full-context i 40/67 reduced-context
zahteva. Zato se F1/token/latency porede samo na zajedničkih 11, dok se dobitak
podobnosti od 29/67 posebno izveštava kao operativni ishod redukcije. Dva
zahteva prelaze čak i dijagnostički kontekst 32.768; njihov strukturirani
`n_prompt_tokens` se beleži bez skrivenog skraćivanja.

Za višesatno nenadgledano prikupljanje zamrznuta je politika
`continue_after_task_failure=true`: očekivani otkaz jednog JSON/schema,
transportnog ili drugog modelskog zadatka atomski se čuva, ne ulazi u metrike kao
uspeh i ne prekida kasnije nezavisne zadatke. To nije automatski retry. Ponovni
pokušaj zahteva `--resume --retry-failed`, a izvorni neuspeh ostaje sačuvan.
Neslaganje digest-a, konteksta ili GPU placement-a i oštećenje manifesta,
hash-a, storage-a, konfiguracije ili evaluatorskog invarianta prekida ceo batch.
Svaki neuspešan zadatak čini sažetak nekonačnim.

Kanonska akvizicija je zadržala takve neuspehe, pa prvobitni uslov „nula
otkaza” nije ostvaren. Plan nije naknadno prepravljen da bi sažetak postao
konačan. Umesto toga, poglavlje 7 jasno odvaja zamrznutu akviziciju od
postakvizicione analize: kvalitet se prvo izveštava uslovno nad validnim
izlazima, a zatim kao mera od kraja do kraja u kojoj otkaz dobija F1 vrednost 0,
uz identifikacione granice 0–1. Ovaj drugi korak je eksplicitno označeno
odstupanje od prvobitnog uslova potpunosti, ne deo zamrznutog plana.

Razdvajanje sintaksne ispravnosti od prolaza kroz šemu je namerno: to su različiti
načini otkaza, sa različitim posledicama po proizvod (poglavlje 6.4.1).

### Ponovljivost

Ponovljivost se meri ponovljenim identičnim izvršavanjima nad unapred određenim
operativnim podskupom uzoraka, a ne nad svim ćelijama. Mera je srednja parna
Žakarova sličnost skupova strukturnih potpisa primarnih predviđanja, gde je
potpis četvorka `(kategorija, težina, prva linija, poslednja linija)`. Sekundarni
nalazi su isključeni iz potpisa. Uporedo se izveštava i varijacija broja
prijavljenih defekata.

Konfiguracija `stability_subset.yaml`, zamrznuta pre merenja, bira 20 programa
semenom `20260830` i predviđa tri ponavljanja za svaki model. Upareno
token-isključenje je pre inferencije zadržalo 17 programa, pa svaki model ima 51
podoban mereni zahtev. Otkaz ostaje otkaz i ne ulazi u Žakarovu meru kao prazan
skup.

## 5.10 Plan statističke analize

Sva poređenja su **uparena po uzorku**: isti program se poredi između dve ćelije,
čime se uklanja varijabilnost koja potiče od težine samog programa.

### Potvrdna porodica testova

Unapred je definisano devet potvrdnih poređenja. Nijedno drugo poređenje se ne
tumači kao potvrdno.

| # | Pitanje | Poređenje |
|---:|---|---|
| 1–3 | IP1 | tri parna poređenja između tri modela |
| 4–6 | IP2 | bez primera naspram sa nekoliko primera, po jedno za svaki od tri modela |
| 7–9 | IP3 | sirov ulaz naspram statičke analize, po jedno za svaki od tri modela |

Ablacija A1 se izveštava **izvan** ove porodice, kao istraživački nalaz, i njen
p-vrednost se ne uključuje u korekciju; to se izričito navodi uz tabelu 7.11.

### Postupak

1. **Interval poverenja.** Za srednju razliku F1-mere po uzorku računa se
   uparen butstrep percentilni interval poverenja od 95 %, sa 10 000 ponovnih
   uzorkovanja i zabeleženim semenom [12]{efron1993}.
2. **Test značajnosti.** Koristi se dvostrani upareni Wilcoxonov test rangova sa
   znakom nad F1-merom po uzorku [13]{wilcoxon1945}. Neparametarski test je
   izabran jer raspodela F1-mere po uzorku nije normalna: ograničena je na
   interval `[0, 1]` i ima izražene skupine vrednosti na 0 i 1.
3. **Korekcija za višestruko testiranje.** Na svih devet p-vrednosti primenjuje
   se Holmova silazna korekcija [14]{holm1979}; izveštavaju se i sirove i
   korigovane vrednosti.
4. **Veličina efekta.** Izveštava se korelacija ranga i biserijalna mera za
   uparene uzorke, jer p-vrednost sama po sebi ne govori o veličini razlike.
5. **Prikaz raspodela.** Uz uparena poređenja prilaže se prikaz raspodele
   razlika (slike 7.2–7.5), a ne samo srednje vrednosti.

### Pravila tumačenja

- Prag značajnosti je `α = 0,05` nad **korigovanim** p-vrednostima.
- **Izostanak značajnosti nije dokaz ekvivalentnosti.** Ako razlika nije
  značajna, zaključak je „nema dovoljno dokaza za razliku”, uz obavezno navođenje
  intervala poverenja koji pokazuje koje su razlike podaci mogli da isključe.
- Praktičan značaj se procenjuje veličinom efekta i intervalom poverenja, ne
  p-vrednošću.
- Rezultati sa nenultim brojem nerazrešenih dvosmislenih parova se ne
  interpretiraju.

### Postakviziciono postupanje sa nedostajućim validnim izlazima

Prvobitna potvrdna analiza zahtevala je da svaki podobni zahtev uspe. Pošto je u
kanonskoj akviziciji bilo modelskih otkaza, nijedna naknadna imputacija ne može
vratiti taj unapred postavljen uslov. Zato su istih devet kontrasta izračunata u
dva unapred jasno razdvojena postakviziciona pogleda:

1. **complete-case:** samo programi sa validnim izlazom obe strane kontrasta
   (za IP1 zajednički validni presek sva tri modela);
2. **failure-penalized:** ceo unapred podobni upareni skup, uz F1 = 0 za neuspešan
   izlaz.

Za svaki neuspešan izlaz dodatno se dopušta ceo mogući raspon F1 od 0 do 1.
Najnepovoljnija i najpovoljnija kombinacija po strani kontrasta daju
identifikacione granice srednje razlike. One opisuju neizvesnost zbog
nedostajućeg kvaliteta, dok butstrep interval opisuje uzoračku varijabilnost i
zato te dve vrste intervala nisu međusobne zamene.

Holmova korekcija se primenjuje odvojeno na devet complete-case i devet
failure-penalized testova. Nijedna porodica se ne predstavlja kao neizmenjena
potvrdna analiza, a zaključak mora biti stabilan ili jasno uslovljen razlikom
između pogleda. Ablacija ostaje van obe porodice.

Implementacija ovih pravila nalazi se u `src/reviewer/evaluation/statistics.py` i
pokrivena je testovima u `tests/test_statistics.py`.

## 5.11 Kontrola reproducibilnosti

Pre izvršavanja se zamrzavaju i beleže:

- tačne oznake modela u Ollama registru i, kada su dostupni, njihovi sažeci;
- verzije upita, šeme predviđanja, šeme reference i algoritma uparivanja;
- temperatura i seme;
- verzije Pythona, Ollame i `pylint`-a, i opis hardvera;
- za RunPod: tačan image tag/digest, network volume, driver i CUDA verziju;
- SHA-256 sažeci uzoraka i referenci;
- SHA-256 token census-a i model-specifični per-request count/eligibility;
- konfiguraciona YAML datoteka i izlazni CSV.

Dva ponašanja sistema podržavaju ovu kontrolu i namerno su implementirana kao
otkaz umesto kao pogodnost:

1. Izvršavanje **pada** ako zamrznuti model nije već instaliran, umesto da model
   bude tiho preuzet i time potencijalno zamenjen novijom verzijom tokom merenja.
2. Konfiguracija se validira pre izvršavanja; nedosledan ili nepotpuno zamrznut
   plan ne pokreće merenje.
3. Nedostajući ili promenjen token census, prompt/config/model hash ili Ollama
   verzija blokira scored preflight; runtime context overflow posle census-a
   smatra se drift-om i prekida batch.

Potpuna kontrolna lista reproducibilnosti nalazi se u Prilogu A.

RunPod Secure Cloud je izvršna infrastruktura, ne eksperimentalni tretman. Svi
primarni uslovi, podskup stabilnosti i ablacija izvršavaju se na istom
RTX 4090 podu i zamrznutom runtime-u; hardware smoke je neocenjena dijagnostika.
Očekivano hard odbijanje dugog hardware prompta ili uspešan odgovor iznad
fiksnog input budžeta beleži se kao tipiziran capacity nalaz sa brojem tokena,
efektivnim limitom i izvorom limita. Ovo važi samo za deklarisani neocenjeni
long smoke; short i medium probe moraju uspešno potvrditi puni GPU placement za
sva tri modela, a isti događaj u scored run-u ostaje fatalan drift.
Ako hardware probe vrati stvarni odgovor na tačnom modelu/kontekstu i punom
GPU-u, ali izlaz ne prođe JSON/schema/completion/coordinate ugovor, zapisuje se
odvojeni `diagnostic_failure`. On je dokaz placement-a i latencije, ne validan
review. Public smoke i svi scored zadaci ostaju strogi.
