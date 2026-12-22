# DEV HUB

App per Windows che trova i tuoi progetti di sviluppo, li cataloga e li avvia, più un piccolo
nodo di rete che mostra i servizi web degli altri tuoi computer via Tailscale. Tutto resta in
locale. [Read in English](README.md).

## Che cosa fa

- **Trova i progetti** nelle cartelle che aggiungi: Node.js, Python, .NET, Flutter, pagine
  HTML statiche e altro. Le cartelle vengono solo lette, mai modificate.
- **Una panoramica** di servizi, collegamenti e progetti, con filtri (Servizi, Collegamenti,
  Progetti, Preferiti, Recenti, Da confermare), viste Elenco, Compatta e Griglia, schede di
  dimensione regolabile.
- **Ricerca** per nome, descrizione, `#etichetta` (`#python`, `#daconfermare`, `#docker`) o data
  (`2025`, `marzo 2025`, `creato:2025-03`, `modificato:2026`), nella finestra e nella palette
  dei comandi (`Alt+D` da qualsiasi programma).
- **Nomi puliti**: "2024. notesApp" si legge "notesApp"; i prefissi messi per ordinare
  le cartelle in Windows spariscono, i percorsi restano quelli veri.
- **Avvia i progetti** con comandi che approvi tu. L'approvazione è legata al comando e al
  contenuto dello script: se cambia, DEV HUB chiede di nuovo. Il codice trovato non parte mai
  da solo.
- **Servizi in rete**: ogni computer condivide i servizi web che scegli, anche i container
  Docker, con i nodi Tailscale che approvi. I nodi spenti spariscono; una scansione facoltativa
  trova le pagine web dei dispositivi senza DEV HUB, come un NAS o il router.
- **Italiano e inglese**, ogni azione da tastiera, tema e colore a scelta, collegamenti sul
  desktop e nel menu Start.

## Requisiti

- Windows 10 o 11 per l'app, con [uv](https://docs.astral.sh/uv/).
- Tailscale, solo per la rete.
- Il nodo da solo (`src/devhub/node.py`) gira su Linux, macOS o Windows con Python 3.8 o più
  recente, senza altre librerie.

## Avvio

```powershell
git clone <indirizzo del repository> dev-hub
cd dev-hub
.\avvia.bat
```

`avvia.bat` installa le dipendenze la prima volta e apre DEV HUB. Al primo avvio propone i
collegamenti sul desktop e nel menu Start. La lingua segue Windows e si cambia in
**Personalizza**, **Generale**.

I dati stanno in `data/` accanto al programma (catalogo, immagini, impostazioni di rete) e git
li ignora.

## Nodo di rete

Vedi [docs/RETE.md](docs/RETE.md): server Linux, approvazioni, impostazioni, Docker, scansione,
systemd, Home Assistant e dashboard, problemi comuni.

## Sicurezza

- Nessun comando parte senza la tua approvazione; nulla di ciò che trova la scansione viene
  eseguito.
- Il nodo non apre porte finché non approvi un altro nodo, ascolta solo sull'indirizzo
  Tailscale e risponde solo ai nodi approvati. Passano solo nomi e indirizzi web, mai file,
  percorsi o comandi, e nessun nodo può comandarne un altro.
- Dettagli e prove punto per punto: [docs/RELIABILITY.md](docs/RELIABILITY.md).

## Sviluppo

```powershell
uv sync
uv run pytest -q                                   # tutta la suite, circa due minuti
uv run pytest -q tests/test_network.py -k scan     # solo la parte toccata
```

I testi sono scritti in italiano dentro `tr()`; le versioni inglesi stanno in
`src/devhub/i18n_en.py`, e un test fallisce se ne manca una.

## Licenza

[MIT](LICENSE).
