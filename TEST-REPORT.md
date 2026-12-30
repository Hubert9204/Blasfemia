# Test Blasfemia 0.1.0

30 dicembre 2026 — ambiente Linux, Python 3.12.16, Printrun 2.2.0, pyserial 3.5.

- PASS: parsing dei report M105, commenti e fast path G-code.
- PASS: rifiuto temperature oltre profilo, parametri duplicati, comandi EEPROM/limiti/finecorsa, righe sovradimensionate, target piano riscaldato.
- PASS: caricamento del file senza modifica della sorgente, preview XY e coda finale M400/M104 S0.
- PASS: connessione e identificazione M115/M105 mediante **vera porta seriale PTY** e firmware simulato.
- PASS: stampa di 75 movimenti simulati, checksum verificati dal simulatore, richiesta Resend effettivamente elaborata dal motore Printrun, pausa/ripresa e terminazione con target 0.
- PASS: arresto M112 ricevuto dal simulatore.
- PASS: stampa bloccata senza conferma dei controlli fisici.
- PASS: sintassi Python e shell.
- NON ESEGUITI: collaudo grafico con display reale (ambiente di test senza DISPLAY), hardware Melzi, stampa effettiva, compatibilità del pacchetto Fedora Printrun 2.0.0-rc8.

I sei metodi di test comprendono più asserzioni e sottocasi. Lanciare `python3 -m unittest discover -s tests -v`. Il simulatore non emula la fisica, protezioni termiche o temporizzazione reale di Marlin. Non dichiarare pronto per la stampa senza collaudo reale controllato.

# Test Blasfemia 0.2.0 — Desktop e USB

30 dicembre 2026 — Python 3.12, Printrun 2.2.0, pyserial 3.5. **16 test superati**, inclusi i 6 precedenti, in circa 6 secondi.

- PASS: errore di apertura senza eccezione con il vero Printcore (errore Device simulato); ripristino immediato dello stato disconnesso.
- PASS: permesso negato prima dell'apertura, porta occupata, porta inesistente, firmware incompatibile e nuova connessione dopo fallimento.
- PASS: cambio numero ttyUSB e handshake con soli comandi di lettura.
- PASS: creazione isolata della voce menu `.desktop`, validazione con `desktop-file-validate`, installazione dell'icona PNG, `Terminal=false`, lancio diretto del modulo Python.
- PASS: regola udev limitata a USB CH340 `1a86:7523`, verifica sintattica `udevadm verify`.
- PASS: suite PTY completa con Printcore, inclusi resend, pausa/ripresa, arresto M112 e fine stampa con target 0.
- NON VERIFICATI: caricamento del menu KDE e connessione fisica sulla macchina Nobara dell'utente; applicazione effettiva di `uaccess` su quell'hardware; GUI con display reale (server grafico di prova non avviabile nel container); versione RPM Printrun 2.0.0-rc8.

La prima prova reale resta la sola connessione a freddo; i controlli fisici e le protezioni di stampa non sono stati rimossi.
