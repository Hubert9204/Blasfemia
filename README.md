# Blasfemia

Host di stampa 3D desktop Linux, dedicato alla Tronxy X1 con firmware **Marlin X1 Custom R1**.
Nessun browser, servizio web, server remoto o scheda SD necessari. L'applicazione non modifica il firmware, non esegue homing o riscaldamento alla connessione.

**Versione 0.5.0 — interfaccia desktop Qt 6, preparazione 3D e anteprima percorsi, 30 dicembre 2026.**

Vedi [GAP-ANALYSIS.md](GAP-ANALYSIS.md) per il confronto con Cura, PrusaSlicer e OrcaSlicer.

## Installazione su Nobara/Fedora (una sola volta)

    git clone https://github.com/Hubert9204/Blasfemia.git
    cd Blasfemia
    bash install.sh

Se hai già clonato il repository:

    cd ~/Blasfemia
    git pull
    bash install.sh

L'installer verifica Qt 6 (PySide6), NumPy per la geometria 3D e installa `python3-numpy` se necessario. Installa inoltre il pacchetto nativo `prusa-slicer`, se il suo motore CLI non è presente. **Non apre la sua interfaccia grafica:** Blasfemia lo usa soltanto come processo di slicing locale e isolato, senza browser e senza profili personali.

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

Il comportamento del pacchetto Fedora Printrun 2.0.0-rc8 e del motore PrusaSlicer RPM 2.9.6 non è stato verificato sulla macchina reale. I test usano Python 3.12, Printrun 2.2.0 e PrusaSlicer CLI 2.8.1. È possibile indicare un eseguibile CLI alternativo con la variabile `BLASFEMIA_SLICER` (solo per installazioni personalizzate/test). Se serve un ambiente isolato con Python 3.12 e Qt 6:

    uv venv --python 3.12 .venv
    uv pip install --python .venv/bin/python --no-deps -r requirements.txt
    bash install.sh

## Uso

La vista 3D usa un renderer CPU illuminato, senza OpenGL; il selettore file Qt usa il dialogo nativo quando disponibile e ricorda l’ultima cartella. Le impostazioni comuni sono mostrate per default; **Avanzate** mostra tutte le 54 voci e la ricerca trova anche quelle nascoste.

### Preparazione di un piano

1. Aprire Blasfemia dal menu del desktop. **Preparazione** funziona anche senza stampante collegata.
2. **Importa modelli** permette di selezionare più STL ASCII/binari, OBJ e 3MF core. Nei 3MF si importano soltanto mesh, unità e trasformazioni dei componenti; niente profili macchina, G-code o impostazioni esterne. Gli oggetti vengono riposizionati sul piano.
3. Selezionare un oggetto nella lista. Usare **Disponi**, **Duplica**, **Elimina**, **Adatta** (riduce se troppo grande e centra) oppure modificare X/Y, scala, rotazione XYZ e specchiatura (applicazione automatica). Nella vista dall'alto si trascinano gli oggetti; nella vista 3D si ruota la camera. Clic destro su una faccia visibile per appoggiarla al piano (se la faccia è una superficie d'appoggio valida).
4. Scegliere uno dei quattro profili PLA (Equilibrato, Dettaglio, Rapido, Resistente), oppure configurare le 54 impostazioni nelle schede **Qualità, Velocità, Materiale, Supporti**. I controlli scorrono verticalmente. **Salva** accanto al profilo salva le impostazioni in `~/.config/blasfemia/profiles.json` (o XDG_CONFIG_HOME). Tutti i preset sono proposte iniziali da calibrare, non profili collaudati sulla stampante reale.
5. Con **Salva** / **Apri progetto** si conserva il piano con tutte le geometrie, trasformazioni e impostazioni in un archivio locale `.blasfemia` autonomo. Lo slicing non è salvato nel progetto e si rigenera all'apertura.
6. Premere **Esegui slicing**. Il motore genera G-code Marlin testuale in una directory temporanea isolata, senza aprire PrusaSlicer né modificare i file originali. Se gli oggetti o i margini non entrano nel piano o si sovrappongono, la generazione viene bloccata. Si controllano anche coordinate XYZ e temperatura del G-code generato.
7. La modalità **Percorsi** mostra i percorsi effettivi del G-code, con slider Z e colori per pareti, riempimento, superfici solide, supporti, adesione e viaggi facoltativi. Risultati: numero strati, tempo stimato, lunghezza e massa filamento, costo del materiale (se impostato il prezzo al kg). È una stima del motore, non una verifica del risultato fisico.
8. **Esporta G-code** salva un file; **Stampa USB** usa lo stesso risultato dopo connessione e conferma delle verifiche fisiche. Modificare impostazioni, geometrie o posizione invalida il G-code precedente e richiede un nuovo slicing.

Il profilo è fissato a Tronxy X1 con ugello 0,4 mm, filamento 1,75 mm, volume 150 × 150 × 150 mm e piano non riscaldato. Max target 210 °C. La ventola del dissipatore non è quella del pezzo e deve funzionare sempre. Gli strumenti di trasformazione operano sulla geometria completa, anche se la visualizzazione semplifica modelli molto grandi. Il posizionamento automatico e la collisione usano rettangoli conservativi, non un algoritmo di nesting sofisticato.

