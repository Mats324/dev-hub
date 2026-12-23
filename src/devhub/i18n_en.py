"""Testi in inglese. La chiave è il testo italiano passato a tr(); {0}, {1} restano dove servono.

Un test controlla che ogni testo dell'interfaccia abbia qui la sua traduzione.
"""

ENGLISH = {
    # Tasti
    "Invio": "Enter", "Spazio": "Space", "Maiusc": "Shift", "Canc": "Del", "Ins": "Ins",
    "Windows": "Windows", "Sinistra": "Left", "Destra": "Right", "Giù": "Down",
    "Pag su": "PgUp", "Pag giù": "PgDown", "Inizio": "Home", "Fine": "End",
    "Alt+Freccia su": "Alt+Up", "Alt+Freccia giù": "Alt+Down",
    # Comandi
    "Apri DEV HUB": "Open DEV HUB",
    "Mostra preferiti": "Show favorites",
    "Mostra recenti": "Show recent",
    "Mostra tutti i progetti": "Show all projects",
    "Mostra la panoramica": "Show the overview",
    "Rete e condivisione": "Network and sharing",
    "Riscansiona le cartelle": "Rescan folders",
    "aggiorna scansione": "refresh scan",
    "Aggiungi cartella": "Add folder",
    "Personalizza DEV HUB": "Customize DEV HUB",
    "impostazioni tema aspetto disposizione scansione scorciatoie":
        "settings theme appearance layout scan shortcuts",
    "Esci da DEV HUB": "Quit DEV HUB",
    "Apri la palette": "Open the palette",
    "Vai alla ricerca": "Go to search",
    "cerca trova": "search find",
    "Avvia il progetto selezionato": "Start the selected project",
    "Apri la cartella del progetto selezionato": "Open the selected project's folder",
    "esplora file": "explorer files",
    "Apri il terminale nel progetto selezionato": "Open a terminal in the selected project",
    "Apri il progetto selezionato in VS Code": "Open the selected project in VS Code",
    "Aggiungi o togli dai preferiti": "Add to or remove from favorites",
    "Modifica la scheda selezionata": "Edit the selected card",
    "nome descrizione": "name description",
    "Aggiungi un'immagine al progetto": "Add an image to the project",
    "Ingrandisci l'immagine": "Enlarge the image",
    "Mostra o nascondi il registro": "Show or hide the log",
    "Vista Elenco": "List view", "Vista Compatta": "Compact view", "Vista Griglia": "Grid view",
    "Schede più grandi": "Bigger cards", "Schede più piccole": "Smaller cards",
    "ingrandisci zoom dimensione": "enlarge zoom size",
    "riduci zoom dimensione": "reduce zoom size",
    "Mostra o nascondi la barra laterale": "Show or hide the sidebar",
    "Mostra o nascondi la scheda": "Show or hide the card",
    "Ordina: creati di recente": "Sort: recently created",
    "Ordina: creati per primi": "Sort: oldest first",
    "Ordina: modificati di recente": "Sort: recently modified",
    "Ordina: per nome": "Sort: by name",
    "Tema: Come Windows": "Theme: Like Windows", "Tema: Scuro": "Theme: Dark",
    "Tema: Chiaro": "Theme: Light", "Tema: Contrasto elevato": "Theme: High contrast",
    # Scorciatoie
    "Combinazione non valida.": "Invalid combination.",
    "Aggiungi Ctrl o Alt, oppure usa un tasto funzione: da solo serve per scrivere.":
        "Add Ctrl or Alt, or use a function key: on its own it is for typing.",
    "{0} serve per modificare il testo.": "{0} is used to edit text.",
    "{0} è riservata a Windows.": "{0} is reserved by Windows.",
    "{0} scrive un carattere con AltGr.": "{0} types a character with AltGr.",
    "{0} apre già la palette da ogni programma.": "{0} already opens the palette from any program.",
    "{0} è già usata da: {1}.": "{0} is already used by: {1}.",
    "{0} è già usata da un altro programma. Scegline un'altra in Personalizza, Comandi.":
        "{0} is already used by another program. Choose another in Customize, Commands.",
    # Comandi dell'utente
    "Sito web": "Website", "File o cartella": "File or folder",
    "Programma o script": "Program or script",
    "Automatica": "Automatic", "Mondo": "Globe", "Collegamento": "Link", "Libro": "Book",
    "Cartella": "Folder", "Immagine": "Image", "Terminale": "Terminal", "Codice": "Code",
    "Database": "Database", "Nuvola": "Cloud", "Posta": "Mail", "Fulmine": "Lightning",
    "Avvio": "Start", "Stella": "Star", "Cuore": "Heart", "Orologio": "Clock",
    "Scrivi un indirizzo web, per esempio https://github.com":
        "Write a web address, for example https://github.com",
    "File o cartella non trovati: {0}": "File or folder not found: {0}",
    "{0} può eseguire codice: scegli il tipo Programma o script.":
        "{0} can run code: choose the Program or script type.",
    "Manca il nome.": "The name is missing.",
    # Personalizza
    "Spazio mostra o nasconde, Alt e frecce sposta": "Space shows or hides, Alt and arrows move",
    "Comandi": "Commands",
    "Premi la combinazione da usare, Canc la toglie": "Press the combination to use, Del removes it",
    "Fai clic e premi la combinazione. Canc la toglie.":
        "Click and press the combination. Del removes it.",
    "Comando": "Command", "Mostra la finestra del terminale": "Show the terminal window",
    "Nome": "Name", "Icona": "Icon", "Tipo": "Type", "Scegli file": "Choose file",
    "Scegli cartella": "Choose folder", "Cartella di lavoro": "Working folder",
    "Conferma": "Confirm", "Esempio: {0}": "Example: {0}",
    "Togli la spunta se il programma ha già una sua finestra. Al primo avvio, e se lo script "
    "cambia, DEV HUB chiede la tua approvazione.":
        "Untick it if the program already has its own window. On first start, and whenever "
        "the script changes, DEV HUB asks for your approval.",
    "Scegli il file": "Choose the file", "Scegli la cartella": "Choose the folder",
    "Personalizza": "Customize", "Aspetto": "Appearance", "Pannelli": "Panels",
    "Contenuti": "Contents", "Generale": "General", "Salva": "Save", "Tema": "Theme",
    "Colore principale": "Accent color", "Dimensione del testo": "Text size",
    "Spaziatura": "Spacing", "Dimensione delle schede": "Card size",
    "Barra laterale": "Sidebar", "Mostra la barra laterale": "Show the sidebar",
    "Larghezza della barra": "Sidebar width", "Scheda del progetto": "Project card",
    "Mostra la scheda": "Show the card", "Spazio della scheda": "Card space",
    "Altezza del registro": "Log height",
    "Puoi anche trascinare i bordi tra i pannelli nella finestra.":
        "You can also drag the borders between panels in the window.",
    "Palette da ogni programma": "Palette from any program",
    "palette da ogni programma": "palette from any program",
    "Scorciatoia del comando selezionato": "Shortcut of the selected command",
    "comando selezionato": "selected command",
    "Modifica": "Edit", "Elimina": "Delete", "Cartelle da ignorare": "Folders to ignore",
    "Riscansiona all'avvio di DEV HUB": "Rescan when DEV HUB starts",
    "Avvia DEV HUB con Windows": "Start DEV HUB with Windows",
    "Comando eliminato. Annulla lo recupera, Salva conferma.":
        "Command deleted. Cancel brings it back, Save confirms.",
    "Questo tasto non funziona dagli altri programmi.": "This key does not work from other programs.",
    "Nessuna": "None", "Come lo cercherai nella palette": "How you will search for it in the palette",
    "Vuota: quella del programma": "Empty: the program's own", "Annulla": "Cancel",
    "Ripristina tutto": "Reset everything",
    "Schede più grandi, meno per riga. Anche con Ctrl+rotellina o Ctrl+Più e Ctrl+Meno.":
        "Bigger cards, fewer per row. Also with Ctrl+wheel or Ctrl+Plus and Ctrl+Minus.",
    "Trascina le voci per ordinarle, togli la spunta per nasconderle. Da tastiera: Alt+Frecce "
    "e Spazio.":
        "Drag items to sort them, untick them to hide them. From the keyboard: Alt+Arrows and "
        "Space.",
    "Comandi tuoi": "Your commands", "Nuovo": "New",
    "Con la spunta il comando compare appena apri la palette. Gli altri si trovano scrivendo. "
    "Per una scorciatoia: scegli il comando, fai clic nel campo e premi i tasti.":
        "When ticked, the command appears as soon as you open the palette. The others are found "
        "by typing. For a shortcut: choose the command, click the field and press the keys.",
    "Togli": "Remove", "Predefinita": "Default", "Esempio: vecchi, prove": "Example: old, tests",
    "Nomi separati da virgole, non percorsi: valgono ovunque si trovino. node_modules, venv, "
    "build e simili sono già ignorate. I progetti su cui hai salvato qualcosa restano nel "
    "catalogo.":
        "Names separated by commas, not paths: they apply wherever they are. node_modules, venv, "
        "build and similar are already ignored. Projects you saved something on stay in the "
        "catalog.",
    "Parte nascosto vicino all'orologio: la palette è pronta da subito.":
        "Starts hidden near the clock: the palette is ready right away.",
    "Collegamento sul desktop": "Desktop shortcut",
    "Collegamento nel menu Start": "Start menu shortcut",
    "Aprono questa copia di DEV HUB. Dal menu Start puoi anche aggiungerlo alla barra delle "
    "applicazioni.":
        "They open this copy of DEV HUB. From the Start menu you can also pin it to the taskbar.",
    "Sempre visibile": "Always visible", "Indirizzo": "Address", "Percorso": "Path",
    "C:\\Documenti\\note.txt": "C:\\Documents\\notes.txt",
    "\"C:\\Script\\backup.bat\" argomento": "\"C:\\Scripts\\backup.bat\" argument",
    "Torna alle impostazioni iniziali e conserva i comandi tuoi. Vale solo se salvi.":
        "Goes back to the initial settings and keeps your commands. Applies only if you save.",
    "Scheda": "Card", "Pulsanti": "Buttons",
    "Sito, file, cartella o programma": "Site, file, folder or program",
    "{0}: sposta {1}": "{0}: move {1}",
    "Lingua": "Language",
    "La lingua cambia al prossimo avvio di DEV HUB.": "The language changes the next time DEV HUB starts.",
    # Immagini
    "Immagini (": "Images (",
    "Immagine del progetto, Invio la ingrandisce": "Project image, Enter enlarges it",
    "Aggiungi immagine": "Add image",
    "Puoi anche incollarla con Ctrl+V o trascinarla nella finestra":
        "You can also paste it with Ctrl+V or drag it into the window",
    "Immagini di {0}": "Images of {0}", "Usa come copertina": "Use as cover",
    "Rimuovi": "Remove", "Chiudi": "Close", "file non leggibile": "unreadable file",
    "Immagine precedente": "Previous image", "Immagine successiva": "Next image",
    "copia salvata in DEV HUB": "copy saved in DEV HUB", "trovata nel progetto": "found in the project",
    "Nascondi": "Hide", "Precedente": "Previous", "Successiva": "Next",
    "{0} di {1}, {2}": "{0} of {1}, {2}", "{0} di {1}": "{0} of {1}",
    # Avvio dei programmi
    "Il comando è vuoto.": "The command is empty.",
    "Il comando deve stare su una sola riga.": "The command must fit on one line.",
    "Il comando non è leggibile.": "The command cannot be read.",
    "La cartella di lavoro non esiste: {0}": "The working folder does not exist: {0}",
    "Programma non trovato: {0}": "Program not found: {0}",
    "Uno script .bat o .cmd non può ricevere \" o % tra percorso e argomenti.":
        "A .bat or .cmd script cannot receive \" or % between path and arguments.",
    "In una finestra terminale il comando non può contenere %.":
        "In a terminal window the command cannot contain %.",
    "Script non leggibile: {0}": "Unreadable script: {0}",
    "Non so come avviare {0}. Indica il programma da usare.":
        "I don't know how to start {0}. Choose the program to use.",
    "Windows non ha avviato il processo": "Windows did not start the process",
    "In esecuzione dalle {0}": "Running since {0}", "Fermato": "Stopped", "Terminato": "Ended",
    "Errore, codice {0}": "Error, code {0}",
    # Rete
    "attivo": "active", "fermo": "stopped",
    "risponde solo su questo computer": "answers only on this computer",
    "non raggiungibile": "unreachable", "deve ancora approvare questo nodo": "has yet to approve this node",
    "Linux": "Linux", "Servizio condiviso": "Shared service", "Nodi approvati": "Approved nodes",
    "Spazio approva o revoca": "Space approves or revokes",
    "Condividi da solo i servizi web dei container Docker":
        "Share Docker containers' web services automatically",
    "Servizi condivisi da questo computer": "Services shared by this computer",
    "Aggiungi": "Add", "questo nodo": "this node", "Esempio: Immich": "Example: Immich",
    "Esempio: http://localhost:2283": "Example: http://localhost:2283",
    "Indirizzo su questo computer": "Address on this computer",
    "Gli altri nodi vedono nome e indirizzo, e solo quando il servizio risponde.":
        "Other nodes see name and address, and only while the service answers.",
    "Un nodo approvato vede i servizi condivisi da questo computer. Per vedere i suoi, anche lui "
    "deve approvare questo.":
        "An approved node sees the services shared by this computer. To see its services, it "
        "must approve this one too.",
    "da salvare": "not saved yet", ", Docker": ", Docker", "servizio {0}": "service {0}",
    "Questo nodo: {0}": "This node: {0}", "Lettura della rete in corso": "Reading the network",
    "Salva per cercare i container.": "Save to look for containers.",
    "Includi": "Show", "Escludi": "Hide", "non più in rete": "no longer on the network",
    "Rete": "Network", "Nodi approvati e condivisione": "Approved nodes and sharing",
    "Condivisione": "Sharing", "Impostazioni": "Settings", "Scansione": "Scan",
    "Porta del nodo": "Node port",
    "Uguale su tutti i nodi: ognuno chiede agli altri su questa porta.":
        "The same on every node: each one asks the others on this port.",
    "Secondi tra due controlli": "Seconds between checks",
    "Attesa massima di una risposta, in secondi": "Longest wait for an answer, in seconds",
    "Controlli falliti prima di nascondere": "Failed checks before hiding",
    "Programma tailscale": "Tailscale program",
    "Vuoto: cercato da solo": "Empty: found automatically",
    "Usa i nomi MagicDNS negli indirizzi": "Use MagicDNS names in addresses",
    "Solo i nodi con queste etichette Tailscale": "Only nodes with these Tailscale tags",
    "Esempio: tag:casa, tag:server. Vuoto: tutti i nodi.":
        "Example: tag:home, tag:server. Empty: every node.",
    "Cerca pagine web sulle porte comuni": "Look for web pages on common ports",
    "Porte da provare": "Ports to try",
    "Minuti tra due scansioni": "Minutes between scans",
    "Nodi senza DEV HUB da scansionare": "Nodes without DEV HUB to scan",
    "Solo richieste GET a pagine web, sui nodi che scegli tu. Le porte di database e posta non "
    "vengono mai provate. Ciò che trovi resta su questo computer.":
        "Only GET requests to web pages, on the nodes you choose. Database and mail ports are "
        "never tried. What you find stays on this computer.",
    "Scansiona ora": "Scan now", "Trovati su questo computer": "Found on this computer",
    "Condividi": "Share", "Nessuna pagina trovata.": "No page found.",
    "Scansione non ancora fatta.": "No scan yet.",
    "Ultima scansione: {0}": "Last scan: {0}",
    "Trovato": "Found",
    "Servizio trovato dalla scansione su {0}: {1}. Clic o Invio per aprirlo.":
        "Service found by the scan on {0}: {1}. Click or Enter to open it.",
    # Panoramica
    "Tutto": "All", "Servizi": "Services", "Collegamenti": "Links", "Progetti": "Projects",
    "Preferiti": "Favorites", "Recenti": "Recent", "Da confermare": "To review",
    "In esecuzione": "Running", "Non trovato": "Missing", "Docker": "Docker",
    "Apri": "Open", "Mostra": "Show", "Ordina i progetti": "Sort projects",
    "Panoramica": "Overview", "Mostra il registro": "Show the log", "Avvia": "Start",
    "Togli dai preferiti": "Remove from favorites", "Aggiungi ai preferiti": "Add to favorites",
    "Vista {0}": "{0} view",
    "Nessun risultato. Prova un'altra parola o un altro filtro.":
        "No results. Try another word or another filter.",
    "Togli i filtri": "Clear filters",
    "Mostra: {0}": "Show: {0}", "Tutti i nodi": "All nodes", "Nodo {0}": "Node {0}",
    # Palette
    "Palette di DEV HUB": "DEV HUB palette", "Cerca un progetto o un'azione": "Search a project or an action",
    "Risultati": "Results", "Passa all'elenco": "Switch to list", "Passa alla griglia": "Switch to grid",
    "Nessun risultato. Prova un'altra parola.": "No results. Try another word.",
    "Progetto, azione, #etichetta o data": "Project, action, #tag or date",
    "Invio: avvia    Ctrl+Invio: cartella    Maiusc+Invio: scheda    Esc: chiudi":
        "Enter: start    Ctrl+Enter: folder    Shift+Enter: card    Esc: close",
    "Invio: esegui    Ctrl+G: cambia vista    Esc: chiudi":
        "Enter: run    Ctrl+G: change view    Esc: close",
    "{0} (Ctrl+G)": "{0} (Ctrl+G)",
    # Scelte
    "Come Windows": "Like Windows", "Scuro": "Dark", "Chiaro": "Light",
    "Contrasto elevato": "High contrast", "Viola": "Violet", "Blu": "Blue", "Acqua": "Teal",
    "Rosa": "Pink", "Grafite": "Graphite", "Comoda": "Comfortable", "Compatta": "Compact",
    "A sinistra": "Left", "A destra": "Right", "Sotto la lista": "Below the list",
    "Non trovati": "Missing", "Esclusi": "Excluded", "Linguaggi": "Languages",
    "Immagini": "Images", "Descrizione": "Description", "Indizi trovati": "Evidence found",
    "VS Code": "VS Code", "Registro": "Log", "Creati di recente": "Recently created",
    "Creati per primi": "Oldest first", "Modificati di recente": "Recently modified",
    "Per nome": "By name", "Griglia": "Grid", "Elenco": "List",
    # Finestra
    "Tutti": "All", "Nessun progetto trovato nelle cartelle aggiunte.":
        "No project found in the added folders.",
    "Nessun progetto in esecuzione.": "No project running.",
    "Aggiungi un preferito con la stella nella scheda.": "Add a favorite with the star on the card.",
    "Qui compaiono i progetti che apri da DEV HUB.": "Projects you open from DEV HUB appear here.",
    "Nessun caso dubbio.": "Nothing to review.", "Tutti i percorsi sono validi.": "Every path is valid.",
    "Nessun progetto escluso.": "No excluded project.",
    "Qui compaiono servizi, collegamenti e progetti. Aggiungi una cartella di progetti, oppure "
    "premi Rete per collegare gli altri computer.":
        "Services, links and projects appear here. Add a projects folder, or press Network to "
        "connect your other computers.",
    "Viste": "Views", "Cartelle": "Folders", "Riscansiona": "Rescan",
    "Cerca progetti": "Search projects", "Svuota la ricerca": "Clear the search",
    "Cerca per nome, per cosa fa, #etichetta o data (2025, marzo 2025)":
        "Search by name, by what it does, #tag or date (2025, March 2025)",
    "Cerca": "Search", "Qui compare l'output del programma.": "The program's output appears here.",
    "Modifica scheda": "Edit card", "Profilo di avvio": "Start profile",
    "Modifica questo avvio": "Edit this start", "Aggiungi un altro avvio": "Add another start",
    "Palette dei comandi": "Command palette", ", da ogni programma {0}": ", from any program {0}",
    "Schede al {0}%.": "Cards at {0}%.", "Ordine: {0}": "Order: {0}",
    "Nessun comando di avvio": "No start command",
    "Chiude subito il programma: i dati non salvati si perdono":
        "Closes the program at once: unsaved data is lost",
    "Nessun avvio in questa sessione": "Nothing started in this session",
    "Immagine aggiunta.": "Image added.", "{0} immagini aggiunte.": "{0} images added.",
    " {0} non leggibili.": " {0} unreadable.",
    "Questo computer": "This computer", "questo computer": "this computer",
    "porta {0}": "port {0}", "Filtro: {0}.": "Filter: {0}.",
    "Collegamenti di DEV HUB": "DEV HUB shortcuts",
    "Vuoi aprire DEV HUB dal desktop e dal menu Start?":
        "Do you want to open DEV HUB from the desktop and the Start menu?",
    "Crea il collegamento in entrambi i posti. Puoi aggiungerli o toglierli quando vuoi in "
    "Personalizza, Generale.":
        "Creates the shortcut in both places. You can add or remove them any time in Customize, "
        "General.",
    "Crea i collegamenti": "Create the shortcuts", "Non ora": "Not now",
    "Collegamenti creati sul desktop e nel menu Start.":
        "Shortcuts created on the desktop and in the Start menu.",
    "Collegamenti non creati. {0}": "Shortcuts not created. {0}",
    "Scegli la cartella dei progetti": "Choose the projects folder",
    "Togliere questa cartella da DEV HUB?": "Remove this folder from DEV HUB?",
    "{0}\n\nI file restano intatti. Preferiti, immagini, modifiche e profili di questi progetti "
    "in DEV HUB andranno persi.":
        "{0}\n\nThe files stay untouched. Favorites, images, edits and profiles of these "
        "projects in DEV HUB will be lost.",
    "Apri la cartella": "Open the folder", "Apri il terminale": "Open the terminal",
    "Apri in VS Code": "Open in VS Code", "Ingrandisci": "Enlarge",
    "Impostazioni salvate.": "Settings saved.", "Scansione in corso": "Scanning",
    "Nessuna descrizione. Aggiungila con la matita.": "No description. Add one with the pencil.",
    ". Totale {0}.": ". Total {0}.",
    "La cartella non è più in questo percorso.": "The folder is no longer at this path.",
    "Ricollega": "Relink", "Rimuovi voce": "Remove entry", " Ferma": " Stop",
    "Catalogo vuoto": "Empty catalog",
    "Aggiungi la cartella che contiene i tuoi progetti. DEV HUB la legge senza modificarla.":
        "Add the folder that holds your projects. DEV HUB reads it without changing it.",
    "Profilo eliminato.": "Profile deleted.", "Registro di {0}, {1}: {2}": "Log of {0}, {1}: {2}",
    "Apri cartella": "Open folder", "Apri nel terminale": "Open in terminal",
    "Copia percorso": "Copy path", "Scegli le immagini": "Choose images",
    "Copertina cambiata.": "Cover changed.", "Ferma {0}": "Stop {0}",
    "1 servizio": "1 service", "{0} servizi": "{0} services",
    "Servizio di {0}{1}: {2}. Clic o Invio per aprirlo.":
        "Service of {0}{1}: {2}. Click or Enter to open it.",
    ", container Docker": ", Docker container",
    "Rete salvata.": "Network saved.", "Rete non salvata. {0}": "Network not saved. {0}",
    "Esci": "Quit", "icona non salvata": "icon not saved",
    "Rimuovere {0}?": "Remove {0}?",
    "Nome, descrizione, immagini, preferito e profili salvati in DEV HUB andranno persi.":
        "Name, description, images, favorite and profiles saved in DEV HUB will be lost.",
    "Dove si trova ora {0}?": "Where is {0} now?",
    "Pagine web (*.html *.htm)": "Web pages (*.html *.htm)",
    "Quella cartella è già un progetto con dati propri.":
        "That folder is already a project with its own data.",
    "Ferma prima i progetti in esecuzione.": "Stop the running projects first.",
    "Cartella non trovata. Riscansiona per aggiornare il catalogo.":
        "Folder not found. Rescan to update the catalog.",
    "Lo script è cambiato durante l'approvazione. Riprova.":
        "The script changed during approval. Try again.",
    "Escluso dal catalogo. I file sono intatti.": "Excluded from the catalog. The files are untouched.",
    "Ripristina": "Restore", "Mostra i progetti {0}": "Show {0} projects",
    "Mostra progetti {0}": "Show {0} projects", "{0}, mostra i progetti": "{0}, show projects",
    "Avvio suggerito, da approvare": "Suggested start, to approve",
    " Avvia": " Start", " Configura avvio": " Set up start",
    "Nessun risultato": "No results", "Prova un'altra parola o cambia vista.":
        "Try another word or change view.",
    "Niente da mostrare": "Nothing to show",
    "Seleziona un progetto per vederne la scheda.": "Select a project to see its card.",
    "Avvio non riuscito. {0}": "Start failed. {0}", "{0} non riuscito. {1}": "{0} failed. {1}",
    "{0} avviato.": "{0} started.",
    "Profilo salvato.": "Profile saved.", "Ferma": "Stop",
    "Ripristina nel catalogo": "Restore to the catalog", "Escludi dal catalogo": "Exclude from the catalog",
    "Immagine non salvata. {0}": "Image not saved. {0}",
    "Collegamento: {0}. Clic o Invio per aprirlo.": "Link: {0}. Click or Enter to open it.",
    "Tutti i progetti": "All projects", "{0} nel catalogo": "{0} in the catalog",
    "Nascondi l'elenco completo": "Hide the full list",
    "Mostra o nasconde, qui sotto, la sezione con tutti i progetti.":
        "Shows or hides, below, the section with all projects.",
    "Scheda salvata.": "Card saved.",
    "Ferma {0} prima di escluderlo.": "Stop {0} before excluding it.",
    "Ferma {0} prima di rimuoverlo.": "Stop {0} before removing it.",
    "{0} escluso. Lo ritrovi in Esclusi, i file sono intatti.":
        "{0} excluded. You'll find it in Excluded, the files are untouched.",
    "{0} confermato nel catalogo.": "{0} confirmed in the catalog.",
    "{0} ricollegato.": "{0} relinked.", "{0} cartelle lette.": "{0} folders read.",
    "{0} non accessibili.": "{0} not accessible.",
    "Non letta: {0} ({1}).": "Not read: {0} ({1}).",
    "Apertura non riuscita: {0}": "Could not open: {0}", "VS Code non trovato": "VS Code not found",
    "DEV HUB resta attivo": "DEV HUB keeps running",
    "Lo riapri dall'icona vicino all'orologio. Per chiuderlo davvero scegli Esci.":
        "Reopen it from the icon near the clock. To really close it choose Quit.",
    "Chiudere DEV HUB?": "Close DEV HUB?", "Ferma e chiudi": "Stop and close",
    "Un programma è in esecuzione e verrà fermato. I dati non salvati si perdono.":
        "A program is running and will be stopped. Unsaved data is lost.",
    "{0} programmi sono in esecuzione e verranno fermati. I dati non salvati si perdono.":
        "{0} programs are running and will be stopped. Unsaved data is lost.",
    "Nessun browser disponibile.": "No browser available.", "Togli {0}": "Remove {0}",
    "Pochi indizi: è un tuo progetto?": "Little evidence: is it one of your projects?",
    "Sì, conferma": "Yes, confirm", "No, escludi": "No, exclude",
    "Profilo non salvato: manca il comando.": "Profile not saved: the command is missing.",
    "Immagine rimossa.": "Image removed.", "Immagine nascosta.": "Image hidden.",
    "Avvio con Windows non modificato. {0}": "Start with Windows not changed. {0}",
    "Creato il {0}": "Created on {0}", "Modificato il {0}": "Modified on {0}",
    "Rimuovere questa immagine?": "Remove this image?",
    "La copia salvata in DEV HUB viene eliminata. Il file originale resta dov'è.":
        "The copy saved in DEV HUB is deleted. The original file stays where it is.",
    "{0}: tolto dai preferiti.": "{0}: removed from favorites.",
    "{0}: aggiunto ai preferiti.": "{0}: added to favorites.",
    "Catalogo creato da una versione più recente di DEV HUB":
        "Catalog created by a newer version of DEV HUB",
    "Menu Start": "Start menu", "Desktop": "Desktop",
    "Windows non permette di creare il collegamento.": "Windows does not allow creating the shortcut.",
    "Catalogo e avvio dei progetti": "Project catalog and launcher",
    "Collegamento non creato: {0}": "Shortcut not created: {0}",
    "Collegamento non creato in {0}.": "Shortcut not created in {0}.",
    # Schede e finestre di modifica
    "Nessuna descrizione": "No description", "Nel registro di DEV HUB": "In the DEV HUB log",
    "In una finestra terminale": "In a terminal window", "Approva il comando": "Approve the command",
    "A cosa serve?": "What is it for?",
    "I file del progetto non cambiano. Campo vuoto: torna il valore rilevato.":
        "The project files do not change. Empty field: the detected value comes back.",
    "Esempio: npm run dev": "Example: npm run dev", "Cartella del progetto": "Project folder",
    "Sottocartella di lavoro": "Working subfolder", "Dove eseguirlo": "Where to run it",
    "Scegli la finestra terminale se il programma ti chiede di scrivere qualcosa. In quel caso "
    "DEV HUB non può fermarlo.":
        "Choose the terminal window if the program asks you to type something. In that case "
        "DEV HUB cannot stop it.",
    "Avviare {0}?": "Start {0}?", "Comando eseguito": "Command run",
    "Il programma avrà i permessi del tuo utente. L'approvazione vale finché comando e script non "
    "cambiano; DEV HUB non controlla il resto del codice.":
        "The program will have your user's permissions. The approval lasts while command and "
        "script do not change; DEV HUB does not check the rest of the code.",
    "Approva e avvia": "Approve and start",
    "Il comando o il suo script è cambiato dall'ultima approvazione.":
        "The command or its script changed since the last approval.",
    "Contenuto dello script": "Script content",
    # Script e prima apertura
    "Script": "Scripts", "Mostra gli script": "Show scripts",
    "file sorgente": "source file", "eseguibile": "program", "pagina HTML": "HTML page",
    "script Linux e macOS": "Linux and macOS script", "script Windows": "Windows script",
    'In una finestra terminale un argomento non può avere insieme " e uno tra & | < > ^.':
        'In a terminal window an argument cannot contain both " and one of & | < > ^.',
    "[Altri {0} caratteri non mostrati: leggi il file.]":
        "[{0} more characters not shown: read the file.]",
    "Per avviare uno script .sh su Windows serve Git for Windows.":
        "Starting a .sh script on Windows needs Git for Windows.",
    "{0} è uno script per Windows: qui non può partire.":
        "{0} is a Windows script: it cannot run here.",
    "Per avviare {0} serve PowerShell (pwsh).": "Starting {0} needs PowerShell (pwsh).",
    "Configurazione guidata": "Guided setup",
    "prima apertura inizio aiuto cartelle": "first start help folders",
    "Indietro": "Back", "Più tardi": "Later", "Ho finito": "Done",
    "Dove tieni progetti e script?": "Where do you keep projects and scripts?",
    "Scegli una o più cartelle. DEV HUB le legge soltanto: non modifica i file e non esegue ciò che "
    "trova.":
        "Choose one or more folders. DEV HUB only reads them: it does not change files and does not "
        "run what it finds.",
    "Cartelle da leggere": "Folders to read", "Spazio sceglie o toglie": "Space selects or clears",
    "Scegli un'altra cartella": "Choose another folder",
    "Lettura delle cartelle": "Reading the folders",
    "Puoi chiudere questa finestra: la lettura continua.":
        "You can close this window: reading goes on.",
    "Per avviare qualcosa selezionalo e premi Avvia. La prima volta DEV HUB mostra il comando e "
    "chiede la tua approvazione; se poi il comando o lo script cambia, la chiede di nuovo.":
        "To start something, select it and press Start. The first time DEV HUB shows the command and "
        "asks for your approval; if the command or the script changes later, it asks again.",
    "Collegamento nel menu delle applicazioni": "Shortcut in the applications menu",
    "Leggi le cartelle": "Read the folders",
    "Progetti: {0}. Script: {1}.": "Projects: {0}. Scripts: {1}.",
    "Sono nella Panoramica. Da confermare: {0}, con il filtro dallo stesso nome.":
        "They are in the Overview. To review: {0}, with the filter of the same name.",
    "Sono nella Panoramica, tutti già confermati.": "They are in the Overview, all confirmed.",
    "Nessun progetto trovato": "No project found",
    "In queste cartelle non ci sono progetti, pagine o script riconoscibili. Torna indietro e "
    "scegline altre.":
        "These folders hold no recognizable project, page or script. Go back and choose others.",
    "{0} apre la ricerca da qualsiasi programma, {1} dentro DEV HUB.":
        "{0} opens the search from any program, {1} inside DEV HUB.",
    "{0} apre la ricerca dei comandi.": "{0} opens the command search.",
    # Linux e macOS
    "Come il sistema": "Same as the system",
    "Tema: Come il sistema": "Theme: Same as the system",
    "{0} è riservata al sistema.": "{0} is reserved by the system.",
    "Nessun terminale trovato. Installa per esempio gnome-terminal o xterm.":
        "No terminal found. Install one, for example gnome-terminal or xterm.",
    "Menu delle applicazioni": "Applications menu",
    "Voce nel menu delle applicazioni": "Entry in the applications menu",
    "Avvia DEV HUB all'accesso": "Start DEV HUB at login",
    "Avvio automatico non modificato. {0}": "Automatic start not changed. {0}",
    "Nelle impostazioni della tastiera del sistema assegna una scorciatoia a questo comando:":
        "In the system's keyboard settings, assign a shortcut to this command:",
    "Comando che apre la palette": "Command that opens the palette",
    "Vuoi aprire DEV HUB dal desktop e dal menu delle applicazioni?":
        "Do you want to open DEV HUB from the desktop and the applications menu?",
    "Collegamenti creati.": "Shortcuts created.",
    # Dati e diagnostica
    "DEV HUB non è partito.\n\n{0}\n\nI dettagli sono nel registro:\n{1}":
        "DEV HUB did not start.\n\n{0}\n\nDetails are in the log:\n{1}",
    "Questo file non è un'esportazione di DEV HUB, oppure è danneggiato.":
        "This file is not a DEV HUB export, or it is damaged.",
    "Esportazione creata da una versione più recente di DEV HUB: aggiorna prima questo.":
        "This export comes from a newer version of DEV HUB: update this one first.",
    "Diagnostica": "Diagnostics",
    "Nulla viene inviato. Percorsi, indirizzi e testi tra virgolette sono già tolti, ma rileggi "
    "prima di pubblicare.":
        "Nothing is sent. Paths, addresses and quoted texts are already removed, but read it "
        "before publishing.",
    "Apri una segnalazione": "Open an issue", "Copia": "Copy",
    "Copiato negli appunti.": "Copied to the clipboard.",
    "Esporta i dati": "Export data", "Importa i dati": "Import data",
    "copia backup salva zip": "copy backup save zip",
    "ripristina backup zip": "restore backup zip",
    "Mostra la diagnostica": "Show diagnostics",
    "errore problema segnala registro": "error problem report log",
    "I tuoi dati": "Your data",
    "Esporta": "Export", "Importa": "Import",
    "DEV HUB conserva una copia del catalogo al giorno, le ultime sette. L'esportazione contiene "
    "nomi, percorsi e comandi: non pubblicarla.":
        "DEV HUB keeps one copy of the catalog a day, the last seven. An export contains names, "
        "paths and commands: do not publish it.",
    "Esportazione non riuscita. {0}": "Export failed. {0}",
    "Dati esportati in {0}.\n\nContiene nomi, percorsi e comandi dei tuoi progetti: non "
    "pubblicarlo. Nodi di rete e approvazioni dei comandi restano fuori.":
        "Data exported to {0}.\n\nIt contains names, paths and commands of your projects: do not "
        "publish it. Network nodes and command approvals are left out.",
    "Sostituire il catalogo attuale?": "Replace the current catalog?",
    "DEV HUB si riavvia con i dati importati. Il catalogo di adesso resta nella cartella backups. "
    "I comandi di avvio andranno approvati di nuovo.":
        "DEV HUB restarts with the imported data. The present catalog stays in the backups folder. "
        "Start commands will need your approval again.",
    "Importa e riavvia": "Import and restart",
    "Importazione annullata.": "Import cancelled.",
    "Qualcosa non ha funzionato.": "Something went wrong.",
    "DEV HUB resta aperto. Se il problema si ripete, copia la diagnostica e segnalalo: nulla parte "
    "da solo.":
        "DEV HUB stays open. If it happens again, copy the diagnostics and report it: nothing is "
        "sent on its own.",
    "Copia giornaliera del catalogo non riuscita. {0}": "Daily catalog copy failed. {0}",
    "Il catalogo è danneggiato.": "The catalog is damaged.",
    "Puoi tornare alla copia del {0}.": "You can go back to the copy of {0}.",
    "Non ci sono copie integre: puoi ricominciare e scansionare di nuovo.":
        "There is no intact copy: you can start over and scan again.",
    "Il file danneggiato resta nella cartella backups. I progetti non sono toccati.":
        "The damaged file stays in the backups folder. Your projects are not touched.",
    "Ripristina la copia": "Restore the copy", "Ricomincia da vuoto": "Start empty",
    # Nuove versioni
    "Controlla gli aggiornamenti": "Check for updates",
    "versione nuova release aggiorna": "new version release update",
    "Avvisami quando esce una nuova versione": "Tell me when a new version is out",
    "Una volta al giorno legge da GitHub il numero dell'ultima versione. Non scarica e non "
    "installa nulla.":
        "Once a day it reads the latest version number from GitHub. It downloads and installs "
        "nothing.",
    "Controllo dell'ultima versione in corso.": "Checking the latest version.",
    "Controllo non riuscito. Verifica la connessione e riprova.":
        "The check failed. Check the connection and try again.",
    "DEV HUB {0} disponibile.": "DEV HUB {0} is available.",
    "DEV HUB {0} è la versione più recente.": "DEV HUB {0} is the latest version.",
    "Aggiorna: {0}": "Update: {0}",
    "Nuova versione": "New version",
    "DEV HUB {0} è disponibile. Stai usando la {1}.":
        "DEV HUB {0} is available. You are using {1}.",
    "Scarica il nuovo file dalla pagina della versione, chiudi DEV HUB e aprilo. Progetti e "
    "impostazioni restano.":
        "Download the new file from the version page, close DEV HUB and open it. Projects and "
        "settings stay.",
    "Scarica il nuovo file dalla pagina della versione, chiudi DEV HUB e sostituisci il programma. "
    "Progetti e impostazioni restano.":
        "Download the new file from the version page, close DEV HUB and replace the program. "
        "Projects and settings stay.",
    "Chiudi DEV HUB ed esegui questi comandi nella sua cartella. Progetti e impostazioni restano.":
        "Close DEV HUB and run these commands in its folder. Projects and settings stay.",
    "Apri la pagina": "Open the page",
    "versione {0}": "version {0}",
    "da aggiornare": "needs an update",
    "Copia il comando": "Copy the command",
    "Per aggiornare {0} alla {1}, esegui lì il comando di installazione.":
        "To update {0} to {1}, run the install command there.",
    "Comando copiato: incollalo nel terminale del server.":
        "Command copied: paste it in the server's terminal.",
}
