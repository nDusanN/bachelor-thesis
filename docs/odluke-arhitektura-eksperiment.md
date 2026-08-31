# Dnevnik ključnih odluka o arhitekturi i eksperimentu

Ovaj dokument beleži samo odluke koje menjaju naučnu validnost, ponovljivost ili
rizik gubitka podataka. Konačne oznake modela unose se tek posle hardverskog
preflight-a; privatni kod i referentne anotacije nisu deo repozitorijuma.

## ODL-01 — Matrica eksperimenata

**Problem.** Pun faktorijal `3 modela × 2 prompta × 3 obrade × ponavljanja`
brzo bi povećao broj poziva bez direktnog doprinosa istraživačkim pitanjima.

**Razmatrane alternative.** Pun faktorijal; tri odvojena RQ run-a sa fizički
ponovljenim baseline-ima; samo jedan model za RQ2/RQ3; jedna deduplikovana
matrica i zaključani RQ pogledi.

**Izbor.** Jedan counterbalanced run ima 9 jedinstvenih uslova:
`3 modela × [raw-zero baseline, raw-few, static-zero]`. RQ1 čita tri baseline-a,
RQ2 uparuje svaki baseline sa `raw-few`, a RQ3 isti baseline sa `static-zero`.
Svaki kontrast koristi presek eligible `sample_id` vrednosti. Redukcija konteksta
ostaje poseban dvocelijski `context_stress` test na `model_1`.

**Zašto.** Isti raw-zero poziv je ista opservacija; njegovo ponavljanje u RQ2 i
RQ3 ne stvara novi uslov, već 6 suvišnih ćelija i dodatni stohastički šum. Za
133 core uzorka deduplikacija štedi približno 798 poziva.

**Kompromis/pretnja.** Ne mogu se proceniti sve interakcije prompta i
preprocesiranja. Zaključci moraju ostati ograničeni na planirane kontraste.

**Kako objasniti usmeno.** „Baseline sam izmerio jednom i content-addressed
rezultat koristim u sva tri unapred definisana pogleda. Uparivanje je i dalje
po istom programu, samo bez plaćanja i šuma ponovljene identične inferencije.”

## ODL-02 — Fer uslovi za modele

**Problem.** Različiti podrazumevani parametri, kontekst i promenljive oznake
modela mogu dati prividnu razliku u kvalitetu.

**Razmatrane alternative.** Ollama defaults; posebni parametri po modelu;
zajednički eksplicitni decoding/context parametri i tačne instalirane oznake.

**Izbor.** Sve varijante u konfiguraciji dele temperaturu, seed, `num_ctx`,
`num_predict`, `top_k`, `top_p`, `min_p` i `repeat_penalty`. Modeli su tri
slot-a; online preflight zahteva tačan tag, beleži digest kada ga Ollama izloži i
odbija model čiji deklarisani kontekst ne podržava konfiguraciju.

**Zašto.** Razlika treba da potiče od modela ili planiranog tretmana, ne od
skrivenih runtime defaults.

**Kompromis/pretnja.** Isti parametri nisu nužno optimalni za svaki model, a
tokenizatori se razlikuju. Zato se beleže stvarni prompt/completion tokeni i
zaključak je poređenje pod zajedničkim protokolom, ne maksimalni mogući rezultat.

**Kako objasniti usmeno.** „To je controlled benchmark, ne tuning takmičenje:
svaki model dobija ista pravila, eksplicitne parametre i isti lokalni ulaz.”

## ODL-03 — Ponavljanja i stabilnost

**Problem.** Čak i sa temperaturom nula lokalni runtime i implementacija mogu
proizvesti varijacije, ali ponavljanje svih 9 glavnih ćelija je skupo.

**Razmatrane alternative.** Bez ponavljanja; ponoviti ceo eksperiment; poseban
deterministički operativni poduzorak.

