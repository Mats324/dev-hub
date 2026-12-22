# DEV HUB

App per Windows, Linux e macOS che trova i tuoi progetti di sviluppo, li cataloga e li avvia, più un piccolo
nodo di rete che mostra i servizi web degli altri tuoi computer via Tailscale. Tutto resta in
locale. [Read in English](README.md).

![Panoramica con progetti, filtri e scheda del progetto](docs/images/overview-it.png)

## Che cosa fa

- **Trova i progetti** nelle cartelle che aggiungi: Node.js, Python, .NET, Flutter, pagine
  HTML statiche e altro. Le cartelle vengono solo lette, mai modificate.
- **Trova gli script** per Windows (`.bat`, `.cmd`, `.ps1`), Linux e macOS (`.sh`, `.bash`, `.zsh`,
  `.command`), ognuno con la descrizione scritta nel suo primo commento.
- **Una panoramica** di servizi, collegamenti e progetti, con filtri (Servizi, Collegamenti,
  Progetti, Preferiti, Recenti, Da confermare), viste Elenco, Compatta e Griglia, schede di
  dimensione regolabile.
- **Ricerca** per nome, descrizione, `#etichetta` (`#python`, `#script`, `#daconfermare`,
  `#docker`) o data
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

- Per l'app, uno di questi:
  - Windows 10 (1809) o 11, a 64 bit
  - Linux x86_64 con glibc 2.35 o più recente (da Ubuntu 22.04, Debian 12, Fedora 36), X11 o Wayland
  - macOS 14 o più recente, chip Apple o Intel
- Tailscale, solo per la rete.
- Il nodo da solo (`src/devhub/node.py`) gira su Linux, macOS o Windows con Python 3.8 o più
  recente, senza altre librerie.

## Installazione

