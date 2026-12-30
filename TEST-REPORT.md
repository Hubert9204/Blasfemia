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
