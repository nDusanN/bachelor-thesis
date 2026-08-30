# Vodič kroz odluke i pripremu odbrane

Ovaj dokument nije deo teksta rada. On postoji da bi svaka veća metodološka i
projektna odluka mogla da se **objasni i odbrani**, a ne samo da se pročita iz
rada.

Svaka odluka je opisana po istom obrascu:

1. **Problem** — šta bi pošlo naopako bez ove odluke.
2. **Odbačene alternative** — šta je razmatrano i zašto nije uzeto.
3. **Zašto ovako** — razlog izbora.
4. **Kompromisi i pretnje** — šta se gubi i koji rizik ostaje.
5. **Odgovor od 30 sekundi** — usmena formulacija, spremna za izgovaranje.
6. **Verovatna potpitanja** — pitanja komisije i kratki odgovori.

**Pravilo koje važi za ceo dokument:** nijedan rezultat se ne pominje kao poznat.
Gde odgovor zavisi od merenja, to je izričito rečeno.

---

## V.0 Kako koristiti ovaj vodič

- **Pred odbranu:** pročitati sve odeljke „Odgovor od 30 sekundi”; oni čine
  usmenu okosnicu rada.
- **Tokom pripreme:** za svaki odeljak proveriti da tvrdnja i dalje odgovara
  stanju repozitorijuma (Prilog B.3).
- **Ako se metodologija promeni:** prvo se menja rad, pa ovaj vodič — nikad
  obrnuto.
- **Zlatno pravilo:** na pitanje o rezultatu koji nije izmeren odgovor je „to
  nije mereno u ovom radu”, a ne procena (odeljak V.13).

> **Status odgovora.** Odgovori od 30 sekundi napisani su u obliku u kom se
> izgovaraju **na odbrani**, dakle posle izvršenog merenja. U trenutku pisanja
> izgrađena je i zamrznuta platforma i metodologija, izvršen je kalibracioni
> pilot nad 15 programa i završena je anotacija svih 200 programa, dok merenja
> tek predstoje (Prilog E). Planirana slepa provera autora **nije izvršena**,
> pa odgovor u odeljku V.4 opisuje upravo taj izostanak. Nijedan od ovih
> odgovora ne sme se koristiti pre nego što odgovarajući posao bude stvarno
> obavljen.

---

## V.1 Podela na 200 ocenjenih i 15 kalibracionih programa

**Problem.** Protokol anotacije se mora uterati na stvarnim programima, jer se
dvosmislenosti uputstva ne vide na papiru. Ako se to uterivanje radi nad
programima koji se kasnije ocenjuju, uputstvo je prilagođeno baš njima i rezultat
je optimistički pristrasan. Isto važi za primere u few-shot upitu.

**Odbačene alternative.**

| Alternativa | Zašto je odbačena |
|---|---|
| Sve programe koristiti i za kalibraciju i za ocenjivanje | direktno curenje; rezultat neupotrebljiv |
| Kalibrisati na javnom skupu (npr. programi sa interneta) | drugačija raspodela grešaka; uputstvo se ne bi uterelo na stvarne studentske obrasce |
| Podela na dva jednaka dela | gubitak polovine podataka za merenje bez dobitka; 15 uzoraka je dovoljno da se otkriju dvosmislenosti uputstva |
| Nasumična podela bez stratifikacije | kalibracija bi mogla da promaši duge ili složene programe, tj. baš one na kojima uputstvo puca |

**Zašto ovako.** 15 programa je dovoljno da se pokriju svi raspoloživi stratumi
dužine, složenosti i generacije i da se otkriju granični slučajevi uputstva, a
dovoljno malo da se sačuva 200 programa za merenje. Izbor je determinističan i
ravnomeran po **pojedinačnim** stratumima; on ne garantuje pokrivenost svake
kombinacije dužine i složenosti, niti minimalan broj uzoraka po kombinaciji.
Kalibracioni skup se bira iz radova koje benčmark **nije** iskoristio, a
disjunktnost se proverava po SHA-256 u oba smera, i pri izgradnji i pri
validaciji, i ponovo pri svakom sastavljanju few-shot upita.

**Kompromisi i pretnje.** 15 uzoraka daje ograničen uvid: retka dvosmislenost
uputstva može ostati neotkrivena. Programi iz istog kursa mogu biti strukturno
slični i kad nisu identični, pa se korist od few-shot primera može precenjivati.
Ova pretnja je navedena uz IP2 (poglavlje 8.3).

**Odgovor od 30 sekundi.**
> Uputstvo za anotaciju mora da se uteruje na stvarnim programima, ali ako to
> radite na programima koje kasnije ocenjujete, sami sebi napišete ispit. Zato
> sam odvojio 15 programa koji se nikada ne ocenjuju i koriste se samo za pilot,
> za jednu dozvoljenu reviziju uputstva i kao izvor primera u upitu.
> Disjunktnost nije stvar dogovora — proverava se heširanjem sadržaja pri
> izgradnji, pri validaciji i pri svakom sastavljanju upita, i program pada ako
> se poklope.

**Verovatna potpitanja.**

- *Zašto baš 15, a ne 10 ili 30?* Petnaest pokriva sve raspoložive stratume
  dužine, složenosti i generacije, a zadržava 200 za merenje. Broj je fiksiran
  pre pilota, ne posle.
- *Šta ako se ista greška pojavi u oba skupa?* To je moguće i dozvoljeno —
  zabranjeno je deljenje **programa**, ne klase greške. Deljenje programa je
  isključeno heširanjem.
- *Kako znate da nema duplikata?* SHA-256 nad sadržajem koda; validator odbija
  preklapanje sažetaka i identifikatora.

---

## V.2 Referentni skup je mašinski potpomognut, a ne ljudska istina

**Problem.** Merenje zahteva referencu. Za 200 neanotiranih programa potpuno
ručna anotacija po zatvorenoj taksonomiji, sa dokazom i verifikacijom za svaki
defekt, nije izvodljiva u okviru završnog rada.

