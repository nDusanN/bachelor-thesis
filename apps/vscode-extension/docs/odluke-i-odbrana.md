# Odluke i podsetnik za odbranu

Dokument opisuje odluke važne za tezu i integraciju sa uvezenim VS Code
prototipom. Kod u ovom repozitorijumu sadrži kompletno proširenje i zaseban,
testabilan adapter ugovora.

## 1. VS Code ostaje samo proizvodni/demo sloj

**Alternative:** povezati UI sa eksperimentalnim pipeline-om; prebaciti
istraživanje u TypeScript; ili zadržati Python kao autoritet, a VS Code kao
adapter.

**Izbor:** Python backend ostaje autoritativan. Postojeći VS Code prototip
koristi samo javni kompaktni predikcioni ugovor.

**Razlog:** interaktivni izbor koda i UI izmene ne smeju menjati zamrznute
promptove, reference, metrike ili uslove eksperimenta.

**Ograničenje:** demo rezultat nije eksperimentalni rezultat i ne dokazuje
učinak iz evaluacije.

**Za odbranu:** „VS Code pokazuje praktičnu upotrebu rezultata teze, ali nije
merni instrument. Naučna evaluacija ostaje u kontrolisanom Python toku.“

## 2. Lokalni Ollama je podrazumevani model runtime

**Alternative:** cloud API, model upakovan u ekstenziju ili korisnički upravljan
lokalni Ollama.

**Izbor:** uvezeni i prilagođeni prototip šalje eksplicitno izabrani kod
lokalnom Ollama servisu; nema automatskog preuzimanja modela.

**Razlog:** studentski kod ostaje na uređaju u podrazumevanoj konfiguraciji, bez
cloud naloga i spoljne telemetrije.

**Ograničenje:** lokalni hardver ograničava brzinu i model. Ekstenzija ne može
garantovati kako je sam Ollama host konfigurisan ili šta loguje.

**Za odbranu:** „Privatnost je podrazumevana mrežna granica adaptera, ali ne
tvrdim da kontrolišem čitav korisnički sistem.“

## 3. Izlaz je strogi, verzionisan ugovor

**Alternative:** slobodan tekst; tolerantno parsiranje i fallback; ili JSON
Schema plus semantička validacija.

**Izbor:** `review-prediction-v1` sa `issues` i odvojenim
`quality_findings`. Adapter odbija neispravan JSON, dodatna polja, nepoznate
kategorije, obrnute raspone i linije van selekcije.

**Razlog:** „validan JSON“ sam po sebi ne sprečava promenu značenja ili
haluciniranu lokaciju. Fail-closed ponašanje sprečava da greška izgleda kao
uspešno „nema problema“.

**Ograničenje:** šema potvrđuje strukturu, ne semantičku istinitost nalaza.

**Za odbranu:** „Model tretiram kao nepouzdan izvor. Prikaz počinje tek posle
strukturne i lokacijske validacije.“

Autoritativni ugovor je Pydantic model u backendu. TypeScript direktno uvozi
generisani JSON Schema; `python scripts/export_schemas.py --check` otkriva
zastareo artefakt.

## 4. Primarni problemi postaju dijagnostike

**Alternative:** sve prikazati samo u webview-u; sve tretirati kao editor
upozorenje; ili mapirati samo primarne probleme na VS Code dijagnostike.

**Izbor:** adapter pravi DTO sa originalnim linijama pretvorenim u zero-based
VS Code raspone. `critical/high` su error, `medium` warning, `low`
information. Kvalitet ostaje u odvojenom sažetku.

**Razlog:** Problems panel i oznaka uz liniju su prirodan programerski tok.
Razdvajanje čuva metodološku činjenicu da nalazi kvaliteta nisu skorovani
primarni defekti.

**Ograničenje:** lokacija je precizna po liniji, ne koloni; selekcija može
izostaviti potreban kontekst.

**Za odbranu:** „Primarne kategorije dobijaju nativan editor signal. Kvalitet je
vidljiv, ali se ne predstavlja kao deo naučnog skora.“

