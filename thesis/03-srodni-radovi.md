# 3. Srodni radovi

Ovo poglavlje pozicionira rad u odnosu na četiri linije istraživanja:
automatizaciju pregleda koda pre pojave velikih jezičkih modela, jezičke modele
specijalizovane za kod, evaluaciju takvih modela i njihovu primenu na sam pregled
koda. Poglavlje se zatvara eksplicitnom razlikom u odnosu na postojeće radove.

## 3.1 Automatizacija pregleda koda pre jezičkih modela

Prvi talas automatizacije oslanjao se na determinističku statičku analizu i na
statističko rudarenje istorije promena. Ovi pristupi su reproducibilni i jeftini,
ali su vezani za unapred definisana pravila ili za obrasce koji su dovoljno česti
u podacima. Njihovo ograničenje je već opisano u poglavlju 2.2: pokrivenost
stvarnih defekata je delimična, a preklapanje između alata malo [5]{habib2018}.

Za ovaj rad relevantno je da su takvi alati **komplementarni**, a ne konkurentni
jezičkim modelima; upravo zato se u trećem istraživačkom pitanju izlaz statičke
analize koristi kao dodatni ulazni kontekst, a ne kao osnova za poređenje.

## 3.2 Jezički modeli specijalizovani za kod

Modeli obučavani ili dodatno podešavani nad izvornim kodom čine zasebnu granu
razvoja. Za ovaj rad su neposredno relevantni upravo oni modeli koji se ocenjuju:

- **Code Llama** je porodica otvorenih modela za kod izvedenih iz Llama osnove,
  sa varijantama prilagođenim praćenju uputstava [7]{roziere2023};
  u ovom radu se koristi varijanta `codellama:7b-instruct`.
- **Qwen2.5-Coder** je novija porodica modela specijalizovanih za kod, dostupna u
  više veličina [8]{hui2024}; u ovom radu se koristi `qwen2.5-coder:7b`.
- **Llama 3.1** je opšta porodica modela, koja u ovom radu služi kao kontrola
  „model koji nije specijalizovan za kod” [9]{grattafiori2024}; koristi se
  `llama3.1:8b`.

Sva tri izvora su tehnički izveštaji objavljeni kao preprinti i tako su i
označeni u spisku literature. Oni se ovde koriste kao **primarna dokumentacija
ocenjivanih artefakata**, a ne kao dokaz o performansama; tvrdnje o kvalitetu u
ovom radu potiču isključivo iz sopstvenog merenja.

Oznake su proverene u zamrznutom Ollama runtime-u. Sažeci konkretnih artefakata
su `dae161...f4364` za Qwen, `8fdf8...225f` za CodeLlamu i
`46e0c...666e` za Llamu; pune vrednosti su u tabeli 7.1 i manifestu rezultata.

## 3.3 Evaluacija modela nad kodom

Uporedo sa modelima razvijala se i kritika načina na koji se oni ocenjuju.
Istraživanja evaluacije generisanja koda pokazuju da referentni skupovi sa
nedovoljno strogim proverama precenjuju sposobnosti modela i da pooštravanje
provere menja poredak modela [10]{liu2023}. Iako se taj rad bavi generisanjem, a
ne pregledom koda, njegova metodološka pouka direktno se primenjuje ovde:
**strogost evaluacionog postupka može da promeni zaključak jednako koliko i izbor
modela**.

Sistematski pregledi primene jezičkih modela u softverskom inženjerstvu beleže
istu tendenciju na nivou oblasti — brz rast broja radova uz nedoslednu
metodologiju merenja i nedovoljno izveštavanje o uslovima eksperimenta
[2]{hou2024}.

Iz ove linije rada preuzete su tri konkretne mere: unapred zamrznut evaluacioni
postupak, izveštavanje intervala poverenja i veličine efekta umesto samih
srednjih vrednosti, i eksplicitno beleženje svih uslova merenja (poglavlja 5.10 i
5.11).

## 3.4 Jezički modeli u pregledu koda

Najbliža linija radova primenjuje modele obučene nad velikim skupovima
istorijskih pregleda koda na zadatke kao što su predviđanje potrebe za promenom,
generisanje komentara recenzenta i predlaganje izmene [11]{li2022}. Ti radovi
koriste javne repozitorijume i stvarne komentare recenzenata kao referencu.

Postoje tri razlike u odnosu na postavku ovog rada.

1. **Priroda reference.** Komentar ljudskog recenzenta iz repozitorijuma je
   *ono što je neko rekao*, a ne nužno objektivno branjiv defekt. Ovaj rad
   referencu gradi po unapred definisanoj taksonomiji i zahteva dokaz vezan za
   kod, verifikaciju i obrazloženje težine (poglavlje 4.4).
2. **Domen.** Studentski programi nisu industrijski kod: nemaju istoriju promena,
   testove ni recenzentske komentare, često nemaju dostupnu specifikaciju, a
   greške su drugačije raspodeljene.
3. **Režim izvršavanja.** Navedeni radovi po pravilu koriste modele na
   infrastrukturi velikih razmera. Ovaj rad je ograničen na modele veličine koja
   staje na uobičajen razvojni računar i koji se pokreću na sopstvenoj
   infrastrukturi.

## 3.5 Pozicioniranje ovog rada

Rad se ne takmiči sa velikim industrijskim studijama po obimu podataka niti sa
tehničkim izveštajima po veličini modela. Njegov doprinos je u kombinaciji koja u
pregledanoj literaturi nije uobičajena:

| Aspekt | Uobičajeno u srodnim radovima | U ovom radu |
|---|---|---|
| Izvršavanje modela | udaljena infrastruktura ili zatvoren servis | mali modeli na sopstvenoj infrastrukturi, sa zamrznutom i proverljivom verzijom |
| Referenca | postojeći komentari recenzenata ili testovi | namenski konstruisan skup po zamrznutoj taksonomiji |
| Poreklo reference | često neopisano | zabeleženo po fazi, modelu i verziji upita |
| Uparivanje predviđanja i reference | tekstualno ili od strane modela-sudije | determinističko, sa izdvajanjem dvosmislenih parova |
| Odnos prema dvosmislenosti | tiho razrešenje | eksplicitna arbitraža, obavezna pre konačne tabele |
| Kontrola curenja | retko eksplicitna | disjunktne podele sa proverom po SHA-256 |
| Statistika | srednje vrednosti | upareni testovi, intervali poverenja, korekcija, veličina efekta |
| Ishod | model ili skup podataka | studija **i** alat sa odvojenim ugovorom podataka |

Rad, dakle, ne odgovara na pitanje „koliko je jezički model dobar u pregledu
koda uopšte”, nego na uže i proverljivije pitanje: **koliko su tri konkretna
lokalna modela, pod zamrznutim uslovima i uz protokol koji ne skriva
dvosmislenost, sposobna da nađu objektivno branjive defekte u studentskim Python
programima.**

Završna pretraga naslova i sažetaka do 31. avgusta 2026. nije identifikovala rad
sa istom kombinacijom lokalno izvršavanih otvorenih modela, studentskog Python
koda, issue-level reference i poređenja upita/statičkog konteksta. To nije dokaz
da takav rad ne postoji: rezultat pretrage zavisi od indeksiranih baza i
izabranih ključnih reči, pa se doprinos ovde ne zasniva na tvrdnji o apsolutnoj
novini.
