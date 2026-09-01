# 1. Uvod

## 1.1 Motivacija

Pregled koda je jedna od retkih praksi u razvoju softvera koja istovremeno
otkriva defekte, prenosi znanje i održava zajedničko vlasništvo nad sistemom.
Empirijska istraživanja modernog pregleda koda pokazuju, međutim, da očekivanja
i stvarni ishodi ne moraju da se poklope: iako učesnici od pregleda prvenstveno
očekuju pronalaženje grešaka, veliki deo komentara odnosi se na održivost i
razumljivost, a sam proces je vremenski skup jer zahteva pažnju iskusnih
inženjera [1]{bacchelli2013}.

U nastavnom kontekstu taj trošak je izraženiji. Kurs sa nekoliko stotina
studenata generiše nekoliko stotina programa po zadatku, a povratna informacija
mora da bude i brza i konzistentna da bi imala pedagošku vrednost. Ručni pregled
je ograničen brojem asistenata; automatsko testiranje daje samo binarnu ocenu
prolaza i ne objašnjava *zašto* je program pogrešan, niti primećuje defekte koje
zadati testovi ne aktiviraju.

Veliki jezički modeli (engl. *large language model*, LLM) obećavaju da popune tu
prazninu: mogu da čitaju proizvoljan kod, da opišu problem prirodnim jezikom i da
predlože ispravku. Sistematski pregledi literature o primeni jezičkih modela u
softverskom inženjerstvu potvrđuju brzo širenje ovakvih primena, ali i
nedoslednost evaluacionih postupaka među radovima [2]{hou2024}.

Zašto onda **lokalni** modeli, a ne servis? Prvi razlog je **ponovljivost**:
modeli dostupni preko servisa menjaju se bez najave, pa merenje izvršeno danas ne
mora biti reproducibilno za nekoliko meseci. Lokalno instaliran model
identifikuje se oznakom i sažetkom sadržaja (engl. *digest*), pa se isto merenje
može ponoviti nad tačno istim artefaktom [3]{ollama}. Drugi je **primenljivost**:
mnogi timovi i ustanove ne mogu ili ne žele da svoj kod šalju zatvorenom servisu,
pa je alat koji radi na sopstvenoj infrastrukturi upotrebljiv i tamo gde servis
nije opcija. Treći je **cena i dostupnost**: pregled stotina programa po zadatku,
bez naplate po pozivu i bez zavisnosti od mreže.

Predmet ovog rada zato nisu jezički modeli uopšte, nego mali modeli koji se
izvršavaju na sopstvenoj infrastrukturi, veličine koja staje na uobičajen
razvojni računar.

## 1.2 Definicija problema

Otvoreno pitanje nije da li lokalni model *može* da proizvede tekst koji liči na
pregled koda — može. Pitanje je da li taj tekst sadrži **objektivno branjive
defekte na tačnim lokacijama**, u meri koja opravdava upotrebu, i da li se ta
mera može izmeriti postupkom koji je ponovljiv i otporan na samoobmanu.

Merenje je ovde teže od izgradnje sistema, iz tri razloga.

1. **Ne postoji referentna istina.** Studentski programi nisu anotirani, a
   tekstovi zadataka su često nedostupni, pa se deo mogućih tvrdnji o
   ispravnosti ne može braniti bez specifikacije.
2. **Uparivanje je netrivijalno.** Model i referentna anotacija mogu opisati isti
   defekt različitim rečima, u različitom opsegu linija i različitom nivou
   apstrakcije. Naivno uparivanje po tekstu proizvodi metriku koja meri
   formulaciju umesto detekcije.
3. **Postoji rizik curenja podataka.** Ako se isti programi koriste i za
   podešavanje uputstava ili primera u upitu i za konačno ocenjivanje, rezultat
   je optimistički pristrasan.

Rad zato tretira konstrukciju referentnog skupa, algoritam uparivanja i
statistički postupak kao ravnopravan deo doprinosa, a ne kao pomoćni korak.

## 1.3 Cilj i doprinosi rada

Cilj rada je da se pod kontrolisanim i zamrznutim uslovima izmeri sposobnost tri
mala, lokalno pokrenuta jezička modela da detektuju primarne defekte u
studentskim Python programima, i da se isti mehanizam predstavi kao upotrebljiv
alat u razvojnom okruženju.

Doprinosi rada su:

1. **Privatni referentni skup** od 200 sintaksno ispravnih studentskih Python
   programa sa disjunktnim kalibracionim skupom od 15 programa, sa strogim
   kontrolama curenja podataka zasnovanim na SHA-256 sažecima.
2. **Zamrznut protokol anotacije** u tri koraka — predlog, nezavisna kritika,
   arbitraža nerešenih slučajeva — sa potpunom evidencijom porekla svake odluke,
   koji proizvodi *mašinski potpomognut referentni skup arbitriran sa tri
   modela*, izričito različit od ljudske referentne istine. Zamrznuta referenca
   korišćena za scoring ima `human_audit = null` u svih 200 zapisa i ne
   predstavlja nezavisnu ljudsku proveru na nivou pojedinačnog nalaza; to je
   navedeno kao ograničenje doprinosa, a ne prećutano (poglavlja 4.8 i 4.11).
3. **Deterministički evaluator** koji upoređuje kategoriju i lokaciju defekta i
   koji **odbija da tiho pretvori dvosmislen slučaj u tačno pozitivan**;
   dvosmisleni parovi se izdvajaju za evidentiranu arbitražu, a konačna tabela
   rezultata zahteva da ih ne bude.
4. **Kontrolisano poređenje** tri lokalna modela, dve strategije upita i dva
   načina pripreme ulaza, uz uparenu statističku analizu sa intervalima
   poverenja, korekcijom za višestruko testiranje i veličinom efekta.
5. **Proizvodna komponenta**: ugovor prikaza za proširenje razvojnog okruženja,
   izveden isključivo iz validiranog izlaza modela i namerno odvojen od naučnog
   ugovora podataka.

## 1.4 Granice rada

Rad namerno ne pokušava sledeće. Ne poredi lokalne modele sa komercijalnim
servisima: predmet rada su modeli koji se izvršavaju na sopstvenoj
infrastrukturi, a zatvoreni servisi se menjaju bez najave, pa poređenje ne bi
bilo ponovljivo. Ne meri
pedagoški efekat alata na studente, jer bi to zahtevalo zasebnu studiju sa
ljudskim ispitanicima. Ne obučava niti dodatno podešava modele; svi modeli se
koriste kakvi jesu. Ne tvrdi da su programi označeni kao ispravni zaista bez
greške — tvrdi samo da pod primenjenim protokolom defekt nije pronađen.

## 1.5 Struktura rada

Poglavlje 2 uvodi problem i teorijske osnove: pregled koda, granice statičke
analize, jezičke modele i merenje detekcije defekata. Poglavlje 3 pozicionira rad
u odnosu na srodna istraživanja. Poglavlje 4 opisuje konstrukciju skupa podataka
i protokol anotacije, uključujući poreklo podataka i režim korišćenja. Poglavlje 5 definiše
istraživačka pitanja, hipoteze, metrike i statistički plan. Poglavlje 6 opisuje
implementaciju i arhitekturu sistema, sa izabranim implementacionim izazovima i
isečcima koda. Poglavlje 7 iznosi mernu platformu i rezultate. Poglavlje 8 sadrži
diskusiju i pretnje validnosti. Poglavlje 9 prikazuje način korišćenja sistema i
studiju slučaja. Poglavlje 10 sažima zaključke i budući rad.
