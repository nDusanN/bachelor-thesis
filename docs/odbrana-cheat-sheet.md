# Odbrana — jednolistni podsetnik

## Priča za 60 sekundi

„Rad poredi tri lokalna LLM-a kao reviewere Python studentskog koda. RQ1 meri
razliku modela pod istim raw/zero-shot uslovom; RQ2 upareno poredi zero-shot i
few-shot; RQ3 upareno poredi raw i statički obogaćen ulaz. Ne koristim pun
faktorijal: jedan 9-uslovni run deli tri baseline-a između svih RQ pogleda, a
redukcija konteksta je samo fokusirana stress ablation. Referenca je
LLM-assisted, zamrznuta i odvojena od evaluiranih izlaza. Primarno prijavljujem
issue-level micro/macro precision, recall i F1; dodatno severity, localization i
clean FPR. Svi pozivi imaju iste eksplicitne decoding uslove, counterbalanced
redosled i numerisane originalne linije. Immutable manifest i atomski task
zapisi čuvaju raw odgovor, parsed predikciju, hash-eve, modele, hardver i vreme.
Nejasno matching uparivanje ne postaje automatski TP, već zahteva zabeleženu
ljudsku odluku. Statistika je paired bootstrap + Wilcoxon + Holm + effect size.”

## Brojevi koje treba znati

| Stavka | Vrednost |
|---|---:|
| Scored benchmark | 200 programa |
| Kalibracioni skup | 15 disjunktnih programa |
| Model slotovi | 3 |
| Fizički primarni uslovi | 9 (3 baseline + 3 few + 3 static) |
| RQ1 / RQ2 / RQ3 pogledi | 3 / 6 / 6, sa deljenim baseline-ima |
| Few-shot demonstracije | 3 snippet-a: clean / correctness / runtime |
| Ljudski audit reference | 0 od 200 scoring zapisa ima predstavljen `human_audit` (`not_performed`) |
| Context ablation | 2 ćelije, `model_1`, samo `context_stress` |
| Stability subset | 20 uzoraka × 3 ponavljanja × 3 modela |
| Bootstrap | 10.000 resamplova, 95% interval |
| Glavna metrika | issue-level micro F1 |

## Rečenice za ključne odbrane

- **Zašto lokalno?** Privatnost studentskog koda, kontrola runtime-a i
  reproduktivno merenje bez promene udaljenog API modela.
- **Zašto nije ground truth?** Referenca je LLM-assisted, tri-model-adjudicated
  reference dataset sa nezavisnim critic/adjudication koracima. Svih 200
  zamrznutih scoring zapisa ima `human_audit=null`, pa ljudska issue-level
  provera nije predstavljena u korišćenom artefaktu
  (`human_audit_status: not_performed`). To ne tvrdi šta je rađeno van
  zamrznute reference.
- **Zašto temperature 0 nije dovoljna?** Runtime može i dalje varirati; zato
  postoji poseban stability subset i beleži se repeatability.
- **Zašto micro i macro?** Micro meri sve probleme zajedno; macro daje jednaku
  težinu programima i pokazuje heterogenost.
- **Zašto Wilcoxon?** Isti uzorci su na obe strane, F1 nije normalan, pa je
  upareni neparametarski test prikladniji.
- **Zašto Holm?** Više planiranih testova mora kontrolisati family-wise grešku.
- **Zašto ne LLM judge?** Nije dovoljno auditabilan kao jedini matcher;
  automatika koristi kategoriju/lokaciju/simbol, a čovek rešava samo nejasne
  parove.
- **Šta je izvor istine?** `manifest.json` + `records/TASK-*.json`; CSV je
  izvedeni prikaz.
- **Kako sprečavaš HARKing/metodološku promenu posle rezultata?** Scored runner
  zahteva frozen experiment-lock koji unapred hashira prompt, schema-e,
  preprocessore, matricu, matcher, statistiku i plan tabela/figura.
- **Šta se desi sa lošim JSON-om?** Raw izlaz se atomski sačuva kao neuspešan
  zadatak i nikad se ne ocenjuje kao uspeh. Unattended politika nastavlja sledeće
  nezavisne zadatke bez retry-a, a summary ostaje nekonačan.
- **Kako sprečavaš context bias?** Isti limiti i decoding; overflow se eksplicitno
  i upareno isključuje, bez tihog skraćivanja.
- **Zašto RunPod?** Samo kao izvršna infrastruktura posle hardware smoke-a i p90
  procene, ne kao tretman. Svih devet uslova, stability i ablacija ostaju na
  jednom Secure Cloud 4090 podu i zamrznutom runtime-u.
- **Zašto baseline samo jednom?** Isti model/raw/zero poziv je ista condition
  definicija; RQ pogledi dele opservaciju, dok stabilnost meri poseban repeated
  subset.

## Tačna pitanja koja komisija može postaviti

1. **„Zašto niste uradili pun faktorijal svih modela, promptova i
   preprocessora?”** — Zato što tri RQ traže tri planirana glavna efekta; pun
   faktorijal bi povećao trošak i multiplicitet bez opravdane hipoteze.
2. **„Kako dokazujete da je poređenje modela fer?”** — Isti ulaz, schema,
   decoding, context budget i raspored; tačan tag/digest i stvarni tokeni su u
   manifestu.