La prima prova reale consigliata è un modello piccolo. I valori iniziali sono conservativi, non sostituiscono le calibrazioni della singola macchina.

### Controllo e stampa

1. Collegare la stampante ferma e fredda, premere **Connetti**. Il profilo usa 250000 baud e richiede risposta M115 Marlin con identificazione Tronxy X1 Custom e una risposta M105.
2. Verificare fisicamente finecorsa e direzioni, termistore, ventola del dissipatore e limite reale dell'hotend. M105 a temperatura ambiente non certifica l'accuratezza a caldo; M119 mostra lo stato dei contatti. Solo dopo questi controlli spuntare la conferma.
3. Il controllo manuale permette home XYZ, piccoli jog, target hotend entro 0-210 °C e spegnimento del riscaldatore. I jog richiedono un home comandato dall'app. Nessun movimento è automatico alla connessione.
4. Caricare il risultato della preparazione oppure un G-code Marlin affidabile con **Apri G-code**. Il file originale resta invariato; il job aggiunge M400 e M104 S0 in coda.
5. Premere **Stampa USB** e confermare. Si può sospendere il flusso e riprenderlo; la pausa non ferma istantaneamente i movimenti già accodati e mantiene il riscaldamento. Non muovere la stampante durante la pausa. Non sospendere il PC.
6. **Annulla stampa** interrompe l'invio del lavoro, attende i movimenti già pianificati e chiede lo spegnimento dell'ugello; attende una risposta con target 0 °C. Non è un arresto istantaneo, specialmente durante un comando di attesa temperatura. Non riprende il lavoro annullato.
7. In emergenza usare **ARRESTO M112**, che tenta di interrompere il firmware via seriale anche senza attendere l'ack e disconnette l'app. Il riavvio della stampante sarà richiesto. **Tenere sempre accessibile l'interruttore fisico**; se il comando non arriva, spegnere la macchina. Non lasciare la stampante incustodita.

### Protezioni e limiti del profilo

- Il profilo limita il target a 210 °C, non una certificazione del limite fisico dell'hotend. Non utilizzare valori superiori alla temperatura ammessa dai componenti effettivi. Le protezioni termiche del firmware restano attive.
- La prevalidazione rifiuta alcuni comandi incompatibili/pericolosi, temperature del bed non nulle, comandi EEPROM/firmware, parametri velocità/accelerazione superiori a quelli R1 e righe troppo lunghe. **Non è un validatore completo del G-code**, non controlla ogni parametro né garantisce assenza di collisioni. Usare solo file affidabili e generati per la propria stampante.
- Se il file viene rifiutato per M201/M203/M204, disattivare l'emissione dei limiti macchina da parte dello slicer o impostarli a X/Y max 80 mm/s, Z 2, E 25; accelerazioni X/Y 400, Z 40, E 1000; stampa 250, retrazione 1000, viaggio 400 mm/s².
- La console accetta comandi diagnostici M105, M115, M114, M119, M503, M27, M20 e M21, non arbitrari comandi di riscaldamento/movimento. L'interfaccia offre controlli dedicati.
- La percentuale indica le righe inviate. Il tempo attivo e il residuo indicativo (estrapolato dal ritmo di invio, non dal tempo fisico dei movimenti) sono separati dalla stima del motore. La pausa non conta nel tempo attivo.
- Il piano singolo supporta fino a 24 oggetti e 2 milioni di triangoli totali. Non supporta STL oltre 100 MB, OBJ con facce oltre quattro vertici, 3MF con componenti esterni né XML geometrico oltre 30 MB. La preview degli strati proietta i segmenti realmente generati in 3D ortografico (non rendering volumetrico), limitata a 1,5 milioni di segmenti e campionata per visualizzazione. Non include ancora STEP/AMF/SVG, piani multipli, taglio/riparazione manuale mesh, supporti dipinti, layer variabili, modificatori per oggetto, streaming 3D animato, invio su SD. La stampa via USB richiede il PC acceso; nessuna ripresa dopo blackout.
- Il rilevamento guasti e M112 software **non sostituiscono** le protezioni fisiche e l'interruttore di alimentazione.

## Test

    python3 -m unittest discover -s tests -v

Per verificare con le dipendenze isolate:

    .venv/bin/python -m unittest discover -s tests -v

I test utilizzano una porta PTY Linux e il vero motore printcore, con firmware simulato; nessun comando viene inviato alla stampante. Coprono handshake, G-code, controllo dei limiti, checksum e resend, pausa/ripresa, terminazione M400/M104 S0, M112 e controllo preventivo. Il risultato effettivo è in TEST-REPORT.md. Con un display Qt (oppure QT_QPA_PLATFORM=offscreen) e un motore CLI disponibile vengono eseguiti anche i test grafici Qt. I test reali di slicing sono saltati se il motore non è disponibile.

**Non ancora collaudato sulla Tronxy reale.** Il primo test sul PC deve essere solo una connessione a freddo e diagnostica M105/M115/M119; movimento e stampa soltanto dopo i controlli fisici.

I motori esterni Printrun (GPLv3) e PrusaSlicer (AGPLv3) sono dipendenze installate separatamente, non copiati nel repository. Il repository Blasfemia è pubblico; nessuna licenza pubblica aggiunta in questa fase.
