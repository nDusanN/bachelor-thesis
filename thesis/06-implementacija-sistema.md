# 6. Implementacija i arhitektura sistema

## 6.1 Pregled arhitekture

Sistem je Python paket `reviewer` sa CLI omotačem, projektovan tako da naučni
tok podataka i proizvodni tok podataka dele isti model, ali **ne dele ugovor
podataka**.

```text
                 privatni uzorak                zamrznuta referenca
                        │                              │
                        ▼                              │
      ┌──────────────────────────────┐                 │
      │  priprema ulaza              │                 │
      │  raw / static / reduction    │                 │
      └──────────────┬───────────────┘                 │
                     ▼                                 │
      ┌──────────────────────────────┐                 │
      │  sastavljanje upita          │                 │
      │  zero_shot / few_shot        │                 │
      └──────────────┬───────────────┘                 │
                     ▼                                 │
      ┌──────────────────────────────┐                 │
      │  Ollama, lokalno             │                 │
      │  izlaz ograničen šemom       │                 │
      └──────────────┬───────────────┘                 │
                     ▼                                 │
      ┌──────────────────────────────┐                 │
      │  validacija predviđanja      │                 │
      │  JSON  →  šema               │                 │
      └───────┬──────────────┬───────┘                 │
              │              │                         │
   naučna grana│              │proizvodna grana         │
              ▼              ▼                         ▼
   ┌────────────────────┐  ┌──────────────┐   ┌──────────────────┐
   │ deterministički    │◄─┼──────────────┼───┤  referenca       │
   │ evaluator          │  │  adapter     │   └──────────────────┘
   └───────┬─────┬──────┘  │  prikaza     │
           │     │         └──────┬───────┘
           ▼     ▼                ▼
   konačna   dvosmisleni    dijagnostike i
   uparivanja   parovi        verdikt (UI)
                  │
                  ▼
        zabeležena arbitraža
```

Dve osobine dijagrama su namerne i nose metodološku težinu.

**Referenca ulazi samo u naučnu granu.** Adapter prikaza nikada ne vidi
referentnu anotaciju, pa proizvod ne može slučajno da prikaže „tačan odgovor”
niti da se metrika izračuna iz nečega što je proizvod već znao.

**Dvosmisleni parovi izlaze iz automatskog toka.** Oni ne završavaju ni kao tačno
pozitivni ni kao lažno pozitivni, već kao zaseban artefakt koji zahteva
zabeleženu odluku.

## 6.2 Granice komponenata

| Komponenta | Datoteka | Odgovornost | Šta izričito **ne** radi |
|---|---|---|---|
| CLI | `cli.py` | dve komande: pregled jedne datoteke i pokretanje eksperimenta | ne sadrži logiku merenja |
| Konfiguracija | `src/reviewer/config.py` | validacija zamrznutog plana eksperimenta | ne popravlja nedosledan plan |
| Učitavanje podataka | `src/reviewer/dataset.py` | spajanje uzoraka i referenci, filtriranje po opsegu | ne menja i ne normalizuje izvorni kod |
| Priprema ulaza | `src/reviewer/preprocessing/` | tri varijante pripreme | ne menja numeraciju linija |
| Sastavljanje upita | `src/reviewer/prompting/` | dve strategije upita | ne bira primere van kalibracionog skupa |
| Klijent modela | `src/reviewer/ollama_client.py` | HTTP poziv lokalnoj izvršnoj sredini, merenje | ne preuzima modele |
| Orkestrator | `src/reviewer/reviewer.py` | jedan pregled: priprema → upit → poziv → validacija | ne računa metrike |
| Evaluator | `src/reviewer/evaluation/metrics.py` | uparivanje i metrike po uzorku | ne razrešava dvosmislenost |
| Statistika | `src/reviewer/evaluation/statistics.py` | intervali, testovi, korekcija, veličina efekta | ne bira poređenja |
| Operativne mere | `src/reviewer/evaluation/operational.py` | validnost, latencija, ponovljivost | ne ulazi u primarne metrike |
| Pokretač eksperimenta | `src/reviewer/experiment.py` | petlja varijanta × uzorak × ponavljanje, upis CSV i JSONL | ne interpretira rezultate |
| Konsolidacija anotacija | `src/reviewer/annotation/consolidation.py` | spajanje faza anotacije u zamrznutu referencu | ne prihvata sporan slučaj bez arbitraže |
| Adapter prikaza | `src/reviewer/schemas/product.py` | izvođenje dijagnostika i verdikta | ne dodiruje referencu i ne utiče na metrike |
| VS Code klijent | `apps/vscode-extension/src/extension.ts` | komanda, transport, dijagnostike i panel | ne učitava privatne podatke i ne učestvuje u merenju |
| Integracioni adapter | `apps/vscode-extension/src/reviewAdapter.ts` | validacija ugovora i izvedeni prikaz | ne uvozi interfejs uređivača |

