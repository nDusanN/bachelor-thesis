# 9. Korišćenje sistema i studija slučaja

Ovo poglavlje pokazuje sistem iz ugla korisnika. Svi prikazani primeri koriste
**javne, sintetičke** programe iz `data/samples/`; nijedan studentski program se
ne prikazuje (poglavlje 4.10).

## 9.1 Preduslovi

| Preduslov | Napomena |
|---|---|
| Python | `3.12.3`; zavisnosti u `requirements.txt` |
| Ollama [3]{ollama} | instaliran i pokrenut lokalno |
| Instalirani modeli | bar jedan od tri zamrznuta modela |
| Privatni skup podataka | potreban **samo** za eksperimente, ne za demonstraciju |

```bash
python -m pip install -r requirements.txt
ollama pull qwen2.5-coder:7b
```

> **Napomena.** Ručno preuzimanje modela dozvoljeno je za demonstraciju. Za
> merenje se model mora instalirati **pre** pokretanja: pokretač eksperimenta
> namerno odbija da preuzme nedostajući model (poglavlje 6.4.5).

## 9.2 Podešavanje

Podešavanja se čitaju iz promenljivih okruženja; predložak je `.env.example`:

```bash
OLLAMA_HOST=http://localhost:11434
OLLAMA_TIMEOUT=300
```

Podrazumevana adresa je lokalna. Promenljiva `OLLAMA_HOST` može da pokazuje i na
udaljenu instancu, na primer na virtuelnu mašinu u oblaku, što je korisno kada
lokalni hardver nije dovoljan. Izbor ne menja ugovore podataka ni evaluaciju, ali
menja latenciju i propusnost, pa mora biti zabeležen uz rezultate (tabela 7.1).

## 9.3 Pregled jedne datoteke

Osnovni scenario je pregled jednog Python fajla:

```bash
python cli.py review data/samples/binary_search_buggy.py \
  --model qwen2.5-coder:7b \
  --preprocess raw \
  --prompt zero_shot
```

Komanda ispisuje validirani JSON objekat i, u poslednjem redu, latenciju i broj
tokena. Ako izlaz nije ispravan, alat **ne pokušava da ga popravi**: ispisuje da
li je pao na nivou JSON-a ili na nivou šeme, prikazuje sirov izlaz i vraća
izlazni kod različit od nule (poglavlje 6.4.1).

Dostupne opcije:

| Opcija | Vrednosti | Podrazumevano |
|---|---|---|
| `--model` | tačna oznaka instaliranog modela | obavezno, nema skrivene vrednosti |
| `--preprocess` | `raw`, `static_analysis`, `context_reduction` | `raw` |
| `--prompt` | `zero_shot`, `few_shot` | `zero_shot` |

> `--prompt few_shot` zahteva privatni kalibracioni skup i njegove primere; bez
> njih komanda namerno pada sa jasnom porukom (poglavlje 6.4.4).

Komanda nije ponovo pokretana radi snimka ekrana posle završetka kanonske
akvizicije, jer bi to bila nova inferencija izvan zamrznutog rezultata. Format
izlaza je u celosti prikazan javnim primerima u `examples/predictions/` i šemom
`schemas/review-prediction-v1.schema.json`.

## 9.4 Pokretanje eksperimenta

```bash
python cli.py run experiments/configs/primary_matrix.yaml
```

Pokretač redom: validira zamrznuti plan; proverava da je svaki model instaliran i
beleži njegov sažetak; učitava uzorke i zamrznute reference i filtrira ih po
opsegu; izvršava petlju varijanta × uzorak × ponavljanje uz ispis napretka; i
atomski upisuje manifest i JSON zapis za svaki zadatak. JSONL i CSV su obnovljivi
checkpoint prikazi. Jedan devetocelijski run daje sva tri IP pogleda bez ponovnog
izvršavanja raw-zero baseline-a.

Oba izlaza su privatni artefakti i isključeni su iz verzionisanja.

Kanonski terminalski dnevnik ostaje u privatnom, ignorisanom paketu rezultata
jer sadrži interne identifikatore uzoraka. U radu se zato prikazuju agregatni
statusi iz poglavlja 7, a ne snimak privatnog dnevnika.

## 9.5 Studija slučaja: pretraga polovljenjem sa dva defekta

Za demonstraciju se koristi javni program `data/samples/binary_search_buggy.py`,
napisan namenski za ovaj rad:

```python
 1  def binary_search(arr, target):
 2      low = 0
 3      high = len(arr)
 4      while low <= high:
 5          mid = (low + high) // 2
 6          if arr[mid] == target:
 7              return mid
 8          elif arr[mid] < target:
 9              low = mid
10          else:
11              high = mid - 1
12      return -1
```

Program sadrži dva nezavisna defekta, oba zabeležena u zamrznutoj referenci
`data/reference_annotations/binary_search_buggy.json`:

| ID | Kategorija / podtip | Težina | Linija | Opis |
|---|---|---|---:|---|
| `binary_search_buggy:PRI-001` | `runtime` / `unhandled_exception` | `high` | 3 | Gornja granica počinje od `len(arr)`, pa indeks može izaći iz opsega. |
| `binary_search_buggy:PRI-002` | `runtime` / `non_termination` | `high` | 9 | `low = mid` ne pomera donju granicu, pa petlja može da se ne završi. |