**Odbačene alternative.**

| Alternativa | Zašto je odbačena |
|---|---|
| Potpuno ručna anotacija svih 200 | vremenski neizvodljivo na traženom nivou detalja |
| Ocene nastavnika kao referenca | ne postoje po defektima, nego zbirno; nisu lokalizovane |
| Automatski testovi kao referenca | ne postoje; pisanje testova za 200 različitih zadataka je zaseban projekat |
| Jedan model kao anotator | nema nezavisne provere; sistematska greška ostaje nevidljiva |
| Nazvati rezultat „ground truth” | netačno i lako oborivo na odbrani |

**Zašto ovako.** Kombinacija je izabrana tako da se izvodljivost dobije bez
lažnog predstavljanja: tri različita modela u tri različite uloge, zatvorena
taksonomija sa obaveznim dokazom, obavezna arbitraža svakog spora i potpuna
evidencija porekla. Planirana slepa provera autora nad 30 programa **nije
izvršena** (odeljak V.4), pa terminologija ide još dalje u opreznost — artefakt
se u celom radu zove **mašinski potpomognut referentni skup arbitriran sa tri
modela**, bez ijedne ljudske provere.

**Kompromisi i pretnje.** Ako predlagač i kritičar dele slepu tačku, ona ostaje u
referenci, a model koji istu klasu defekata takođe propušta biva nagrađen. Bez
slepe provere ta pretnja nije ni izmerena. Rezultati mere slaganje sa **ovom**
referencom, ne apsolutnu ispravnost.

**Odgovor od 30 sekundi.**
> Nemam nastavnika koji je ručno anotirao 200 programa i ne pretvaram se da
> imam. Referencu gradi kombinacija tri modela u tri odvojene uloge, uz zatvorenu
> taksonomiju, obavezan dokaz u kodu i obaveznu arbitražu svakog spora. Planirao
> sam i slepu proveru 30 programa, ali je nisam izveo zbog vremena, pa referenca
> nema nijednu ljudsku proveru — to piše u radu i tako je označeno i u samim
> podacima. Zato je doslovno zovem mašinski potpomognutim referentnim skupom, a
> rezultate čitam kao slaganje sa tom referencom, ne kao tačnost.

**Verovatna potpitanja.**

- *Ne merite li onda samo koliko se mali model slaže sa velikim?* Delimično da, i
  to je izričito navedeno. Trebalo je da to izmerim slepom proverom autora, ali
  ona nije izvedena, pa pretnja ostaje navedena i nemerena.
- *Zašto verujete tim modelima?* Ne verujem im na reč. Svaki prihvaćen defekt
  mora da ima tačnu lokaciju, dokaz iz koda, okidač i verifikaciju; nešto što ne
  može da se potkrepi ne ulazi u referencu.
- *Koliko je ljudska provera pokrila?* Nula od 200. Paket za 30 programa postoji,
  ali nijedan obrazac nije popunjen.

---

## V.3 Tri odvojene uloge: predlagač, kritičar, arbitar

**Problem.** Jedan prolaz jednog modela daje spisak koji niko nije proverio.
Dva prolaza istog modela daju samopotvrđivanje. Potreban je mehanizam koji
aktivno traži **propuštene** defekte, a ne samo potvrđuje predložene.

**Odbačene alternative.**

| Alternativa | Zašto je odbačena |
|---|---|
| Jedan model, jedan prolaz | nema kontrole; greške nevidljive |
| Isti model dva puta | visoka korelacija grešaka; potvrđuje sam sebe |
| Dva modela, glasanje | nerešeni sporovi ostaju bez odluke, ili se rešavaju prećutno |
| Tri modela, većinsko glasanje | većina može biti pogrešna iz istog razloga; nema traga o obrazloženju |
| Model-sudija koji odlučuje sve | neproverljiv postupak na najosetljivijem mestu |

**Zašto ovako.** Uloge su različite po zadatku, a ne samo po modelu. Kritičar
**prvo** pravi sopstveni nezavisan popis defekata, pa tek onda vidi tuđe
predloge — bez toga bi drugi prolaz bio samo potvrda prvog. Arbitar vidi samo
nerešene sporove, čime se izbegava da preuređuje već saglasne odluke. Pravila
konsolidacije su namerno asimetrična: potvrda i nesporna dopuna prolaze,
**svaka izmena ili odbacivanje obavezno ide na arbitražu**, a alat odbija da sam
razreši spor.

**Kompromisi i pretnje.** Tri modela znače tri izvora troška i tri mesta gde se
poreklo mora zabeležiti. Kalibracioni pilot nije sačuvao tačan identifikator
arbitra; ta praznina se ne popunjava pretpostavkom nego eksplicitnom oznakom
`gemini-model-not-recorded`, a za prolaz nad 200 programa tačni identifikatori su
obavezni.

**Odgovor od 30 sekundi.**
> Uloge su podeljene po zadatku. Prvi model predlaže defekte. Drugi model prvo
> nezavisno napravi svoj spisak, pa tek onda gleda tuđi — inače bi drugi prolaz
> bio samo potvrda prvog. Treći model dobija isključivo sporne slučajeve. Pravila
> spajanja su namerno asimetrična: potvrda prolazi, ali svaka izmena ili
> odbacivanje mora da ima odluku arbitra, a alat odbija da sam razreši spor.
> Svaka odluka nosi model, verziju upita, vreme i heš izvora.

**Verovatna potpitanja.**

- *Zašto baš ta tri modela?* Zato što dolaze iz tri različite porodice, pa je
  manja šansa da dele istu slepu tačku. Tačni identifikatori moraju biti
  zabeleženi pre početka prolaza nad 200 programa; za kalibracioni pilot identitet
  arbitra nije sačuvan i to je u radu izričito označeno umesto da se pretpostavi.
- *Šta ako sva tri pogreše isto?* Moguće je i navedeno je kao pretnja validnosti
  konstrukta. Trebalo je da se izmeri slepom proverom autora, ali ona nije
  izvršena, pa pretnja ostaje nemerena (odeljak V.4).
