# 8. Diskusija i pretnje validnosti

## 8.1 Tumačenje nalaza

`[REZULTAT: diskusija se piše tek nakon popunjavanja poglavlja 7. Struktura koja
se popunjava data je ispod; okvir se ne menja, popunjavaju se samo nalazi.]`

Diskusija se organizuje po istraživačkim pitanjima, i za svako odgovara na četiri
pitanja istim redom:

1. **Šta je izmereno?** Konkretan broj sa uputom na tabelu.
2. **Da li je razlika značajna posle korekcije?** Sirova i Holmova *p*-vrednost,
   interval poverenja i veličina efekta.
3. **Šta to znači u praksi?** Prevod razlike u posledicu za korisnika alata, ne u
   tvrdnju o sposobnosti modela uopšte.
4. **Šta ovaj nalaz ne dokazuje?** Eksplicitno ograničenje.

Četvrta stavka je obavezna za svaki nalaz i nije stilski dodatak.

## 8.2 Validnost konstrukta

*Da li se meri ono što se tvrdi da se meri?*

### Referenca nije ljudska referentna istina i nema ljudsku proveru

Najozbiljnija pretnja konstruktu, i posle izostanka slepe provere ozbiljnija
nego što je bila planirana. Predloge, kritiku i arbitražu proizvode jezički
modeli (poglavlje 4.6). Planirana slepa provera autora nad 30 programa **nije
izvršena** (poglavlje 4.8), pa je udeo ljudski proverenih programa **0 %**. Ako
predlagač i kritičar dele sistematsku slepu tačku, ona ostaje u referenci i
model koji tu istu klasu defekata takođe propušta biće **nagrađen** za propust.

*Ublažavanje:* dve različite porodice modela u ulogama predlagača i kritičara;
obavezan nezavisan popis kritičara pre nego što vidi predloge; treći model samo
za sporne slučajeve; zatvorena taksonomija sa obaveznim dokazom vezanim za kod;
potpuno zabeleženo poreklo, uključujući 21 odbačenog kandidata. Sve to su mere
**unutrašnje doslednosti protokola**; nijedna od njih nije spoljna provera u
odnosu na jezičke modele.

*Preostali rizik:* nije uklonjen i, za razliku od prvobitnog plana, **nije ni
izmeren**. Bez slepe provere ne postoji gornja granica ni procena stope
ispravki, pa se veličina ove pretnje može opisati samo kvalitativno. Rezultati
se moraju čitati kao slaganje sa ovom referencom pod ovim protokolom, nikada kao
apsolutna tačnost. Ovo se navodi uz svaku tabelu u poglavlju 7.

### Metrika meri lokaciju i kategoriju, ne razumevanje

Uparivanje se oslanja na poklapanje kategorije i preklapanje linija ili simbola
(poglavlje 5.7). Model koji tačno opiše defekt, ali ga svrsta u susednu
kategoriju, biće ocenjen kao promašaj — dvaput, kao lažno pozitivan i kao lažno
negativan.

*Ublažavanje:* normalizacija prihvaćenih sinonima kategorija; izdvajanje
dvosmislenih parova za arbitražu umesto tihog odbacivanja.

*Preostali rizik:* granični slučajevi između `correctness` i `runtime` ostaju
osetljivi. Ovo sistematski **potcenjuje** performanse, pa je pristrasnost u smeru
opreza, što se izričito navodi.

### F1-mera nije mera korisnosti

Visoka F1-mera ne znači da je alat koristan: deset tačnih nalaza uz dvadeset
lažnih verovatno je manje upotrebljivo od pet tačnih uz jedan lažni. Zato se
izveštavaju preciznost i odziv odvojeno i uvodi se stopa lažnih prijava na
programima bez defekata (poglavlje 5.8).

### Sekundarni nalazi su namerno isključeni

Odluka da održivost ne ulazi u ocenjivanje (poglavlje 4.5) štiti primarnu meru od
subjektivnosti, ali istovremeno znači da se **ne meri** deo posla koji ljudski
recenzenti stvarno rade [1]{bacchelli2013}. Rad zato ne tvrdi ništa o sposobnosti
modela da procenjuje kvalitet koda, samo o detekciji defekata.

## 8.3 Interna validnost

*Da li izmerena razlika potiče od faktora koji se menja?*

### Curenje podataka

Najveća pretnja jer bi **poboljšala** rezultat i ostala nevidljiva. Kontrole su
opisane u poglavlju 4.9 i implementirane kao zatvoreni otkazi (poglavlje 6.4.4),
a ne kao dokumentaciona pravila.

*Preostali rizik:* programi iz istog kursa mogu deliti obrasce rešenja, pa
kalibracioni primer može biti strukturno sličan ocenjivanom programu iako nije
identičan. Sličnost nije duplikat, ali povećava korist od primera. Ovo se navodi
kao ograničenje kod IP2.

### Nezamrznuti faktori

Ako bi se između izvršavanja promenio model, verzija `pylint`-a ili upit,
razlika bi se pripisala pogrešnom uzroku.

*Ublažavanje:* odbijanje pokretanja ako model nije instaliran (poglavlje 6.4.5);
validacija zamrznutog plana (poglavlje 6.4.6); beleženje sažetaka modela i
verzija u svakom redu rezultata.

*Preostali rizik:* verzija `pylint`-a mora biti ista za sva izvršavanja IP3.
Ovo trenutno nije mašinski osigurano.
`[TODO: zabeležiti verziju `pylint`-a pre početka IP3 i proveriti je ponovo posle
poslednjeg izvršavanja.]`

### Nedeterminizam izvršne sredine

Temperatura 0 i fiksno seme ne garantuju identičan izlaz na svim konfiguracijama.
*Ublažavanje:* ponovljivost se meri, a ne pretpostavlja (tabela 7.14); ako je
Žakarova sličnost manja od 1, to je nalaz koji se izveštava.