Pomoćne skripte odvojene su od biblioteke: `scripts/dataset/build_raw_dataset.py`
gradi podele, `scripts/dataset/validate_jsonl.py` ih nezavisno proverava,
`scripts/dataset/consolidate_annotations.py` pokreće konsolidaciju, a
`scripts/export_schemas.py` generiše JSON Schema artefakte iz modela i u režimu
`--check` obara build ako su zastareli.

## 6.3 Ugovori podataka

Tri ugovora iz poglavlja 2.5 implementirana su kao `pydantic` modeli sa
zabranjenim dodatnim poljima, i izvezena kao JSON Schema datoteke u `schemas/`.

| Šema | Model | Verzija |
|---|---|---|
| `review-prediction-v1.schema.json` | `ReviewResult` | `review-prediction-v1.0.0` |
| `reference-annotation-v1.schema.json` | `ReferenceAnnotation` | `reference-annotation-v1.0.0` |
| `vscode-review-view-v1.schema.json` | `VSCodeReviewViewModel` | `vscode-review-view-v1.0.0` |
| `teacher-proposal-v1.schema.json` | `TeacherProposal` | faza anotacije |
| `critic-review-v1.schema.json` | `CriticReview` | faza anotacije |
| `adjudication-review-v1.schema.json` | `AdjudicationReview` | faza anotacije |
| `experiment-config-v1.schema.json` | `ExperimentConfig` | `experiment-config-v1.0.0` |

Asimetrija između predviđanja i reference je namerna. Predviđanje je **kompaktno**
jer se od malog lokalnog modela ne može tražiti da popuni bogat zapis sa
verifikacijom i poreklom; referenca je **bogata** jer mora da izdrži proveru.
Evaluator premošćuje tu razliku uparivanjem po kategoriji i lokaciji, a ne po
tekstu (poglavlje 5.7).

## 6.4 Izabrani implementacioni izazovi

Ovo poglavlje ne opisuje ceo kod, nego šest mesta na kojima je jednostavno rešenje
bilo pogrešno.

### 6.4.1 Strukturirani izlaz i tri nivoa validnosti

**Problem.** Model treba da vrati JSON, a modeli reda 7–8 milijardi parametara
često dodaju objašnjenje ispred ili iza objekta, ili proizvedu strukturu koja
liči na traženu, ali nije.

**Rešenje.** Primenjena su dva nezavisna sloja. Prvi je ograničavanje generisanja
na nivou izvršne sredine: JSON Schema izvedena iz `pydantic` modela prosleđuje se
Ollami kao `format`.

```python
payload = {
    "model": model,
    "messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ],
    "format": json_schema or "json",
    "stream": False,
    "options": {"temperature": temperature, "seed": seed},
}
```
*Isečak 6.1 — `src/reviewer/ollama_client.py`, metoda `OllamaClient.chat_json`.*

Drugi sloj je validacija na strani klijenta, koja **razdvaja dve vrste otkaza**.
Orkestrator ne vraća prosto „neuspeh”, nego zapis koji zasebno beleži da li je
izlaz bio sintaksno ispravan JSON i da li je zadovoljio šemu:

