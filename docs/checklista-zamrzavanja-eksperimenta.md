# Checklista za zamrzavanje eksperimenta pre prvog scored izlaza

`experiments/experiment-lock-v1.json` je mašinski proverljiv paket odluka.
Trenutno je namerno `status=template`: privatni benchmark/reference artefakti i
tri konačna modela još nisu prisutni. Nijedan RQ/stability/ablation run ne može
početi online dok lock nije potpuno razrešen i zamrznut.

## Šta je već zaključano

- [x] Jedna primarna matrica sa 9 jedinstvenih acquisitions; RQ1/RQ2/RQ3 su
  zaključani pogledi koji dele tri raw-zero baseline-a bez ponovnog poziva.
- [x] Poseban stability poduzorak, broj ponavljanja i seed.
- [x] Warm-up, counterbalanced redosled i random seed.
- [x] Context/output limit, zabrana tihog truncation-a i paired exclusion.
- [x] Timeout, retry samo za transport i exact-manifest resume.
- [x] Prediction/reference schema, taksonomija i severity.
- [x] Zero-shot prompt i kompaktni few-shot format: tačno tri balansirana,
  provenance-proverena calibration snippet-a uz fiksan size limit.
- [x] Raw, pylint/static i context-reduction algoritmi, tačan pylint config i
  verzije direktnih dependencies.
- [x] Matcher, micro/macro metrike, clean FPR, severity/localization.
- [x] 10.000-resample paired bootstrap, Wilcoxon, Holm i rank-biserial efekat.
- [x] Raw/parsed output schema, atomic checkpoint i analysis/estimator kod.
- [x] Unapred deklarisane tabele, figure, kolone i format.
- [x] Post-freeze pravilo promene.

Svaka stavka je predstavljena konkretnim SHA-256 u lock-u, ne samo tekstualnom
tvrdnjom.

## Šta ostaje eksplicitno nerazrešeno

- [ ] Tačan SHA-256 i redosled `samples.jsonl`.
- [ ] Tačan SHA-256 finalnog `reference-v1.jsonl`.
- [ ] Hash calibration pool-a i fiksnih few-shot exemplara.
- [ ] Tri Ollama taga, digest-a, quantization nivoa i advertised context window-a.
- [ ] Konačni hardware/software runtime (jedan lokalni host ili jedan Azure SKU).

Ovo nisu dozvoljene odluke „posle rezultata”: moraju biti razrešene, pregledane
i commit-ovane **pre prvog scored inference poziva**.

Few-shot zapis se popunjava po
`schemas/few-shot-exemplar-v1.schema.json`, bez uvida u benchmark predikcije:
tačno jedan clean snippet sa `issues: []`, jedan correctness i jedan runtime
snippet, iz tri različita calibration roditelja. Loader mora uspešno dokazati
parent/span/snippet hash i size balance pre finalizacije lock-a.

## Procedura

1. Proveri da finalni privatni artefakti postoje na zaključanim putanjama i da
   preflight potvrđuje 200/15 disjunktnih programa.
2. Zamrzni model slotove u `.env`; proveri digest/quantization kroz neocenjeni
   calibration-only matched hardware smoke i izaberi jednu finalnu okolinu.
3. Na finalnoj okolini instaliraj tačno `requirements.txt`, Ollama/driver/OS koji
   će se koristiti za sve uslove.
4. Commit-uj sav kod i konfiguracije. `git status --short` mora biti prazan.
5. Finalizuj lock:

   ```bash
   python scripts/experiment_lock.py finalize \
     --path experiments/experiment-lock-v1.json
   ```

6. Pregledaj diff: dozvoljene promene su samo razrešeni privatni hash-evi,
   model identiteti, runtime i `frozen_at`. Commit-uj finalizovani lock.
7. Na finalnoj mašini pokreni:

   ```bash
   python scripts/experiment_lock.py verify \
     --path experiments/experiment-lock-v1.json
   python cli.py preflight experiments/configs/primary_matrix.yaml \
     --output experiments/results/primary-preflight.json
   ```

8. Tek nakon oba uspešna koraka pokreni scored run. Online preflight odbija:
   unresolved placeholder, dirty worktree, drugačiji hash fajla, model,
   quantization/context, OS/CPU/GPU/driver/Ollama/Python/package verziju ili
   konfiguraciju koja nije deo lock-a.

## Post-freeze politika

Posle `status=frozen` nema menjanja metode na osnovu viđenih rezultata. Svaka
suštinska promena dobija novi `thesis-experiment-vX.Y.Z`, novi lock i ponovno
izvršavanje svih pogođenih uslova. To uključuje model, prompt/exemplar, schema,
preprocessor/linter, uzorak/isključenje, generation parametar, raspored,
repetition, matcher, metriku/test/korekciju, runtime ili format izlaza.

Dozvoljene su samo analize koje su već navedene u
`experiments/analysis-spec-v1.yaml`. Neočekivana post-hoc analiza mora biti jasno
označena kao eksplorativna i ne menja unapred definisane zaključke.

Novi template se eksplicitno pravi novom verzijom i putanjom; postojeći frozen
lock se ne finalizuje ponovo:

```bash
python scripts/experiment_lock.py create-template \
  --experiment-version thesis-experiment-v1.2.0 \
  --path experiments/experiment-lock-v1.2.json
```

## Kako objasniti komisiji

„Pre rezultata sam napravio content-addressed ugovor eksperimenta. Lock ne čuva
samo YAML parametre: hashira kod koji pravi prompt i preprocesiranje, schema-e,
matcher, statistiku, plan tabela i izlazni format. Privatni podaci i modeli su
prvo eksplicitni placeholder-i; scored runner je tehnički blokiran dok njihove
tačne hash/digest vrednosti i finalni runtime nisu upisani. Posle zamrzavanja
svaka metodološka promena znači novu verziju i rerun pogođenih uslova.”
