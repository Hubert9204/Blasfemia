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

# Test Blasfemia 0.3.0 — STL, slicing e stampa

30 dicembre 2026 — Python 3.12, Printrun 2.2.0, pyserial 3.5 e **PrusaSlicer CLI 2.8.1 reale**, AppImage ufficiale estratta nell'ambiente QA (non inclusa nel repository).

- **25 test automatici superati** (16 regressioni desktop/USB + 9 slicing) in circa 12 secondi.
- Importazione STL binario/ASCII, rifiuto file non validi, coordinate non finite, limiti di dimensioni, temperatura e velocità; verifica delle coordinate del G-code generato.
- Slicing reale di cubo da 20 mm: 100 strati a 0,20 mm (primo 0,24), 20.166 comandi, stima 24m 43s, 1,23 m di filamento. G-code esportato identico al file del motore; STL originale immutato.
- Secondo slicing reale (scala 50%, layer 0,15, infill 25%, temperatura primo strato 205 °C, strati successivi 195 °C, ventola 60%, supporti attivati): 66 strati, 5.641 comandi, verifica dei relativi M109/M104/M106.
- Slicing reale di cubo 2 mm, trasmissione del G-code risultante attraverso il vero Printcore a Marlin simulato su PTY, resend/checksum elaborati, fine stampa con target a zero. Il simulatore non riscalda e non muove hardware.
- Prova GUI con Xvfb (finestra Tk reale): invocazione pulsanti Importa STL, Esegui slicing, Esporta G-code e Stampa via USB; file esportato verificato byte per byte; caricamento automatico nel controllo stampa; cambiamento impostazioni invalida il risultato precedente. Controllo visivo e geometrico dei pulsanti a 1180×820 e 950×700.
- Non ancora collaudati: motore RPM Fedora/Nobara 2.9.6, GUI KDE sulla macchina dell'utente, stampa fisica e calibrazioni X1. Anteprima schematica, STL singolo, supporti automatici; niente posizionamento libero o preview 3D per strato in questa versione.

# Test Blasfemia 0.4.0 — riduzione gap slicing e desktop

30 dicembre 2026 — Debian Linux, Python 3.12.16, NumPy 2.3.5, Printrun 2.2.0, pyserial 3.5, PrusaSlicer CLI ufficiale 2.8.1 (AppImage estratta) e Xvfb 21.1.16.

**39 test superati, 0 falliti, 0 saltati, in 17,819 s** (suite finale con display virtuale e motore reale).

- Regressioni 0.1–0.3: caricamento/validazione G-code, handshake, checksum/resend, pausa/ripresa, M112, gate di sicurezza, launcher e slicing reale.
- Geometria: STL ASCII/binario, OBJ, 3MF con unità e componenti, esclusione dei dati di configurazione 3MF, rifiuto entità XML, trasformazioni sulla mesh completa, appoggio di 12 facce di un cubo ruotato, adattamento, disposizione e rifiuto delle sovrapposizioni.
- Progetto portabile: round trip di geometrie/trasformazioni/impostazioni, rifiuto di profili fuori limite; preset personali convalidati.
- Slicing reale di due cubi in XY distinti: 40 strati, presenza di percorsi a X < 40 e X > 100, ruolo riempimento/parete, stima massa e costo.
- Slicing reale di una geometria a sbalzo con supporti grid/snug/organic e opzioni avanzate attive: 34/33/39 strati con percorsi di supporto rispettivamente. Il motore genera G-code Marlin valido rispetto al profilo controllato. I risultati geometrici non sono una prova fisica di aderenza o qualità.
- GUI Tk reale su Xvfb: importazione multipla, rotazione, trascinamento dall'alto, duplica/elimina, disposizione, preset Dettaglio, salvataggio e riapertura progetto, slicing reale con 124 strati, selezione strato 20, esportazione G-code, invalidazione dopo modifiche, accessibilità dei pulsanti a 1180×820 e 1020×760 (compreso Annulla stampa).
- Monitor USB: nuovo test PTY di annullamento dopo avvio e target 200 °C, effettivi M400/M104 S0, verifica del target zero, nessun M112, nuovo lavoro avviabile senza reset nel simulatore.
- Sintassi Python/shell e diff check.

