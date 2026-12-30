# Blasfemia

Host di stampa 3D desktop Linux, dedicato alla Tronxy X1 con firmware **Marlin X1 Custom R1**.
Nessun browser, servizio web, server remoto o scheda SD necessari. L'applicazione non modifica il firmware, non esegue homing o riscaldamento alla connessione.

**Versione 0.2.0 — integrazione desktop Linux, 30 dicembre 2026.**

## Installazione su Nobara/Fedora (una sola volta)

    git clone https://github.com/Hubert9204/Blasfemia.git
    cd Blasfemia
    bash install.sh

Se hai già clonato il repository:

    cd ~/Blasfemia
    git pull
    bash install.sh

L'installer aggiunge Blasfemia al menu delle applicazioni KDE/GNOME con un'icona e una voce `.desktop` (`Terminal=false`). Dopo questa operazione **avvia Blasfemia dal menu**, non dal terminale: il launcher esegue direttamente Python con il modulo grafico. Mantieni la cartella del repository nella sua posizione; per spostarla, riesegui l'installer dal nuovo percorso. `run.sh` resta disponibile solo per sviluppo/diagnostica.

Il comando richiede `sudo` solo per installare eventuali dipendenze RPM e una regola udev a livello di sistema. Non avvia Blasfemia come root e non modifica il firmware. Il repository è pubblico e il clone HTTPS non richiede credenziali.

### USB senza comandi ripetuti

L'installer aggiunge `/etc/udev/rules.d/70-blasfemia-tronxy.rules`: assegna `uaccess` al solo tipo di interfaccia seriale CH340 (USB `1a86:7523`, uguale a quello della X1). Il desktop locale attivo riceve accesso tramite systemd-logind anche se il numero ttyUSB cambia. La regola include eventuali altri dispositivi seriali con lo stesso identificativo USB, non tutte le porte seriali. Non rende il dispositivo scrivibile da tutti. L'installer aggiorna anche i device CH340 già connessi; se necessario, scollega e ricollega il cavo USB una volta, a stampante ferma e fredda.

Chiudi Cura, Pronterface, miniterm, OctoPrint e printcore prima di connetterti: aprire la seriale può resettare Marlin. Blasfemia aggiorna automaticamente l'elenco delle porte mentre è disconnessa; premendo Connetti usa la porta disponibile, privilegiando il CH340. Puoi comunque scegliere manualmente la porta. Non sono inviati comandi di movimento o calore durante la connessione. Il firmware deve rispondere a M115/M105; un breve ritardo dovuto al reset fisico è normale. In caso di errore appare un messaggio leggibile ed è possibile riprovare subito. La console tecnica resta accessibile da **Diagnostica**, non è mostrata di default.

Per rimuovere soltanto l'integrazione desktop e la regola USB, eliminare `blasfemia.desktop` da `~/.local/share/applications`, `blasfemia.png` da `~/.local/share/icons/hicolor/256x256/apps` (o le corrispondenti directory XDG_DATA_HOME), poi:

    sudo rm /etc/udev/rules.d/70-blasfemia-tronxy.rules
    sudo udevadm control --reload-rules

Scollegare/ricollegare il dispositivo a macchina ferma. Non serve disinstallare le dipendenze.

### Ambiente di test alternativo

Il comportamento del pacchetto Fedora Printrun 2.0.0-rc8 non è stato verificato in laboratorio. I test usano Python 3.12 e Printrun 2.2.0. Se serve un ambiente isolato e Tk è disponibile nell'interprete:

    uv venv --python 3.12 .venv
    uv pip install --python .venv/bin/python --no-deps -r requirements.txt
    bash install.sh

## Uso