**Izbor.** Glavne RQ ćelije imaju jedno merenje, a `stability_subset.yaml` ima
tri ponavljanja na deterministički izabranih 20 uzoraka za sva tri modela.

**Zašto.** Dobijaju se repeatability, varijacija broja problema i latency
pokazatelji bez umnožavanja celog dizajna.

**Kompromis/pretnja.** Stabilnost poduzorka možda nije stabilnost svih 200
programa. Seed, pravilo izbora i identiteti izabranih uzoraka ostaju u manifestu.

**Kako objasniti usmeno.** „Odvojio sam inferencijalni eksperiment od
operativne stabilnosti; ponavljam reprezentativan, unapred determinisan poduzorak
umesto da trošak utrostručim svuda.”

## ODL-04 — Redosled izvršavanja

**Problem.** Zagrevanje modela, temperatura uređaja i vreme izvršavanja mogu
favorizovati varijantu koja uvek ide prva ili poslednja.

**Razmatrane alternative.** Redosled iz YAML-a; potpuno slučajan redosled;
seed-ovan counterbalanced redosled sa rotacijom varijanti.

**Izbor.** Podrazumevan je seed-ovan counterbalanced raspored: uzorci i bazni
redosled se deterministički permutuju, a pozicija varijante rotira po uzorku i
ponavljanju. Warm-up pozivi se beleže, ali se ne boduju.

**Zašto.** Svaka varijanta se približno ravnomerno pojavljuje na svakoj poziciji,
a ceo raspored se može reprodukovati iz manifesta.

**Kompromis/pretnja.** Kada broj uzoraka nije deljiv brojem varijanti balans nije
savršen, već se razlikuje najviše za jednu poziciju.

**Kako objasniti usmeno.** „Seed daje ponovljivost, a rotacija smanjuje time/order
confounding; warm-up uklanja cenu prvog učitavanja iz merenih rezultata.”

## ODL-05 — Kontekst, truncation i isključenja

**Problem.** Ollama može skratiti predug ulaz, čime nestaju linije i lokalizacija
više nije uporediva.

**Razmatrane alternative.** Tiho head/tail skraćivanje; različit limit po modelu;
zajednički limit i eksplicitno isključenje; AST redukcija za sve eksperimente.

**Izbor.** Svaki Ollama chat šalje `truncate=false`. Pre finalizacije lock-a
model-specifičan census broji tokene za tačno renderovane scored zahteve
jednotokenskim dijagnostičkim pozivom na privremenom 16k primary, odnosno 32k
ablation kontekstu. Artefakt
čuva samo identitete, hash-eve, broj tokena i eligibility, bez koda, prompta ili
izlaza. Zahtev iznad `8192 - 1536 = 6656` tokena isključuje se pre scored poziva:
direktno po primarnom uslovu, a upareno za stability/ablaciju. AST redukcija
ostaje samo posebna ablation varijanta i čuva originalne brojeve linija.

**Zašto.** Ollama ne može tiho skratiti ulaz, tokenizer razlike su eksplicitne,
upareni presek je proverljiv, a lokalizacija ostaje u originalnim koordinatama.

**Kompromis/pretnja.** Isključenja mogu smanjiti eksternu validnost za veoma duge
programe; njihov broj i razlog moraju se posebno prijaviti.

**Kako objasniti usmeno.** „Nisam dozvolio da različiti tokenizer tiho izbaci
različit kod. Ili je ceo planirani ulaz prihvaćen, ili je isključenje vidljivo i
simetrično za obe strane poređenja.”

## ODL-06 — Determinističko uparivanje problema

**Problem.** Model i referenca mogu isti problem opisati različitim tekstom, dok
čisto tekstualno ili LLM-judge uparivanje nije dovoljno transparentno.

**Razmatrane alternative.** Exact text match; embeddings/LLM judge; samo
kategorija; deterministički kandidati plus zabeležena ljudska odluka za
neodređene parove.