```python
try:
    data = json.loads(resp.content)
except json.JSONDecodeError as error:
    return ReviewRun(..., json_valid=False, schema_valid=False, error=str(error))

try:
    result = ReviewResult.model_validate(data)
except ValidationError as error:
    return ReviewRun(..., json_valid=True, schema_valid=False, error=str(error))
```
*Isečak 6.2 — `src/reviewer/reviewer.py`, funkcija `run_review` (skraćeno).*

**Zašto je razdvajanje bitno.** To su različiti kvarovi sa različitim
posledicama: neispravan JSON znači da izlaz nije ni mašinski čitljiv, dok
ispravan JSON koji ne prolazi šemu znači da je model razumeo format ali ne i
ugovor. Prvi kvar je fatalan za proizvod; drugi je popravljiv strožim upitom.
Mešanje ta dva u jednu meru sakrilo bi taj nalaz.

**Posledica za merenje.** Neuspešno izvršavanje se ne izostavlja iz rezultata.
Beleži se kao izvršavanje sa nula predviđanja, čime svi referentni defekti tog
uzorka postaju lažno negativni. Odbacivanje neuspeha bilo bi pristrasno u korist
modela koji češće otkazuju.

### 6.4.2 Dvosmislenost u uparivanju koja ne sme tiho da nestane

**Problem.** Kada model prijavi dva defekta u istoj funkciji, a referenca sadrži
tri, greedy uparivanje po najboljem preklapanju uvek proizvede neki broj — ali
taj broj meri redosled obilaska, a ne detekciju.

**Rešenje.** Kandidat se formira samo uz poklapanje kategorije i uz preklapanje
linija ili poklapanje simbola. Zatim se iterativno prihvataju **isključivo**
parovi koji su jedinstveni sa obe strane:

```python
while remaining:
    pred_counts = Counter(pair.prediction_id for pair in remaining)
    ref_counts = Counter(pair.reference_issue_id for pair in remaining)
    unique = [
        pair
        for pair in remaining
        if pred_counts[pair.prediction_id] == 1
        and ref_counts[pair.reference_issue_id] == 1
    ]
    if not unique:
        break
    ...
```
*Isečak 6.3 — `src/reviewer/evaluation/metrics.py`, funkcija `_unique_strong_matches`.*

Kada više nema jednoznačnih parova, petlja se prekida. Preostale povezane
komponente ostaju **dvosmisleni parovi**, a rezultat uparivanja nosi zastavicu
koja govori da tabela nije konačna dok se oni ne razreše (`MatchResult.is_final`,
`requires_adjudication`). Broj nerazrešenih parova je kolona u izlaznom CSV-u.

Simbol na strani predviđanja se **ne uzima od modela**, nego se izvodi iz
apstraktnog sintaksnog stabla izvornog koda na osnovu prijavljenih linija; model
tako ne može da dobije poen za pogađanje imena funkcije.

**Zašto ovako.** Alternativa — model-sudija koji odlučuje da li dva opisa
označavaju isti defekt — prebacila bi ključnu meru u neproverljiv postupak.
Ovako je svaka nejednoznačnost vidljiva, prebrojiva i mora da bude razrešena
zabeleženom odlukom pre nego što se rezultat sme prikazati.

### 6.4.3 Redukcija konteksta uz očuvanje koordinata

**Problem.** Ako se iz koda uklone linije radi skraćivanja ulaza, sve linije
ispod pomeraju se naviše. Model bi tada prijavljivao ispravne defekte na
pogrešnim koordinatama, a evaluator bi ih brojao kao promašaje — merio bi se
pomak numeracije, ne detekcija.

**Rešenje.** Zadržane linije se ne prenumerišu. Skupljaju se originalni brojevi
zadržanih linija, a formatiranje ispisuje `(broj, sadržaj)` parove:

```python
retained_lines.update(range(_node_start(node), node.end_lineno + 1))
...
source_lines = code.splitlines()
selected = [
    (line_number, source_lines[line_number - 1])
    for line_number in sorted(retained_lines)
]
return format_numbered_lines(selected)
```
*Isečak 6.4 — `src/reviewer/preprocessing/context_reduction.py`.*