## 5. Verdict je izveden deterministički

**Alternative:** pitati model za verdict; ne prikazati zaključak; ili ga izvesti
iz validirane liste.

**Izbor:**

```text
issues.length > 0  -> primary_issues_found
issues.length == 0 -> no_primary_issues
```

`quality_findings` ne utiču na verdict.

**Razlog:** model ne može vratiti kontradiktorne vrednosti, na primer praznu
listu i „needs improvement“. Pravilo je ponovljivo i lako za proveru.

**Ograničenje:** `no_primary_issues` nije dokaz da je kod ispravan; model je
mogao propustiti problem.

**Za odbranu:** „Verdict nije druga modelska procena, već čista funkcija
validiranog ugovora.“

## 6. Endpoint zaštita je podrazumevana

**Alternative:** dozvoliti svaki URL; dozvoliti samo fiksni localhost; ili
loopback po default-u uz eksplicitan opt-in za drugo.

**Izbor:** adapter blokira nelokalni URL, kredencijale, query i fragment.
Integracija treba da koristi machine-scoped podešavanja, isključene redirect-e i
modalnu potvrdu pri svakom eksplicitno dozvoljenom nelokalnom slanju.

**Razlog:** repozitorijum ne sme kroz workspace podešavanje neprimetno
preusmeriti izvorni kod. Dodatna potvrda čini promenu granice privatnosti
vidljivom.

**Ograničenje:** opt-in ne čini udaljeni servis privatnim niti proverava njegovo
vlasništvo, TLS ili politiku čuvanja.

**Za odbranu:** „Lokalnost nije samo početna vrednost URL-a; proverava se pre
izgradnje zahteva, a udaljeno slanje mora biti eksplicitno.“

## 7. Greške se prikazuju, ne pretvaraju u prazan rezultat

**Alternative:** tiho vratiti prazne liste; pokušati popravljanje modelskog
teksta; ili zaustaviti prikaz i prijaviti konkretnu grešku.

**Izbor:** adapter baca tipizovanu grešku za prazan unos, neispravan endpoint,
Ollama envelope, JSON, šemu i lokaciju. Integracija treba da doda timeout,
AbortController i `maxRedirects: 0`, zatim korisniku prikaže grešku bez logovanja
koda ili sirovog odgovora.

**Razlog:** prazan fallback bi izgledao kao potvrda da problema nema. Strogo
odbijanje je bezbednije i naučno poštenije.

**Ograničenje:** slabiji modeli mogu češće zahtevati ponavljanje jer adapter ne
„popravlja“ skoro-validan JSON.

**Za odbranu:** „Neuspeh ostaje neuspeh. Nijedna dijagnostika se ne prikazuje
dok ceo odgovor nije validan.“

## 8. Produktni rezultat ne ulazi u evaluaciju

**Alternative:** čuvati pregled kao anotaciju; automatski ga slati u metrike;
ili ga zadržati samo u trenutnoj VS Code sesiji.

**Izbor:** prototip koristi rezultat samo za dijagnostike i bezbedno renderovan
sažetak. Adapter ne čita privatne podatke i ne piše eksperimentalne predikcije.

**Razlog:** korisnička selekcija, model i interaktivno otkazivanje nisu
kontrolisani eksperimentalni uslovi. Mešanje bi narušilo poreklo podataka.

**Ograničenje:** nema istorije, izvoza ni longitudinalne analitike; to je namerna
granica demonstracije.

**Za odbranu:** „Demo koristi isti javni jezik rezultata, ali nikada ne postaje
novi izvor ground truth-a ili skora.“

## Bezbedan webview

Postojeći prototip može zadržati sažetak, ali mora koristiti
`renderSafeSummary`, `enableScripts: false`, prazne `localResourceRoots` i
nasumičan nonce. Svako polje modela se escape-uje. Alternativa—samo plain text
output—bila bi jednostavnija, ali bi slabije demonstrirala odvajanje primarnih i
quality nalaza. Ograničenje je da panel ostaje samo prikaz; editor dijagnostike
su glavni interfejs.