### Redosled i efekat obilaska

Uparivanje je nezavisno od redosleda po konstrukciji: kandidati se sortiraju, a
prihvataju se samo jedinstveni parovi (poglavlje 6.4.2). Iteracija po varijantama
ne utiče na rezultat jer su izvršavanja međusobno nezavisna.

### Arbitraža dvosmislenih parova

Ovde odlučuje čovek koji zna koja varijanta je proizvela koje predviđanje, pa je
moguća nesvesna pristrasnost u korist očekivanog ishoda.

*Ublažavanje:* arbitraža sme samo da prihvati ili odbije već formiran par, ne i
da stvori novi; svaka odluka se beleži; stratifikovan podskup se ponovo
proverava.

*Preostali rizik:* nije eliminisan.
`[TODO: razmotriti izvođenje arbitraže bez oznake varijante (slepo) i izveštavanje
udela dvosmislenih parova od ukupnog broja kandidata.]`

## 8.4 Eksterna validnost

*Koliko daleko zaključci važe?*

| Ograničenje | Posledica |
|---|---|
| Jedan kurs, jedan tip zadataka | Raspodela defekata ne mora da važi za drugačije programe. |
| Studentski kod | Nema testova, istorije izmena ni recenzentskih komentara; industrijski kod je drugačiji. |
| Tri modela reda 7–8 milijardi parametara | Ne govori ništa o većim modelima niti o komercijalnim servisima. |
| Jedan jezik (Python) | Nalazi se ne prenose automatski na jezike sa drugačijom tipizacijom. |
| Jedna merna platforma | Latencija i propusnost važe samo za konfiguraciju iz tabele 7.1. |
| Programi bez dostupne specifikacije | Cela klasa defekata zavisnih od specifikacije je van dometa merenja. |

Zaključci se zato formulišu u obliku „pod ovim uslovima, nad ovim skupom, ova tri
modela pokazuju…”, a ne u obliku opšte tvrdnje o jezičkim modelima.

## 8.5 Validnost zaključivanja

*Da li statistički postupak podržava izvedene zaključke?*

- **Snaga testa.** Broj uzoraka opsega `core` određuje snagu; mali efekti mogu
  ostati neotkriveni. Interval poverenja se izveštava upravo zato da pokaže šta
  podaci nisu mogli da isključe.
- **Višestruko testiranje.** Devet potvrdnih poređenja bez korekcije davalo bi
  visoku verovatnoću lažnog otkrića; primenjuje se Holmova korekcija
  [14]{holm1979}.
- **Izbor testa.** Raspodela F1-mere po uzorku je ograničena na `[0, 1]` i
  koncentrisana na krajevima, pa se koristi neparametarski upareni test
  [13]{wilcoxon1945}, a interval poverenja se dobija butstrepom [12]{efron1993}.
- **Nezavisnost.** Uzorci su različiti studentski programi; pretpostavka
  nezavisnosti je razumna, ali programi iz iste generacije mogu deliti obrasce.
- **Selektivno izveštavanje.** Potvrdna porodica je **unapred** definisana
  (poglavlje 5.10). Ablacija je izričito označena kao istraživačka i ne ulazi u
  korekciju. Nijedno poređenje se ne dodaje posle uvida u podatke.
- **Nekorektno tumačenje neznačajnosti.** Izostanak značajnosti se ne izveštava
  kao ekvivalentnost; ovo je navedeno i kao zabranjena formulacija u poglavlju
  7.10.

## 8.6 Ograničenje replikacije

Skup podataka se ne objavljuje (poglavlje 4.10), pa nezavisna replikacija nad
istim podacima nije moguća.

*Ublažavanje:* ceo kod, sve šeme, svi upiti, sve konfiguracije, protokol
anotacije i postupak izgradnje skupa su javni i verzionisani, pa je metodologija
u potpunosti replikabilna nad drugim korpusom. Objavljuju se i svi agregatni
brojevi potrebni za proveru izvedenih statistika.

## 8.7 Sažetak pretnji i mera

| # | Pretnja | Tip | Mera | Preostali rizik |
|---:|---|---|---|---|
| 1 | Referenca je mašinski potpomognuta i bez ljudske provere | konstrukt | tri uloge, dve porodice, obavezan dokaz, potpuno poreklo; slepa provera 30 uzoraka **nije izvršena** | značajan i **nemeren**; izričito naveden |
| 2 | Uparivanje po kategoriji i liniji | konstrukt | normalizacija sinonima, arbitraža dvosmislenih | umeren; smer opreza |
| 3 | F1 nije korisnost | konstrukt | odvojeni P/O, stopa lažnih prijava | mali |
| 4 | Curenje podataka | interna | disjunktne podele, provera sažetaka pri svakom upitu | mali |
| 5 | Promena verzije modela ili alata | interna | zabrana tihog preuzimanja, beleženje sažetaka | mali |
| 6 | Nedeterminizam | interna | merena ponovljivost | umeren |
| 7 | Pristrasnost arbitraže | interna | ograničen opseg odluka, evidencija, ponovna provera | umeren |
| 8 | Jedan kurs i jedan jezik | eksterna | opseg zaključaka izričito ograničen | značajan po definiciji |
| 9 | Tri mala modela | eksterna | tvrdnje ograničene na merene modele | značajan po definiciji |
| 10 | Višestruko testiranje | zaključivanje | unapred definisana porodica, Holm | mali |
| 11 | Mala snaga testa | zaključivanje | intervali poverenja i veličina efekta | umeren |
| 12 | Nemogućnost replikacije nad istim podacima | replikacija | javna metodologija i kod, agregatni brojevi | prihvaćen |