Dekoratori se uključuju u opseg čvora, jer bi u suprotnom prvi red definicije
bio odsečen. Ako se kod ne parsira, priprema se tiho vraća na `raw`, pa ablacija
nikada ne pada zbog ulaza.

Ovo svojstvo je pokriveno testom
`tests/test_preprocessing_and_config.py::test_context_reduction_preserves_original_coordinates`,
jer je reč o pretpostavci od koje zavisi validnost cele ablacione studije.

### 6.4.4 Sastavljanje upita sa primerima otporno na curenje

**Problem.** Najlakši način da se dobiju dobri few-shot primeri jeste da se uzmu
iz istog skupa nad kojim se meri. To bi rezultat učinilo bezvrednim, a greška bi
bila nevidljiva u izlazu.

**Rešenje.** Zabrana nije dokumentaciona nego izvršna. Manifest kalibracionog
skupa mora **tačno** da odgovara zamrznutoj vrednosti, a format zahteva tri
kompaktna snippet-a iz različitih roditelja: clean, correctness i runtime.
Loader proverava obe podele, parent identitet, tačan opseg ili AST simbol,
snippet sadržaj i hash:

```python
if manifest != expected_manifest:
    raise ValueError("few-shot calibration pool manifest is not frozen")
...
if benchmark_hashes & calibration_hashes:
    raise ValueError("calibration and scored benchmark code hashes overlap")
...
if {exemplar.role for exemplar in exemplars} != REQUIRED_ROLES:
    raise ValueError("few-shot exemplars require clean, correctness, and runtime balance")
if exemplar.snippet != expected_snippet:
    raise ValueError("snippet is not exact parent source")
```
*Isečak 6.5 — `src/reviewer/prompting/few_shot.py`, funkcija `_load_bundle` (skraćeno).*

Dodatno se validira `ReviewResult`, nezavisna verifikacija, maksimalno 50 linija
i 1.500 karaktera po snippet-u, kao i 7.500 karaktera ukupnog rendered bloka.
Clean primer mora imati `issues: []`, a correctness/runtime po jedan problem
odgovarajuće vrste unutar izabranog opsega. Tako se izbegava reporting-prior bias
koji bi nastao jer su svih 15 celih kalibracionih programa defektni.

**Zašto ovako.** Curenje podataka je greška koja **poboljšava** rezultat, pa je
neće otkriti niko ko gleda samo brojeve. Jedina odbrana je da postupak padne
zatvoreno pre nego što merenje uopšte počne.

### 6.4.5 Zamrzavanje modela bez tihog preuzimanja

**Problem.** Uobičajeno ponašanje alata jeste da nedostajući model preuzme
automatski. Tokom višesatnog merenja to znači da se u eksperiment može uvesti
druga verzija modela, bez traga u rezultatima.

**Rešenje.** Sistem proverava listu lokalno instaliranih modela i **odbija** da
nastavi ako traženi model nije već prisutan; ujedno vraća sažetak, koji se upisuje
u svaki red rezultata:

```python
if matched is None:
    raise OllamaError(
        f"Required frozen model {model!r} is not installed; install it before the run"
    )
digest = matched.get("digest")
return digest if isinstance(digest, str) else None
```
*Isečak 6.6 — `src/reviewer/ollama_client.py`, metoda `OllamaClient.ensure_model`.*

Provera se izvršava jednom po varijanti, pre petlje po uzorcima, pa se neispravno
podešeno merenje prekida odmah, a ne posle nekoliko sati.

### 6.4.5a Zabrana skrivenog skraćivanja i token census