1. Collegare la stampante ferma e fredda, premere **Connetti** (la porta viene rilevata automaticamente). Il profilo usa 250000 baud e richiede risposta M115 Marlin con identificazione Tronxy X1 Custom e una risposta M105.
2. Verificare fisicamente finecorsa e direzioni, termistore, ventola del dissipatore e limite reale dell'hotend. M105 a temperatura ambiente non certifica l'accuratezza a caldo; M119 mostra lo stato dei contatti. Solo dopo questi controlli spuntare la conferma.
3. Il controllo manuale permette home XYZ, piccoli jog, target hotend entro 0-210 °C e spegnimento del riscaldatore. I jog richiedono un home comandato dall'app. Nessun movimento è automatico alla connessione.
4. Generare nello slicer un G-code **Marlin** per 150×150×150 mm, ugello 0,4 mm, piano non riscaldato. Usare un file noto e affidabile. Caricare il file con **Apri G-code** e verificare la preview schematica XY. Il file originale resta invariato; il job aggiunge M400 e M104 S0 in coda.
5. Premere **Stampa via USB** e confermare. Si può sospendere il flusso e riprenderlo; la pausa non ferma istantaneamente i movimenti già accodati e mantiene il riscaldamento. Non muovere la stampante durante la pausa. Non sospendere il PC.
6. In emergenza usare **ARRESTO M112**, che tenta di interrompere il firmware via seriale anche senza attendere l'ack e disconnette l'app. Il riavvio della stampante sarà richiesto. **Tenere sempre accessibile l'interruttore fisico**; se il comando non arriva, spegnere la macchina. Non lasciare la stampante incustodita.

### Protezioni e limiti del profilo

- Il profilo v0.2 limita il target a 210 °C, non una certificazione del limite fisico dell'hotend. Non utilizzare valori superiori alla temperatura ammessa dai componenti effettivi. Le protezioni termiche del firmware restano attive.
- La prevalidazione rifiuta alcuni comandi incompatibili/pericolosi, temperature del bed non nulle, comandi EEPROM/firmware, parametri velocità/accelerazione superiori a quelli R1 e righe troppo lunghe. **Non è un validatore completo del G-code**, non controlla ogni parametro né garantisce assenza di collisioni. Usare solo file affidabili e generati per la propria stampante.
- Se il file viene rifiutato per M201/M203/M204, disattivare l'emissione dei limiti macchina da parte dello slicer o impostarli a X/Y max 80 mm/s, Z 2, E 25; accelerazioni X/Y 400, Z 40, E 1000; stampa 250, retrazione 1000, viaggio 400 mm/s².
- La console v0.2 accetta comandi diagnostici M105, M115, M114, M119, M503, M27, M20 e M21, non arbitrari comandi di riscaldamento/movimento. L'interfaccia offre controlli dedicati.
- La percentuale indica l'avanzamento delle righe inviate, non il tempo residuo. Anteprima XY semplificata, non rendering 3D.
- Nessuno slicer integrato, nessun invio su SD, nessuna ripresa dopo blackout o stampa autonoma in assenza del PC.
- Il rilevamento guasti e M112 software **non sostituiscono** le protezioni fisiche e l'interruttore di alimentazione.

## Test

    python3 -m unittest discover -s tests -v

Per verificare con le dipendenze isolate:

    .venv/bin/python -m unittest discover -s tests -v

I test utilizzano una porta PTY Linux e il vero motore printcore, con firmware simulato; nessun comando viene inviato alla stampante. Coprono handshake, G-code, controllo dei limiti, checksum e resend, pausa/ripresa, terminazione M400/M104 S0, M112 e controllo preventivo. Il risultato effettivo è in TEST-REPORT.md.

**Non ancora collaudato sulla Tronxy reale.** Il primo test sul PC deve essere solo una connessione a freddo e diagnostica M105/M115/M119; movimento e stampa soltanto dopo i controlli fisici.

Il motore Printrun è un progetto GPLv3; viene utilizzato come dipendenza esterna, non copiato nel repository. Il repository Blasfemia è pubblico; nessuna licenza pubblica aggiunta in questa fase.