- *Zašto dopuna kritičara ne ide uvek na arbitražu?* Zato što dopuna nije spor —
  niko joj ne protivreči. Arbitraža je za neslaganje. Ako je dopuna izričito
  osporena, ide na arbitražu, i alat to proverava.

---

## V.4 Planirana slepa provera 30 programa — i zašto je nema

**Problem.** Ako je referenca mašinski potpomognuta, trebalo bi da postoji
nezavisna mera koliko je pouzdana. Ta mera u ovom radu **ne postoji**.

**Šta je bilo planirano.** Slepa provera autora nad 30 programa: autor vidi samo
kod i specifikaciju kada postoji, pre svih oznaka i pre svih izlaza ocenjivanih
modela. Uzorak je stratifikovan tako da cilja mesta gde je referenca
najverovatnije pogrešna: 15 nasumičnih po zabeleženom semenu, 7 sa najvećim
neslaganjem faza, 4 kandidata označena kao „bez defekata” i 4 najduža programa,
odnosno programa iz opsega `context_stress`.

**Šta je stvarno urađeno.** Paket od 30 stavki je determinističkim postupkom
napravljen, zamrznut — i ostavljen neiskorišćen. Zbog vremenskog ograničenja
pred predaju provera nije izvršena i neće se izvršiti. Svih 30 obrazaca ostaje
na vrednosti `unreviewed`, manifest nosi `status: not_performed`, a razlog i
posledice su zapisani u `data/dataset/human_audit/audit-status-v1.1.json`.
Nijedan prolaz jezičkog modela nije upotrebljen kao zamena i ništa se ne
prikazuje kao ljudska provera.

**Posledice, bez ublažavanja.**

| Posledica | Status |
|---|---|
| Slaganje sa čovekom na nivou nalaza | nije mereno i ne sme se navoditi |
| Stopa ispravki reference | nije merena |
| Slaganje o statusu „bez defekata” | nije mereno |
| Tabela 7.4 | ostaje bez brojeva, sa oznakom `not_performed` |
| Konstruktna validnost reference | počiva samo na slaganju i arbitraži tri modela |

**Odgovor od 30 sekundi.**
> Planirao sam slepu proveru 30 programa i za nju sam napravio ceo paket —
> deterministički izabrane stavke, seme, stratume i obrasce. Nisam je izveo:
> ponestalo je vremena pred predaju. Zato u radu ne postoji nijedna brojka o
> slaganju sa čovekom, a referenca se svuda označava kao mašinski potpomognuta i
> arbitrirana sa tri modela, sa `human_audit_status: not_performed` i u
> podacima. Nisam popunio nijedan obrazac i nisam pustio model da to odradi
> umesto mene, jer bi to bilo lažno predstavljanje. Konstruktna validnost zato
> stoji na slaganju tri odvojena modela i na potpuno zabeleženom poreklu, a
> izvođenje provere je prvi sledeći korak.

**Verovatna potpitanja.**

- *Zašto niste bar deo uradili?* Delimično popunjen paket dao bi podskup koji
  nije ni slep ni stratifikovan kako je planirano, pa bi brojka zavarala više
  nego što bi pomogla. Izostanak je čist i proverljiv.
- *Zašto niste pustili model da odradi proveru?* Zato što četvrti model ne bi
  bio nezavisna ljudska provera nego još jedan prolaz iste vrste; predstaviti to
  kao ljudsku validaciju bilo bi neistinito.
- *Koliko je to ozbiljno?* Ozbiljno je i tako je i navedeno: pretnja broj 1 u
  tabeli pretnji je sada „značajna i nemerena”. Rezultati se smeju čitati samo
  kao slaganje sa ovom referencom.
- *Može li da se izvede kasnije?* Može, jer su paket, seme i stratumi zamrznuti,
  ali samo pre uvida u izlaze ocenjivanih modela i uz novu verziju protokola.

---

## V.5 Razdvajanje primarnih defekata od nalaza održivosti

**Problem.** Ako se u istoj meri nađu „program pada na praznom ulazu” i „ova
funkcija je predugačka”, metrika postaje neuporediva: model koji prijavljuje
mnogo stilskih primedbi izgleda bolje od modela koji nalazi stvarne greške.

**Odbačene alternative.**

| Alternativa | Zašto je odbačena |
|---|---|
| Sve u jednu meru | meša objektivno i subjektivno; nagrađuje brbljivost |
| Potpuno odbaciti održivost | gubi se deo koji ljudski recenzenti stvarno rade |
| Težinsko sabiranje | težine bi bile proizvoljne i neodbranjive |
| Odvojena metrika za održivost | zahtevala bi sopstvenu referencu i sopstvenu validaciju; van okvira rada |

**Zašto ovako.** Održivost se **prikuplja** i prikazuje korisniku, ali po
konstrukciji zaobilazi primarni evaluator. Nalazi održivosti dozvoljeni su samo
uz reproducibilan kriterijum sa pragom — šest uzastopnih dupliranih izvršnih
linija, ciklomatska složenost preko deset, dužina funkcije preko šezdeset linija.
Subjektivan stil, imenovanje i ukus u dokumentaciji izričito su isključeni.

**Kompromisi i pretnje.** Rad ne meri sposobnost modela da procenjuje kvalitet
koda i to ne tvrdi. Deo stvarne vrednosti pregleda koda ostaje van merenja.

**Odgovor od 30 sekundi.**
> Ako u istu meru stavite „program pada” i „funkcija je dugačka”, dobijete
> metriku koja nagrađuje brbljivost. Zato su primarni defekti — ispravnost,
> izvršavanje, performanse, bezbednost — jedino što ulazi u preciznost i odziv.
> Održivost se i dalje prikuplja i prikazuje korisniku, ali po konstrukciji ne
> dodiruje metriku, i dozvoljena je samo uz merljiv prag, na primer složenost
> preko deset. Rad zato ne tvrdi ništa o proceni kvaliteta koda.