Svaki `/api/chat` zahtev šalje `truncate: false`. Odgovor HTTP 400 sa kodom
`exceed_context_size_error` parsira se u tipiziran otkaz sa poljima
`n_prompt_tokens` i `n_ctx`; detail može biti direktan objekat ili jedan
JSON-string-enkodovan objekat sa ugnježdenim `error` poljem. Parser radi najviše
jedno dekodovanje i jedno raspakivanje; neispravan ili nepovezan envelope ostaje
fatalna protocol greška i ne ulazi u transport retry. Pre finalizacije lock-a
alat `scripts/token_census.py` prolazi kroz 1.197 primarnih i 134 ablaciona
tačno renderovana zahteva sa privremenim `num_ctx=16384`, odnosno `32768` za
ablaciju, i `num_predict=1`;
stability hash-verifikovano koristi odgovarajuće primary baseline count-ove.
Atomski checkpoint omogućava resume, a izlaz namerno sadrži samo identitete,
hash-eve, token count, probe-overflow indikator i eligibility. Dva uzastopna
identična probe-a moraju dati isti count da bi cache-sensitive metrika pala
zatvoreno.

I zahtev koji je unapred isključen coarse character pravilom zadržava puni
preprocess-ovan i renderovan prompt za census identitet i brojanje. Scored
raspored ga i dalje ne šalje modelu. Generator pre poziva odbija prazan prompt
ili neslaganje stvarnog sadržaja sa system/user hash-evima i veličinama u
`RequestSnapshot`-u.

Posle potpune census identity validacije, helper kopira tačan frozen
eligibility u `PreparedReview` i `RequestSnapshot`: token-eligible coarse-only
zahtev dobija `excluded=false`, a token-ineligible zahtev frozen token razlog.
Bez učitanog census-a (`None`, ne prazan rečnik) postojeći coarse status ostaje
na snazi; `run_prepared_review` i dalje odbija svaki stvarno isključen zahtev.

Preflight zatim zahteva isti census SHA, config/request/prompt hash, model
tag/digest/kvantizaciju/context i Ollama verziju. Zahtevi iznad 6.656 tokena
postaju manifestom označeni `excluded` pre poziva modela. Primarni kontrasti
koriste presek eligible ID-eva, a stability i ablacija upareno isključuju uzorak.
Ablacioni izveštaj dodatno čuva direktnu podobnost 11/67 naspram 40/67 i
operativni dobitak redukcije 29/67, dok se metričko poređenje vrši na zajedničkih
11.

Hardware smoke normalizuje dve vrste očekivanog long capacity nalaza: hard
Ollama odbijanje i soft prekoračenje fiksnog input budžeta posle uspešnog
odgovora. Oba čuvaju `prompt_tokens`, efektivni limit i izvor limita, ali samo
za neocenjeni deklarisani long band; scored pojava ostaje fatalna.
Poseban `diagnostic_failure` status dozvoljen je samo hardware benchmark-u kada
je odgovor prisutan i potvrđeni su tačan model, kontekst i puni GPU, ali izlaz
ne prolazi JSON/schema/completion/coordinate ugovor. Sirov odgovor, greška,
tokeni i latencija ostaju sačuvani; public smoke i scored run ne koriste ovu
iznimku.

Polje `raw_response` jedino je tekstualno polje run ugovora koje ne primenjuje
opšte Pydantic uklanjanje okolnih whitespace znakova. Čuva se tačan dekodovan
Ollama message string, uključujući Unicode i granične nove redove, a SHA-256 se
računa nad UTF-8 bajtovima upravo te vrednosti. Neslaganje sadržaja i hash-a
ostaje fatalan dokaz korupcije.

### 6.4.6 Konfiguracija i konsolidacija koje padaju zatvoreno

**Problem.** Zamrznut dizajn iz poglavlja 5.3 lako se naruši običnom izmenom
YAML datoteke — dodavanjem četvrtog modela, promenom temperature ili mešanjem
strategija upita unutar istog pitanja.

**Rešenje.** Plan eksperimenta se validira pre izvršavanja, a pravila su
specifična po istraživačkom pitanju:

