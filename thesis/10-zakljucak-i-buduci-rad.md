# 10. Zaključak i budući rad

## 10.1 Šta je urađeno

> **Status.** Kanonska akvizicija `final-20260831-r2`, arbitraža kandidata za
> uparivanje i failure-aware analiza su završene. Zamrznuta referenca korišćena
> za scoring nema predstavljen ljudski issue-level audit i ima status
> `human_audit_status: not_performed`.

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
   jedinom dozvoljenom revizijom uputstva (poglavlje 4.7). Zamrznuta referenca
   korišćena za scoring ima `human_audit = null` u svih 200 zapisa, pa ne
   predstavlja nezavisnu ljudsku proveru i tako se i izveštava (poglavlje 4.8).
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
7. **Potpuna kanonska akvizicija** na jednoj RTX 4090 platformi: svih 1.525
   planiranih zadataka u primarnoj matrici, stabilnosti i ablaciji ima trajan
   zapis. Modelski otkazi su sačuvani i nijedan nije ponovljen radi ulepšavanja
   ishoda.
8. **Deterministički izlaz za publikovanje** koji proverava zapečaćen paket,
   odvaja uslovni kvalitet od sposobnosti od kraja do kraja, izračunava uparene
   intervale, Wilcoxonove testove, Holmovu korekciju, veličine efekta i
   identifikacione granice, i generiše tabele i slike bez privatnih identifikatora.

## 10.2 Odgovori na istraživačka pitanja

| Pitanje | Odgovor | Uput |
|---|---|---|
| IP1 — poređenje modela | Qwen ima najveći tačkasti mikro F1 na zajedničkom validnom skupu (0,119), ali nijedna razlika nije značajna posle Holmove korekcije; najmanje `p_Holm = 0,0732`. | tabele 7.6, 7.7 |
| IP2 — bez primera / sa primerima | Nema dovoljno dokaza da tri zamrznuta primera menjaju F1 bilo kog modela; failure-penalized razlike su 0,000, 0,028 i 0,018, sa intervalima koji sadrže nulu. | tabele 7.8, 7.9 |
| IP3 — sirov ulaz / statička analiza | Statički kontekst nije dao potkrepljeno poboljšanje; sve tri tačkaste failure-penalized razlike su negativne, a `p_Holm ≥ 0,6399`. | tabela 7.10 |
| A1 — redukcija konteksta | Podobnost dugih programa raste sa 11 na 40, tokeni i latencija opadaju, ali nema dokaza o promeni F1 (`Δ = -0,013`, 95 % IP [-0,136; 0,104]). | tabela 7.11 |

IP1 ne potvrđuje hipotezu da specijalizovan model nužno nadmašuje opšti model:
tačkasti poredak ide u korist Qwena, ali je statistička neizvesnost prevelika za
takvu tvrdnju. IP2 i IP3 takođe ne potvrđuju očekivane koristi od nekoliko
primera i statičkog konteksta. Izostanak značajnosti nije dokaz jednakosti;
intervali pokazuju da podaci dopuštaju i manje pozitivne i manje negativne
efekte.

Operativni rezultat je jednako važan kao odgovori na IP: stopa uspešnog izlaza
u primarnoj matrici varira od 81,2 % do 97,5 %. Zato model koji izgleda
prihvatljivo kada se gledaju samo validni izlazi može biti slabiji izbor od
kraja do kraja. Svi brojevi predstavljaju slaganje sa mašinski potpomognutom
referencom, ne slaganje sa ljudskim recenzentom.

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
   varijanta je proizvela predviđanje već je primenjeno; sledeći korak je
   nezavisna ljudska provera uzorka tih odluka, koja nije predstavljena u
   artefaktima ove verzije.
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
10. **Sledljiva ljudska provera reference.** Prvi i najvažniji sledeći korak
    jeste izrada nove verzije reference u kojoj je ljudski issue-level prolaz
    eksplicitno povezan sa svakim proveravanim zapisom. Samo takav artefakt može
    podržati brojke o ljudskom slaganju ili ispravkama.
11. **Ljudska referenca kao gornja granica.** Nezavisna anotacija podskupa od
    strane više nastavnika, koja bi dala slaganje među ljudima i time realnu
    gornju granicu za automatsko poređenje.

## 10.5 Završna napomena

Najveći deo napora u ovom radu nije otišao na povezivanje modela sa alatom — to
je kratak i dobro dokumentovan zadatak. Otišao je na izgradnju postupka u kome
rezultat ne može tiho da se ulepša: na disjunktne podele koje se proveravaju pri
svakom upitu, na uparivanje koje odbija da pogađa, na zamrznut plan koji pada
umesto da se prilagodi, i na eksplicitno priznanje da referenca nije ljudska
istina i da zamrznuti scoring artefakt ne predstavlja ljudsku proveru.

Glavni nalaz nije pobeda jednog tretmana, nego granica ove klase sistema:
tačkaste razlike postoje, ali nijedna od devet planiranih razlika nije opstala
posle korekcije, dok operativni otkazi ostaju česti i neravnomerno raspoređeni.
Lokalni model zato ne treba procenjivati samo po kvalitetu odgovora koji je
uspeo da proizvede, već po verovatnoći da korisniku pouzdano vrati validan i
upotrebljiv rezultat.