**Non verificati**: stampa fisica, adesione sul piano della X1, calibratura dei preset, interfaccia grafica sul PC Nobara e specifiche versioni RPM locali di Printrun/PrusaSlicer. I test su display virtuale non simulano gli effetti della GPU/Wayland del PC dell'utente; il firmware PTY non emula la fisica. Resta obbligatoria la verifica controllata su stampante reale. L'anteprima è schematica e limitata, non garantisce assenza di collisioni.

# Test Blasfemia 0.5.0 — Desktop Qt 6

30 dicembre 2026 — Linux, Python 3.12.16, PySide6 6.9.3 (Qt 6), NumPy, Printrun 2.2.0, pyserial 3.5 e PrusaSlicer CLI 2.8.1 reale. Qt eseguito con il backend offscreen.

**41 test superati, 0 falliti, 0 saltati, in 26,502 s.**

- Qt: selezione multipla, rotazione, trascinamento reale con eventi mouse, disposizione, duplica/elimina, cambio preset, salvataggio/riapertura progetto, slicing reale con 333 strati, selezione strato 20, esportazione e invalidazione di un risultato obsoleto. I selettori file sono stati sostituiti dai dialoghi Qt; nel test automatico i percorsi sono forniti tramite mock dei dialoghi. Il dialogo nativo KDE non è stato testato.
- Verifica di tutte le 54 impostazioni, filtri base/avanzato/ricerca, dimensioni dei controlli e diagnostica; screenshot delle viste a 1440×840 e 1100×700, corretti i campi compressi con pannello a scorrimento.
- Monitor Qt collegato al firmware simulato su PTY usando il vero printcore: handshake M115/M105, temperatura mostrata, controlli manuali disabilitati senza verifica fisica, richiesta M119 e disconnessione.
- Tutte le regressioni di slicing, geometria, progetti, profili, USB, M112, integrità e validazione del lavoro sono superate. Nessun comando inviato alla stampante fisica.
- Il renderer ortografico CPU usa triangoli reali con illuminazione e visualizza segmenti reali del G-code per layer, senza OpenGL. Campionamento dei modelli e percorsi complessi; l'anteprima non è una simulazione fisica e non garantisce assenza di collisioni.

Non verificati: installazione RPM di Qt 6 su Nobara, integrazione dialogo nativo KDE e comportamento su Wayland/NVIDIA reale, stampante fisica e qualità della stampa.

# Test Heretic 3D 0.6.0 — Renderer, supporti, controlli macchina

31 dicembre 2026 — Qt 6 offscreen, vero motore PrusaSlicer CLI 2.8.1 e Printcore 2.2.0 su seriale PTY.

**47 test superati, 0 falliti, 0 saltati, in 30,863 s.**

- Renderer C compilato localmente: verificati occlusione per profondità indipendente dall'ordine dei triangoli, picking del triangolo visibile, continuità tra triangoli, percorsi opachi e occlusione tra strati.
- Supporti stimati prima dello slicing di una mensola: colonne sotto gli sbalzi, niente colonne dentro il solido, modalità solo dal piano. Anteprima geometrica separata dal motore di slicing; non promette forma identica ai supporti generati.
- Eventi mouse reali Qt: trascinamento sull'oggetto in 3D, annulla/ripristina, centratura, rotazione rapida, analisi supporti asincrona. Slicing effettivo, slider strati, visibilità categorie e verifica alpha del framebuffer, esportazione.
- GUI con firmware simulato: M119 interpretato, Home confermato da M114, spostamento X e lettura delle coordinate, rifiuto del movimento fuori piano, blocco estrusore a freddo, estrusione simulata a caldo con M83/G1 E/M82, comandi M106/M107, override M220/M221, M84 e invalidazione della posizione referenziata.
- Apertura dei progetti precedenti, regressioni dei preset, migrazione launcher e icona, connessione/permessi, annullamento, arresto M112, stampa del G-code effettivo via seriale PTY.
- Screenshot a 1440×840 e 1100×700; controlli nella colonna macchina scrollabili quando la finestra o la console riducono lo spazio. Verificata accessibilità del tasto sblocco motori anche con console aperta.
- Sintassi shell e git diff check.