**Izbor.** Kandidat zahteva istu normalizovanu kategoriju i preklapanje linija
ili isti AST simbol. Samo jednoznačan location match bez konflikta se automatski
prihvata. Symbol-only, konfliktni i many-to-many parovi ostaju neodređeni.
Verzionisani adjudication JSONL ih prihvata/odbija uz obrazloženje i čuva
one-to-one ograničenje.

**Zašto.** Većina slučajeva je reproduktivna, a semantički teški slučajevi ostaju
auditabilni bez „crne kutije”.

**Kompromis/pretnja.** Semantički isti problem na udaljenim linijama može ostati
bez kandidata; autor treba da audituje uzorak matched/unmatched odluka.

**Kako objasniti usmeno.** „Automatika predlaže samo proverljive kandidate; ne
pretvaram nejasnoću u TP. Čovek odlučuje samo tamo gde strukturalni dokaz nije
dovoljan, a odluka i razlog ostaju sačuvani.”

## ODL-07 — Primarne i sekundarne metrike

**Problem.** Sam precision ili accuracy skriva odnos čistih i defektnih uzoraka,
kao i razliku između mnogo lakih i nekoliko teških programa.

**Razmatrane alternative.** Sample-level accuracy; samo micro F1; samo macro F1;
zajednički micro/macro skup uz sekundarne mere.

**Izbor.** Primarno se prijavljuju issue-level micro i macro
precision/recall/F1. Headline je micro F1; macro F1 pokazuje varijaciju po
programu. Sekundarno se prijavljuju severity agreement, exact line-range
localization i verified-clean FPR. Quality findings ne ulaze u primarno bodovanje.

**Zašto.** Micro meri ukupnu detekciju problema, macro sprečava da programi sa
mnogo anotacija potpuno dominiraju, a clean FPR meri praktičnu sklonost ka lažnim
alarmima.

**Kompromis/pretnja.** Exact localization je stroga; rezultati zavise od kvaliteta
LLM-assisted reference skupa i moraju se tumačiti uz njegove limite.

**Kako objasniti usmeno.** „Micro odgovara na pitanje koliko je svih problema
nađeno, macro koliko je prosečan program dobro pregledan, a clean FPR koliko
često alat uznemirava korisnika bez referentnog defekta.”

## ODL-08 — Statistička analiza

**Problem.** Poređenja dele iste programe, distribucija F1 nije normalna, a više
testova povećava verovatnoću lažno pozitivnog zaključka.

**Razmatrane alternative.** Nezavisni t-test; paired t-test; samo deskriptivno;
paired bootstrap + Wilcoxon + korekcija.

**Izbor.** Poređenja su uparena po `sample_id`. Prijavljuju se 95% seed-ovani
bootstrap intervali (10.000 resamplova), two-sided Wilcoxon signed-rank test,
Holm korekcija po unapred planiranoj porodici testova i matched-pairs
rank-biserial effect size.

**Zašto.** Metode ne zahtevaju normalnost i daju i neizvesnost i veličinu efekta,
ne samo p-vrednost.

**Kompromis/pretnja.** Wilcoxon sa mnogo nultih razlika ima manju moć; odsustvo
signifikantnosti nije dokaz ekvivalencije.

**Kako objasniti usmeno.** „Pošto isti program prolazi obe varijante, koristim
paired analizu. Holm kontroliše family-wise grešku, a effect size kaže da li je
razlika praktično važna.”

## ODL-09 — Manifest, atomsko čuvanje i resume

**Problem.** Višednevni run može biti prekinut; CSV overwrite ili lažni prazni
rezultat mogu izgubiti dokaz i promeniti metrike.

**Razmatrane alternative.** Sve držati u memoriji pa upisati CSV; append-only
JSONL; baza podataka; read-only manifest i atomski JSON po zadatku.

**Izbor.** Pre prvog poziva nastaje read-only manifest sa Git SHA/diff
fingerprintom, data/config/schedule hash-evima, modelima, verzijama i hardverom.
Svaki zadatak se piše preko `fsync` + atomic replace/link. JSONL i CSV su samo
obnovljivi checkpoint prikazi. Resume proverava identičan manifest; neuspešan
pokušaj se arhivira pre ručno odobrenog retry-a.

