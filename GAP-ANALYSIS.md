# Confronto funzionale — Blasfemia 0.4

Analisi del 30 dicembre 2026. Obiettivo: un'applicazione desktop unica per la Tronxy X1, senza server e senza esporre GUI di slicer terzi. Il confronto non è un conteggio arbitrario di tutte le impostazioni di altri software; priorità alle funzioni realmente utilizzabili con questa macchina.

## Fonti di riferimento

- [PrusaSlicer 3.0: primo utilizzo](https://help.prusa3d.com/article/first-print-with-prusaslicer-3-0-0_1079761) — importazione, orientamento, disposizione, profili e anteprima.
- [PrusaSlicer: supporti](https://help.prusa3d.com/article/support-material_1698?product=prusaslicer) — generazione automatica e scelta delle strategie.
- [UltiMaker Cura: primo utilizzo](https://support.ultimaker.com/s/article/1872100983001) — impostazioni avanzate, slicing, slider strati ed esportazione.
- [UltiMaker Cura: impostazioni per modello](https://support.ultimaker.com/s/article/1667411288884) — override individuali, da implementare separatamente.
- [OrcaSlicer: altezza variabile degli strati](https://github.com/OrcaSlicer/OrcaSlicer/wiki/prepare_variable_layer_height) — regolazione adattiva e manuale.

## Matrice dei divari

| Area | Blasfemia 0.3 | Blasfemia 0.4 | Divari residui |
|---|---|---|---|
| Import | STL singolo | STL/OBJ/3MF core, più oggetti | STEP, AMF, SVG; 3MF con estensioni, texture o configurazione completa |
| Gestione piano | Modello centrato | Fino a 24 oggetti, selezione, duplica, elimina, disposizione automatica | Piani multipli, nesting a sagoma, stampa sequenziale collision-aware |
| Trasformazioni | Scala uniforme | Traslazione X/Y numerica e trascinamento dall'alto; rotazione XYZ, specchio X/Y, adatta, faccia sul piano | Scala non uniforme, manipolatori 3D, snap, supporto scene complesse |
| Visualizzazione | Vista isometrica fissa | Camera orbitale, vista dall'alto, zoom, selezione di facce | Rendering GPU completo, trasparenze, clipping, diagnosi mesh |
| Profili | Valori singoli | 4 preset PLA e preset personali persistenti | Libreria stampanti, filamenti, profili per ugelli e materiali aggiuntivi |
| Progetti | Nessuno | Archivio nativo autonomo con geometrie e impostazioni | Standard 3MF esportabile, salvataggio automatico/versioni |
| Qualità | Layer, pareti, top/bottom | Larghezza linea, Arachne/classic, 9 pattern di infill, cuciture, ironing, pattern superfici, pareti extra, compensazioni | Layer adattivi, modificatori, painting cucitura, split/taglio/mesh repair visuale |
| Velocità | Globali e travel | Primo strato, parete esterna, infill, ponti, limite portata, durata minima strato; Z-hop, wipe, retrazione avanzata, evita attraversamento pareti | Accelerazioni per feature, analisi vibrazioni, configurazione firmware |
| Materiale | Temperatura/ventola | Flusso, bridge flow, densità, costo/kg, ventola pezzo | Procedure calibrazione assistita, torre temperatura, pressure advance (dipendente da firmware) |
| Supporti/adesione | Supporti sì/no, brim | Grid, snug, organic; angolo, Z-gap, supporti solo dal piano, spaziatura, interfaccia, skirt, tipi brim | Supporti dipinti, blockers/modificatori, raft e tecniche specifiche da convalidare per piano freddo |
| Preview | Aggregato XY | Percorsi effettivi per strato e categoria, toggle viaggi, zoom, altezza Z | Preview 3D volumetrica, simulazione progressiva, modalità velocità/portata/temperatura |
| Stime | Tempo e metri | Tempo, metri, grammi, costo materiale | Profilazione tempo fisico, consumo energetico, storia costi |
| Stampa | USB, pausa/ripresa, M112 | Conservate, annulla normale con verifica del target 0 °C; tempo attivo e stima residuo | Override live, spool management, upload SD, coda lavori, storico |
| Installazione | Linux desktop | Conservata: icona, menu, USB senza terminale; aggiunta NumPy | Pacchetto RPM/AppImage autosufficiente |
| Hardware avanzato | Non supportato | Non aggiunto deliberatamente | Multi-estrusore, AMS/MMU, piano caldo, camera, mesh bed leveling, rete/camera: non richiesti dalla X1 originale |

**Non è parità completa.** Blasfemia usa il motore di slicing PrusaSlicer CLI, ma espone solo valori convalidati per il profilo fissato alla X1. Le 54 opzioni sono effettivamente collegate alla configurazione del motore; non sono elementi decorativi. Alcune dipendono da altre opzioni (supporti, brim, ecc.). Le velocità di feature sono limitate dal massimo di stampa; infill 100% usa rettilineo. Il limite termico rimane 210 °C e la macchina va comunque verificata fisicamente.

### Prossimi incrementi ragionevoli

1. Anteprima 3D reale dei percorsi, modificatori per oggetto, layer variabili.
2. Taglio e separazione della mesh, riparazione e verifica visiva di sbalzi.
3. Calibrazioni guidate PLA e profili personalizzati di macchina/ugello con limiti espliciti.
4. Coda lavori, storico, controllo live e trasferimento G-code su SD con protocollo verificato sull'AVR.

L'integrazione SD e le modifiche al firmware non fanno parte di questo aggiornamento.


## Aggiornamento Heretic 3D 0.6.0 (31 dicembre 2026)

- Manipolazione sul piano direttamente nella vista 3D: frecce X/Y, spostamento, rotazione e scala, tastiera, centro, rotazione rapida, annulla/ripristina.
- Renderer nativo CPU con z-buffer, modelli opachi e occlusione dei percorsi effettivi. Visibilità indipendente delle categorie G-code. Non è un renderer fisico né una simulazione di collisione.
- Analisi geometrica di sbalzi e stima di supporti prima dello slicing; supporti effettivi dopo slicing. Mancano ancora pittura, blockers, modificatori e anteprima esatta delle ramificazioni organiche.
- Controlli macchina: coordinate e finecorsa dal firmware, jog vincolati dopo Home, estrusione a caldo, ventola del pezzo, override velocità/flusso e sblocco motori.
- Identità Heretic 3D, launcher migrato, compatibilità dei progetti e profili precedenti.

Restano aperti: layer variabili, modifica/riparazione/taglio mesh, modificatori per oggetto, scala non uniforme, nesting a sagoma, piani multipli, profili macchina/materiali generalizzati, calibrazioni guidate, supporti dipinti, preview per velocità o portata, storico/coda e trasferimento su SD. Non viene dichiarata parità con slicer maturi.

## 0.7.0 — Supporti più selettivi e verificabili

- Preset organici con solo dal piano, salto ponti riconosciuti, soglia 40°, distanze Z/XY e interfaccia più aperta. Nuovi controlli per distanza XY e ponti effettivamente inoltrati al motore.
- Protezione facoltativa delle superfici rivolte verso il basso geometricamente coperte da altra parte dello stesso oggetto: esclusioni native del motore nel 3MF temporaneo, non solo nel rendering; non garantisce riconoscimento di ogni cavità.
- Pittura manuale di blocker per faccia visibile, gomma, annulla/ripristina, salvataggio per oggetto. Vista dal basso, vista isolata di supporti e verifica di tutti gli strati sul G-code effettivo.
- Restano da implementare pittura di supporti forzati, volumi blocker, analisi di estraibilità topologica, controllo lunghezza dei ponti in base al materiale e calibrazione fisica. Le 57 impostazioni comprendono 56 valori/toggle del profilo e il nuovo controllo geometrico in Heretic 3D.

## 0.8.0 — Anteprima e orientamento basati sul G-code effettivo

- Eliminata la rappresentazione a colonne dalla vista: il calcolo automatico leggero per l'interfaccia, ma completo per il motore, genera i veri supporti dopo variazioni del modello o del profilo. Arresto volontario e risultati obsoleti scartati; nessun avvio della stampa.
- Cinque nuovi parametri degli organici passati a PrusaSlicer, per regolare distanza e densità punte, diametro punte/rami, inclinazione preferita. Supporti e interfaccia misurati dal G-code anche se la visualizzazione è limitata.
- Confronto orientamenti per oggetto singolo: shortlist geometrica, fino a tre slicing effettivi, scelta esplicita dell'utente dopo confronto tra filamento dei supporti, appoggio e tempo. Nessuna garanzia di ottimo globale, estraibilità dei rami o resistenza.
- Restano da sviluppare blocchi volumetrici, analisi di estraibilità, supporti forzati dipinti, orientamento multi-oggetto, calibrazione materiale/ponte e collaudo fisico.