La connessione e i movimenti della versione precedente sono stati confermati dall'utente sulla Tronxy reale. Non sono stati verificati direttamente su hardware i nuovi comandi, il comportamento termico o la stampa fisica, né l'installazione aggiornata sul PC Nobara. Nessun movimento o riscaldamento è stato comandato dalla suite QA.

# Test Heretic 3D 0.6.1 — Rifinitura layout

31 dicembre 2026 — **48 test superati, 0 falliti, 0 saltati, 33,174 s.**
Nuovo test Qt: tutte e quattro le schede del controllo macchina a 1440×840 e 1100×700, con console aperta/chiusa. Verificati margini interni, altezza dei pulsanti, accessibilità tramite scorrimento, riduzione console e assenza di necessità di scroll verticale a 1440×840 con console chiusa. Nessuna modifica ai preset, al G-code, al protocollo seriale o al firmware.

# Test Heretic 3D 0.7.0 — Supporti e cavità

31 dicembre 2026 — Qt 6 offscreen, PrusaSlicer CLI 2.8.1 reale, Printcore 2.2.0 su seriale PTY.

**54 test superati, 0 falliti, 0 saltati, 37,163 s.**

- Condotto cavo rettangolare aperto alle estremità (24 × 24 × 16 mm): confrontando i segmenti classificati Supporti nel canale interno nel G-code reale, il profilo precedente produce 580 segmenti; il profilo organico senza protezione cavità e senza salto ponti ne produce 5037; attivando la protezione cavità ne produce 0 sia con salto ponti sia senza. Non è una misura del volume o una verifica della qualità del ponte fisicamente stampato.
- Due mensole distinte con supporti griglia: 789/792 segmenti prima e 0/783 dopo le esclusioni sulla prima, mantenendo i supporti dell'altra e il numero di strati. I blocchi per faccia sono effettivamente interpretati dal motore, non soltanto mostrati nella preview.
- Protezione geometrica: identifica le facce interne rivolte verso il basso nel condotto sintetico e non blocca nessuna faccia della mensola aperta; stima colonnare rispetta i blocker espliciti.
- Round-trip di blocker, rotazione, specchio e appoggio faccia; geometria sorgente immutata, rifiuto indici fuori intervallo.
- Qt: selezione delle facce visibili dal basso, pittura con eventi mouse reali, gomma, annulla/ripristina, visualizzazione dei soli segmenti supporto effettivi con/nascondendo il modello, riuso del G-code e invalidazione a ogni modifica. Screenshot controllato; regressioni layout, seriale, esportazione e slicing.
- Il nuovo algoritmo campiona l'occlusione geometrica: non verifica l'accessibilità dei supporti, non identifica tutte le cavità, non prova la stampabilità degli sbalzi. Il modello concreto dell'utente non era disponibile come STL; non testati quel pezzo, la qualità di stampa, la rimozione fisica, la versione locale del motore sulla X1 o il comportamento senza ventola del pezzo. Protezioni termiche/USB e firmware invariati.

# Test Heretic 3D 0.8.0 — Anteprima reale e orientamenti

31 dicembre 2026 — Qt 6 offscreen, PrusaSlicer CLI 2.8.1 reale, Printcore 2.2.0 su seriale PTY.