**Verovatna potpitanja.**

- *Zar održivost nije važna?* Jeste, i zato se prikuplja i prikazuje. Nije
  merena jer za nju nemam referencu koja bi izdržala istu proveru.
- *Odakle pragovi?* Zamrznuti su pre anotacije, u uputstvu, tako da svaka ocena
  mora da ima merenje iza sebe.
- *Kako sprečavate da ipak uđu u metriku?* Predviđanje ih drži u zasebnoj listi
  koju evaluator ne čita; to je pokriveno testom.

---

## V.6 Pravilo internog ugovora programa

**Problem.** Za veći deo programa tekst zadatka nije sačuvan. Bez njega se ne sme
tvrditi „program ne radi ono što je traženo”. Ali doslovna primena tog pravila
oborila bi i očigledne slučajeve: aktivna stavka menija koja vodi u prazno telo
jeste defekt, bez obzira na to što tekst zadatka nedostaje.

**Odbačene alternative.**

| Alternativa | Zašto je odbačena |
|---|---|
| Zabraniti sve tvrdnje bez specifikacije | odbacila bi očigledne, dokazive defekte |
| Dozvoliti pretpostavke o nameri zadatka | otvara vrata izmišljanju zahteva; neodbranjivo |
| Rekonstruisati zadatke iz koda | rekonstrukcija bi bila pretpostavka predstavljena kao činjenica |
| Koristiti samo programe sa dostupnom specifikacijom | drastično smanjuje skup i menja njegov sastav |

**Zašto ovako.** Razlikuje se **spoljna specifikacija** (tekst zadatka) od
**internog ugovora** koji program sam iskazuje. Interni ugovor mogu da uspostave
samo tri stvari: konkretna aktivna stavka menija, eksplicitan tekst koji
korisniku obećava operaciju, i eksplicitna lokalna simetrija. Kada takav ugovor
postoji a funkcionalnost vodi u prazno telo ili `pass`, defekt je prihvatljiv i
**nezavisan je od specifikacije**, uz obavezno citiranje dokaza na tačnim
linijama. Kozmetički ispis, naslovi, neaktivne oznake i neodređeni komentari
ugovor **ne** uspostavljaju.

**Kompromisi i pretnje.** Ovo je najsuptilnije pravilo u radu i najosetljivije na
proširenje u praksi. Granica između „eksplicitna lokalna simetrija” i „verovatno
je zadatak tražio i ovo” zahteva disciplinu. Pravilo je zato uvedeno tek posle
pilota, kada je postalo jasno gde tačno uputstvo puca, i zamrznuto je pisano.

**Odgovor od 30 sekundi.**
> Tekst zadatka najčešće nije sačuvan, pa ne smem da tvrdim da program ne radi
> ono što je traženo. Ali program često sam kaže šta obećava: ako u meniju
> postoji aktivna opcija koja vodi u prazno telo, to je defekt bez obzira na
> zadatak. Zato razlikujem spoljnu specifikaciju od internog ugovora programa.
> Interni ugovor mogu da uspostave samo aktivna opcija, eksplicitno obećanje
> korisniku ili eksplicitna simetrija — nikad naslov, komentar ili
> pretpostavljena namera.

**Verovatna potpitanja.**

- *Nije li to i dalje pretpostavka?* Ne, jer dokaz mora da bude vidljiv na
  tačnim linijama u kodu i mora se citirati. Ako se ne vidi, defekt ne ulazi.
- *Zašto to niste imali od početka?* Zato što se pokazalo tek na pilotu. To je
  bila jedina dozvoljena revizija uputstva i posle nje je sve zamrznuto.
- *Ko proverava da se pravilo ne rasteže?* Kritičar i arbitraža; slepa provera
  autora je bila predviđena kao dodatna kontrola, ali nije izvršena (odeljak
  V.4). Formulacija u uputstvu izričito nabraja šta **ne** uspostavlja ugovor.

---

## V.7 Tri istraživačka pitanja, bez punog faktorijalnog plana

**Problem.** Faktori koji utiču na rezultat su najmanje četiri: model, strategija
upita, priprema ulaza i redukcija konteksta. Puna kombinacija daje 24 ćelije po
200 programa.

**Odbačene alternative.**

| Alternativa | Zašto je odbačena |
|---|---|
| Pun faktorijal, 24 ćelije | 4 800 izvršavanja na lokalnom hardveru; porodica testova prevelika za smislenu korekciju |
| Jedno pitanje (samo poređenje modela) | ne bi iskoristilo postojeću infrastrukturu i ne bi odgovorilo na praktična pitanja |
| Smanjiti skup na 50 programa da bi stao faktorijal | gubitak statističke snage tamo gde je najpotrebnija |
| Sva četiri faktora kao ravnopravna pitanja | ablacija ima premalo uzoraka da bi bila potvrdni test |

**Zašto ovako.** Svako pitanje menja **tačno jedan faktor**, a ostali su
zamrznuti. IP1 ima tri baseline ćelije, dok IP2 i IP3 prikazuju po šest uparenih
ćelija, ali iste tri baseline opservacije ne izvršavaju ponovo. Fizički primarni
plan zato ima devet jedinstvenih uslova, ne 15 poziva po uzorku. Redukcija
konteksta je namerno degradirana na ablaciju: izvršava se samo sidrišnim modelom,
samo nad uzorcima označenim kao kontekstom zahtevni, i izveštava se **izvan**
potvrdne porodice testova. Potvrdna porodica i dalje ima devet testova.

**Kompromisi i pretnje.** Interakcije se ne mere — na primer, da li statička
analiza pomaže više uz few-shot upit. To je izričito navedeno i predloženo kao
budući rad.

