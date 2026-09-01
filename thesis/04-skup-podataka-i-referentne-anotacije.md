# 4. Skup podataka i referentne anotacije

Ovo poglavlje opisuje kako je nastao materijal nad kojim se meri. Redosled je
namerno takav da se prvo definiše *šta se uopšte sme tvrditi* o studentskom
programu bez specifikacije, pa tek onda kako se te tvrdnje proizvode i
verifikuju.

## 4.1 Poreklo i priroda korpusa

Korpus čine rešenja studentskih zadataka iz kursa Algoritmi i strukture podataka
1, prikupljena iz arhive predatih radova. Programi su pisani u jeziku Python,
međusobno nezavisni i bez istorije izmena, testova ili recenzentskih komentara.

Tri svojstva korpusa oblikuju celu metodologiju:

1. **Tekst zadatka je najčešće nedostupan.** Za veći deo programa ne postoji
   sačuvana formulacija zadatka, pa se ne može tvrditi da program „ne radi ono što
   je traženo” osim ako se zahtev vidi iz samog koda (poglavlje 4.3).
2. **Programi nisu anotirani.** Ne postoji nikakva postojeća oznaka ispravnosti,
   pa referenca mora da se konstruiše.
3. **Skup se ne objavljuje.** Reč je o tuđem autorskom delu, pa ni izvorni kod
   ni anotacije nisu javno dostupni (poglavlje 4.10).

Iz korpusa se zadržavaju samo **sintaksno ispravni** programi. Program koji se ne
može parsirati nije predmet pregleda koda nego prijave sintaksne greške, i takav
uzorak bi trivijalno rešio i najjednostavniji alat.

## 4.2 Konstrukcija podela: 200 + 15

Korpus je podeljen u dve potpuno odvojene podele.

| Podela | Veličina | Namena | Status u repozitorijumu |
|---|---:|---|---|
| Referentni skup (benčmark) | 200 | isključivo konačni eksperimenti | privatan, isključen iz verzionisanja |
| Kalibracioni skup | 15 | pilot protokola, jedno dozvoljeno uterivanje uputstva, izvor primera za few-shot | privatan, isključen iz verzionisanja |

Prvih 68 programa referentnog skupa preuzeto je iz ranije, neispravno formirane
skice skupa podataka; preostala 132 programa izabrana su determinističkim
postupkom, približno ravnomerno po dostupnim generacijama 2019/20, 2020/21 i
2021/22. Kalibracionih 15 programa bira se tek zatim, i to isključivo iz
predatih radova koje referentni skup nije iskoristio.

Duplikati se uklanjaju poređenjem SHA-256 sažetka izvornog koda. Alat za
izgradnju skupa odbija rezultat u kojem dve podele dele isti sažetak ili isti
identifikator uzorka; ista provera se nezavisno ponavlja i validatorom
(poglavlje 4.9).

Izbor kalibracionih uzoraka je stratifikovan: pokriva dostupne generacije, sve
tri kategorije dužine i raspoložive kategorije strukturne složenosti. Izbor je
determinističan po stratumu i sažetku, a verzija alata i dobijeni broj uzoraka po
stratumu beleže se u privatnom manifestu.

## 4.3 Kriterijumi podobnosti i opseg ocenjivanja

Svaki program nosi metapodatke o sintaksnoj ispravnosti, broju linija koda,
kategoriji dužine, kategoriji složenosti, generaciji kada je poznata, i jedan
opseg ocenjivanja.

| Opseg | Operativno značenje |
|---|---|
| `core` | dovoljno ograničen program, ulazi u glavne metrike |
| `context_stress` | ispravan ali dugačak i kontekstom zahtevan; koristi se kao dokaz o opterećenju konteksta |
| `excluded` | ne može da podrži branjivo ocenjivanje; razlog je obavezan |

Kategorije dužine su fiksirane: kratak do 100 linija, srednji 101–400, dugačak
preko 400 linija.

### Dostupnost specifikacije

Dostupnost teksta zadatka beleži se kao `available`, `partial` ili `unavailable`.
Pravilo je strogo: ako specifikacija nije dostupna, prihvaćen primarni defekt
mora biti **nezavisan od specifikacije**. Pretpostavljeno, ali nigde iskazano
ponašanje zadatka nikada ne postaje deo primarne reference.

### Pravilo internog ugovora programa

