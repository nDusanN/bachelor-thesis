# 2. Problem i teorijske osnove

## 2.1 Pregled koda kao proces obezbeđenja kvaliteta

Pregled koda je sistematsko čitanje tuđeg koda sa ciljem da se pre integracije
uoče defekti, rizici i odstupanja od dogovorenih praksi. Za razliku od
testiranja, koje proverava ponašanje na konačnom skupu ulaza, pregled se oslanja
na razumevanje namere i može da uoči defekt koji nijedan postojeći test ne
aktivira.

Empirijska istraživanja modernog, alatom podržanog pregleda koda pokazuju
raskorak između motivacije i ishoda: pronalaženje defekata je najčešće navedeni
razlog za pregled, dok se u praksi znatan deo komentara odnosi na razumljivost i
održivost, a prenos znanja se pojavljuje kao značajan sporedni efekat
[1]{bacchelli2013}. Za ovaj rad iz toga slede dve posledice.

Prvo, **detekcija defekata i procena održivosti su različiti zadaci** i ne smeju
da se mere istom metrikom. Rad ih zato razdvaja na *primarne defekte*, koji ulaze
u ocenjivanje, i *sekundarne nalaze održivosti*, koji se prikupljaju ali se ne
boduju (poglavlja 4.4 i 4.5).

Drugo, **kvalitet pregleda zavisi od konteksta koji recenzent ima**. Ljudski
recenzent zna namenu sistema, konvencije tima i tekst zadatka. Model u ovom radu
po pravilu nema tekst zadatka, pa se skup tvrdnji koje sme da izrekne mora
odgovarajuće ograničiti (poglavlje 4.3).

## 2.2 Automatizacija pregleda koda i granice statičke analize

Statička analiza je najzrelija automatizacija pregleda koda. Alati tipa lintera
grade apstraktno sintaksno stablo i primenjuju unapred definisana pravila, bez
izvršavanja programa. Za Python se u ovom radu koristi `pylint`, koji prijavljuje
greške, sumnjive konstrukcije i odstupanja od konvencija, uz mogućnost
selektivnog isključivanja klasa poruka [4]{pylint}.

Prednost statičke analize je determinizam: isti ulaz uvek daje isti izlaz, pa je
rezultat trivijalno reproducibilan. Ograničenje je što ovakvi alati detektuju
samo one klase defekata za koje postoji unapred napisano pravilo. Empirijske
studije pokazuju da statički detektori grešaka pronalaze samo mali deo stvarnih
defekata u realnim programima i da se skupovi defekata koje različiti alati
otkrivaju međusobno slabo preklapaju [5]{habib2018}.
Pošto se ovde prenosi kvalitativni zaključak studije, a ne njena stopa za
pojedinačan alat i korpus, ne navodi se izdvojen procenat van originalnog
konteksta.

Semantički defekti koji su u fokusu ovog rada — pogrešan rezultat, pogrešno
obrađena granična vrednost, izostavljeno obavezno ponašanje, netermininacija —
po pravilu izmiču pravilima lintera, jer zahtevaju razumevanje namere programa,
a ne samo njegove strukture.

Ova komplementarnost direktno motiviše treće istraživačko pitanje (poglavlje
5.1): ako statička analiza pouzdano vidi jednu klasu problema, a jezički model
drugu, da li dodavanje izlaza statičke analize u ulaz modela poboljšava detekciju
ili samo unosi šum?

## 2.3 Veliki jezički modeli i učenje iz konteksta

Veliki jezički modeli su neuronske mreže obučene da predviđaju naredni token nad
velikim korpusima teksta i izvornog koda. Model ne izvršava program i nema pristup
rezultatu izvršavanja; on nad kodom operiše kao nad nizom tokena, oslanjajući se
na statističke pravilnosti naučene tokom obuke.

Za ovaj rad su značajna dva svojstva.

**Učenje iz konteksta.** Model može da promeni ponašanje na osnovu primera
navedenih u samom upitu, bez izmene parametara. Razlikuju se režim *bez primera*
(engl. *zero-shot*), u kome upit sadrži samo uputstvo, i režim *sa nekoliko
primera* (engl. *few-shot*), u kome upit sadrži i demonstracije željenog ulaza i
izlaza [6]{brown2020}. Ovo je direktna osnova drugog istraživačkog pitanja.

**Osetljivost na dužinu i sastav konteksta.** Ulaz modela je ograničen prozorom
konteksta, a relevantnost informacija u dugačkom ulazu nije uniformna. Studentski
programi često sadrže veliku količinu šablonskog koda — ispis menija, formatiranje
i ponovljene rutine za unos — koji ne nosi informaciju o defektu. Otuda ablaciona
studija u kojoj se ulaz redukuje uz očuvanje originalnih koordinata linija
(poglavlje 5.5).

