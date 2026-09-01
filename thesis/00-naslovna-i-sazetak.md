# Prednji deo rada

> Ovaj deo sadrži elemente koji u zvaničnom šablonu imaju propisan izgled.
> Ovde se čuva samo **sadržaj** polja; formatiranje preuzima
> `docs/template/thesis-template.dotx`.

---

## Naslovna strana

| Polje | Vrednost |
|---|---|
| Ustanova | Univerzitet u Beogradu, Elektrotehnički fakultet |
| Studijski program | **Elektrotehnika i računarstvo — modul Računarska tehnika i informatika (RTI)** |
| Vrsta rada | Završni (diplomski) rad osnovnih akademskih studija |
| Naslov (srpski) | **Lokalni veliki jezički modeli kao automatski recenzenti Python koda: empirijsko poređenje i integracija u razvojno okruženje** |
| Naslov (engleski) | **Local Large Language Models as Automated Python Code Reviewers: An Empirical Comparison and IDE Integration** |
| Kandidat | **Dušan Novaković, broj indeksa 2022/0277** |
| Mentor | **prof. dr Marko Mišić** |
| Članovi komisije | **Nije dostavljeno — uneti ako se navodi u konačnom obrascu** |
| Mesto i datum | Beograd, 2026. — **mesec odbrane uneti pre predaje** |

Korišćeni ETF šablon ima jednu naslovnu stranu; engleski naslov se navodi uz
engleski sažetak, bez dodavanja zasebne naslovne strane.

---

## Sažetak (srpski)

> **Status.** Sažetak uključuje rezultate kanonske akvizicije
> `final-20260831-r2`. Zamrznuta referenca korišćena za scoring ne predstavlja
> ljudski issue-level audit i zato ima status
> `human_audit_status: not_performed`.

Pregled koda je jedna od najefikasnijih, ali i najskupljih praksi obezbeđenja
kvaliteta softvera, jer troši vreme iskusnih inženjera i, u nastavnom kontekstu,
vreme asistenata. Veliki jezički modeli otvaraju mogućnost delimične
automatizacije tog posla, ali njihova upotreba kao mernog instrumenta nailazi na
prepreku koju zatvoreni servisi ne rešavaju: modeli iza servisa menjaju se bez
najave, pa merenje nije ponovljivo. Uz to, alat koji se izvršava na sopstvenoj
infrastrukturi upotrebljiv je i tamo gde slanje koda spoljnom servisu nije
opcija.

Ovaj rad ispituje da li i pod kojim uslovima **lokalno pokrenuti** jezički modeli
mogu da pronađu objektivno branjive defekte u studentskim Python programima. Rad
ima dva dela. Prvi je kontrolisana empirijska studija: konstruisan je privatni
referentni skup od 200 sintaksno ispravnih studentskih programa i odvojen,
disjunktan kalibracioni skup od 15 programa; nad njima se primenjuje zamrznut
protokol anotacije zasnovan na predlogu, nezavisnoj kritici i arbitraži tri
odvojena modela. Svih 200 zamrznutih referentnih zapisa ima
`human_audit = null`, pa scoring artefakt ne sadrži sledljivu nezavisnu ljudsku
proveru na nivou pojedinačnog nalaza. Porede se tri lokalna
modela pod zamrznutim uslovima, uticaj upita bez primera naspram upita sa
nekoliko primera, i uticaj obogaćivanja ulaza rezultatima statičke analize.
Drugi deo je proizvodni: integracioni sloj koji postojeći radni prototip
proširenja razvojnog okruženja usklađuje sa istim javnim ugovorima — stroga
validacija izlaza modela, deterministički izvedene dijagnostike i verdikt — uz
ugovor podataka strogo odvojen od naučnog dela.

Na zajedničkom skupu od 93 programa sa validnim baseline izlazom sva tri modela,
Qwen2.5-Coder 7B imao je najveći tačkasti mikro F1 (0,119), ispred Llama 3.1 8B
(0,095) i CodeLlama 7B Instruct (0,022). Ipak, nijedno od devet unapred
definisanih poređenja modela, strategija upita i statičkog konteksta nije bilo
značajno posle Holmove korekcije. U primarnoj matrici 103 od 1.081 podobnog
merenog zahteva završila su modelskim otkazom; nijedan otkaz nije ponovljen niti
pretvoren u uspeh. Redukcija konteksta povećala je broj podobnih dugih programa
sa 11 na 40 i smanjila srednji broj tokena i medijanu latencije, bez dokaza o
promeni kvaliteta.

Rad zato ne potvrđuje da nekoliko primera ili statička analiza pouzdano
poboljšavaju ova tri mala lokalna modela. Pokazuje da su kvalitet validnog izlaza
i verovatnoća dobijanja takvog izlaza odvojene dimenzije koje se moraju zajedno
izveštavati. Ograničenja su referentni skup bez predstavljene nezavisne ljudske
provere na nivou nalaza, AI-potpomognuta arbitraža kandidata za uparivanje,
postakviziciona analiza usled sačuvanih otkaza, jedan kurs i samo tri modela.

**Ključne reči:** pregled koda, veliki jezički modeli, lokalna inferencija,
Ollama, statička analiza, Python, evaluacija, referentni skup, studentski kod,
razvojno okruženje.

---

## Abstract (English)