**Windows.** Scarica `DevHub-<versione>-setup.exe` dall'[ultima
release](https://github.com/Mats324/dev-hub/releases/latest). Installa solo per il tuo utente,
senza permessi di amministratore, e non serve avere Python o git. Il file `portable.zip` non
richiede installazione: estrailo e apri `DevHub.exe`. Per aggiornare, esegui il nuovo setup.

Una volta al giorno DEV HUB legge da GitHub il numero dell'ultima versione e, se ce n'è una nuova,
mostra un pulsante nella barra laterale. Non scarica e non installa nulla. Si spegne in
**Personalizza**, **Generale**.

I file non sono ancora firmati, quindi Windows SmartScreen può dire "PC protetto da Windows":
[perché, e come controllare un file scaricato](docs/SIGNING.md) (in inglese).

**Linux.** Dalla stessa pagina scarica `DevHub-<versione>-linux-x86_64.tar.gz`, poi:

```bash
tar xzf DevHub-*-linux-x86_64.tar.gz -C ~/.local/share
~/.local/share/DevHub/DevHub
```

Al primo avvio propone di aggiungersi al desktop e al menu delle applicazioni. Se con X11 la finestra
non si apre, installa `libxcb-cursor0` (Debian, Ubuntu) o `xcb-util-cursor` (Fedora, Arch).

**macOS.** Scarica `DevHub-<versione>-macos-arm64.zip` (chip Apple) oppure `-macos-x86_64.zip`
(Intel), estrailo e trascina `DevHub.app` in Applicazioni. La prima volta macOS rifiuta di aprirlo:
vai in **Impostazioni di Sistema**, **Privacy e sicurezza**, e scegli **Apri comunque**. Fallo solo
con un file scaricato dalla pagina qui sopra.

**Differenze fuori da Windows**

- La scorciatoia della palette da ogni programma si assegna nelle impostazioni della tastiera del
  sistema, al comando mostrato in **Personalizza**, **Comandi**.
- **Ferma** chiude il programma e i processi che ha avviato, tranne quelli che si staccano apposta.
  Se DEV HUB viene chiuso a forza, i programmi avviati restano attivi.
- Alcuni desktop Linux non hanno l'area di notifica: lì chiudere la finestra chiude DEV HUB.

**Server Linux** (solo il nodo), con il tuo utente normale, senza `sudo`:

```bash
curl -fsSL https://github.com/Mats324/dev-hub/releases/latest/download/install.sh -o install.sh
sh install.sh
```

Controlla l'impronta, installa il comando `devhub-node` e lo avvia con systemd. Eseguilo di nuovo
per aggiornare; `sh install.sh --uninstall` lo toglie e conserva la configurazione.

**Dai sorgenti**, su Windows, con git:

```powershell
git clone https://github.com/Mats324/dev-hub.git
cd dev-hub
.\avvia.bat
```

Su Linux e macOS, al posto dell'ultima riga: `uv run devhub`.

`avvia.bat` ha bisogno di [uv](https://docs.astral.sh/uv/) e propone di installarlo. Per
aggiornare: chiudi DEV HUB, poi `git pull` e `uv sync --no-dev`.

La lingua segue Windows e si cambia in **Personalizza**, **Generale**. I dati (catalogo, immagini,
impostazioni di rete) stanno in `%LOCALAPPDATA%\DEV HUB Data` su Windows, `~/.local/share/dev-hub`
su Linux, `~/Library/Application Support/DEV HUB` su macOS, oppure in `data/` se lo avvii dai
sorgenti. Aggiornare o disinstallare non li tocca. Per passare dai sorgenti al programma
installato, chiudi DEV HUB e copia lì il contenuto di `data/`.

**Copie e cambio di computer.** DEV HUB copia il catalogo una volta al giorno in `backups`, tiene
le ultime sette copie e, se il catalogo si danneggia, propone la più recente integra.
**Personalizza**, **Generale**, **Esporta** scrive catalogo e immagini in un solo `.zip`, da
importare su un altro computer. Approvazioni dei comandi e nodi di rete non vengono mai esportati.
Il file contiene nomi e percorsi dei progetti: non pubblicarlo.

**Se qualcosa non va.** Gli errori finiscono in `devhub.log`, nella cartella dei dati, e da nessuna
altra parte. Il comando **Mostra la diagnostica** ne mostra una versione senza percorsi e
indirizzi, pronta per una [segnalazione](https://github.com/Mats324/dev-hub/issues).

## Nodo di rete

Vedi [docs/RETE.md](docs/RETE.md): server Linux, approvazioni, impostazioni, Docker, scansione,
systemd, Home Assistant e dashboard, problemi comuni.

## Sicurezza

- Nessun comando parte senza la tua approvazione; nulla di ciò che trova la scansione viene
  eseguito. L'approvazione copre il comando e lo script che avvia, oppure gli `scripts` di
  `package.json`. Non copre il resto del codice: approvato `python main.py`, una modifica a
  `main.py` non fa chiedere di nuovo.
- Il nodo non apre porte finché non approvi un altro nodo, ascolta solo sull'indirizzo
  Tailscale e risponde solo ai nodi approvati. Passano solo versione, nomi e indirizzi web, mai file,
  percorsi o comandi, e nessun nodo può comandarne un altro.
- Dettagli e prove punto per punto: [docs/RELIABILITY.md](docs/RELIABILITY.md).
- Per segnalare una vulnerabilità: [SECURITY.md](SECURITY.md) (in inglese).

## Sviluppo

```powershell
uv sync
uv run pytest -q                                   # tutta la suite, circa due minuti
uv run pytest -q tests/test_network.py -k scan     # solo la parte toccata
```

`uv run --group build python packaging/build.py` crea il programma in `dist/`; per il setup serve
anche Inno Setup 6. Il push di un tag come `v0.3.0` esegue tutti i test e pubblica la release.

`uv run python packaging/screenshots.py` rifà le immagini del README, con progetti inventati.

I testi sono scritti in italiano dentro `tr()`; le versioni inglesi stanno in
`src/devhub/i18n_en.py`, e un test fallisce se ne manca una.

Per partecipare vedi [CONTRIBUTING.md](CONTRIBUTING.md); per le novità [CHANGELOG.md](CHANGELOG.md)
(in inglese).

## Licenza

[MIT](LICENSE).