```python
uses_few_shot = any(variant.prompt == "few_shot" for variant in self.variants)
if uses_few_shot and self.calibration_pool_id is None:
    raise ValueError("few-shot variants require the frozen calibration_pool_id")
...
if self.research_question == "PRIMARY":
    if len(self.variants) != 9 or observed != expected:
        raise ValueError("PRIMARY requires exactly nine unique model/condition cells")
```
*Isečak 6.7 — `src/reviewer/config.py`, validator `validate_frozen_design` (skraćeno).*

Konfiguracija dodatno odbija uzorke opsega `excluded`, zahteva jedinstvena imena
varijanti, jedan `analysis_views_path` i jedinstven output direktorijum sa
manifestom i atomskim task zapisima.

Isti princip primenjen je i na konsolidaciju anotacija: alat proverava sažetke
izvora i potpunu pokrivenost faza, primenjuje izmene kritičara i izričite odluke
arbitra, zadržava odbačene kandidate u istoriji i **odbija da sam prihvati**
slučaj u kome je kritičar tražio izmenu ili odbacivanje bez odluke arbitra.
Nepoznat identifikator u ulazu arbitraže takođe je greška, a ne poruka
upozorenja.

### 6.4.7 Verifikacija rezultata i analiza sa očuvanim otkazima

Povratni paket sa merne mašine ne prihvata se samo zato što direktorijum postoji.
Modul `result_bundle.py` proverava tačan skup datoteka iz `SHA256SUMS`, pečat i
terminalski marker, Git bundle i commit zamrznutog izvora, svih 69 statičkih
artefakata iz lock-a, runtime manifest, token census, manifeste, rasporede,
pojedinačne zapise i sažetke sve tri faze. Kanonski identitet uključuje i
eksplicitni run ID, pa se stari `final-20260831` ne može tiho analizirati kao
`final-20260831-r2`.

Zamrznuti `analysis.py` namerno ostaje nepromenjen i odbija svaki skup sa
otkazom. Naknadni modul `posthoc_analysis.py` zato ne menja zapis niti evaluator,
nego jasno označava odstupanje: ponovo reprodukuje svako sačuvano uparivanje,
primenjuje evidentirane odluke samo na postojeće kandidate i paralelno računa
uslovni i failure-penalized pogled. Javna projekcija prolazi kroz eksplicitnu
listu agregatnih polja; generator odbija privatne identifikatore uzoraka, zadataka
i pojedinačnih defekata.

```python
if expected_run_id == "final-20260831":
    raise ValueError("the immutable failed old-GPU run is not canonical")
...
"failed_outputs_coerced_to_success": False,
"automatic_retries_performed": False,
"human_audit_status": "not_performed",
```
*Isečak 6.8 — zaštita kanonskog identiteta i politika postakvizicione analize
(skraćeno).*

## 6.5 Testiranje implementacije

Testovi ne pokrivaju kod ravnomerno; pokrivaju **pretpostavke od kojih zavisi
validnost merenja**.

| Datoteka | Šta štiti |
|---|---|
| `tests/test_schema.py` | ugovori podataka: kompaktnost predviđanja, izvedeni verdikt, odbijanje defekta zavisnog od specifikacije bez specifikacije, odbijanje neverifikovanog prihvaćenog defekta, jedinstvenost identifikatora |
| `tests/test_evaluation.py` | uparivanje: neslaganje kategorije nije poklapanje, poklapanje samo po simbolu ostaje dvosmisleno, više-na-više zahteva arbitražu, stopa lažnih prijava na ispravnim programima |
| `tests/test_dataset.py` | disjunktnost podela, odbijanje preklapanja sažetaka, stratifikacija kalibracionog izbora, ignorisanje privatnih putanja |
| `tests/test_consolidation.py` | asimetrična pravila konsolidacije, zatvoren otkaz bez arbitraže, provera porekla i verzija upita |
| `tests/test_statistics.py` | determinizam butstrepa uz seme, veličina efekta, očuvanje redosleda kod Holmove korekcije, ponovljivost |
| `tests/test_preprocessing_and_config.py` | očuvanje koordinata pri redukciji, zamrznut dizajn konfiguracija, aktuelnost izvezenih šema |
| `tests/test_few_shot_exemplars.py` | parent/span/snippet poreklo, clean/correctness/runtime balans i size limit kompaktnih demonstracija |
| `tests/test_runner_hardening.py` | atomski resume, counterbalanced redosled, fail-closed izlaz i hardware diagnostic režim |
| `tests/test_token_census.py` | content-free census, model-specifični count/eligibility, resume i paired exclusions |
| `tests/test_runpod_automation.py` | tačan SSH parser, image/runtime manifest, privatni allowlist i dry-run bez provisioning-a |
| `tests/test_experiment_lock.py` | hash površina metode i zabrana scored run-a sa unresolved lock-om |
| `tests/test_methodology_freeze.py` | zamrznute verzije uputstva i upita, očuvano poreklo pilota, agregatnost izveštaja o kalibraciji |
| `apps/vscode-extension/src/test/reviewAdapter.test.ts` | granice proizvodnog adaptera: neispravan izlaz modela, linije van opsega, izvedeni verdikt i težina, omotač odgovora i provera adrese, umetanje HTML-a |