Dva svojstva su ograničenja koja rad mora da tretira eksplicitno. Model može da
proizvede uverljiv, ali netačan nalaz; i model nije determinističan po
konstrukciji. Prvo se rešava evaluacionim protokolom (poglavlje 5.7), drugo
fiksiranjem temperature i semena i merenjem ponovljivosti (poglavlje 5.9).

## 2.4 Lokalna inferencija i kvantizacija

Lokalna inferencija znači da se model izvršava na korisnikovom računaru, bez
mrežnog poziva ka spoljnom servisu. Ollama je izvršna sredina koja preuzima,
skladišti i pokreće modele lokalno i izlaže ih preko lokalnog HTTP servisa
[3]{ollama}.

Tri posledice su bitne za ovaj rad:

1. **Nezavisnost od zatvorenog servisa.** Model radi bez poziva ka trećoj
   strani, pa je alat upotrebljiv i tamo gde slanje koda spolja nije opcija. To
   je glavni praktični razlog za lokalno pokretanje modela.
2. **Zamrzavanje verzije.** Lokalno instaliran model se identifikuje oznakom i
   sažetkom sadržaja, pa se merenje može ponoviti nad tačno istim artefaktom.
   Sistem u ovom radu odbija da pokrene eksperiment ako traženi model nije već
   instaliran, umesto da ga tiho preuzme (poglavlje 6.4.5).
3. **Cena resursa.** Modeli veličine reda 7–8 milijardi parametara po pravilu se
   izvršavaju u kvantizovanom obliku, gde su težine predstavljene manjim brojem
   bita radi smanjenja potrebne memorije. Kvantizacija utiče na kvalitet izlaza,
   pa se tačna oznaka modela mora zabeležiti (poglavlje 5.11).

Izvršna sredina se ne mora nalaziti na istoj mašini: adresa se zadaje
konfiguracijom, pa je moguće i izvršavanje na udaljenom hostu. Koja je postavka
korišćena mora biti zabeležena, jer latencija i propusnost važe samo za nju
(poglavlje 5.4).

## 2.5 Strukturirani izlaz i ugovor šeme

Slobodan tekst nije merljiv bez dodatnog tumačenja. Da bi izlaz modela bio
uporediv sa referentnom anotacijom, u ovom radu se od modela zahteva JSON objekat
propisane strukture, a zahtev se dodatno sprovodi ograničavanjem generisanja na
šemu na nivou izvršne sredine (poglavlje 6.4.1).

Rad razlikuje tri odvojena ugovora podataka i to razdvajanje smatra
metodološkim, a ne implementacionim izborom:

| Ugovor | Namena | Ko ga proizvodi |
|---|---|---|
| predviđanje (`review-prediction-v1.0.0`) | kompaktan izlaz ocenjivanog modela | lokalni model |
| referentna anotacija (`reference-annotation-v1.0.0`) | bogat zapis defekta sa dokazima i poreklom | protokol anotacije |
| prikaz proizvoda (`vscode-review-view-v1.0.0`) | dijagnostike i verdikt za korisnički interfejs | adapter, iz validiranog predviđanja |

Ključna posledica: ocenjivani model **ne proizvodi verdikt**. Verdikt je izveden,
determinističan i pripada isključivo proizvodnom sloju, pa ne može da zagadi
naučnu metriku.

## 2.6 Merenje kvaliteta detekcije defekata

Detekcija defekata se meri kao zadatak pronalaženja, sa tri osnovne veličine po
uzorku: broj tačno pozitivnih (TP), lažno pozitivnih (FP) i lažno negativnih (FN)
nalaza. Iz njih slede preciznost, odziv i njihova harmonijska sredina, F1-mera.

Za ovaj rad relevantne su tri metodološke odluke.

**Mikro naspram makro agregacije.** Mikro metrike sabiraju TP, FP i FN preko svih
uzoraka pre računanja odnosa, pa im dominiraju programi sa mnogo defekata. Makro
metrike računaju vrednost po uzorku pa uzimaju aritmetičku sredinu, pa svaki
program ima jednaku težinu. Rad izveštava obe (poglavlje 5.8).

**Konvencija za programe bez defekata.** Program za koji referenca ne sadrži
nijedan defekt i za koji model ne prijavi nijedan defekt tretira se kao ispravan
ishod sa vrednošću 1; svaka prijava na takvom programu daje odziv i F1 jednake
nuli. Bez ove konvencije programi bez defekata bi bili nedefinisani, a lažne
prijave nekažnjene.

**Uparivanje pre metrike.** Pre nego što se bilo šta prebroji, mora da postoji
pravilo koje odlučuje kada predviđanje i referentni defekt opisuju *isti* defekt.
To pravilo je u ovom radu determinističko i namerno konzervativno: slučajevi koje
ne može da razreši ne postaju tiho tačno pozitivni, već se izdvajaju za
evidentiranu arbitražu (poglavlje 5.7). Ova odluka je najvažniji pojedinačni
element konstrukcione validnosti rada (poglavlje 8.2).