**Odgovor od 30 sekundi.**
> Pun faktorijal bi bio dvadeset četiri ćelije puta dvesta programa, što je i
> neizvodljivo lokalno i statistički loše — porodica testova bi bila toliko
> velika da bi korekcija pojela svaki nalaz. Zato svako pitanje menja tačno jedan
> faktor, a ostali su zamrznuti. Isti raw-zero baseline merim samo jednom i delim
> između tri unapred zaključana pogleda; stabilnost merim posebnim ponovljenim
> poduzorkom. Redukciju konteksta sam namerno spustio na
> ablaciju sa jednim modelom i izveštavam je izvan potvrdne porodice. Ostaje
> devet planiranih testova, unapred definisanih.

**Verovatna potpitanja.**

- *Ne propuštate li interakcije?* Da, i to je navedeno kao ograničenje i kao
  pravac budućeg rada.
- *Zašto je ablacija slabija?* Zato što ima mali broj uzoraka; tumači se opisno i
  ne ulazi u korekciju, da se ne bi predstavljala kao jača nego što jeste.
- *Ko garantuje da se plan nije menjao?* Konfiguracija se validira pre
  izvršavanja i odbija svaki plan koji ne odgovara zamrznutom dizajnu.

---

## V.8 Kriterijumi izbora tri modela

**Problem.** Izbor modela određuje šta se uopšte može zaključiti. Loše izabran
skup daje rezultat koji ne odgovara ni na jedno smisleno pitanje.

**Odbačene alternative.**

| Alternativa | Zašto je odbačena |
|---|---|
| Komercijalni servisi | predmet rada su modeli na sopstvenoj infrastrukturi; uz to se zatvoreni model menja bez najave, pa poređenje ne bi bilo ponovljivo |
| Modeli od 30B i više | ne staju na potrošačku mašinu koja je predmet rada |
| Tri modela iste porodice | merila bi se veličina, ne pristup |
| Tri opšta modela | ne bi bilo kontrole „specijalizovan naspram opšteg” |
| Deset modela | vreme izvršavanja i porodica testova rastu, a svaki pojedinačni nalaz slabi |

**Zašto ovako.** Kriterijumi su bili: (1) model mora da se izvršava na
infrastrukturi kojom se upravlja samostalno, na jednoj uobičajenoj mašini, jer je
to predmet rada; (2) veličine moraju biti uporedive, reda 7–8 milijardi
parametara, da poređenje ne bude poređenje veličina; (3) najmanje dve **različite
porodice** specijalizovane za kod, da nalaz ne zavisi od jednog proizvođača; (4)
tačno jedan opšti model iste veličine kao kontrola. Odatle
`qwen2.5-coder:7b`, `codellama:7b-instruct` i `llama3.1:8b`.

**Kompromisi i pretnje.** Zaključci ne govore ništa o većim ni o komercijalnim
modelima. Kvantizacija utiče na kvalitet, pa se tačna oznaka i sažetak beleže.
Modeli zastarevaju brzo, pa rad meri stanje na zabeleženi datum, ne trajno
svojstvo.

**Odgovor od 30 sekundi.**
> Kriterijuma je bilo četiri. Model mora da radi lokalno na običnoj mašini, jer
> je to cela poenta rada. Veličine moraju biti slične, oko sedam do osam
> milijardi parametara, da ne bih merio veličinu umesto pristupa. Uzeo sam dve
> različite porodice specijalizovane za kod, da nalaz ne zavisi od jednog
> proizvođača. I jedan opšti model iste veličine kao kontrolu. Zatvorene servise
> nisam razmatrao, jer se menjaju bez najave, pa poređenje ne bi bilo ponovljivo.

**Verovatna potpitanja.**

- *Zašto niste uporedili sa GPT-om ili sličnim?* Zato što su predmet rada modeli
  koji se izvršavaju na sopstvenoj infrastrukturi, i zato što se zatvoreni model
  menja bez najave, pa merenje ne bi bilo ponovljivo.
- *Šta ako je za godinu dana neki drugi model bolji?* Vrlo verovatno hoće. Zato
  beležim tačne oznake i sažetke i tvrdim samo za merene modele na merenom
  datumu.
- *Zašto sidrišni model za ablaciju baš taj?* Zato što je jedan od dva
  specijalizovana za kod i ablacija zahteva jedan fiksan model; izbor je
  zamrznut u konfiguraciji pre izvršavanja.

---

## V.9 Determinističko uparivanje uz ograničenu arbitražu

**Problem.** Model i referenca opisuju isti defekt različitim rečima, u
različitom opsegu linija. Pravilo koje odlučuje kada su to „isti defekt” određuje
sve brojeve u radu. Loše pravilo meri formulaciju, a ne detekciju.

**Odbačene alternative.**

| Alternativa | Zašto je odbačena |
|---|---|
| Poređenje po tekstu ili sličnosti opisa | meri stil pisanja, ne detekciju |
| Model-sudija odlučuje sve parove | najosetljiviji korak postaje neproverljiv |
| Greedy uparivanje po najboljem preklapanju | uvek daje broj, ali broj zavisi od redosleda obilaska |
| Uparivanje samo po liniji | kažnjava tačan nalaz opisan u susednoj kategoriji ili širem opsegu |
| Ručno uparivanje svega | 200 programa puta petnaest ćelija; neizvodljivo i nekonzistentno |

**Zašto ovako.** Kandidat se formira samo uz poklapanje kategorije **i**
preklapanje linija ili poklapanje simbola. Automatski se prihvataju isključivo
parovi jedinstveni sa obe strane. Sve ostalo — poklapanje samo po simbolu,
konflikt simbola, komponente više-na-više — **izlazi iz automatskog toka** kao
dvosmislen par. Simbol se izvodi iz apstraktnog sintaksnog stabla, a ne uzima od
modela, pa model ne dobija poen za pogađanje imena funkcije. Arbitraža sme samo
da prihvati ili odbije već formiran par i mora da očuva uparivanje jedan na
jedan; konačna tabela zahteva nula nerazrešenih parova.