Primer okidača za prvi defekt zabeležen je u referenci kao
`binary_search([1], 2)`; očekivano ponašanje je povratna vrednost `-1`, a uočeno
je izuzetak `IndexError`. Verifikacija je izvršena test slučajem, a defekt je
označen kao nezavisan od specifikacije, jer ga uspostavlja sam ugovor funkcije
(završno `return -1`), a ne tekst zadatka.

Ovaj primer ilustruje tri elementa metodologije odjednom:

1. **Zašto se traži tačna lokacija.** Oba defekta su u istoj funkciji, ali na
   različitim linijama. Model koji prijavi „problem u `binary_search`” bez
   tačne linije ne razrešava se automatski (poglavlje 5.7).
2. **Zašto je jedan defekt `runtime`, a ne `correctness`.** Program ne vraća
   pogrešan rezultat — on pada. Kategorija prati posledicu, a ne opšti utisak.
3. **Zašto je granični slučaj okidač, a ne kategorija.** „Tražena vrednost veća
   od svih elemenata” je uslov koji aktivira defekt, a ne vrsta defekta
   (poglavlje 4.4).

Javni primer nije bio deo privatnog kanonskog rasporeda i posle akvizicije nije
izvršena dodatna inferencija samo radi ilustracije. Zbog toga se ne prikazuje
izmišljeno „poređenje tri modela”. Studija slučaja ovde proverava sledljivost
ulaza, reference, lokacije i ugovora evaluatora; empirijsko poređenje modela
ostaje isključivo u poglavlju 7.

## 9.6 Prikaz u razvojnom okruženju

Radni prototip proširenja postoji izvan ovog repozitorijuma
(`nDusanN/ai-code-review-extension`). Ovaj repozitorijum sadrži integracioni
adapter u `apps/vscode-extension/`, koji taj prototip usklađuje sa javnim
ugovorima rada; korak-po-korak uputstvo za ugrađivanje je u
`apps/vscode-extension/README.md`.

Tok rada korisnika:

1. Korisnik otvara Python datoteku, bira funkciju i pokreće komandu pregleda.
2. Prototip preko adaptera sastavlja zahtev ka lokalnom modelu, sa opsegom
   izabranih linija i generisanom šemom predviđanja.
3. Odgovor se strogo validira; neispravan izlaz ne postaje delimičan rezultat.
4. Adapter izvodi dijagnostike i verdikt iz validiranog predviđanja.
5. Uređivač prikazuje primarne defekte kao dijagnostike na originalnim linijama,
   a sekundarne nalaze održivosti odvojeno, u sažetku.

Ponašanje pri otkazu mora da bude eksplicitno, jer je to najčešće stanje sa malim
lokalnim modelima:

| Situacija | Očekivano ponašanje |
|---|---|
| Ollama nije pokrenuta | jasna poruka sa uputstvom, bez dijagnostika |
| Model nije instaliran | poruka sa tačnom oznakom modela |
| Izlaz nije ispravan JSON | poruka o neuspehu; **bez** delimičnih dijagnostika |
| Izlaz ne prolazi šemu | isto kao prethodno, uz drugačiju poruku |
| Nema pronađenih defekata | verdikt `no_primary_issues`, bez dijagnostika |

Prikaz delimično validiranog izlaza se izričito zabranjuje: korisnik bi dobio
dijagnostike koje ne odgovaraju nijednom ugovoru.

Adapter nije ugrađen u spoljni prototip u okviru ove verzije rada, pa se ne
prikazuje snimak ekrana koji bi sugerisao suprotno. Implementirani i testirani
doprinos je granica ugovora i transformacija podataka; registracija komande i
vizuelni panel ostaju u spoljašnjem projektu i navedeni su kao budući rad.

## 9.7 Scenario demonstracije za odbranu

Scenario je projektovan za približno pet minuta i namerno uključuje jedan
neuspeh, jer se ograničenja alata najbolje pokazuju uživo. Nije vremenski
uvežban na mernoj platformi; navedena trajanja su plan demonstracije, ne
izmerene latencije.

| # | Korak | Trajanje | Poenta koju dokazuje |
|---:|---|---:|---|
| 1 | Prikazati instalirane modele i njihove sažetke (`ollama list`) | 30 s | verzija modela je zamrznuta i proverljiva |
| 2 | Pokrenuti pregled nad `binary_search_buggy.py` | 60 s | osnovna funkcionalnost i strukturiran izlaz |
| 3 | Uporediti izlaz sa zamrznutom referencom za isti program | 45 s | šta znači „tačan nalaz” |
| 4 | Pokrenuti pregled nad `list_dedup_clean.py` | 45 s | ponašanje na programu bez defekata i lažne prijave |
| 5 | Pokrenuti isti program sa `--preprocess static_analysis` | 45 s | razlika u ulazu za IP3, vidljiva u promptu |
| 6 | Pokrenuti `--prompt few_shot` bez privatnog skupa | 30 s | kontrola curenja pada zatvoreno, po projektu |
| 7 | Prikazati CSV iz ranijeg izvršavanja i kolonu dvosmislenih parova | 45 s | metodologija ne skriva nejednoznačnost |
| 8 | Prikazati pregled u uređivaču preko prototipa sa ugrađenim adapterom | 60 s | proizvodna vrednost rada |

## 9.8 Lista slika u poglavlju

U poglavlju nisu dodati snimci ekrana koji bi zahtevali novu inferenciju,
otkrivali privatne identifikatore iz dnevnika ili predstavljali neugrađen
spoljni prototip kao završen. Umesto toga, javni sintetički primer daje potpuni
tok podataka, a poglavlje 7 sadrži sedam reproduktivno generisanih grafikona.
