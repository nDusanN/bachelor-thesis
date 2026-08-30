# 10. Zaključak i budući rad

## 10.1 Šta je urađeno

> **Status.** Ovo poglavlje je napisano u obliku u kom će stajati u gotovom radu.
> U trenutku pisanja izgrađena je i zamrznuta **platforma i metodologija**, a
> anotacija 200 programa je završena; sva merenja tek predstoje (Prilog E).
> Planirana slepa provera autora nad 30 programa **nije izvršena** i neće se
> izvršiti (poglavlje 4.8). Formulacije u prošlom vremenu odnose se isključivo
> na ono što je stvarno izgrađeno.

Rad postavlja kontrolisano poređenje tri lokalno pokrenuta jezička modela u ulozi
recenzenta studentskog Python koda i gradi platformu koja to poređenje čini
ponovljivim, uz proizvodni sloj koji isti mehanizam priprema za upotrebu tokom
pisanja koda.

Izgrađeno je i zamrznuto:

1. **Privatni referentni skup** od 200 sintaksno ispravnih studentskih programa,
   sa disjunktnim kalibracionim skupom od 15 programa i mašinski proverenom
   disjunktnošću po SHA-256 (poglavlja 4.2 i 4.9).
2. **Zamrznut protokol anotacije** sa tri odvojene uloge, obaveznom arbitražom
   spornih slučajeva i potpuno zabeleženim poreklom svake odluke (poglavlje 4.6),
   kalibrisan pilotom nad svih 15 kalibracionih programa i zamrznut jednom
   jedinom dozvoljenom revizijom uputstva (poglavlje 4.7). Protokol je dovršen
   **bez** planirane slepe provere autora: ona nije izvršena zbog vremenskog
   ograničenja, pa referentni skup nema nezavisnu ljudsku proveru i tako se i
   izveštava (poglavlje 4.8).
3. **Deterministički evaluator** koji dvosmislene slučajeve izdvaja umesto da ih
   tiho razreši, i koji konačnu tabelu rezultata uslovljava time da nerazrešenih
   slučajeva nema (poglavlja 5.7 i 6.4.2).
4. **Eksperimentalni okvir** sa zamrznutim planom koji odbija nedosledne
   konfiguracije, zabranjuje tiho preuzimanje modela i beleži sve što je potrebno
   za ponavljanje merenja (poglavlja 6.4.5 i 6.4.6).
5. **Statistički postupak** sa uparenim poređenjima, butstrep intervalima,
   neparametarskim testovima, korekcijom za višestruko testiranje i veličinom
   efekta (poglavlje 5.10).
6. **Ugovor i adapteri proizvoda**, koji iz validiranog predviđanja izvode
   dijagnostike i verdikt, potpuno odvojeno od naučnog toka, i integracioni sloj
   u `apps/vscode-extension/` koji postojeći spoljni prototip proširenja
   usklađuje sa istim ugovorima. Ovaj repozitorijum namerno **ne sadrži** drugi,
   duplirani klijent uređivača (poglavlje 6.6).

## 10.2 Odgovori na istraživačka pitanja

`[REZULTAT: popuniti tek posle poglavlja 7. Za svako pitanje jedan pasus koji
navodi izmerenu vrednost, tabelu iz koje potiče, da li je razlika značajna posle
Holmove korekcije, veličinu efekta i interval poverenja.]`

| Pitanje | Odgovor | Uput |
|---|---|---|
| IP1 — poređenje modela | `[REZULTAT]` | tabele 7.6, 7.7 |
| IP2 — bez primera / sa primerima | `[REZULTAT]` | tabele 7.8, 7.9 |
| IP3 — sirov ulaz / statička analiza | `[REZULTAT]` | tabela 7.10 |
| A1 — redukcija konteksta | `[REZULTAT]`, istraživački nalaz | tabela 7.11 |

Formulacija odgovora mora da poštuje pravila iz poglavlja 7.10: bez tvrdnji o
razumevanju, bez izjednačavanja neznačajnosti sa jednakošću, i uvek uz napomenu
da je referenca mašinski potpomognuta.

