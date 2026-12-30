# Blasfemia

Host di stampa 3D desktop Linux, dedicato alla Tronxy X1 con firmware **Marlin X1 Custom R1**.
Nessun browser, servizio web, server remoto o scheda SD necessari. L'applicazione non modifica il firmware, non esegue homing o riscaldamento alla connessione.

**Versione 0.3.0 — slicing STL integrato e stampa USB, 30 dicembre 2026.**

## Installazione su Nobara/Fedora (una sola volta)

    git clone https://github.com/Hubert9204/Blasfemia.git
    cd Blasfemia
    bash install.sh

Se hai già clonato il repository:

    cd ~/Blasfemia
    git pull
    bash install.sh

L'installer installa anche il pacchetto nativo `prusa-slicer`, se il suo motore CLI non è presente. **Non apre la sua interfaccia grafica:** Blasfemia lo usa soltanto come processo di slicing locale e isolato, senza browser e senza profili personali.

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

Il comportamento del pacchetto Fedora Printrun 2.0.0-rc8 e del motore PrusaSlicer RPM 2.9.6 non è stato verificato sulla macchina reale. I test usano Python 3.12, Printrun 2.2.0 e PrusaSlicer CLI 2.8.1. È possibile indicare un eseguibile CLI alternativo con la variabile `BLASFEMIA_SLICER` (solo per installazioni personalizzate/test). Se serve un ambiente isolato e Tk è disponibile nell'interprete:

    uv venv --python 3.12 .venv
    uv pip install --python .venv/bin/python --no-deps -r requirements.txt
    bash install.sh

## Uso

### Preparazione di un modello

1. Aprire Blasfemia dal menu del desktop. La scheda **Preparazione STL** funziona anche senza stampante collegata.
2. Premere **Importa STL** (ASCII o binario). Vengono mostrate dimensioni e anteprima isometrica schematica del modello centrato nel piano.
3. Modificare le impostazioni: altezza del primo strato e degli altri strati, riempimento, pareti, strati superiori/inferiori, temperature PLA, velocità, retrazione, ventola del pezzo, brim, supporti e scala uniforme. Il profilo è fissato a Tronxy X1 con ugello 0,4 mm, filamento 1,75 mm, volume 150 × 150 × 150 mm e piano non riscaldato. La ventola del dissipatore non è quella del pezzo e deve funzionare sempre.
4. Premere **Esegui slicing**. Il motore genera G-code Marlin testuale in una cartella temporanea isolata, senza aprire PrusaSlicer e senza alterare l'STL né i suoi profili. La verifica controlla anche le coordinate XYZ del G-code generato e i limiti di temperatura. Il modello non viene riparato preventivamente da Blasfemia; eventuali problemi geometrici sono gestiti o segnalati dal motore esterno.
5. Vengono visualizzati il numero di strati, la stima di tempo/filamento, l'anteprima schematica del percorso XY e il G-code pronto nella scheda stampa. Se cambiano le impostazioni o il modello, il risultato precedente viene invalidato: bisogna eseguire nuovamente lo slicing.
6. **Esporta G-code** salva un file `.gcode` nella destinazione scelta; **Stampa via USB** passa alla schermata di controllo e, soltanto dopo connessione e conferma delle verifiche fisiche, può avviare lo stesso lavoro. L'esportazione non richiede la stampante.

La prima prova reale consigliata è un modello piccolo. I valori iniziali sono conservativi, non sostituiscono le calibrazioni della singola macchina.

### Controllo e stampa

1. Collegare la stampante ferma e fredda, premere **Connetti**. Il profilo usa 250000 baud e richiede risposta M115 Marlin con identificazione Tronxy X1 Custom e una risposta M105.
2. Verificare fisicamente finecorsa e direzioni, termistore, ventola del dissipatore e limite reale dell'hotend. M105 a temperatura ambiente non certifica l'accuratezza a caldo; M119 mostra lo stato dei contatti. Solo dopo questi controlli spuntare la conferma.
3. Il controllo manuale permette home XYZ, piccoli jog, target hotend entro 0-210 °C e spegnimento del riscaldatore. I jog richiedono un home comandato dall'app. Nessun movimento è automatico alla connessione.
4. Caricare il risultato della preparazione oppure un G-code Marlin affidabile con **Apri G-code**. Il file originale resta invariato; il job aggiunge M400 e M104 S0 in coda.
5. Premere **Stampa via USB** e confermare. Si può sospendere il flusso e riprenderlo; la pausa non ferma istantaneamente i movimenti già accodati e mantiene il riscaldamento. Non muovere la stampante durante la pausa. Non sospendere il PC.
6. In emergenza usare **ARRESTO M112**, che tenta di interrompere il firmware via seriale anche senza attendere l'ack e disconnette l'app. Il riavvio della stampante sarà richiesto. **Tenere sempre accessibile l'interruttore fisico**; se il comando non arriva, spegnere la macchina. Non lasciare la stampante incustodita.

### Protezioni e limiti del profilo

- Il profilo v0.3 limita il target a 210 °C, non una certificazione del limite fisico dell'hotend. Non utilizzare valori superiori alla temperatura ammessa dai componenti effettivi. Le protezioni termiche del firmware restano attive.
- La prevalidazione rifiuta alcuni comandi incompatibili/pericolosi, temperature del bed non nulle, comandi EEPROM/firmware, parametri velocità/accelerazione superiori a quelli R1 e righe troppo lunghe. **Non è un validatore completo del G-code**, non controlla ogni parametro né garantisce assenza di collisioni. Usare solo file affidabili e generati per la propria stampante.
- Se il file viene rifiutato per M201/M203/M204, disattivare l'emissione dei limiti macchina da parte dello slicer o impostarli a X/Y max 80 mm/s, Z 2, E 25; accelerazioni X/Y 400, Z 40, E 1000; stampa 250, retrazione 1000, viaggio 400 mm/s².
- La console v0.3 accetta comandi diagnostici M105, M115, M114, M119, M503, M27, M20 e M21, non arbitrari comandi di riscaldamento/movimento. L'interfaccia offre controlli dedicati.
- La percentuale indica l'avanzamento delle righe inviate, non il tempo residuo. Anteprima XY semplificata, non rendering 3D.
- Lo slicer supporta un STL alla volta, scala uniforme e profilo PLA X1. Non include ancora rotazione dell'oggetto, piatti multipli, editing della mesh, supporti dipinti, preview 3D interattiva a strati o invio su SD. La stampa via USB richiede che il PC resti acceso; nessuna ripresa dopo blackout.
- Il rilevamento guasti e M112 software **non sostituiscono** le protezioni fisiche e l'interruttore di alimentazione.

## Test

    python3 -m unittest discover -s tests -v

Per verificare con le dipendenze isolate:

    .venv/bin/python -m unittest discover -s tests -v

I test utilizzano una porta PTY Linux e il vero motore printcore, con firmware simulato; nessun comando viene inviato alla stampante. Coprono handshake, G-code, controllo dei limiti, checksum e resend, pausa/ripresa, terminazione M400/M104 S0, M112 e controllo preventivo. Il risultato effettivo è in TEST-REPORT.md.

**Non ancora collaudato sulla Tronxy reale.** Il primo test sul PC deve essere solo una connessione a freddo e diagnostica M105/M115/M119; movimento e stampa soltanto dopo i controlli fisici.

I motori esterni Printrun (GPLv3) e PrusaSlicer (AGPLv3) sono dipendenze installate separatamente, non copiati nel repository. Il repository Blasfemia è pubblico; nessuna licenza pubblica aggiunta in questa fase.
