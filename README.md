# Heretic 3D

Host di stampa 3D desktop Linux, dedicato alla Tronxy X1 con firmware **Marlin X1 Custom R1**.
Nessun browser, servizio web, server remoto o scheda SD necessari. L'applicazione non modifica il firmware, non esegue homing o riscaldamento alla connessione.

**Versione 0.8.1 — 31 dicembre 2026: annullamento con sollevamento Z e parcheggio Home XY.**

La 0.8.0 ha introdotto anteprima automatica dei supporti effettivi, confronto orientamenti e regolazioni dei supporti organici.

La versione 0.6 ha introdotto manipolazione diretta 3D, renderer opaco e controllo macchina esteso; la 0.7 ha introdotto supporti organici, protezione delle cavità ed esclusioni dipinte.

Heretic 3D è il nuovo nome di Blasfemia. Il repository, la cartella di installazione, i profili e la regola USB mantengono i nomi precedenti per compatibilità.

Vedi [GAP-ANALYSIS.md](GAP-ANALYSIS.md) per il confronto con Cura, PrusaSlicer e OrcaSlicer.

## Installazione su Nobara/Fedora (una sola volta)

    git clone https://github.com/Hubert9204/Blasfemia.git
    cd Blasfemia
    bash install.sh

Se hai già clonato il repository:

    cd ~/Blasfemia
    git pull --ff-only
    bash install.sh

L'installer verifica Qt 6 (PySide6), NumPy per la geometria 3D e installa `python3-numpy` se necessario. Installa inoltre il pacchetto nativo `prusa-slicer`, se il suo motore CLI non è presente. **Non apre la sua interfaccia grafica:** Heretic 3D lo usa soltanto come processo di slicing locale e isolato, senza browser e senza profili personali.

L'installer compila anche il renderer CPU locale con un compilatore C (gcc, se assente). Aggiunge Heretic 3D al menu delle applicazioni KDE/GNOME con un'icona e una voce `.desktop` (`Terminal=false`). Dopo questa operazione **avvia Heretic 3D dal menu**, non dal terminale: il launcher esegue direttamente Python con il modulo grafico. Mantieni la cartella del repository nella sua posizione; per spostarla, riesegui l'installer dal nuovo percorso. `run.sh` resta disponibile solo per sviluppo/diagnostica.

Il comando richiede `sudo` solo per installare eventuali dipendenze RPM e una regola udev a livello di sistema. Non avvia Heretic 3D come root e non modifica il firmware. Il repository è pubblico e il clone HTTPS non richiede credenziali.

### USB senza comandi ripetuti

L'installer aggiunge `/etc/udev/rules.d/70-blasfemia-tronxy.rules`: assegna `uaccess` al solo tipo di interfaccia seriale CH340 (USB `1a86:7523`, uguale a quello della X1). Il desktop locale attivo riceve accesso tramite systemd-logind anche se il numero ttyUSB cambia. La regola include eventuali altri dispositivi seriali con lo stesso identificativo USB, non tutte le porte seriali. Non rende il dispositivo scrivibile da tutti. L'installer aggiorna anche i device CH340 già connessi; se necessario, scollega e ricollega il cavo USB una volta, a stampante ferma e fredda.

Chiudi Cura, Pronterface, miniterm, OctoPrint e printcore prima di connetterti: aprire la seriale può resettare Marlin. Heretic 3D aggiorna automaticamente l'elenco delle porte mentre è disconnessa; premendo Connetti usa la porta disponibile, privilegiando il CH340. Puoi comunque scegliere manualmente la porta. Non sono inviati comandi di movimento o calore durante la connessione. Il firmware deve rispondere a M115/M105; un breve ritardo dovuto al reset fisico è normale. In caso di errore appare un messaggio leggibile ed è possibile riprovare subito. La console tecnica resta accessibile da **Diagnostica**, non è mostrata di default.

Per rimuovere soltanto l'integrazione desktop e la regola USB, eliminare `heretic3d.desktop` da `~/.local/share/applications`, `heretic3d.png` da `~/.local/share/icons/hicolor/256x256/apps` (o le corrispondenti directory XDG_DATA_HOME), poi:

    sudo rm /etc/udev/rules.d/70-blasfemia-tronxy.rules
    sudo udevadm control --reload-rules

Scollegare/ricollegare il dispositivo a macchina ferma. Non serve disinstallare le dipendenze.

### Ambiente di test alternativo

Il comportamento del pacchetto Fedora Printrun 2.0.0-rc8 e del motore PrusaSlicer RPM 2.9.6 non è stato verificato sulla macchina reale. I test usano Python 3.12, Printrun 2.2.0 e PrusaSlicer CLI 2.8.1. È possibile indicare un eseguibile CLI alternativo con la variabile `BLASFEMIA_SLICER` (solo per installazioni personalizzate/test). Se serve un ambiente isolato con Python 3.12 e Qt 6:

    uv venv --python 3.12 .venv
    uv pip install --python .venv/bin/python --no-deps -r requirements.txt
    bash install.sh

