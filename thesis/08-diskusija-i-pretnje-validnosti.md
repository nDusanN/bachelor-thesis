# 8. Diskusija i pretnje validnosti

## 8.1 Tumačenje nalaza

### IP1 — razlike između modela

Qwen2.5-Coder ima najveći tačkasti mikro F1 na 93 programa sa validnim baseline
izlazom sva tri modela (0,119), ispred Llama 3.1 (0,095) i CodeLlame (0,022).
Međutim, u analizi od kraja do kraja nijedno poređenje nije značajno posle
Holmove korekcije: najmanja korigovana *p*-vrednost je 0,0732 za
Qwen–CodeLlama, uz srednju razliku 0,046 i 95 % IP [-0,006; 0,098] (tabela 7.7).
Complete-case pogled daje isti zaključak.

Praktično, Qwen je najrazumniji izbor među merenim modelima ako se traži
ravnoteža detekcije i operativne pouzdanosti, ali podaci nisu dovoljno jaki za
tvrdnju da je univerzalno bolji. Posebno, identifikacione granice pokazuju da
različit obrazac otkaza može menjati veličinu poređenja sa Llamom. Nalaz ne
dokazuje ništa o drugim kvantizacijama, većim modelima ili ljudskom pregledu.

### IP2 — nekoliko primera u upitu

Tačkaste failure-penalized razlike su 0,000 za Qwen, 0,028 za CodeLlamu i 0,018
za Llamu. Sva tri intervala poverenja obuhvataju nulu, a korigovane
*p*-vrednosti su 1,0000, 0,6084 i 1,0000 (tabela 7.9). Uslovni porast CodeLlame
od 0,041 ima sirovo `p = 0,0428`, ali ne ostaje značajan posle korekcije.

Primeri su kod sva tri modela podigli preciznost, ali su kod Qwena i Llame
smanjili odziv. Za korisnika to znači da primeri mogu menjati stil prijavljivanja
bez pouzdanog neto dobitka u F1. Nalaz ne dokazuje da je few-shot pristup
beskoristan uopšte: rezultat važi za tačno tri kratka, zamrznuta primera i ove
modele.

### IP3 — kontekst statičke analize

Failure-penalized razlike `static − raw` su negativne za sva tri modela:
-0,032, -0,005 i -0,006. Nijedna nije značajna posle korekcije, a svi intervali
obuhvataju nulu (tabela 7.10). Kod Qwena je statički kontekst povećao i latenciju
i broj otkaza; kod CodeLlame je uslovni mikro F1 blago porastao, ali bez
statističke potpore.

Za proizvod to znači da dodavanje izlaza statičke analize nije besplatno i ne
treba ga uključiti kao podrazumevani kontekst samo zato što sadrži više
informacija. Nalaz ne govori o drugim alatima ili drugačijem filtriranju
upozorenja; odnosi se na `pylint 4.0.5` i ovu serijalizaciju.

### A1 — redukcija konteksta

Redukcija je povećala broj dugih programa koji staju u budžet sa 11 na 40,
smanjila srednji ulaz sa 6.178 na 3.993 tokena i medijanu latencije sa 5,13 na
2,94 sekunde. Failure-penalized razlika F1 je -0,013, 95 % IP
[-0,136; 0,104], `p = 0,7150` (tabela 7.11). Operativna korist je jasna, dok je
uticaj na kvalitet neodređen zbog samo 11 uparenih programa. Nalaz ne dokazuje
očuvanje kvaliteta; pokazuje samo da koordinatno očuvana redukcija širi
pokrivenost i ubrzava obradu u ovom malom podskupu.

### Operativni nalaz

Stopa uspešnog završetka u primarnoj matrici kreće se od 81,2 % do 97,5 %.
Najveći broj otkaza ima Llama baseline (25/133), dok CodeLlama baseline ima
najnižu medijanu latencije (1,64 s). Zato kvalitet uslovljen validnim izlazom ne
može sam opisati upotrebljivost: model sa sličnim F1, ali češćim nevalidnim
izlazom, korisniku češće ne daje nikakav rezultat.

## 8.2 Validnost konstrukta

*Da li se meri ono što se tvrdi da se meri?*

### Referenca nije ljudska referentna istina i nema ljudsku proveru

Najozbiljnija pretnja konstruktu potiče od izostanka predstavljene ljudske
provere u scoring artefaktu. Predloge, kritiku i arbitražu proizvode jezički
modeli (poglavlje 4.6). U svih 200 zamrznutih zapisa korišćenih za scoring polje
`human_audit` je `null`, a istorije ne sadrže ljudskog aktera. Zato je udeo
zapisa sa **predstavljenom i sledljivom** ljudskom proverom 0 %. Ovaj iskaz je
ograničen na scoring artefakt; ne tvrdi šta je moglo biti napisano izvan njega.
Ako predlagač i kritičar dele sistematsku slepu tačku, ona ostaje u referenci i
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

*Preostali rizik:* sva izvršavanja IP3 koristila su verziju `pylint 4.0.5`,
zabeleženu u zamrznutom runtime manifestu i svakom manifestu eksperimenta.
Time je promena verzije unutar akvizicije isključena, ali nalaz i dalje ne mora
važiti za druga izdanja alata.

### Nedeterminizam izvršne sredine