**Zašto.** Posle prekida je jasno šta je završeno, raw odgovor se ne gubi i
postojeći zapis se ne prepisuje.

**Kompromis/pretnja.** Više malih fajlova i stroga kompatibilnost troše prostor i
ne dozvoljavaju „usputnu” promenu konfiguracije. To je namerna cena
reproduktivnosti.

**Kako objasniti usmeno.** „CSV nije dokazni artefakt. Izvor istine je immutable
manifest plus atomski task record sa raw i parsed izlazom; resume sme samo da
nastavi isti eksperiment.”

## ODL-10 — Fail-closed greške i retry politika

**Problem.** Mrežni prekid i schema greška nisu ista pojava; automatsko
ponavljanje ili prazna zamena mogu promeniti uzorak rezultata.

**Razmatrane alternative.** Retry svega; nikakav retry; retry samo tranzijentnih
transport/server grešaka.

**Izbor.** Bounded exponential retry važi samo za timeout/connection i unapred
definisane tranzijentne HTTP statuse, unutar ukupnog sample timeout-a. Zamrznuta
politika `continue_after_task_failure=true` čuva invalid JSON/schema, očekivanu
transportnu, koordinatnu ili completion grešku kao neuspešan
zadatak, ne ocenjuje je kao uspeh i nastavlja kasnije nezavisne zadatke. To nije
retry. Neočekivani context overflow/count posle zamrznutog census-a,
digest/context/placement mismatch i oštećen manifest/hash/storage/config,
evaluator ili record invariant odmah zaustavljaju batch. Novi pokušaj zahteva
eksplicitni `--resume --retry-failed`.

**Zašto.** Infrastrukturni šum se amortizuje bez „popravljanja” naučno relevantnog
neuspeha strukturisanog izlaza.

**Kompromis/pretnja.** Unattended batch može završiti sa neuspešnim zadacima, ali
summary tada ostaje nekonačan i analiza odbija rezultat. Time jedan loš odgovor
ne baca preostale nezavisne opservacije, bez tihog bias-a ili success fallback-a.

**Kako objasniti usmeno.** „Retryujem samo ono što nije odgovor modela. Ako je
model dao nevažeći odgovor, to je rezultat koji moram sačuvati i prijaviti, ne
sakriti novim automatskim pokušajem.”

## ODL-11 — Izbor hardvera i RunPod finalna infrastruktura

**Problem.** M2 sa 8 GB je već pokazao swap i vreme preko šest minuta, dok T400
ima samo 4 GB VRAM; nepoznata parcijalna offload putanja može učiniti punu
matricu vremenski nepraktičnom.

**Razmatrane alternative.** Mac kao finalna mašina; overnight T400 workstation;
Azure PAYG T4 16 GB; RunPod Secure Cloud RTX 4090 24 GB on-demand.

**Izbor.** Isti deterministički i neocenjeni short/medium/long smoke iz
calibration pool-a, isti model
digest/quantization, 8k kontekst, output cap, seed i warm-up prvo meri placement i
p50/p90 na kandidatu. Izabrana finalna infrastruktura je jedan RunPod Secure
Cloud RTX 4090 24 GB on-demand pod sa pinovanim image/Ollama runtime-om i
network volume-om. Konačna uparena matrica koristi taj jedan pod, fizički GPU i
runtime; Mac i Azure/T4 ostaju samo razvojna ili fallback procena kapaciteta.

**Zašto.** Hardware-report otkriva full/partial CPU-GPU offload pre skupog run-a,
a p90 estimator daje realan rok i trošak. Jedinstveno okruženje sprečava da
hardver postane confounder.