## 10.3 Granice zaključaka

Zaključci rada važe za: tri navedena modela, u navedenim verzijama i
kvantizacijama; programe iz jednog kursa, na jednom jeziku; zamrznuti upit i
zamrznuti algoritam uparivanja; i jednu mernu platformu.

Rad **ne tvrdi**: da su programi označeni kao ispravni zaista bez defekata; da bi
veći ili komercijalni modeli dali sličan poredak; da izmereni brojevi važe za
industrijski kod; niti da alat može da zameni nastavnika ili recenzenta.

Dokaz o ograničenjima nije formalnost — to je uslov pod kojim su ostali brojevi
uopšte smisleni (poglavlje 8).

## 10.4 Budući rad

### Kratkoročno, direktno nadovezivanje

1. **Ugraditi integracioni adapter u prototip.** Ugovor prikaza, integracioni
   adapter i uputstvo postoje (poglavlje 6.6); nedostaje spajanje sa spoljnim
   prototipom i snimci prikaza. Ovo je najmanji korak sa najvidljivijim efektom.
2. **Slepa arbitraža.** Razrešavanje dvosmislenih parova bez podatka o tome koja
   varijanta je proizvela predviđanje, čime bi se uklonila pretnja iz poglavlja
   8.3.
3. **Analiza po kategorijama defekata.** Odziv po kategoriji i po težini, koji
   bi pokazao *koju vrstu* defekata modeli sistematski propuštaju; podaci za to
   već postoje u zamrznutoj referenci.
4. **Merenje potrošnje resursa.** Sistematsko beleženje memorije i energije uz
   latenciju, radi realne procene primenljivosti na studentskim laptopovima.

### Srednjoročno, proširenje dizajna

5. **Veći i drugačiji modeli.** Isti zamrznuti protokol nad modelima od 14 ili 32
   milijarde parametara, radi provere da li poredak zavisi od veličine.
6. **Drugi kurs i drugi jezik.** Ponavljanje nad korpusom iz drugog predmeta
   direktno bi napalo najveću pretnju eksternoj validnosti (poglavlje 8.4).
7. **Iterativni pregled.** Merenje da li drugi prolaz nad istim programom, uz
   sopstveni prethodni izlaz, povećava odziv ili samo broj lažnih prijava.
8. **Kombinovanje sa izvršavanjem.** Automatsko generisanje test slučaja za
   prijavljeni okidač i njegovo izvršavanje, čime bi deo prijava bio automatski
   verifikovan umesto samo prijavljen.

### Dugoročno, pedagoška evaluacija

9. **Studija sa korisnicima.** Da li povratna informacija ovakvog alata zaista
   pomaže studentu da ispravi program, i da li menja obrazac grešaka u narednim
   zadacima. To zahteva odobrenje i zaseban dizajn sa ljudskim ispitanicima i
   izlazi iz okvira ovog rada.
10. **Ljudska provera reference.** Prvi i najvažniji sledeći korak jeste
    izvršavanje već pripremljene slepe provere nad 30 programa, koja u ovom radu
    nije izvršena. Paket, seme i stratumi su zamrznuti i spremni, pa je
    postupak neposredno izvodljiv.
11. **Ljudska referenca kao gornja granica.** Nezavisna anotacija podskupa od
    strane više nastavnika, koja bi dala slaganje među ljudima i time realnu
    gornju granicu za automatsko poređenje.

## 10.5 Završna napomena

Najveći deo napora u ovom radu nije otišao na povezivanje modela sa alatom — to
je kratak i dobro dokumentovan zadatak. Otišao je na izgradnju postupka u kome
rezultat ne može tiho da se ulepša: na disjunktne podele koje se proveravaju pri
svakom upitu, na uparivanje koje odbija da pogađa, na zamrznut plan koji pada
umesto da se prilagodi, i na eksplicitno priznanje da referenca nije ljudska
istina i da planirana ljudska provera nije izvršena.

`[REZULTAT: jedna ili dve završne rečenice sa glavnim nalazom, tek nakon
eksperimenata.]`