Nedostupna *spoljna* specifikacija ne poništava *interni* ugovor koji program sam
iskazuje. Ovo razlikovanje je uvedeno posle kalibracionog pilota (poglavlje 4.7) i
predstavlja jedno od najosetljivijih mesta metodologije, pa je definisano usko:

Interni ugovor može da uspostavi samo:

- konkretna, aktivna stavka menija vidljiva korisniku;
- eksplicitan tekst koji korisniku obećava operaciju;
- eksplicitna lokalna simetrija u kodu.

Kada takav ugovor postoji, a odgovarajuća funkcionalnost je usmerena na prazno
telo, `pass` ili drugu operaciju bez efekta, defekt
`missing_required_behavior` je prihvatljiv i **nezavisan je od specifikacije**;
obrazloženje mora da citira interni dokaz na tačnim linijama.

Interni ugovor **ne** mogu da uspostave: kozmetički ispis, naslovi, neaktivne
oznake i neodređeni komentari. Lokalna simetrija mora biti eksplicitna, a ne
zaključak da je zadatak verovatno tražio i neku dodatnu funkciju.

## 4.4 Taksonomija primarnih defekata

Samo objektivno branjivi defekti ulaze u primarno ocenjivanje. Taksonomija je
zatvorena, sa fiksnim podtipovima:

| Kategorija | Podtipovi |
|---|---|
| `correctness` | `wrong_result`, `missing_required_behavior`, `boundary_condition`, `state_management`, `specification_violation` |
| `runtime` | `unhandled_exception`, `non_termination`, `invalid_input_handling`, `resource_leak` |
| `performance` | `time_complexity`, `space_complexity`, `avoidable_recomputation` |
| `security` | `injection`, `path_traversal`, `unsafe_deserialization`, `sensitive_data_exposure`, `insecure_randomness` |

Granični slučaj je **okidač** defekta, a ne kategorija defekta. Ovo pravilo
sprečava čestu grešku u kojoj se „ne obrađuje prazan unos” prijavljuje kao
zasebna vrsta problema umesto kao okidač konkretnog defekta izvršavanja.

### Težina

| Težina | Operativna definicija |
|---|---|
| `low` | lokalizovano pogrešno ponašanje, ograničen uticaj, lako zaobilaženje |
| `medium` | pogrešno ponašanje na ispravnom necentralnom slučaju ili oporavljiv otkaz |
| `high` | osnovno ponašanje je pogrešno, program pada ili se blokira na uobičajenom ispravnom ulazu |
| `critical` | sveobuhvatan otkaz, gubitak podataka ili direktno iskoristiv bezbednosni uticaj |

Najviša težina je namerno retka. Svaki defekt nosi zasebno obrazloženje težine
vezano za ove definicije. Gubitak neupisanog interaktivnog stanja koji korisnika
primorava da ponovo unese ispravne podatke ocenjuje se kao `medium`, a ne kao
`low` samo zato što je ponovni unos moguć.

### Obavezan dokaz za prihvaćen defekt

Svaki prihvaćen primarni defekt sadrži: stabilan identifikator oblika
`<sample_id>:PRI-NNN`; kategoriju i podtip; težinu i obrazloženje težine; tačan
opseg linija (numeracija od 1) i po potrebi simbol; naslov, opis i dokaz vezan za
kod; okidač i primer ulaza kada je primenljiv; očekivano i uočeno ponašanje;
konkretnu ispravku; metod, status i detalje verifikacije; zavisnost od
specifikacije sa citatom kada postoji; i pouzdanost u intervalu `[0, 1]`.

Prihvaćeni defekti moraju imati status verifikacije `verified`. Maskiran defekt —
onaj koji se u praksi ne ispoljava jer ga raniji defekt zaklanja — zadržava se
samo uz eksplicitan kontrafaktički trag ili test.

## 4.5 Sekundarni nalazi održivosti

Održivost se prikuplja, ali **nikada ne ulazi** u preciznost, odziv ili F1-meru.
Kategorije su fiksne: `dead_code`, `duplication`, `excessive_complexity`,
`excessive_length`.

Svaki nalaz navodi reproducibilan kriterijum i dokaz. Ocena ozbiljnosti je
opciona i dozvoljena samo uz merenje:

| Nalaz | Reproducibilna osnova | Opsezi ocene |
|---|---|---|
| Duplirani izvršni kod | ≥6 uzastopnih normalizovanih izvršnih linija | 6–15 manji, 16–30 umeren, >30 veći |
| Ciklomatska složenost funkcije | >10 | 11–15 manji, 16–20 umeren, >20 veći |
| Dužina funkcije | >60 izvršnih linija | 61–100 manji, 101–150 umeren, >150 veći |
| Mrtav kod | dokaz nedostižnosti ili neiskorišćene definicije iz AST/toka kontrole | po pravilu bez ocene |