**59 test distinti superati, 0 falliti, 0 saltati**: suite da 57 in 59,760 s, più due test mirati in 5,206 s.
- Il rendering in preparazione usa i segmenti di Support material / Support material interface realmente estrusi, con quota Z effettiva, occlusione e aggiornamento automatico al cambio di rotazione. Nessuna colonna stimata visibile. Misura filamento di supporto completa anche oltre il limite di segmenti visualizzabili.
- Qt: modifica la geometria, invalida la preview, ricalcola il G-code, non carica automaticamente un nuovo job nel monitor. Annullamento durante un worker volutamente ritardato: risultato scartato, directory temporanea rimossa, nessun job o geometria di supporto obsoleta. Pittura, gomma e vista isolata dei supporti reali verificate, così come i controlli a 1100×700.
- Confronto orientamenti reale sulla mensola di prova al 50%: 124,52 mm di filamento di supporto nella posa iniziale; 0 mm in ciascuna delle due alternative. Scelta utente, riuso del G-code, annullamento senza cambio di posa e pulizia dei risultati non selezionati.
- Parametri organici: stessa mensola e stesso profilo con ponti non esclusi; distanza punte 1 mm/densità 15%/angolo preferito 25° → 156,906 mm filamento supporti; distanza 2 mm/densità 12%/angolo 30° → 124,522 mm (-20,64%). Misura relativa al modello di prova, non generalizzabile.
- Regressione condotto cavo: 580 segmenti interni con supporti griglia precedenti, 5000 con organici senza protezione, 0 con organici e protezione (con o senza esclusione ponti) per la geometria e le impostazioni del test. Regressione blocker manuale: prima 789/792 segmenti nelle due metà, dopo 0/783.
- Tutte le regressioni precedenti di USB, sicurezza, slicing, G-code, preview e layout superate. Nessun aggiornamento firmware, nessun comando alla stampante fisica.

Non testati: il vero condotto dell'utente (solo immagini, nessun STL), qualità fisica dei supporti/adesione e resistenza, versione RPM del motore sulla macchina Nobara, risposta di modelli molto complessi. L'orientamento è una ricerca limitata, non garantisce il minimo globale; la protezione geometrica delle cavità non garantisce rimozione fisica di tutti i supporti. L'anteprima automatica esegue uno slicing locale completo e può richiedere tempo.

# Test Heretic 3D 0.8.1 — Annullamento con parcheggio

31 dicembre 2026 — Qt 6 offscreen, Printcore 2.2.0 su seriale PTY e PrusaSlicer CLI 2.8.1 reale.

**68 test distinti superati, 0 falliti, 0 saltati**: suite da 67 in 61,175 s, ultimo test GUI aggiuntivo in 1,789 s.
- Test PTY con Printcore reale: annullamento in stampa e in pausa; target 0 °C, M107, barriera M400, echo univoco M118 e M114 prima di ogni fase; Z 5 → 10 mm; Home XY soltanto dopo conferma Z, mantenendo Z sollevato (simulati i minimi R1 X=-4,25/Y=-14,25). Nessun Home Z dopo annullamento.
- Rifiuto del parcheggio con assi non referenziati, quote incompatibili, offset non riconosciuti, inattività, fine corsa Z vicino, o precedente quota troppo alta. Verificata la gestione di resend e movimenti relativi nel tracker. Una risposta di posizione obsoleta prima della barriera non autorizza Home XY.
- Arresto M112 durante la procedura con risposta M114 mancante: nessun comando XY successivo. Annullamento senza movimento: target 0, nessun Home XY.
- GUI: le tre scelte del dialogo, sequenza di cancellazione su seriale PTY, stato «Annullata · parcheggiata», quota Z visualizzata e richiesta di liberare il piano prima del nuovo homing.
- Regressioni precedenti slicing, geometria, orientamenti, supporti, G-code, USB e sicurezza superate.

Il firmware R1 non è modificato. M118, M114, G28 con X/Y e parametro R0 sono stati verificati nel sorgente Marlin 2.0.5 del progetto firmware. Non collaudati il parcheggio su macchina fisica, gli ingombri reali di clip/convogliatore o i passi eventualmente persi dai motori. M114 riporta la posizione logica del firmware, non garantisce il movimento fisico. Prima prova su piano libero, macchina sorvegliata; usare l'annullamento senza movimento in caso di ostacoli, e M112/interruttore fisico in emergenza.