Temperatura 0 i fiksno seme ne garantuju identičan izlaz na svim konfiguracijama.
*Ublažavanje:* ponovljivost se meri, a ne pretpostavlja (tabela 7.14); ako je
Žakarova sličnost manja od 1, to je nalaz koji se izveštava.

### Redosled i efekat obilaska

Uparivanje je nezavisno od redosleda po konstrukciji: kandidati se sortiraju, a
prihvataju se samo jedinstveni parovi (poglavlje 6.4.2). Iteracija po varijantama
ne utiče na rezultat jer su izvršavanja međusobno nezavisna.

### AI-potpomognuta arbitraža dvosmislenih parova

Kandidatski paket je bio slep u odnosu na model i varijantu i nije sadržao
izvorni kod. GitHub Copilot CLI (GPT-5.6 Sol) odlučio je o svih 671 kandidatskih
parova na osnovu opisa mehanizma defekta: 40 parova je prihvaćeno, a 631
odbijen. Postupak je smeo samo da odlučuje o već formiranim parovima i
mašinski je provereno pravilo jedan-prema-jedan.

*Preostali rizik:* odluke nisu doneo čovek i nisu nezavisno proverene. Jezički
model koji arbitira opis drugog modela može deliti semantičke slepe tačke sa
modelima koji su učestvovali u referenci. Ovaj postupak nije ljudski audit i ne
ublažava `human_audit_status: not_performed`; on je dodatna pretnja konstruktu.

### Otkazi izlaza i postakviziciono odstupanje

Prvobitni plan je blokirao konačnu analizu čim postoji otkaz. Kanonska akvizicija
ima 103 takva merena zapisa u primarnoj matrici, šest u stabilnosti i četiri u
ablaciji. Pošto se otkazi verovatno češće javljaju na težim programima i dužim
izlazima, complete-case skup nije slučajan i može preceniti kvalitet.

*Ublažavanje:* otkazi nisu ponavljani; izveštane su stope i tipovi po varijanti;
uz uslovni kvalitet prikazan je failure-penalized F1 na celom podobnom skupu i
identifikacione granice 0–1.

*Preostali rizik:* nijedan postakvizicioni postupak ne vraća neostvareni uslov
potpunosti. Zato se testovi ne predstavljaju kao neizmenjena potvrdna analiza,
a zaključci se zasnivaju na saglasnosti ili jasno opisanoj razlici oba pogleda.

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
- **Višestruko testiranje.** Devet planiranih poređenja bez korekcije davalo bi
  visoku verovatnoću lažnog otkrića. Zbog postakvizicionog razdvajanja populacija,
  Holmova korekcija je primenjena odvojeno na devet complete-case i devet
  failure-penalized testova [14]{holm1979}; nijedna porodica se ne bira prema
  povoljnijem rezultatu.
- **Izbor testa.** Raspodela F1-mere po uzorku je ograničena na `[0, 1]` i
  koncentrisana na krajevima, pa se koristi neparametarski upareni test
  [13]{wilcoxon1945}, a interval poverenja se dobija butstrepom [12]{efron1993}.
- **Nezavisnost.** Uzorci su različiti studentski programi; pretpostavka
  nezavisnosti je razumna, ali programi iz iste generacije mogu deliti obrasce.
- **Selektivno izveštavanje.** Devet kontrasta je **unapred** definisano
  (poglavlje 5.10) i nijedan nije dodat posle uvida u podatke. Dve populacije
  analize uvedene su tek zbog sačuvanih otkaza i zato su označene kao odstupanje.
  Ablacija je istraživačka i ne ulazi u korekciju.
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
| 1 | Referenca je mašinski potpomognuta i bez predstavljene ljudske provere | konstrukt | tri LLM uloge, obavezan dokaz i sledljivo poreklo; `human_audit = null` u svih 200 scoring zapisa | značajan i **nemeren**; izričito naveden |
| 2 | Uparivanje po kategoriji i liniji | konstrukt | normalizacija sinonima, arbitraža dvosmislenih | umeren; smer opreza |
| 3 | F1 nije korisnost | konstrukt | odvojeni P/O, stopa lažnih prijava | mali |
| 4 | Curenje podataka | interna | disjunktne podele, provera sažetaka pri svakom upitu | mali |
| 5 | Promena verzije modela ili alata | interna | zabrana tihog preuzimanja, beleženje sažetaka | mali |
| 6 | Nedeterminizam | interna | merena ponovljivost | umeren |
| 7 | AI arbitraža uparivanja | konstrukt / interna | slep model/varijanta, ograničen opseg odluka, potpuna evidencija | značajan; nema nezavisne ljudske provere |
| 8 | Otkazi izlaza i complete-case pristrasnost | zaključivanje | bez retry-a; failure-penalized pogled i granice | značajan; nije uklonjen |
| 9 | Jedan kurs i jedan jezik | eksterna | opseg zaključaka izričito ograničen | značajan po definiciji |
| 10 | Tri mala modela | eksterna | tvrdnje ograničene na merene modele | značajan po definiciji |
| 11 | Višestruko testiranje | zaključivanje | unapred definisani kontrasti, odvojene Holmove porodice | mali |
| 12 | Mala snaga testa | zaključivanje | intervali poverenja i veličina efekta | umeren |
| 13 | Nemogućnost replikacije nad istim podacima | replikacija | javna metodologija i kod, agregatni brojevi | prihvaćen |
