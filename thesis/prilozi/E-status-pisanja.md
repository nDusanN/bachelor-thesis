# Prilog E — Status završne verzije

Ovaj dokument je interni kontrolni artefakt i ne ulazi u konačni DOCX/PDF.

## E.1 Završeni radni paketi

| Paket | Status | Dokaz |
|---|---|---|
| Kanonska akvizicija | završeno | `final-20260831-r2`, sva tri rasporeda potpuno zapisana |
| Integritet povratnog paketa | završeno | 1.544 SHA unosa, pečat, terminal, runtime, census i frozen bundle provereni |
| Uparivanje | završeno | 671/671 odluka, 40 pozitivnih, 631 negativna, jedan-prema-jedan |
| Statistika | završeno | butstrep, Wilcoxon, Holm, veličine efekta, failure-penalized analiza i granice |
| Javne tabele i slike | završeno | `thesis/generated/final-20260831-r2/` |
| Poglavlja 1–10 | završeno | rezultati, diskusija i zaključak popunjeni |
| Literatura | završeno | 15 stavki; DOI/strane/URL provereni 31. avgusta 2026. |
| Mentor DOCX/PDF | završeno | privatni izlaz sa manifestom i SHA-256 |

Stari `final-20260831` GPU pokušaj nije korišćen. Neuspešni model-output zapisi
nisu ponovljeni niti pretvoreni u uspeh.

## E.2 Ograde koje moraju ostati

1. Zamrznuta scoring referenca je LLM-assisted i tri-model-adjudicated.
2. Svih 200 njenih `human_audit` polja su null i nema ljudskih događaja; zato
   `human_audit_status: not_performed` opisuje predstavljeno poreklo tog
   artefakta. Ne izvodi se tvrdnja o beleškama van njega.
3. Arbitražu 671 kandidatskog para obavio je GitHub Copilot CLI (GPT-5.6 Sol);
   to nije ljudski audit.
4. Analiza sa otkazima je postakviziciono odstupanje od prvobitnog zero-failure
   uslova i tako je označena.
5. Nijedno od devet planiranih poređenja nije značajno posle Holmove korekcije.
6. Uvezeni VS Code prototip sadrži adapter; nema izmišljenog UI snimka bez ručne demo sesije.

## E.3 Status formalnih podataka

| Polje | Posledica |
|---|---|
| Studijski program | potvrđen i unet |
| Ime kandidata i broj indeksa | potvrđeni i uneti |
| Mentor | potvrđen i unet |
| Članovi komisije / mesec odbrane | uneti ako ih konačni obrazac zahteva |

`--submission` režim proverava obavezna polja kandidata, mentora i studijskog
programa pre generisanja predajnih artefakata.

## E.4 Završna validacija

Pre slanja mentoru ponoviti:

```bash
python scripts/export_schemas.py --check
python scripts/experiment_lock.py verify --allow-unresolved
python -m pytest -q
(cd apps/vscode-extension && npm run check)
python cli.py check-thesis
python cli.py build-thesis --output-dir /privatna/putanja --pdf
```

Ishod poslednjeg pokretanja upisuje se u Prilog A i manifest završnog dokumenta.