**Kompromisi i pretnje.** Postupak sistematski **potcenjuje** modele: tačan
nalaz svrstan u susednu kategoriju broji se dvaput kao greška. Pristrasnost je u
smeru opreza i to je izričito navedeno. Arbitražu radi čovek koji zna koja
varijanta je proizvela predviđanje, pa je moguća nesvesna pristrasnost; predlog
za slepu arbitražu je naveden kao budući rad.

**Odgovor od 30 sekundi.**
> Ovo je najosetljivije mesto u radu, jer to pravilo određuje sve brojeve. Nisam
> hteo ni poređenje po tekstu, jer bi merilo stil pisanja, ni model-sudiju, jer
> bi najvažniji korak postao neproverljiv. Uparujem po kategoriji i lokaciji, i
> automatski prihvatam samo parove koji su jedinstveni sa obe strane. Sve
> dvosmisleno izlazi iz automatskog toka i mora da dobije zabeleženu odluku;
> tabela rezultata se ne sme prikazati dok nerazrešenih parova ima.

**Verovatna potpitanja.**

- *Zar ovo ne potcenjuje modele?* Da, i to je namerno. Bolje je grešiti na
  stranu opreza nego prijaviti bolji rezultat nego što jeste.
- *Ko odlučuje o dvosmislenim parovima?* Ja, ali samo prihvatanjem ili
  odbijanjem već formiranog para, uz zapis odluke i naknadnu proveru
  stratifikovanog podskupa.
- *Koliko takvih parova ima?* To je izmerena veličina koja se izveštava u tabeli;
  u konačnim rezultatima mora biti nula nerazrešenih.
- *Zašto simbol ne uzimate od modela?* Zato što bi model dobijao poen za
  pogađanje imena. Izvodim ga iz stabla koda na osnovu prijavljenih linija.

---

## V.10 Metrike i statistički postupak

**Problem.** Srednje vrednosti bez neizvesnosti navode na zaključke koje podaci
ne podržavaju, a devet poređenja bez korekcije skoro sigurno daje bar jedan lažan
nalaz.

**Odbačene alternative.**

| Alternativa | Zašto je odbačena |
|---|---|
| Samo srednje vrednosti | ne pokazuju da li je razlika stvarna |
| Neupareni t-test | zanemaruje da je isti program u obe ćelije; pretpostavlja normalnost |
| Samo *p*-vrednosti | ne govore o veličini razlike |
| Bez korekcije za devet testova | visoka verovatnoća lažnog otkrića |
| Bonferronijeva korekcija | konzervativnija od Holmove bez dobitka |
| Samo mikro metrike | sakrivaju da rezultat nose programi sa mnogo defekata |

**Zašto ovako.** Sva poređenja su uparena po programu. Izveštavaju se i mikro i
makro metrike, jer odgovaraju na različita pitanja. Interval poverenja se dobija
uparenim butstrepom sa zabeleženim semenom, test je dvostrani Wilcoxon jer je
raspodela F1-mere ograničena na `[0, 1]` i zgusnuta na krajevima, korekcija je
Holmova nad **unapred definisanom** porodicom od devet testova, a uz svaki test
ide veličina efekta. Uvedena je i stopa lažnih prijava na programima bez
defekata, jer je za praktičnu upotrebu to često važnije od odziva.

**Kompromisi i pretnje.** Snaga testa zavisi od broja uzoraka; mali efekti mogu
ostati neotkriveni, pa interval poverenja služi da pokaže šta podaci nisu mogli
da isključe. Izostanak značajnosti se nikada ne izveštava kao ekvivalentnost.

**Odgovor od 30 sekundi.**
> Sva poređenja su uparena, jer je isti program u obe ćelije. Za svaku razliku
> dajem butstrep interval poverenja sa zabeleženim semenom, dvostrani Wilcoxonov
> test jer raspodela F1 nije normalna, Holmovu korekciju nad devet unapred
> definisanih testova i veličinu efekta. Izveštavam i mikro i makro metrike, i
> posebno stopu lažnih prijava na programima bez defekata — jer alat koji stalno
> viče vuk gubi poverenje bez obzira na odziv.

**Verovatna potpitanja.**

- *Zašto neparametarski test?* Zato što je F1 po uzorku ograničen na nulu i
  jedinicu i zgusnut na krajevima; normalnost nije opravdana pretpostavka.
- *Zašto Holm, a ne Bonferroni?* Holm je uniformno moćniji uz istu kontrolu
  porodične greške.
- *Šta ako ništa nije značajno?* Onda je nalaz da nema dovoljno dokaza za
  razliku, uz interval poverenja koji pokazuje koje razlike podaci isključuju. To
  nije isto što i „modeli su jednaki”.
- *Da li ste birali testove posle uvida u podatke?* Ne. Porodica od devet testova
  je definisana u metodologiji pre izvršavanja, a ablacija je izričito izvan nje.

---

## V.11 Lokalno pokretanje modela i zamrzavanje verzije

**Problem.** Model koji se koristi kao merni instrument mora da bude isti danas i
za šest meseci. Model iza zatvorenog servisa menja se bez najave, pa merenje
prestaje da bude ponovljivo, a nalaz se ne može proveriti.

**Odbačene alternative.**

| Alternativa | Zašto je odbačena |
|---|---|
| Zatvoreni komercijalni servis | model se menja bez najave; merenje nije ponovljivo, a verzija se ne može zamrznuti ni verifikovati |
| Modeli koji ne staju na potrošačku mašinu | izlaze iz predmeta rada, koji su modeli na sopstvenoj infrastrukturi |
| Automatsko preuzimanje modela pri pokretanju | tokom višesatnog merenja mogla bi se tiho uvesti druga verzija |
| Sintetički kod umesto studentskog | izgubila bi se stvarna raspodela grešaka, što je poenta rada |

