# Guida breve: servizi in rete

Ogni computer (nodo) mostra i propri servizi web attivi e quelli dei nodi Tailscale approvati.
Non c'è un server centrale. Un nodo spento sparisce di solito entro mezzo minuto e ricompare
da solo. [English version](NETWORK.md).

Negli esempi: PC Windows `pc-casa`, server Linux `server`, utente `utente`. Usa i tuoi nomi.

## 1. Che cosa serve

- Tailscale connesso su ogni nodo, nella stessa rete.
- Windows: DEV HUB, vedi il [README](../README.it.md).
- Linux o macOS: Python 3.8 o più recente e il solo file `node.py`, senza altre librerie.

## 2. Aggiungere un nodo Linux

Sul server, con il tuo utente normale, senza `sudo`:

```bash
curl -fsSL https://github.com/Mats324/dev-hub/releases/latest/download/install.sh -o install.sh
sh install.sh
devhub-node nodi                 # deve elencare pc-casa
devhub-node approva pc-casa
devhub-node docker attiva        # condivide da solo i servizi web dei container
```

Lo script controlla l'impronta e avvia il nodo con il systemd del tuo utente. Se stampa un comando
`loginctl enable-linger`, eseguilo: tiene il nodo attivo dopo l'uscita e all'accensione.

Senza internet basta copiare i file. Dal PC, in PowerShell, dentro la cartella `dev-hub`:

```powershell
scp src\devhub\node.py install.sh utente@server:
```

Poi `sh install.sh` usa il `node.py` che ha accanto. Puoi anche usare `python3 node.py` da solo: in
questa guida `python3 node.py` e `devhub-node` sono lo stesso comando.

I comandi hanno anche un nome inglese (`nodes`, `approve`, `start`...). I messaggi sono in
italiano se il sistema è in italiano, altrimenti in inglese; `DEVHUB_LANG=it` o `en` li sceglie.

## 3. Approvare dal PC

In DEV HUB: **Panoramica**, **Rete**, scheda **Condivisione**: spunta il nodo, **Salva**.
L'approvazione deve essere reciproca. Per condividere i container di Windows spunta anche la
voce Docker.

## 4. Impostazioni del nodo

Nella finestra **Rete**, scheda **Impostazioni**, oppure da riga di comando:

```bash
python3 node.py impostazioni                    # tutte, con il nome inglese tra parentesi
python3 node.py imposta etichette tag:casa      # solo i nodi con questa etichetta Tailscale
python3 node.py imposta tailscale /usr/bin/tailscale
```

| Impostazione | Predefinita | Limiti | A cosa serve |
|---|---|---|---|
| `porta` (`port`) | 47800 | 1024-65535 | uguale su tutti i nodi |
| `intervallo` (`every`) | 5 s | 2-600 | tempo tra due controlli |
| `attesa` (`timeout`) | 3 s | 0,5-30 | attesa massima di una risposta |
| `tentativi` (`misses`) | 3 | 1-20 | controlli falliti prima di nascondere un nodo o un servizio |
| `rete` (`status_every`) | 30 s | 5-3600 | rilettura dell'elenco dei nodi da Tailscale |
| `docker-intervallo` (`docker_every`) | 15 s | 5-3600 | rilettura dei container |
| `tailscale` | vuoto | | programma da usare; vuoto: cercato nel PATH e nei posti soliti |
| `nomi` (`names`) | sì | | nomi MagicDNS negli indirizzi; no: indirizzi IP |
| `etichette` (`tags`) | vuoto | | solo i nodi con almeno una di queste etichette ACL |
| `scansione` (`scan`) | no | | vedi punto 6 |
| `porte` (`scan_ports`) | 17 porte web comuni | max 64 | porte provate dalla scansione |
| `scansione-intervallo` (`scan_every`) | 300 s | 60-86400 | tempo tra due scansioni |

Un valore fuori dai limiti viene riportato dentro; uno illeggibile torna al predefinito. Un
nodo già avviato applica le modifiche entro pochi secondi, senza riavvio.

## 5. Servizio di sistema a mano

`install.sh` avvia già il nodo da solo. Questa è l'alternativa con un servizio di sistema, più
isolato, che richiede `sudo`. Usa l'uno o l'altro, non entrambi. Il servizio usa il tuo utente,
non root:

```bash
sudo tee /etc/systemd/system/devhub-node.service >/dev/null <<EOF
[Unit]
Description=Nodo DEV HUB
Wants=network-online.target
After=network-online.target tailscaled.service

[Service]
User=$USER
ExecStart=/usr/bin/python3 $HOME/node.py avvia
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=read-only
PrivateTmp=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
LockPersonality=yes

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now devhub-node
systemctl status devhub-node --no-pager
```

## 6. Servizi Docker e scansione

**Docker.** I container attivi con una porta pubblicata compaiono da soli, con l'etichetta
**Docker** e la porta giusta, entro circa 15 secondi. Compare solo ciò che risponde come sito
web; le porte di database e posta vengono saltate.