Code review is among the most effective and most expensive software quality
practices: it consumes senior engineering time and, in an educational setting,
teaching-assistant time. Large language models make partial automation
plausible, but using them as a measuring instrument runs into an obstacle that
closed services do not solve: the models behind a service change without notice,
so measurements are not reproducible. In addition, a tool that runs on one's own
infrastructure remains usable where sending code to an external service is not an
option.

This thesis investigates whether, and under which conditions, **locally hosted**
language models can identify objectively defensible defects in student Python
programs. The work has two parts. The first is a controlled empirical study: a
private benchmark of 200 syntactically valid student programs and a separate,
disjoint calibration pool of 15 programs, annotated under a frozen protocol based
on proposal, independent criticism and adjudication by three separate models.
All 200 frozen reference records have `human_audit = null`, so the scoring
artifact represents no independent human validation at issue level. Three local
models are compared under frozen
conditions, together with the effect of zero-shot versus few-shot prompting and
of augmenting the input with static-analysis output. The second part is a
product integration layer that aligns an existing working editor-extension
prototype with the same public contracts — strict validation of model output and
deterministically derived diagnostics and verdict — with a data contract
strictly separated from the scientific pipeline.

On the common set of 93 programs for which all three baseline conditions
produced valid output, Qwen2.5-Coder 7B had the highest point estimate of
micro-F1 (0.119), followed by Llama 3.1 8B (0.095) and CodeLlama 7B Instruct
(0.022). None of the nine predeclared comparisons of models, prompting
strategies and static-analysis context remained significant after Holm
correction. In the primary matrix, 103 of 1,081 eligible measured requests
failed at the model-output contract; no failure was retried or converted into a
success. Context reduction increased eligible long programs from 11 to 40 and
reduced token use and median latency, without evidence of a quality change.

The results therefore do not establish a reliable benefit from few-shot
examples or static-analysis context for these three small local models. Valid
output quality and the probability of obtaining a valid output must be reported
separately. The principal limitations are an LLM-assisted scoring reference
with no represented human issue-level audit
(`human_audit_status: not_performed`),
AI-assisted candidate-match adjudication, post-acquisition failure-aware
analysis, a single course and only three evaluated models.

**Keywords:** code review, large language models, local inference, Ollama, static
analysis, Python, evaluation, benchmark, student code, IDE integration.

---

## Struktura sadržaja

Sadržaj se u finalnom dokumentu generiše automatski. Planirana struktura:

```text
1. Uvod
   1.1 Motivacija
   1.2 Definicija problema
   1.3 Cilj i doprinosi rada
   1.4 Granice rada
   1.5 Struktura rada
2. Problem i teorijske osnove
   2.1 Pregled koda kao proces obezbeđenja kvaliteta
   2.2 Automatizacija pregleda koda i granice statičke analize
   2.3 Veliki jezički modeli i učenje iz konteksta
   2.4 Lokalna inferencija i kvantizacija
   2.5 Strukturirani izlaz i ugovor šeme
   2.6 Merenje kvaliteta detekcije defekata
3. Srodni radovi
   3.1 Automatizacija pregleda koda pre jezičkih modela
   3.2 Jezički modeli specijalizovani za kod
   3.3 Evaluacija modela nad kodom
   3.4 Jezički modeli u pregledu koda
   3.5 Pozicioniranje ovog rada
4. Skup podataka i referentne anotacije
   4.1 Poreklo i priroda korpusa
   4.2 Konstrukcija podela: 200 + 15
   4.3 Kriterijumi podobnosti i opseg ocenjivanja
   4.4 Taksonomija primarnih defekata
   4.5 Sekundarni nalazi održivosti
   4.6 Protokol anotacije: predlagač, kritičar, arbitar
   4.7 Kalibraciona faza i zamrzavanje
   4.8 Planirana slepa provera 30 programa i razlog izostanka
   4.9 Kontrola curenja podataka
   4.10 Poreklo podataka i režim korišćenja
   4.11 Zašto ovo nije ljudska referentna istina
5. Metodologija i eksperimentalni protokol
   5.1 Istraživačka pitanja
   5.2 Hipoteze
   5.3 Eksperimentalni dizajn i zamrznuti faktori
   5.4 Modeli i tehnologije
   5.5 Priprema ulaza
   5.6 Strategije upita
   5.7 Deterministički algoritam uparivanja
   5.8 Primarne metrike
   5.9 Sekundarne i operativne metrike
   5.10 Plan statističke analize
   5.11 Kontrola reproducibilnosti
6. Implementacija i arhitektura sistema
   6.1 Pregled arhitekture
   6.2 Granice komponenata
   6.3 Ugovori podataka
   6.4 Izabrani implementacioni izazovi
   6.5 Testiranje implementacije
   6.6 Dizajn proizvoda i integracija u razvojno okruženje
7. Rezultati
   7.1 Merna platforma
   7.2 Opis referentnog skupa
   7.3 Kvalitet referentnih anotacija
   7.4 IP1: poređenje modela
   7.5 IP2: bez primera naspram sa nekoliko primera
   7.6 IP3: sirovi ulaz naspram statičke analize
   7.7 Ablacija: redukcija konteksta
   7.8 Sekundarne metrike
   7.9 Operativne metrike i ponovljivost
8. Diskusija i pretnje validnosti
9. Korišćenje sistema i studija slučaja
10. Zaključak i budući rad
Literatura
Prilozi
```