**Zašto ovako.** Ocenjivanje se izvršava preko izvršne sredine kojom se upravlja
samostalno, pa se model identifikuje oznakom i sažetkom sadržaja i merenje se
može ponoviti nad tačno istim artefaktom. Sistem namerno **odbija** da preuzme
nedostajući model umesto da ga tiho povuče usred merenja. Praktična posledica je
i da je alat upotrebljiv tamo gde slanje koda zatvorenom servisu nije opcija, ali
rad to ne predstavlja kao svoj doprinos.

**Napomena o podacima.** Korišćenje korpusa u istraživačke svrhe, uključujući
obradu na udaljenoj infrastrukturi, izričito je odobreno; odobrenje ne pokriva
redistribuciju i skup se ne objavljuje (poglavlje 4.10).
`[TODO: znati ko je odobrio, kada i na osnovu kog dokumenta, za slučaj pitanja.]`

**Kompromisi i pretnje.** Ograničenje na modele koji staju na uobičajen razvojni
računar je posledica predmeta rada. Pošto se skup ne objavljuje, nezavisna
replikacija nad istim podacima nije moguća; objavljuje se sve ostalo — kod,
šeme, upiti, konfiguracije, protokol i agregatni brojevi.

**Odgovor od 30 sekundi.**
> Model koji koristim kao merni instrument mora da bude isti i za šest meseci.
> Zatvoreni servis se menja bez najave, pa se merenje ne može ponoviti. Model koji
> sam pokrećem identifikujem oznakom i sažetkom sadržaja i merenje ponavljam nad
> tačno istim artefaktom. Zato sistem odbija da sam preuzme nedostajući model,
> umesto da usred merenja tiho povuče drugu verziju. Uz to, takav alat radi i tamo
> gde slanje koda spoljnom servisu nije opcija.

**Verovatna potpitanja.**

- *Da li je korišćenje ovih podataka odobreno?* Jeste, uključujući obradu na
  udaljenoj infrastrukturi. Odobrenje ne pokriva redistribuciju; skup se ne
  objavljuje i u radu se navode samo agregatni brojevi.
- *Mora li Ollama da radi na istoj mašini?* Ne. Adresa se zadaje konfiguracijom,
  pa izvršavanje može biti i na udaljenom hostu. To ne menja ugovore podataka ni
  evaluaciju, ali menja latenciju, pa se lokacija beleži uz rezultate.
- *Da li je RunPod novi eksperimentalni tretman?* Ne. To je samo finalna izvršna
  infrastruktura: svih devet uslova, stability podskup i ablacija koriste isti
  Secure Cloud RTX 4090 pod, image, modele i runtime; hardware smoke je neocenjen.
- *Zašto onda niste uporedili sa nekim velikim servisom?* Zato što su predmet
  rada modeli na sopstvenoj infrastrukturi i zato što poređenje sa modelom koji
  se menja bez najave ne bi bilo ponovljivo.

---

## V.12 Razdvajanje pozadinskog sloja i uređivača

**Problem.** Najlakše je napisati proširenje koje samo pozove model i prikaže
tekst. Tada bi logika pregleda živela u klijentu, ne bi se mogla testirati bez
uređivača, a verdikt bi zavisio od toga šta je model rekao u slobodnom tekstu.

**Odbačene alternative.**

| Alternativa | Zašto je odbačena |
|---|---|
| Sva logika u proširenju | netestabilno bez uređivača; naučni i proizvodni tok bi se pomešali |
| Model sam proizvodi verdikt | verdikt bi mogao da protivreči sopstvenoj listi defekata i ušao bi u merene podatke |
| Isti ugovor za merenje i za prikaz | prikaz bi zagadio naučni ugovor, ili bi merenje ograničilo prikaz |
| Prikaz sirovog izlaza modela | korisnik bi video nevalidiran sadržaj |
| Napisati drugi, sopstveni klijent uređivača | radni prototip već postoji spolja; kopija bi značila održavanje dve verzije istog koda |

**Zašto ovako.** Postoje tri odvojena ugovora: kompaktno predviđanje modela,
bogata referentna anotacija i model prikaza za uređivač. Klijent prima **već
validiran** model prikaza i ne sadrži nikakvu logiku pregleda. Verdikt je
**izveden** determinističkim adapterom iz liste dijagnostika, pa je uvek
konzistentan sa njom i ne postoji u podacima nad kojima se meri. Referenca nikada
ne ulazi u proizvodnu granu.

Sam klijent nije pisan iznova. Radni prototip proširenja postoji izvan ovog
repozitorijuma (`nDusanN/ai-code-review-extension`), a ovde se čuva samo
minimalan integracioni adapter (`apps/vscode-extension/`) koji taj prototip
usklađuje sa javnim ugovorima. Adapter je neutralan u odnosu na radni okvir: ne
uvozi interfejs uređivača, pa se proverava običnim testovima
(`npm run check`), i koristi istu generisanu šemu predviđanja, pa ugovor ne može
tiho da se razidje između dva jezika.

**Kompromisi i pretnje.** Više ugovora znači više koda i potrebu da se šeme drže
usklađene; zato se JSON Schema artefakti generišu iz modela i provera aktuelnosti
obara build. Granica prema prototipu znači i da deo demonstracije zavisi od
spoljnog repozitorijuma; ugrađivanje adaptera u prototip i snimci prikaza su
preostali koraci.

**Odgovor od 30 sekundi.**
> Klijent u uređivaču ne sadrži nikakvu logiku pregleda — dobija već validiran
> rezultat. Zbog toga se ceo pozadinski sloj testira bez uređivača, a promena
> modela ne dira klijent. Verdikt ne dolazi od modela nego se izvodi iz liste
> defekata, pa ne može da joj protivreči i ne postoji u podacima nad kojima
> merim. Sam prototip proširenja postoji kao zaseban projekat; u ovom
> repozitorijumu držim samo minimalan integracioni adapter, jer druga kopija
> klijenta ne bi bila doprinos nego dupli posao.

**Verovatna potpitanja.**

- *Zašto model ne daje verdikt?* Zato što bi to bio četvrti, nekontrolisani izlaz
  koji može da protivreči listi defekata — i pojavio bi se u naučnim podacima.