Pokretanje:

```bash
python -m pip install -r requirements.txt
python scripts/export_schemas.py --check
python -m pytest -q

cd apps/vscode-extension && npm ci && npm run check
```

Završno pokretanje obuhvatilo je 176 Python testova i 5 TypeScript testova;
svi su prošli. Provera izvezenih šema, kompilacija Python modula i TypeScript
type-check takođe su završeni bez greške (Prilog A).

Ovi testovi ne dokazuju da su rezultati tačni. Oni sprečavaju klasu tihih grešaka
koje bi rezultat učinile netačnim bez vidljivog kvara — pomereni brojevi linija,
procureli primeri, neusklađena šema, tiho razrešena dvosmislenost.

## 6.6 Dizajn proizvoda i integracija u razvojno okruženje

Produktna komponenta odgovara na pitanje koje merenje ne pokriva: kako isti
lokalni model izgleda kao alat koji se koristi tokom pisanja koda.

### Ugovor prikaza

Prikaz se izvodi iz **validiranog** predviđanja, determinističkim adapterom.
Preslikavanje težine u nivo dijagnostike je fiksno, opsezi linija se prevode iz
numeracije od 1 u numeraciju od 0 koju koristi uređivač, a verdikt se izvodi iz
prisustva dijagnostika:

```python
final_verdict=(
    "primary_issues_found" if diagnostics else "no_primary_issues"
)
```
*Isečak 6.9 — `src/reviewer/schemas/product.py`, funkcija `to_vscode_view_model`.*

| Težina defekta | Nivo dijagnostike u uređivaču |
|---|---|
| `critical`, `high` | `error` |
| `medium` | `warning` |
| `low` | `information` |

Sekundarni nalazi održivosti prenose se u zaseban odeljak prikaza, a okidači
defekata u listu napomena o graničnim slučajevima. Time korisnik vidi i ono što
naučna metrika namerno ignoriše, bez da to utiče na metriku.

### Zašto je verdikt izveden, a ne generisan

Da model sam proizvodi verdikt, verdikt bi bio četvrti, nekontrolisani izlaz koji
bi mogao da protivreči sopstvenoj listi defekata i koji bi se nužno pojavio i u
naučnom toku. Izvođenjem verdikta u proizvodnom sloju postiže se da je on uvek
konzistentan sa listom i da **ne postoji** u podacima nad kojima se meri.

### Stanje implementacije

Proizvodni deo rada nastao je uvozom postojećeg prototipa iz
`nDusanN/ai-code-review-extension` i njegovom integracijom sa javnim ugovorima
rada. Tačan izvorni commit, potpuna lista uvezenih datoteka i izmene zabeleženi
su u `apps/vscode-extension/IMPORTED_FROM_UPSTREAM.md`.

Implementirano je i verzionisano:

| Artefakt | Putanja | Uloga |
|---|---|---|
| ugovor prikaza `vscode-review-view-v1.0.0` | `schemas/vscode-review-view-v1.schema.json` | šema modela prikaza |
| deterministički adapter (Python) | `src/reviewer/schemas/product.py` | prevođenje predviđanja u model prikaza |
| test izvedenog verdikta | `tests/test_schema.py::test_product_verdict_and_edge_notes_are_derived` | verdikt i napomene su izvedeni, ne generisani |
| kompletan VS Code klijent | `apps/vscode-extension/src/extension.ts` | registracija komande, otkazivanje, transport, dijagnostike i panel |
| integracioni adapter (TypeScript) | `apps/vscode-extension/src/reviewAdapter.ts` | granica prema prototipu: zahtev, stroga validacija, izvedeni prikaz |
| testovi integracionog adaptera | `apps/vscode-extension/src/test/reviewAdapter.test.ts` | rizične granice, ne pokrivenost |
| uputstvo za pokretanje | `apps/vscode-extension/README.md` | instalacija, build, test i F5 demo |
| obrazloženje odluka proizvoda | `apps/vscode-extension/docs/odluke-i-odbrana.md` | odluke i podsetnik za odbranu |
| CLI putanja za pregled jedne datoteke | `cli.py` | demonstracija bez uređivača |

Integracioni adapter je namerno **neutralan u odnosu na radni okvir**: on ne
uvozi programski interfejs uređivača, nego izlaže čiste funkcije koje uvezeni
klijent poziva — `buildOllamaChatRequest`,
`extractOllamaChatContent`, `parseReviewResult`, `deriveReviewView`,
`validateEndpoint` i `renderSafeSummary`. Zbog toga se ceo sloj proverava
običnim testovima, bez pokretanja uređivača:

```bash
cd apps/vscode-extension && npm ci && npm run check
```

Ključno svojstvo je da adapter koristi **istu generisanu šemu** koju proizvodi
naučni deo (`schemas/review-prediction-v1.schema.json`), pa ugovor ne može da se
razidje između dva jezika, a da to ne obori proveru. Pri tome nema zavisnosti od
Pythona u vreme izvršavanja.

Repozitorijum sadrži manifest, registraciju komande i izvor kompletnog
proširenja, ali ne sadrži generisani VSIX ni metapodatke za objavljivanje na
Marketplace-u. Pokretanje u Extension Development Host-u opisano je korak po
korak u `apps/vscode-extension/README.md` i oslanja se na zvanični programski
interfejs za proširenja [15]{vscode_api}. Automatski testovi proveravaju build,
ugovor i transformacije; ručni F5 demo ostaje uslov za snimak stvarnog panela.

Podela odgovornosti:

| Sloj | Odgovornost | Status |
|---|---|---|
| Uređivač (uvezeni prototip) | registracija komande, napredak i otkazivanje, podešavanja, prikaz dijagnostika i panela | implementirano u `apps/vscode-extension/src/extension.ts` |
| Integracioni adapter | sastavljanje zahteva, stroga validacija, izvedeni prikaz, provera adrese, bezbedan sažetak | implementirano ovde |
| Adapter prikaza (Python) | prevođenje validiranog predviđanja u model prikaza za naučnu granu | implementirano ovde |
| Pozadinski sloj | priprema ulaza, upit, poziv modela, validacija | implementirano ovde |
| Ollama | izvršavanje modela | spoljna komponenta |

Granica je namerno postavljena tako da klijent **ne sadrži nikakvu logiku
pregleda**: on prima već validiran model prikaza. Posledica je da se pozadinski
sloj i adapter mogu testirati bez uređivača, i da promena modela ne zahteva
izmenu klijenta.

![Slika 6.1. Komponente sistema i granice privatnih i javnih artefakata.](generated/final-20260831-r2/figures/figure-6-1-system-architecture.png)

Slika 6.1 je sačuvani kanonski publikacioni artefakt i prikazuje granicu u
trenutku akvizicije rezultata. Kompletan prototip je uvezen i adapter ugrađen
naknadno, tokom organizovanja repozitorijuma za odbranu; ta promena nije
prepisala istorijski artefakt niti eksperimentalne rezultate.