Subjektivan stil, sklonosti u imenovanju i ukus u dokumentaciji su izričito
isključeni, jer nisu objektivno branjivi.

## 4.6 Protokol anotacije: predlagač, kritičar, arbitar

Referenca se ne proizvodi jednim prolazom jednog modela. Protokol ima tri uloge
sa različitim zadatkom i različitim modelom:

```text
program  ──►  PREDLAGAČ (GPT-5.6 Sol)
                 │  TeacherProposal: predlozi defekata sa dokazima
                 ▼
              KRITIČAR (Claude Opus)
                 │  1) nezavisan sopstveni popis defekata
                 │  2) potvrda / izmena / odbacivanje svakog predloga
                 │  3) dopuna propuštenih defekata
                 │  CriticReview
                 ▼
         nerešeni sporni slučajevi
                 │
                 ▼
              ARBITAR (Gemini)
                    AdjudicationReview: obavezna odluka po spornom kandidatu
                 │
                 ▼
        konsolidacija  ──►  ReferenceAnnotation (zamrznuto)
```

Bitan detalj je redosled rada kritičara: kritičar **prvo** formira sopstveni
nezavisan popis defekata, pa tek onda vidi tuđe predloge. Bez toga bi drugi
prolaz bio samo potvrđivanje prvog.

Pravila konsolidacije su asimetrična i namerno:

- Potvrđen predlog i nesporna dopuna kritičara prihvataju se, uz zapis istorije.
- Svaka izmena ili odbacivanje od strane kritičara **uvek** zahteva potpunu
  odluku arbitra.
- Dopuna kritičara zahteva arbitražu samo ako je njen stabilan identifikator
  izričito uvršten u ulaz arbitraže.
- Program dobija status `verified_clean` tek kada ni prolaz predlaganja ni prolaz
  traženja propuštenog ne nađu nijedan prihvaćen primarni defekt.

Alat za konsolidaciju odbija nedostajuće obavezne odluke i nepoznate
identifikatore u arbitraži, i ne dozvoljava automatsko prihvatanje spornog
slučaja. Odbačeni kandidati ostaju u istoriji anotacije, ali ih evaluator ne
koristi.

Poreklo se čuva u potpunosti: za svaku fazu beleže se identifikator modela,
vremenska oznaka, verzija upita i šeme, i SHA-256 izvora.

## 4.7 Kalibraciona faza i zamrzavanje

Ceo protokol je prvo izvršen nad svih 15 kalibracionih programa. Cilj pilota nije
bio da proizvede podatke za merenje, nego da otkrije mesta na kojima uputstvo
nije jednoznačno.

Agregatni ishod pilota:

| Ishod faze | Broj |
|---|---:|
| Predloženi defekti (predlagač) | 24 |
| Potvrđeno (kritičar) | 22 |
| Izmenjeno (kritičar) | 2 |
| Odbačeno (kritičar) | 0 |
| Dopune kritičara | 15 |
| Formalno sporni kandidati | 5 |
| Prihvaćeno (arbitar) | 5 |
| Odbačeno (arbitar) | 0 |

Konsolidovani popis sadrži 39 prihvaćenih kandidata i nijednog odbačenog.
Nezavisna slepa provera svih 15 kalibracionih programa, koju je izvršio **model
arbitar (Gemini), a ne čovek**, nije otkrila sistemski obrazac propuštanja niti
lažnog prijavljivanja.

Pilot je otkrio tri uske dvosmislenosti, koje su razrešene **jednom jedinom
dozvoljenom** revizijom uputstva:

1. Nedostupan tekst zadatka ne poništava objektivan interni ugovor programa
   (poglavlje 4.3).
2. Aktivna opcija povezana sa praznim telom ili operacijom bez efekta podleže tom
   internom ugovoru.
3. Gubitak neupisanog interaktivnog stanja koji zahteva ponovni unos ispravnih
   podataka je težine `medium`.

Posle revizije zamrznute su verzije uputstva i upita:

| Artefakt | Verzija |
|---|---|
| uputstvo za anotaciju | `annotation-guidelines-v1.1.0` |
| upit predlagača | `reference-proposal-v1.1.0` |
| upit kritičara | `reference-critic-v1.1.0` |
| upit arbitra | `reference-adjudicator-v1.1.0` |
| strukturna šema reference | `reference-annotation-v1.0.0` |

Strukturna verzija šeme ostaje `v1.0.0` jer revizija nije promenila nijedno polje
niti raspored u JSON zapisu; promenjena je samo semantika uputstva, koja se
verzioniše nezavisno.

Nijedan od 200 programa referentnog skupa nije korišćen ni za pilot ni za
reviziju uputstva. Posle zamrzavanja dalje uterivanje uputstva nije dozvoljeno.

Pilot artefakti su sačuvali identitet predlagača i kritičara, ali ne i tačan
identifikator arbitra. Ta praznina se ne popunjava naknadnom pretpostavkom: u
konsolidaciji kalibracije koristi se eksplicitna oznaka
`gemini-model-not-recorded`. Ista ograničena oznaka ostala je u zamrznutoj
referenci, pa tačan Gemini model arbitra **nije moguće naknadno utvrditi**.
Sačuvani identiteti i vremenski opsezi prolaza nad 200 programa su:

| Uloga | Identifikator u artefaktu | Vreme izvršavanja |
|---|---|---|
| predlagač | `gpt-5.6-sol` | 20. avgust 2026, 23:29–23:49 CEST |
| kritičar | `claude-opus-5` | 30. avgust 2026, 15:26–15:27 UTC |
| arbitar | `gemini-model-not-recorded` | 30. avgust 2026, 15:30–15:31 UTC |

Nedostajući tačan identifikator arbitra je odstupanje od planirane
reproducibilnosti anotacije. Ono ne utiče na integritet već zamrznutih bajtova,
ali sprečava potpuno ponavljanje te faze sa identičnim modelom i zato se
zadržava kao ograničenje umesto da se popuni pretpostavkom.

## 4.8 Status ljudske provere u zamrznutoj referenci

Šema je predviđala opciono polje `human_audit` i događaje
`human_confirmed`/`human_corrected`. U tačnoj datoteci `reference-v1.jsonl`
korišćenoj za ocenjivanje svih 200 zapisa ima `human_audit = null`; nijedna
istorija defekta nema događaj ili aktera sa ulogom `human_auditor`. Svi
zabeleženi predlozi, kritike i arbitraže pripisani su trima LLM ulogama.

Zato status `human_audit_status: not_performed` u ovom radu ima precizno,
artefaktno značenje: **ljudska provera na nivou pojedinačnog nalaza nije
ugrađena niti predstavljena u zamrznutoj referenci korišćenoj za scoring**. Iz
tog statusa se ne izvodi šira tvrdnja o beleškama ili anotacijama koje su možda
nastale izvan zamrznutog artefakta; takav rad, ako nije sledljiv u referenci, ne
može uticati na metriku niti biti prikazan kao validacija njenog sadržaja.

Posledice se navode bez ublažavanja:

1. Iz zamrznutog artefakta nije moguće izračunati slaganje sa čovekom, stopu
   ljudskih ispravki ni slaganje o statusu „bez defekata”.
2. Udeo referentnih zapisa sa predstavljenim `human_audit` poreklom je 0 od 200.
3. AI-potpomognuta arbitraža kandidata za uparivanje iz poglavlja 7 nije zamena
   za ljudsku proveru same reference.
4. Konstruktna validnost skupa, u obliku u kome je stvarno korišćen, počiva na
   protokolu tri modela i proverljivosti njegovih sačuvanih odluka.
5. Buduća ljudska validacija mora proizvesti novu, sledljivu verziju reference;
   ne sme se retroaktivno pripisati ovoj verziji bez artefakta koji je dokazuje.

## 4.9 Kontrola curenja podataka

Curenje podataka je najozbiljniji rizik po internu validnost ovog rada, pa se
kontroliše na više nezavisnih nivoa:

1. **Razdvojene datoteke.** Referentni i kalibracioni skup su odvojeni privatni
   JSONL fajlovi; kalibracioni skup se bira iz radova koje benčmark nije
   iskoristio.
2. **Provera sažetaka.** I alat za izgradnju i nezavisni validator odbijaju
   deljeni `code_sha256` ili deljeni identifikator uzorka između podela.
