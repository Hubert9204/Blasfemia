# Blasfemia

Host di stampa 3D desktop Linux, dedicato alla Tronxy X1 con firmware **Marlin X1 Custom R1**. 
Nessun browser, servizio web, server remoto o scheda SD necessari. L'applicazione non modifica il firmware, non esegue homing o riscaldamento alla connessione.

**Versione 0.1.0 — MVP sperimentale, 30 dicembre 2026.**

## Avvio su Nobara/Fedora

Se hai già Printrun installato (come sulla macchina per cui nasce questo progetto):

    sudo dnf install python3-tkinter printrun python3-pyserial
    git clone https://github.com/Hubert9204/Blasfemia.git
    cd Blasfemia
    bash run.sh

Il clone richiede accesso al repository privato. Non scaricare né eseguire applicazioni come root. Non modificare la stampante durante una stampa in corso.

Le prove automatiche sono state eseguite su Python 3.12 e Printrun 2.2.0, non sulla specifica versione RPM 2.0.0-rc8 del PC dell'utente. Se la versione di sistema non funziona, si può provare un ambiente isolato. Con uv e un interprete con Tk disponibile:

    uv venv --python 3.12 .venv
    uv pip install --python .venv/bin/python --no-deps -r requirements.txt
    .venv/bin/python -c 'import tkinter; from printrun.printcore import printcore; print("Dipendenze OK")'
    bash run.sh

L'installazione senza dipendenze evita wxPython, pyglet e visualizzatori OpenGL (non usati da Blasfemia). In caso di problemi con Tk nell'interprete uv, usare l'interprete Fedora con python3-tkinter, oppure una distribuzione Python che includa Tk.

### Porta seriale

Chiudere Cura, Pronterface, miniterm, OctoPrint e printcore prima di connettersi. Non aprire la seriale da più programmi: l'apertura può resettare Marlin. La porta CH340 viene rilevata e preferita, ma la scelta è manuale; ttyUSB0 e ttyUSB1 possono cambiare.

Se l'applicazione non ha accesso, controllare il device corretto:

    ls -l /dev/ttyUSB* /dev/ttyACM* 2>/dev/null
    sudo setfacl -m "u:$USER:rw" /dev/ttyUSB0

Sostituire il nome della porta secondo il risultato. Non cambiare i permessi di tutto /dev e non avviare Blasfemia con sudo. L'ACL temporanea va ripristinata se il device viene ricreato.

## Uso

1. Collegare la stampante ferma e fredda, premere **Rileva USB**, selezionare la porta e **Connetti**. Il profilo usa 250000 baud e richiede risposta M115 Marlin con identificazione Tronxy X1 Custom e una risposta M105.
2. Verificare fisicamente finecorsa e direzioni, termistore, ventola del dissipatore e limite reale dell'hotend. M105 a temperatura ambiente non certifica l'accuratezza a caldo; M119 mostra lo stato dei contatti. Solo dopo questi controlli spuntare la conferma.
3. Il controllo manuale permette home XYZ, piccoli jog, target hotend entro 0-210 °C e spegnimento del riscaldatore. I jog richiedono un home comandato dall'app. Nessun movimento è automatico alla connessione.
4. Generare nello slicer un G-code **Marlin** per 150×150×150 mm, ugello 0,4 mm, piano non riscaldato. Usare un file noto e affidabile. Caricare il file con **Apri G-code** e verificare la preview schematica XY. Il file originale resta invariato; il job aggiunge M400 e M104 S0 in coda.
5. Premere **Stampa via USB** e confermare. Si può sospendere il flusso e riprenderlo; la pausa non ferma istantaneamente i movimenti già accodati e mantiene il riscaldamento. Non muovere la stampante durante la pausa. Non sospendere il PC.
6. In emergenza usare **ARRESTO M112**, che tenta di interrompere il firmware via seriale anche senza attendere l'ack e disconnette l'app. Il riavvio della stampante sarà richiesto. **Tenere sempre accessibile l'interruttore fisico**; se il comando non arriva, spegnere la macchina. Non lasciare la stampante incustodita.

### Protezioni e limiti del profilo

- Il profilo v0.1 limita il target a 210 °C, non una certificazione del limite fisico dell'hotend. Non utilizzare valori superiori alla temperatura ammessa dai componenti effettivi. Le protezioni termiche del firmware restano attive.
- La prevalidazione rifiuta alcuni comandi incompatibili/pericolosi, temperature del bed non nulle, comandi EEPROM/firmware, parametri velocità/accelerazione superiori a quelli R1 e righe troppo lunghe. **Non è un validatore completo del G-code**, non controlla ogni parametro né garantisce assenza di collisioni. Usare solo file affidabili e generati per la propria stampante.
- Se il file viene rifiutato per M201/M203/M204, disattivare l'emissione dei limiti macchina da parte dello slicer o impostarli a X/Y max 80 mm/s, Z 2, E 25; accelerazioni X/Y 400, Z 40, E 1000; stampa 250, retrazione 1000, viaggio 400 mm/s².
- La console v0.1 accetta comandi diagnostici M105, M115, M114, M119, M503, M27, M20 e M21, non arbitrari comandi di riscaldamento/movimento. L'interfaccia offre controlli dedicati.
- La percentuale indica l'avanzamento delle righe inviate, non il tempo residuo. Anteprima XY semplificata, non rendering 3D.
- Nessuno slicer integrato, nessun invio su SD, nessuna ripresa dopo blackout o stampa autonoma in assenza del PC.
- Il rilevamento guasti e M112 software **non sostituiscono** le protezioni fisiche e l'interruttore di alimentazione.

## Test

    python3 -m unittest discover -s tests -v

Per verificare con le dipendenze isolate:

    .venv/bin/python -m unittest discover -s tests -v

I test utilizzano una porta PTY Linux e il vero motore printcore, con firmware simulato; nessun comando viene inviato alla stampante. Coprono handshake, G-code, controllo dei limiti, checksum e resend, pausa/ripresa, terminazione M400/M104 S0, M112 e controllo preventivo. Il risultato effettivo è in TEST-REPORT.md.

**Non ancora collaudato sulla Tronxy reale.** Il primo test sul PC deve essere solo una connessione a freddo e diagnostica M105/M115/M119; movimento e stampa soltanto dopo i controlli fisici.

Il motore Printrun è un progetto GPLv3; viene utilizzato come dipendenza esterna, non copiato nel repository. Il codice Blasfemia rimane nella repository privata. Nessuna licenza pubblica aggiunta in questa fase.