3. **„Da li seed i temperatura nula garantuju determinizam?”** — Ne apsolutno;
   zato merim stabilnost kroz tri ponavljanja na unapred determinisanom poduzorku.
4. **„Zašto je redosled counterbalanced, a ne samo randomizovan?”** — Rotacija
   eksplicitno raspoređuje svaku varijantu po pozicijama i smanjuje time/thermal
   confounding, dok seed čuva reproduktivnost.
5. **„Šta radite kada prompt ne stane u kontekst?”** — Svaki poziv koristi
   `truncate=false`. Pre scored run-a model-specifičan 16k primary/32k ablation
   1-token census broji
   tačno renderovane promptove; zahtev iznad 6.656 tokena vidljivo se isključuje
   iz uslova i zajedničkog uparenog preseka. Primary je zadržao 1.081/1.197
   zahteva; svih 19 short uzoraka staje u svaku ćeliju, a sva 116 isključenja
   su medium. Ablacija poredi metrike na zajedničkih 11/67, a dobitak
   eligibility redukcije je 29/67. Census ne čuva kod ni izlaz.
6. **„Kako znate da prediction i reference issue predstavljaju isti problem?”**
   — Deterministički kandidat koristi kategoriju i lokaciju/simbol; nejasan par
   zahteva auditabilnu ljudsku odluku.
7. **„Zašto je micro F1 glavna metrika?”** — Direktno meri ukupnu issue-level
   detekciju; macro F1 i clean FPR sprečavaju jednostrano tumačenje.
8. **„Zašto ne koristite accuracy?”** — Dominacija čistih uzoraka može dati visok
   accuracy iako model propušta defekte; precision/recall/F1 razdvajaju greške.
9. **„Kako tretirate program bez predikcije i bez referentnog problema?”** —
   Kao ispravan clean rezultat sa per-sample P/R/F1 = 1, uz posebno prijavljen
   clean FPR.
10. **„Zašto bootstrap i Wilcoxon zajedno?”** — Bootstrap daje interval i
    veličinu razlike; Wilcoxon testira uparenu distribuciju rangova. To su
    komplementarni, ne duplirani rezultati.
11. **„Šta znači nesignifikantan rezultat?”** — Nema dovoljno dokaza za razliku;
    ne znači da su metode ekvivalentne.
12. **„Kako rešavate multiple comparisons?”** — Holm step-down korekcijom unutar
    unapred definisane porodice kontrasta.
13. **„Kako nastavljate run posle nestanka struje?”** — Resume učitava atomske
    task zapise i nastavlja samo nedovršene zadatke ako svi manifest hash-evi i
    runtime/model podaci ostanu isti.
14. **„Može li retry sakriti nestabilnost modela?”** — Automatski retry važi samo
    za transport; nevažeći model output se čuva i zahteva ručnu odluku.
15. **„Koja je najveća pretnja validnosti?”** — LLM-assisted referenca i jedan
    ETF corpus ograničavaju construct/external validity; zato zaključci ostaju
    vezani za ovaj protokol i domen.
16. **„Kako garantujete da few-shot nije data leakage?”** — Primeri moraju biti
    iz zasebnog 15-programskog calibration pool-a; preflight odbija isti
    `sample_id` ili SHA-256 kao u scored benchmark-u.
17. **„Zašto exact localization može biti nepravedan?”** — Semantički tačan
    nalaz može navesti susednu liniju; zato ga prijavljujem kao strogu sekundarnu,
    ne glavnu detekcionu metriku.
18. **„Kako bi se rad ponovio na drugom računaru?”** — Isti commit, privatni
    artefakti sa istim hash-evima, exact model tags/digests i config; razlike u
    hardveru/Ollama verziji ostaju vidljive i latency se ne poredi kao da su iste.
19. **„Zašto niste samo koristili MacBook?”** — Kontrolni llama3 test je prešao
    šest minuta i izazvao 4.15 GB swap-a; finalni izbor se zato donosi tek posle
    identičnog short/medium/long smoke-a sa zabeleženim offload-om.
20. **„Da li Spot i on-demand rezultati mogu u istu tabelu?”** — Ne. Spot je
    cost/reliability izbor; svi finalni upareni uslovi koriste jedan fiksni
    SKU/runtime i isti acquisition režim.
21. **„Kako dokazujete da odluke nisu menjane posle uvida u rezultate?”** —
    Finalizovani i commit-ovani experiment-lock je content-addressed; mismatch
    blokira preflight, a suštinska promena zahteva novu verziju i rerun.
22. **„Zašto RQ2 i RQ3 nemaju sopstveni novi baseline run?”** — Zato što bi to
    bio isti uslov, ne nova kontrola. Jedan counterbalanced 9-condition schedule
    čuva zajednički baseline, a svaki kontrast koristi presek eligible uzoraka.
23. **„Kako imate clean few-shot primer ako su svih 15 programa defektni?”** —
    Clean oznaka važi za kompaktni isečak proveren kalibracionim višemodelskim
    prolazom i izvršavanjem (ne ljudski), a ne za ceo program.
    Parent/span/snippet hash se proveravaju, uz još jedan correctness i jedan
    runtime snippet; ništa nije sintetički izmišljeno.

Detaljna obrazloženja i kompromisi su u
[dnevniku odluka](odluke-arhitektura-eksperiment.md).