- *Zašto tri odvojene šeme?* Zato što su tri različita zadatka: od malog modela
  ne mogu tražiti bogat zapis sa verifikacijom, a od reference ne mogu tražiti
  kompaktnost.
- *Zašto proširenje nije u ovom repozitorijumu?* Zato što već postoji kao radni
  prototip u zasebnom projektu. Ovde je samo integraciona granica, koja se može
  testirati nezavisno; duplirati klijent značilo bi održavati dve verzije.
- *Kako znate da se ugovor ne razilazi između Pythona i TypeScripta?* Adapter
  uvozi istu generisanu JSON šemu, a `python scripts/export_schemas.py --check`
  obara build ako izvezena šema zaostane za modelom.

---

## V.13 Pitanja na koja je tačan odgovor „nije mereno”

Ova pitanja se očekuju. Odgovor je uvek isti oblik: **šta jeste mereno, zašto to
nije, i gde bi se to merilo.**

| Pitanje | Tačan odgovor |
|---|---|
| Koliko je alat pomogao studentima? | Nije mereno. To zahteva studiju sa ispitanicima i odobrenje; naveden je kao budući rad (10.4). |
| Da li je bolji od nastavnika? | Nije mereno. Nema ljudske reference ni nad celim skupom ni nad podskupom; poređenje sa više nastavnika je predlog budućeg rada. |
| Koliko se referenca slaže sa čovekom? | Nije mereno. Planirana slepa provera 30 programa nije izvršena (V.4, 4.8); `human_audit_status: not_performed`. |
| Kako se ponaša na C++ ili Javi? | Nije mereno. Rad je ograničen na Python (8.4). |
| Šta bi dao model od 70 milijardi parametara? | Nije mereno. Ograničenje je lokalno izvršavanje (V.8). |
| Koliko je bolji od običnog lintera? | Nije direktno poređeno. Statička analiza je korišćena kao dodatni ulaz u IP3, ne kao takmac. |
| Koliko troši struje? | Nije mereno. Predloženo u 10.4. |
| Da li bi radilo u produkciji na velikim projektima? | Nije mereno. Skup su kratki do srednji studentski programi. |
| Koliko je tačan u apsolutnom smislu? | Meri se slaganje sa mašinski potpomognutom referencom, ne apsolutna ispravnost (4.11). |

---

## V.14 Najopasnija pitanja i kako ih preduhitriti

Bolje je ova ograničenja izgovoriti sam nego ih braniti pod pritiskom.

| # | Pitanje | Preduhitriti tako što se u izlaganju kaže |
|---:|---|---|
| 1 | „Vaša referenca je napravljena veštačkom inteligencijom — čemu onda merenje?” | Već u opisu skupa reći „mašinski potpomognut referentni skup arbitriran sa tri modela”, objasniti tri uloge i **sam** navesti da planirana slepa provera 30 programa nije izvršena, pa mere pouzdanosti u odnosu na čoveka nema. |
| 2 | „Kako znate da nema curenja?” | Pokazati da je disjunktnost mašinska provera na tri mesta, a ne obećanje, i da postupak pada zatvoreno. |
| 3 | „Zašto se rezultati ne mogu proveriti?” | Sam reći da skup podataka nije javan i da se ne redistribuira, i odmah navesti šta jeste javno: kod, šeme, upiti, konfiguracije, protokol, agregatni brojevi. |
| 4 | „Ovo je samo poziv API-ja.” | Naglasiti da je težina rada u postupku merenja: uparivanje koje odbija da pogađa, zamrznut plan koji pada, kontrola curenja, statistika sa korekcijom. |
| 5 | „Proširenje nije u repozitorijumu.” | Reći to prvi, uz jasno razgraničenje: radni prototip postoji kao zaseban projekat, ovde je minimalan integracioni adapter sa sopstvenim testovima, a duplirani klijent bi bio dupli posao, ne doprinos. |
| 6 | „Zašto tako mali modeli?” | Objasniti da je lokalno izvršavanje polazno ograničenje, a ne propust, i da iz njega sledi veličina. |
| 7 | „Rezultati su slabi.” | `[REZULTAT: ako se to pokaže, odgovor je da je nalaz o granicama malih lokalnih modela jednako validan naučni nalaz kao i pozitivan, pod uslovom da je postupak korektan. Ne popravljati postupak posle viđenja rezultata.]` |
| 8 | „Da li ste menjali metodologiju posle rezultata?” | Pokazati da su verzije zamrznute i zabeležene i da konfiguracija odbija plan koji im ne odgovara. |

---

## V.15 Kratka usmena okosnica izlaganja

Redosled koji prirodno vodi kroz odbranu, oko sedam minuta:

1. **Problem** — pregled koda je skup; u nastavi ga nema dovoljno; testovi ne
   objašnjavaju zašto je program pogrešan. (V.0)
2. **Ograničenje** — merenje mora biti ponovljivo, pa model mora da bude zamrznut
   i proverljiv; odatle modeli na sopstvenoj infrastrukturi i njihova veličina.
   (V.11, V.8)
3. **Teško je merenje, ne povezivanje** — nema reference, uparivanje je
   netrivijalno, curenje je nevidljiva greška. (V.2, V.9, V.1)
4. **Kako sam napravio referencu** — tri uloge, arbitraža, zamrzavanje; i
   izostanak slepe provere, izgovoren sam. (V.3, V.4)
5. **Šta merim i kako** — tri pitanja, jedan faktor po pitanju, uparena
   statistika sa korekcijom. (V.7, V.10)
6. **Šta sam napravio** — pozadinski sloj, zatvoreni otkazi, ugovori podataka,
   integraciona granica prema prototipu uređivača. (V.12)
7. **Šta sam našao** — `[REZULTAT]`.
8. **Šta ovo ne dokazuje** — granice zaključaka, izgovorene same. (V.13, V.14)

Poslednja tačka se ne preskače. Ona je najjači deo odbrane.