3. **Provera pri sastavljanju upita.** Graditelj few-shot upita zahteva tačno tri
   kompaktna isečka (clean, correctness, runtime), proverava parent ID/hash,
   rekonstruiše kontinuirani opseg ili AST simbol iz kalibracionog izvora i
   ponovo računa snippet SHA-256. Odbija benchmark poreklo, ponovljenog roditelja,
   ceo program, nekompletan label i prekoračenje size limita (poglavlje 6.4.4).
4. **Zamrznut manifest.** Manifest kalibracionog skupa mora tačno da odgovara
   očekivanoj vrednosti; svaka izmena obara pokretanje.
5. **Jednosmeran tok informacija.** Modeli koji učestvuju u anotaciji nikada ne
   vide izlaz nijednog ocenjivanog lokalnog modela.
6. **Zamrzavanje pre merenja.** Konfiguracija ocenjivanih modela, upiti i
   evaluator zamrzavaju se pre prolaza nad referentnim skupom.

Nijedan kalibracioni program se ne ocenjuje i nijedan program iz referentnog
skupa ne postaje primer u upitu.

## 4.10 Poreklo podataka i režim korišćenja

Autor je prijavio da je korišćenje korpusa u istraživačke svrhe, uključujući
obradu na udaljenoj infrastrukturi, odobreno. Međutim, u artefaktima rada nije
sačuvan identitet davaoca odobrenja, datum niti prateći dokument. Zbog toga se
odobrenje u ovom radu navodi isključivo kao **izjava autora koju nije moguće
nezavisno proveriti iz repozitorijuma**, a ne kao dokumentovana institucionalna
saglasnost.

Odobrenje pokriva istraživačku obradu u okviru ovog rada; ono **ne** pokriva
redistribuciju. Skup podataka se ne objavljuje.

Praktične posledice za rad:

- Iz zapisa su uklonjeni direktni identifikatori; uzorci se referišu internim
  identifikatorom i sažetkom sadržaja.
- Izvorni kod, izlazi faza anotacije, konsolidovane reference i sirovi izlazi
  modela nisu deo verzionisanog repozitorijuma.
- U radu se navode isključivo agregatni brojevi i izvedena statistika. Primeri
  koda u tekstu su sintetički i samostalno napisani; nijedan isečak studentskog
  koda se ne prikazuje.

Ovo su uobičajene mere za rad sa nejavnim skupom podataka i rad ih ne
predstavlja kao svoj doprinos. Metodološka težina rada je u valjanosti
anotacije, kontroli curenja podataka, reproducibilnosti i evaluaciji (poglavlja
4.6–4.9 i 5).

## 4.11 Zašto ovo nije ljudska referentna istina

Ovo je najvažnija metodološka ograda rada i navodi se doslovno i na svakom mestu
gde bi mogla da se pogrešno protumači.

Referentni skup se naziva **mašinski potpomognutim referentnim skupom
arbitriranim sa tri modela** (engl. *LLM-assisted, tri-model-adjudicated
reference dataset*). Nazvati ga ljudskom referentnom istinom bilo bi netačno,
jer:

- predloge defekata generiše jezički model, a ne nastavnik;
- kritiku i traženje propuštenog takođe obavlja jezički model;
- arbitražu spornih slučajeva obavlja treći jezički model;
- zamrznuti zapisi korišćeni za scoring ne sadrže `human_audit` prolaz ni ljudske
  događaje na nivou pojedinačnog nalaza (poglavlje 4.8).

Šta ovakva konstrukcija ipak obezbeđuje: zatvorenu taksonomiju umesto slobodne
procene; obavezan dokaz vezan za kod i verifikaciju za svaki prihvaćen defekt;
dva nezavisna prolaza, od kojih drugi cilja upravo propuštene defekte; obaveznu
arbitražu svakog spora; i potpuno zabeleženo poreklo svake odluke, uključujući
21 odbačenog kandidata koji ostaje u istoriji zapisa.

Šta ne obezbeđuje: nezavisnost od svojstava korišćenih modela za anotaciju. Ako
predlagač i kritičar dele sistematsku slepu tačku, ona može ostati u referenci.
U zamrznutoj referenci nema sledljivog ljudskog prolaza kojim bi se ta pretnja
izmerila, pa ona ostaje **nemerena** i o njoj se može govoriti samo kvalitativno
(poglavlja 4.8 i 8.2).

Praktična posledica za čitanje rezultata: brojevi u poglavlju 7 mere slaganje
ocenjivanog lokalnog modela sa **ovom** referencom pod **ovim** protokolom, a ne
apsolutnu ispravnost programa.