**Za odbranu:** „Webview ne veruje modelskom tekstu: nema skripti, nema
proizvoljnog HTML-a i svaki string se escape-uje.“

## Brzi demo

1. Pokrenuti `ollama serve` i unapred instalirati izabrani model.
2. U postojećem prototipu otvoriti kompletan Python metod i pokrenuti **AI Code
   Review**.
3. Pokazati primarne dijagnostike na originalnim linijama.
4. Pokazati izveden verdict i zaseban, neskorovan quality odeljak.
5. Naglasiti da prazan `issues` ne znači formalno ispravan kod.
6. Zaustaviti Ollama ili vratiti loš JSON da se pokaže fail-closed putanja.
7. Ne obećavati konkretan nalaz modela; rezultat zavisi od modela i selekcije.

### Priča od jednog minuta

„Korisnik bira kod u postojećem VS Code prototipu. Tanak adapter proverava
lokalni endpoint, dodaje originalne brojeve linija i traži kompaktan,
verzionisan JSON od Ollama modela. Odgovor prolazi strogu šemu i lokacijske
provere. Tek tada primarni problemi postaju dijagnostike, kvalitet ostaje
odvojen, a verdict se izvodi iz liste. Ovaj interaktivni rezultat ne ulazi u
naučnu evaluaciju.“

## Verovatna pitanja komisije

| Pitanje | Kratak odgovor |
|---|---|
| Da li je ovo nova ekstenzija? | Ne. Repozitorijum sadrži samo tanak adapter za postojeći radni prototip. |
| Zašto je VS Code van eksperimenta? | Interaktivna selekcija i UI nisu kontrolisani uslovi; Python pipeline ostaje autoritativan za metrike. |
| Zašto lokalni Ollama? | Da izvorni studentski kod podrazumevano ne napušta uređaj i da nema cloud zavisnosti. |
| Da li lokalni Ollama garantuje privatnost? | Ne apsolutno; adapter kontroliše destinaciju svog zahteva, ali ne konfiguraciju i logove Ollama hosta. |
| Zašto nije dovoljan `format: "json"`? | JSON može imati pogrešna polja i lokacije; potrebni su puna šema i semantičke provere. |
| Da li validna šema znači tačan nalaz? | Ne. Ona garantuje ugovor, ne semantičku istinitost. |
| Zašto su quality nalazi odvojeni? | Nisu deo skora primarnih defekata i ne treba da promene verdict ili Problems panel. |
| Zašto model ne vraća verdict? | Deterministički verdict ne može protivrečiti validiranoj listi primarnih problema. |
| Šta znači „no primary issues“? | Samo da je validirana lista prazna, ne da je kod dokazano ispravan. |
| Može li workspace promeniti endpoint? | Defenzivna integracija koristi machine-scoped podešavanje i runtime loopback proveru. |
| Šta se dešava sa lošim JSON-om? | Ceo rezultat se odbacuje; nema parcijalnog prikaza ni praznog fallback-a. |
| Kako sprečavate HTML injection? | Modelska polja se escape-uju, skripte su isključene i CSP je restriktivan. |
| Da li se rezultat čuva kao anotacija? | Ne. Demo ne čita niti piše privatne reference ili eksperimentalne rezultate. |
| Zašto nema automatskog fix-a? | To nije potrebno za dokaz koncepta i zahtevalo bi novu UX i bezbednosnu analizu. |
| Glavno preostalo ograničenje? | Model može propustiti problem ili dati pogrešan, ali strukturno validan nalaz. |

## Formulacije koje treba izbegavati

- Umesto „lokalno garantuje privatnost“ reći „adapter podrazumevano dozvoljava
  samo loopback saobraćaj“.
- Umesto „kod je ispravan“ reći „model nije prijavio validirane primarne
  probleme“.
- Umesto „ovo su rezultati eksperimenta“ reći „ovo je odvojena proizvodna
  demonstracija javnog ugovora“.
- Umesto „šema proverava tačnost“ reći „šema proverava strukturu i granice
  prikaza“.