**Kompromis/pretnja.** Cloud cena i kapacitet se menjaju, a stop/start može
dodeliti drugi fizički GPU; zato fingerprint mismatch blokira resume. Cross-
hardware latency je dijagnostika kapaciteta, ne rezultat modelskog poređenja.

**Kako objasniti usmeno.** „Hardver sam birao pre eksperimenta na potpuno istom
smoke stimulus-u. Kada zamrznem finalnu mašinu, više ne mešam okruženja u
uparene rezultate.”

## ODL-12 — Pre-results experiment lock

**Problem.** I potpuno reproduktivan run može biti metodološki pristrasan ako se
prompt, matcher, tabela ili test promene nakon prvih rezultata.

**Razmatrane alternative.** Samo tekstualni protokol; Git tag bez provere
sadržaja; content-addressed lock koji aktivno blokira scored preflight.

**Izbor.** `experiment-lock-v1` hashira sve metodološke artefakte i unapred
navodi matricu, overlap baseline-a, subset/repetition, metrike, statistiku,
tabele i figure. Razrešavanje ide u dva koraka: `resolve-inputs` upisuje hash-eve
privatnih ulaza i izvedene podskupove čim ti artefakti postoje, bez ijednog
poziva modela, a `finalize` na mernoj mašini dodaje identitet modela i runtime.
Do finalizacije ostaje tačno 14 placeholder-a: prethodnih 13 i hash
model-specifičnog token census-a. Scored preflight zahteva frozen
lock, čisto radno stablo i identične hash/version vrednosti.

**Zašto.** Git istorija daje trag, a mašinska provera sprečava slučajnu ili
post-hoc promenu pre nego što nastane prvi scored izlaz.

**Kompromis/pretnja.** Svaka stvarna promena metode zahteva novu verziju i rerun
pogođenih uslova; to usporava iteraciju nakon freeze-a, namerno.

**Kako objasniti usmeno.** „Pre prvog rezultata sam zamrznuo ne samo parametre,
nego i kod koji ih sprovodi i plan izveštavanja. Runner tehnički odbija rezultat
ako bilo koji zaključani sadržaj ili runtime više nije isti.”

## ODL-13 — Kompaktni i balansirani few-shot primeri

**Problem.** Svih 15 kalibracionih programa je adjudicirano kao defektno.
Korišćenje celih programa zato modelu demonstrira samo izlaze sa problemima i
uvodi reporting-prior bias; dugi programi dodatno troše kontekst.

**Razmatrane alternative.** Tri cela kalibraciona programa; sintetički clean
primer; few-shot bez clean primera; tačni provereni isečci iz kalibracionih
roditelja.

**Izbor.** Zamrzavaju se tačno tri kompaktna isečka iz tri različita
kalibraciona roditelja: clean (`issues: []`), jedan objektivan `correctness` i
jedan objektivan `runtime` primer. Provera je kalibraciona i višemodelska uz
skriptovano ponovno izvršavanje, a ne ljudska. Svaki zapis sadrži parent
ID/hash, tačan kontinuirani opseg ili jednoznačan AST simbol, snippet tekst/hash,
verifikaciju i schema-valid prediction. Loader rekonstruiše snippet iz roditelja,
odbija benchmark poreklo, cele programe, nebalansirane uloge i rendered sadržaj
preko 7.500 karaktera.

**Zašto.** Model dobija i negativan i dva pozitivna demonstraciona ishoda bez
izmišljanja primera ili curenja benchmark-a, uz kontrolisan context overhead.

**Kompromis/pretnja.** Clean snippet ne znači da je ceo roditeljski program
ispravan; tvrdnja se odnosi samo na izolovani opseg, proveren kalibracionim
višemodelskim prolazom i izvršavanjem, ne ljudskom proverom.

**Kako objasniti usmeno.** „Pošto nijedan ceo kalibracioni program nije clean,
nisam fabricirao čist program. Zamrznuo sam provereni clean isečak i dva
objektivna defektna isečka, a loader kriptografski dokazuje njihovo poreklo.”