| Comando | Effetto |
|---|---|
| `docker elenco` | container trovati e loro stato |
| `escludi NOME` / `includi NOME` | nasconde o mostra di nuovo un container |
| `docker disattiva` | spegne la condivisione automatica |
| `condividi Foto http://localhost:2283` | nome migliore, o servizio senza Docker |

**Scansione.** Facoltativa e spenta all'inizio. Cerca pagine web sulle porte scelte di questo
computer e dei nodi che indichi tu, utile per NAS, router o telefoni dove DEV HUB non c'è. Il
nome è il titolo della pagina. Fa solo richieste GET, non prova mai porte di database o posta,
e ciò che trova resta su questo computer: non viene condiviso con gli altri nodi. Dalla
finestra **Rete**, scheda **Scansione**, un servizio trovato su questo computer si condivide
con un clic.

```bash
python3 node.py imposta scansione sì
python3 node.py scansione aggiungi nas      # un nodo senza DEV HUB
python3 node.py scansiona                   # subito, con il risultato a schermo
```

Ogni comando va preceduto da `python3 node.py` e vale subito, senza riavviare il nodo.

**Permessi Docker.** Il nodo esegue solo `docker ps`, ma il tuo utente deve poter usare Docker
senza `sudo`. Aggiungerlo al gruppo `docker` equivale a dargli i permessi di amministratore: se
non lo è già, valuta di restare su `condividi`, che non richiede Docker.

## 7. Usarlo con altri programmi

`python3 node.py elenco --json` stampa i servizi attivi in JSON: nome, nodo, indirizzo e se
vengono da Docker o dalla scansione. Esempio per Home Assistant (`configuration.yaml`):

```yaml
command_line:
  - sensor:
      name: Servizi DEV HUB
      command: "python3 /config/node.py --config /config/devhub.json elenco --json"
      value_template: "{{ value_json.services | length }}"
      json_attributes: [services]
      scan_interval: 60
```

Per Homepage, Dashy e simili, un timer può scrivere il file che leggono:

```bash
*/5 * * * * python3 ~/node.py elenco --json > ~/dashboard/devhub.json
```

Il nodo non apre porte per questo: l'elenco resta dove lo metti tu.

## 8. Aggiornare un nodo Linux

Dalla 0.4.0 ogni nodo comunica la propria versione ai nodi approvati. La finestra **Rete** la
mostra, segna **da aggiornare** quelli rimasti indietro e copia il comando da eseguire sul server.
DEV HUB non aggiorna mai un altro nodo da solo. Versioni diverse continuano a parlarsi.

Esegui di nuovo `sh install.sh`. Con il servizio del punto 5: copia di nuovo `node.py`, poi
`sudo systemctl restart devhub-node`. Il file di configurazione delle versioni precedenti resta
valido.

## 9. Se qualcosa non va

| Messaggio | Che cosa fare |
|---|---|
| `non ha ancora approvato questo nodo` | approva anche dall'altro lato |
| `non raggiungibile` | l'altro nodo è spento, DEV HUB lì non è aperto, o la porta è bloccata o diversa |
| `risponde solo su questo computer` | il servizio ascolta solo su localhost: pubblicalo anche sull'indirizzo Tailscale |
| `Questo utente non può usare Docker` | vedi Permessi Docker, punto 6 |
| `Condivisione non attiva, porta 47800` | un altro nodo DEV HUB è già avviato sullo stesso computer |
| `Programma Tailscale non trovato` | controlla l'impostazione `tailscale` |
| un nodo non compare | controlla l'impostazione `etichette` |

Registro su Linux: `journalctl --user -u devhub-node -n 30 --no-pager`, senza `--user` per il
servizio del punto 5.

## 10. Sicurezza

- Finché nessun nodo è approvato, DEV HUB non apre porte. Poi ascolta solo sull'indirizzo
  Tailscale e risponde solo ai nodi approvati, riconosciuti dal loro indirizzo Tailscale.
- Passano solo versione del nodo, nome, indirizzo web ed etichetta Docker. Mai percorsi, file o comandi.
- Da un altro nodo non si può avviare, fermare o cambiare nulla.
- I dati ricevuti vengono controllati: solo `http` e `https`, porte e percorsi validi, al
  massimo 200 servizi e 256 KB.
- La condivisione mostra un indirizzo, non protegge il servizio: la sua password resta necessaria.

## 11. Togliere un nodo Linux

`sh install.sh --uninstall` conserva la configurazione in `~/.config/devhub`. Con il servizio del
punto 5:

```bash
sudo systemctl disable --now devhub-node
sudo rm /etc/systemd/system/devhub-node.service
sudo systemctl daemon-reload
rm ~/node.py ~/.config/devhub/network.json
```

I tuoi servizi e i container non vengono toccati.