## Uso

La vista 3D usa un renderer CPU nativo con illuminazione, occlusione per profondità e superfici opache, senza OpenGL; il selettore file Qt usa il dialogo nativo quando disponibile e ricorda l’ultima cartella. Le impostazioni comuni sono mostrate per default; **Avanzate** mostra tutte le 62 voci e la ricerca trova anche quelle nascoste.

### Preparazione di un piano

1. Aprire Heretic 3D dal menu del desktop. **Preparazione** funziona anche senza stampante collegata.
2. **Importa modelli** permette di selezionare più STL ASCII/binari, OBJ e 3MF core. Nei 3MF si importano soltanto mesh, unità e trasformazioni dei componenti; niente profili macchina, G-code o impostazioni esterne. Gli oggetti vengono riposizionati sul piano.
3. Selezionare un oggetto nella lista. Usare **Disponi**, **Duplica**, **Elimina**, **Adatta** (riduce se troppo grande e centra) oppure modificare X/Y, scala, rotazione XYZ e specchiatura (applicazione automatica). Premere **Sposta** e trascinare direttamente l'oggetto in 3D o XY, oppure le frecce X/Y del manipolatore; i tasti freccia spostano di 1 mm (Maiusc: 5 mm). **Ruota** e **Scala** trasformano l'oggetto selezionato con il mouse; **Orbita** muove la camera. Trascinare il vuoto per orbitare, il tasto centrale o Maiusc per pan, la rotella per zoom. **Centra**, **Ruota 90°**, annulla/ripristina consentono correzioni rapide. Clic destro su una faccia visibile per appoggiarla al piano (se la faccia è una superficie d'appoggio valida).
4. Scegliere uno dei quattro profili PLA (Equilibrato, Dettaglio, Rapido, Resistente), oppure configurare le 62 impostazioni nelle schede **Qualità, Velocità, Materiale, Supporti**. I controlli scorrono verticalmente. **Salva** accanto al profilo salva le impostazioni in `~/.config/blasfemia/profiles.json` (o XDG_CONFIG_HOME). Tutti i preset sono proposte iniziali da calibrare, non profili collaudati sulla stampante reale.
5. Con **Salva** / **Apri progetto** si conserva il piano con tutte le geometrie, trasformazioni e impostazioni in un archivio locale `.heretic3d` autonomo (i vecchi `.blasfemia` continuano ad aprirsi). Lo slicing non è salvato nel progetto e si rigenera all'apertura.
6. **Vista → Sbalzi critici** evidenzia in rosso le superfici rivolte verso il basso. **Supporti effettivi** avvia automaticamente lo slicing locale in background dopo una breve pausa (circa un secondo) dalle modifiche, senza collegarsi alla stampante. Mostra soltanto i percorsi effettivi dei supporti, sovrapposti al modello opaco e con occlusione. Non mostra più colonne stimate. Quando modifichi modello, posizione, rotazione o profilo, il risultato precedente viene invalidato e ricalcolato. Per modelli complessi l'attesa dipende dal motore; **Annulla anteprima** interrompe il calcolo e torna agli sbalzi. Puoi continuare a modificare il piano durante l'anteprima automatica; l'esportazione usa solo il risultato aggiornato.
7. In **Supporti**, il nuovo preset (supporti disattivati finché non li abiliti) usa organici, solo dal piano, protezione delle cavità, salto dei ponti riconosciuti, 40° dalla superficie orizzontale, gap Z 0,25 mm, XY 0,5 mm e due strati di interfaccia distanziati 0,25 mm. Nei supporti organici: distanza punte 2 mm, densità punte 12%, diametro punta 0,8 mm, diametro ramo 2 mm, angolo preferito 30° (massimo 40°). Sono valori iniziali più aperti, non una garanzia di stabilità o facilità di distacco. **Proteggi cavità (stima)** esclude le facce verso il basso coperte da altra geometria dello stesso oggetto; funziona con Solo dal piano. È un algoritmo geometrico campionato, non riconosce semanticamente ogni condotto o foro e può escludere supporti utili. Disattivalo se necessario. I progetti/preset già salvati mantengono le impostazioni precedenti; seleziona un preset aggiornato o modifica le singole opzioni.
8. **Escludi** permette di dipingere in viola le facce dove il motore non deve generare supporti (tasto sinistro, tasto destro per orbitare anche sotto il modello, rotella per zoom, Gomma per riabilitare, Azzera zone per cancellare quelle dell'oggetto). Il pennello opera sui triangoli visibili, non su voxel, e le esclusioni sono salvate nel progetto e supportano annulla/ripristina. Non modifica l'STL; per il motore viene creato un 3MF temporaneo con i blocchi di supporto nativi.
9. Premere **Esegui slicing** oppure **Verifica supporti** per usare il risultato reale già pronto o calcolarlo se manca; nessuna stampa viene avviata. **Confronta orientamenti** (un solo oggetto, supporti attivati) confronta con il motore la posa attuale e fino a due alternative individuate tramite geometria, ingombro e appoggio. Riporta lunghezza/peso dei supporti (interfacce incluse), superficie di appoggio geometrica e tempo totale. La prima voce minimizza il filamento dei supporti tra le pose provate; scegli tu se applicarla e verifica resistenza, cavità e adesione. Puoi annullare o ripristinare la rotazione. In **Supporti reali**, togli **Mostra modello** e scorri lo slider per verificare anche le aree interne. Il risultato è lo stesso G-code esportabile/stampabile, non una seconda simulazione. Il motore genera G-code Marlin testuale in una directory temporanea isolata, senza aprire PrusaSlicer né modificare i file originali. Se gli oggetti o i margini non entrano nel piano o si sovrappongono, la generazione viene bloccata. Si controllano anche coordinate XYZ e temperatura del G-code generato.
10. La modalità **Percorsi** mostra i percorsi effettivi del G-code, con superfici opache, slider Z, visibilità selettiva e colori per pareti, riempimento, superfici solide, supporti, adesione e viaggi facoltativi. Risultati: numero strati, tempo stimato, lunghezza e massa filamento, costo del materiale (se impostato il prezzo al kg). È una stima del motore, non una verifica del risultato fisico.
11. **Esporta G-code** salva un file; **Stampa USB** usa lo stesso risultato dopo connessione e conferma delle verifiche fisiche. Modificare impostazioni, geometrie o posizione invalida il G-code precedente e richiede un nuovo slicing (automatico in Vista → Supporti effettivi).

Il profilo è fissato a Tronxy X1 con ugello 0,4 mm, filamento 1,75 mm, volume 150 × 150 × 150 mm e piano non riscaldato. Max target 210 °C. La ventola del dissipatore non è quella del pezzo e deve funzionare sempre. Gli strumenti di trasformazione operano sulla geometria completa, e il renderer disegna tutti i triangoli importati nella vista corrente. Il posizionamento automatico e la collisione usano rettangoli conservativi, non un algoritmo di nesting sofisticato.

Le esclusioni impediscono di generare supporti sulle facce dipinte, non costituiscono un volume di interdizione: eventuali rami possono attraversare passaggi aperti per raggiungere altre superfici. Controlla sempre i percorsi effettivi. In particolare senza ventola del pezzo, ponti lunghi possono deformarsi: disattiva Salta ponti riconosciuti e/o Proteggi cavità se la geometria richiede supporto, oppure modifica l’orientamento. La ventola del dissipatore deve restare funzionante.

La prima prova reale consigliata è un modello piccolo. I valori iniziali sono conservativi, non sostituiscono le calibrazioni della singola macchina.

### Controllo e stampa

1. Collegare la stampante ferma e fredda, premere **Connetti**. Il profilo usa 250000 baud e richiede risposta M115 Marlin con identificazione Tronxy X1 Custom e una risposta M105.
2. Verificare fisicamente finecorsa e direzioni, termistore, ventola del dissipatore e limite reale dell'hotend. M105 a temperatura ambiente non certifica l'accuratezza a caldo; M119 mostra lo stato dei contatti. Solo dopo questi controlli spuntare la conferma.
3. La scheda **Movimenti** mostra coordinate XYZ da M114, passi 0,1–20 mm, velocità XY, Home XYZ e sblocco motori. I jog si abilitano dopo Home confermato con M114, con limiti 0–150 mm; dopo 55 s di inattività si richiede un nuovo Home per non usare coordinate con motori potenzialmente disabilitati. **Finecorsa** mostra gli stati M119. In **Filamento** si estrude/ritrae a temperatura impostata e rilevata ≥170 °C e si regola la ventola del pezzo. **Regolazioni** offre velocità 50–100% e flusso 80–110%, anche durante la stampa. I limiti termici restano invariati. Nessun movimento è automatico alla connessione.
4. Caricare il risultato della preparazione oppure un G-code Marlin affidabile con **Apri G-code**. Il file originale resta invariato; il job aggiunge M400 e M104 S0 in coda.
5. Premere **Stampa USB** e confermare. Si può sospendere il flusso e riprenderlo; la pausa non ferma istantaneamente i movimenti già accodati e mantiene il riscaldamento. Non muovere la stampante durante la pausa. Non sospendere il PC.
6. **Annulla → Annulla e parcheggia** interrompe l'invio, spegne il riscaldamento e la ventola del pezzo, attende il planner e verifica target 0 °C/posizione. Solleva Z di circa 5 mm (limitato a 150 mm, tenendo conto della quota massima raggiunta) e, soltanto dopo conferma del sollevamento, esegue **Home XY**, lasciando Z alzato. Non esegue Home Z. Il parcheggio viene saltato se i riferimenti non sono affidabili, se mancano almeno 3 mm di margine sopra la quota più alta, se la macchina è inattiva da troppo tempo o se il sollevamento non è confermato. La verifica della posizione è quella dichiarata dal firmware, non una misura fisica indipendente: **assicurati che il percorso XY sia libero da ostacoli, clip, parti sollevate o distaccate**. È disponibile **Annulla senza movimento**. Un'attesa temperatura o i movimenti accodati possono ritardare la procedura; in emergenza usa M112. Non riprende il lavoro annullato. Rimuovi il pezzo prima del successivo Home XYZ o della nuova stampa.
7. In emergenza usare **ARRESTO M112**, che tenta di interrompere il firmware via seriale anche senza attendere l'ack e disconnette l'app. Il riavvio della stampante sarà richiesto. **Tenere sempre accessibile l'interruttore fisico**; se il comando non arriva, spegnere la macchina. Non lasciare la stampante incustodita.

### Protezioni e limiti del profilo

- Il profilo limita il target a 210 °C, non una certificazione del limite fisico dell'hotend. Non utilizzare valori superiori alla temperatura ammessa dai componenti effettivi. Le protezioni termiche del firmware restano attive.
- La prevalidazione rifiuta alcuni comandi incompatibili/pericolosi, temperature del bed non nulle, comandi EEPROM/firmware, parametri velocità/accelerazione superiori a quelli R1 e righe troppo lunghe. **Non è un validatore completo del G-code**, non controlla ogni parametro né garantisce assenza di collisioni. Usare solo file affidabili e generati per la propria stampante.
- Se il file viene rifiutato per M201/M203/M204, disattivare l'emissione dei limiti macchina da parte dello slicer o impostarli a X/Y max 80 mm/s, Z 2, E 25; accelerazioni X/Y 400, Z 40, E 1000; stampa 250, retrazione 1000, viaggio 400 mm/s².
- La console accetta comandi diagnostici M105, M115, M114, M119, M503, M27, M20 e M21, non arbitrari comandi di riscaldamento/movimento. L'interfaccia offre controlli dedicati.
- La percentuale indica le righe inviate. Il tempo attivo e il residuo indicativo (estrapolato dal ritmo di invio, non dal tempo fisico dei movimenti) sono separati dalla stima del motore. La pausa non conta nel tempo attivo.
- Il piano singolo supporta fino a 24 oggetti e 2 milioni di triangoli totali. Non supporta STL oltre 100 MB, OBJ con facce oltre quattro vertici, 3MF con componenti esterni né XML geometrico oltre 30 MB. La preview degli strati proietta i segmenti realmente generati in 3D ortografico (non rendering volumetrico), limitata a 1,5 milioni di segmenti ; i segmenti acquisiti sono disegnati con occlusione e senza ulteriore campionamento. Non include ancora STEP/AMF/SVG, piani multipli, taglio/riparazione manuale mesh, pittura di supporti forzati, layer variabili, modificatori per oggetto, streaming 3D animato, invio su SD. La stampa via USB richiede il PC acceso; nessuna ripresa dopo blackout.
- Il rilevamento guasti e M112 software **non sostituiscono** le protezioni fisiche e l'interruttore di alimentazione.

## Test

    python3 -m unittest discover -s tests -v

Per verificare con le dipendenze isolate:

    .venv/bin/python -m unittest discover -s tests -v

I test utilizzano una porta PTY Linux e il vero motore printcore, con firmware simulato; nessun comando viene inviato alla stampante. Coprono handshake, G-code, controllo dei limiti, checksum e resend, pausa/ripresa, terminazione M400/M104 S0, M112 e controllo preventivo. Il risultato effettivo è in TEST-REPORT.md. Con un display Qt (oppure QT_QPA_PLATFORM=offscreen) e un motore CLI disponibile vengono eseguiti anche i test grafici Qt. I test reali di slicing sono saltati se il motore non è disponibile.

**La connessione e i movimenti manuali della versione precedente sono stati confermati dall’utente sulla X1 reale.** Le modifiche 0.6.0 sono verificate con firmware simulato; ripetere connessione a freddo, M119, Home e piccoli movimenti prima di ogni prova reale di stampa, dopo aver effettuato i controlli fisici.

I motori esterni Printrun (GPLv3) e PrusaSlicer (AGPLv3) sono dipendenze installate separatamente, non copiati nel repository. Il repository Blasfemia è pubblico; nessuna licenza pubblica aggiunta in questa fase.
