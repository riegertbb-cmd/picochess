# Manuale utente del client web di PicoChess

Prima bozza, italiano

Tradotto con Claude (IA di Anthropic), GPL-3.0-or-later; non ancora riletto da una persona madrelingua.

Questo manuale descrive il client web moderno di PicoChess e le sue voci di
menu. È la traduzione del manuale inglese, che è destinato a fare da testo di
partenza per le traduzioni successive.

## 1. Che cosa fa PicoChess

PicoChess ti permette di giocare a scacchi contro un motore scacchistico,
analizzare posizioni, rivedere partite, usare una scacchiera elettronica fisica
e controllare la partita da un browser web.

Una caratteristica distintiva di PicoChess è l'ampia scelta di motori. Il menu
Moderni contiene i motori attuali, mentre il menu Retro comprende i motori dei
classici computer scacchistici, incluse le emulazioni basate su MAME. Così puoi
giocare e analizzare con motori dalle personalità molto diverse e con stili di
gioco storici.

Puoi anche ampliare l'elenco dei motori con i tuoi motori moderni o retro,
aggiungendo l'eseguibile di un motore e la relativa configurazione. Per i
dettagli sull'installazione, consulta la sezione del README
**How to add more engines?**.

Il client web è utile su un touch screen per Raspberry Pi, un tablet, un
telefono o un computer collegato alla stessa rete. Alcune funzioni sono pensate
soprattutto per le scacchiere elettroniche fisiche, altre soprattutto per l'uso
solo via web. Le descrizioni dei menu qui sotto indicano queste differenze dove
sono rilevanti.

## 2. Le parti principali del client web

### Scacchiera

La scacchiera mostra la posizione attuale della partita. In modalità solo web
puoi muovere i pezzi sulla scacchiera web. Quando è collegata una scacchiera
elettronica fisica, di norma è questa la fonte delle mosse reali e la
scacchiera web rispecchia la partita.

### Area dell'orologio

L'area dell'orologio mostra il tempo, i messaggi del motore, i messaggi di
analisi e brevi messaggi di stato. Durante una partita mostra di norma il tempo
rimanente di entrambi i giocatori. In alcune modalità di analisi può invece
mostrare la mossa migliore del motore, la valutazione o la profondità.

### Comandi rapidi

I comandi rapidi vicino all'orologio danno accesso veloce ad azioni frequenti
come pausa o ripresa, suggerimento, valutazione e cambio di lato. Il comando
pausa/avvio dipende dal contesto:

- mentre scorre il tuo tempo, mette in pausa l'orologio;
- quando è in pausa, riprende il gioco;
- mentre il motore sta pensando, gli chiede di muovere subito;
- quando una mossa del motore è in attesa di essere eseguita sulla scacchiera,
  può richiedere una mossa alternativa;
- durante la riproduzione di un PGN, la mette in pausa o la riprende.

### Elenco delle mosse PGN

L'elenco delle mosse PGN mostra la cronologia delle mosse. Se fai clic su una
mossa dell'elenco, quella posizione viene selezionata sulla scacchiera web. È
utile per rivedere la partita, per l'analisi e per la funzione
Posizione > Imposta posizione.

### Area di analisi

L'area di analisi può mostrare l'analisi del backend di PicoChess e, se
attivata, l'analisi di Stockfish nel browser. L'analisi del backend proviene da
PicoChess o da PicoTutor. L'analisi nel browser viene eseguita nel browser web
e può usare CPU aggiuntiva sul dispositivo che mostra la pagina web.

### Schede del libro di aperture e delle partite

La vecchia area a schede contiene ancora informazioni utili, come le mosse
del libro di aperture, le righe di analisi, le informazioni dell'osservatore e
gli strumenti di ricerca delle partite o per i PGN.

### Menu principale

Apri il menu principale con il pulsante del menu nel client web. Il menu
moderno è organizzato in riquadri:

- Modalità
- Motore
- Tempo
- Libro motore
- Tutor
- Posizione
- Partita
- Sistema
- Schermo

Ogni riquadro apre un gruppo di impostazioni o azioni correlate.

## 3. Iniziare una partita normale

### Con una scacchiera elettronica fisica

1. Collega e accendi la scacchiera elettronica.
2. Disponi i pezzi nella normale posizione iniziale.
3. Scegli il motore, il controllo del tempo e la modalità di gioco, se vuoi
   cambiarli.
4. Comincia eseguendo una mossa sulla scacchiera fisica, oppure usa i comandi
   dell'orologio o del web per far muovere prima PicoChess.

Se la scacchiera viene riportata fisicamente alla normale posizione iniziale,
PicoChess la considera una nuova partita.

### Senza una scacchiera elettronica fisica

1. Se necessario, imposta il tipo di scacchiera elettronica su Nessuna.
2. Usa la scacchiera web per eseguire le mosse.
3. Scegli le impostazioni di modalità, motore e tempo dal menu web.

### Scegliere chi muove per primo

Nella modalità Gioca, se tocca a te, esegui una mossa. Se vuoi che muova prima
il motore, usa Cambia lato oppure il comando pausa/avvio, a seconda dello stato
attuale della partita.

## 4. Consigli di base per giocare

- Aspetta che PicoChess abbia finito di mostrare i messaggi prima di eseguire
  la mossa fisica successiva.
- Se viene mostrata una mossa del motore, eseguila sulla scacchiera
  elettronica, a meno che tu non richieda una mossa alternativa.
- Se la scacchiera web e quella fisica non sono più sincronizzate, usa il menu
  Posizione per risincronizzarle.
- Con una scacchiera elettronica fisica, conta la disposizione reale dei pezzi.
  La scacchiera web è una superficie di visualizzazione e controllo, non la
  fonte della verità fisica.

## 5. Menu Modalità

Il menu Modalità stabilisce che cosa fa PicoChess con la posizione attuale.

### Selezionare le modalità su una scacchiera elettronica fisica

Su una scacchiera elettronica fisica puoi selezionare queste modalità partendo
dalla normale posizione iniziale e mettendo una donna bianca in più sulla
quinta traversa. PicoChess conferma la modalità selezionata; poi riporta la
scacchiera alla normale posizione iniziale.

Metti la donna bianca in più su:

- **a5** per Gioca
- **b5** per Riproduci PGN
- **c5** per Inserisci mosse · Suggerimenti
- **d5** per Inserisci mosse · Valutazione
- **e5** per Partita a due
- **f5** per Analisi
- **g5** per Allenamento
- **h5** per Due giocatori remoti

Mano e Cervello si seleziona dal menu web Modalità e non ha una scorciatoia con
la donna in più.

### Gioca

Gioca è la consueta modalità per giocare contro il motore. Tu giochi con un
colore e il motore con l'altro. L'orologio e la sequenza delle mosse si
comportano come in una partita normale.

Usala quando vuoi una partita standard contro il motore selezionato.

### Allenamento

Allenamento è una modalità di gioco pensata per la pratica guidata. È sempre
una modalità utente contro motore, ma PicoChess può adottare un comportamento
didattico a seconda del motore selezionato e delle impostazioni del tutor.

Usala quando vuoi allenarti invece di limitarti a giocare una partita come quelle
valide per il punteggio.

### Inserisci mosse · Suggerimenti

Inserisci mosse · Suggerimenti ti permette di inserire le mosse per entrambi i
colori mentre PicoChess mostra le mosse suggerite. Il motore non gioca
automaticamente come tuo avversario e le mosse vengono registrate nel
formulario della partita.

Usala quando vuoi aiuto per trovare le mosse mantenendo il controllo di
entrambi i colori.

### Inserisci mosse · Valutazione

Inserisci mosse · Valutazione ti permette di inserire le mosse per entrambi i
colori mentre PicoChess mostra la valutazione del motore e la profondità di
ricerca. Di norma la valutazione è espressa dal punto di vista del Bianco: un
valore positivo favorisce il Bianco e un valore negativo favorisce il Nero. Le
mosse vengono registrate nel formulario della partita.

Usala quando vuoi soprattutto sapere chi sta meglio e di quanto.

### Analisi

Analisi è l'analisi libera con il motore principale selezionato. PicoChess
analizza la posizione attuale senza eseguire mosse per nessuno dei due colori.

Usala per studiare una posizione, controllare una posizione da un PGN o
analizzare entrambi i colori senza iniziare una partita normale.

#### Esplorazione temporanea durante una partita

Ci sono due modi per esaminare una posizione senza inserire le mosse di prova
nella partita in corso.

**Esplora** è l'opzione disponibile solo nel client web. Nell'area di analisi,
porta **Esplora** su **Attivo**, poi esegui mosse di prova legali sulla
scacchiera web. Mentre questa variante temporanea è attiva, lo stato della
scacchiera inizia con `Explore:`. La scacchiera fisica, la partita nel backend
e il PGN salvato restano invariati. Riporta **Esplora** su **Disattivo** per
far tornare la scacchiera web alla posizione della partita in corso.

Usa **Modalità > Analisi** quando vuoi che sia PicoChess stesso ad analizzare
una posizione temporanea, in particolare se usi una scacchiera elettronica
fisica. Entrando in Analisi viene salvato un punto di ripristino della partita
in corso. Puoi muovere i pezzi, inserire mosse, cambiare il lato al tratto o
impostare una posizione da analizzare senza sostituire la partita salvata.

Per tornare indietro, apri il menu Modalità e usa il comando contestuale
**Torna a**. PicoChess ripristina prima la partita salvata. Con una scacchiera
elettronica fisica, rimetti i pezzi nella posizione ripristinata e aspetta la
conferma della posizione prima che il gioco riprenda nella modalità precedente.
Senza una scacchiera elettronica fisica, il ritorno è immediato.

Se invece del comando per tornare indietro scegli un'altra modalità, la
posizione attuale di Analisi viene accettata come nuova posizione della
partita.

### Riproduci PGN

Riproduci PGN serve a scorrere passo passo o a riprodurre una partita PGN
caricata. È distinta dal giocare una nuova partita contro un motore.

Usala quando vuoi rivedere una partita esistente mossa per mossa.

### Mano e Cervello

Mano e Cervello apre una scelta tra le modalità di allenatore Cervello e Mano.

- Cervello: PicoChess offre automaticamente un aiuto sul tipo di mossa o di
  idea da cercare.
- Mano: PicoChess ti permette di sollevare un pezzo per chiedere se quel pezzo
  fa parte di una buona mossa.

Queste modalità sono collegate al comportamento da allenatore di PicoTutor e
sono utili soprattutto per allenarsi.

### Partita a due

Partita a due permette a due persone di giocare sulla scacchiera fisica mentre
PicoChess osserva senza giocare per nessuno dei due. L'orologio si può usare
comunque e il motore può pensare in silenzio in background.

Usala per le partite tra due persone che PicoChess deve osservare.

### Due giocatori remoti

Due giocatori remoti serve per una partita in cui un giocatore usa il client
web e l'altro la scacchiera fisica.

Usala solo quando intendi giocare con un giocatore remoto via web.

## 6. Menu Motore

Il menu Motore seleziona il motore scacchistico e, se disponibile, il suo
livello.

### Moderni

I motori moderni sono motori attuali, pensati per il gioco normale e l'analisi.

### Retro

I motori retro emulano vecchi computer scacchistici o stili di gioco del
passato. Alcuni motori retro hanno impostazioni specifiche per velocità, audio,
schermo e grafica nel menu Sistema.

### Speciali

Speciali contiene i motori contrassegnati come preferiti nella configurazione
dei motori di PicoChess.

### Livelli del motore

Dopo aver selezionato un motore, PicoChess può mostrare un elenco di livelli.
Possono essere livelli Elo, livelli di abilità, personalità o altre opzioni
specifiche del motore.

Cambiare motore o livello influisce sulle mosse e sulle analisi successive del
motore. Non modifica le mosse già giocate.

## 7. Menu Tempo

Il menu Tempo stabilisce quanto tempo usano il motore e i giocatori.

### Blitz: minuti per partita

Ogni colore riceve un numero fisso di minuti per l'intera partita.

Usalo per normali partite a tempo, per esempio di 5 o 15 minuti.

### Fischer: tempo di partita più incremento

Ogni colore riceve un tempo iniziale più un incremento aggiunto dopo ogni
mossa.

Per esempio, 5+3 significa 5 minuti per la partita e 3 secondi aggiunti dopo
ogni mossa.

### Torneo

I controlli del tempo da torneo usano un formato più strutturato, con un numero
di mosse, un tempo principale e incrementi o periodi successivi.

Usalo per partite più lunghe che devono assomigliare ai controlli del tempo dei
tornei.

### Tempo fisso: secondi per mossa

Il motore riceve un numero fisso di secondi per ogni mossa.

Usalo quando vuoi che il motore risponda in tempi prevedibili, invece di avere
un orologio per l'intera partita.

### Profondità

Il motore cerca fino a una profondità fissa, espressa in ply. Un ply è una
semimossa.

Usala per prove o analisi in cui vuoi che il motore si fermi a una profondità
di ricerca nota.

### Nodi

Il motore esamina un numero fisso di nodi. Un nodo è una posizione esaminata
nell'albero di ricerca del motore.

Usalo soprattutto per prove, confronti o configurazioni particolari del motore.

## 8. Menu Libro motore

Il menu Libro motore seleziona il libro di aperture usato dal motore che gioca.

Un libro di aperture consente al motore di giocare all'istante mosse di
apertura note, invece di calcolare fin dalla prima mossa. Se scegli Disattivo o
Nessun libro, il motore calcola dall'inizio.

Questa impostazione riguarda il libro del motore che gioca. È distinta dalle
schede web che si limitano a mostrare all'utente informazioni sulle aperture.

La scheda **Libri** cambia solo le mosse e le statistiche del libro di aperture
mostrate nel client web. Selezionare un libro lì **non** cambia il libro di
aperture usato dal motore. Per cambiare il libro del motore, usa
**Menu > Libro motore**.

## 9. Menu Tutor

Il menu Tutor controlla le funzioni di PicoTutor. PicoTutor può osservare le
partite, valutare le mosse, dare suggerimenti e produrre commenti.

### Osservatore

Osservatore attiva o disattiva la funzione di osservazione di PicoTutor. Quando
è attiva, PicoTutor segue la partita e può segnalare errori o informazioni
utili.

Usalo se vuoi un riscontro mentre giochi o rivedi una partita.

### Allenatore

Allenatore stabilisce quanto attivamente ti aiuta PicoTutor.

- Disattivo: nessun aiuto dell'allenatore.
- Attivo: normali riscontri dell'allenatore.
- Solleva: chiedi aiuto sollevando un pezzo.
- Cervello: suggerimenti automatici in stile Cervello.
- Mano: chiedi se il pezzo sollevato è un buon candidato.

Le impostazioni dell'allenatore possono influire sul gioco, perché cambiano
quando e come compaiono i suggerimenti o i riscontri di allenamento.

### Esplora

Esplora attiva, dove disponibili, le informazioni per l'esplorazione di
aperture o posizioni.

Usalo per avere indicazioni in più su posizioni note o scelte di apertura.

### Commento

Commento stabilisce se PicoTutor salva commenti per il PGN.

- Disattivo: nessun commento del tutor.
- Motore: commenti sulle valutazioni rilevanti per il motore.
- Tutti: include commenti più ampi del tutor.

Questi commenti possono poi comparire nei file PGN salvati.

### Probabilità

Probabilità stabilisce la frequenza con cui vengono forniti alcuni commenti o
riscontri del tutor. Un valore più alto significa che è più probabile che
PicoTutor commenti.

### Suggerimento

Suggerimento chiede a PicoChess un suggerimento nella posizione attuale.

## 10. Menu Posizione

Il menu Posizione serve a mantenere sincronizzati PicoChess, la scacchiera web
e una scacchiera elettronica fisica.

### Lato al tratto

Imposta se il tratto è al Bianco o al Nero quando si scansiona una posizione
fisica.

È importante perché la stessa disposizione dei pezzi può corrispondere a una
posizione legale diversa a seconda di chi deve muovere.

### Lato scacchiera

Imposta se la scacchiera fisica è usata con il Bianco nel consueto lato in
basso o con il Nero in basso.

Usalo se hai girato la scacchiera fisica.

### Chess960

Attiva l'interpretazione dell'arrocco Chess960 per l'impostazione della
posizione.

Usalo solo per posizioni Chess960/Fischer Random e assicurati che il motore
selezionato supporti Chess960.

### Arrocco

Imposta i diritti di arrocco per la posizione scansionata:

- Bianco O-O
- Bianco O-O-O
- Nero O-O
- Nero O-O-O

I diritti di arrocco non si vedono dalla sola disposizione dei pezzi, quindi
PicoChess ha bisogno di questa informazione quando imposti una posizione
personalizzata.

### Scansiona: Leggi scacchiera elettronica

Scansiona legge la posizione attuale sulla scacchiera elettronica fisica e la
fa usare a PicoChess. È utile quando i pezzi sulla scacchiera elettronica
formano la posizione da cui vuoi partire.

Uso tipico:

1. Disponi i pezzi sulla scacchiera elettronica.
2. Imposta lato al tratto, lato scacchiera, Chess960 e diritti di arrocco.
3. Scegli Scansiona.
4. PicoChess parte dalla posizione scansionata sulla scacchiera elettronica.

### Imposta posizione: Imposta sulla scacchiera

Imposta posizione invia a PicoChess la posizione web/PGN attualmente
selezionata. Se è collegata una scacchiera elettronica fisica, devi poi
disporre i pezzi sulla scacchiera elettronica in modo che corrispondano a
quella posizione.

Uso tipico:

1. Fai clic su una mossa nell'elenco delle mosse PGN per selezionare la
   posizione dopo quella mossa.
2. Apri Posizione.
3. Scegli Imposta posizione.
4. PicoChess dimentica le mosse PGN successive e conserva la cronologia della
   partita fino al punto selezionato.
5. Disponi i pezzi della scacchiera elettronica in modo che corrispondano alla
   posizione selezionata.
6. Continua a giocare o scegli una modalità di analisi.

Il risultato voluto è che il client web, lo stato della partita nel backend e
la scacchiera elettronica fisica concordino sulla stessa posizione e sulla
stessa cronologia delle mosse.

## 11. Menu Partita

Il menu Partita contiene le azioni dirette sulla partita.

### Nuova partita

Inizia una nuova partita. Cancella lo stato della partita in corso e torna a
una partita nuova.

### Suggerimento

Chiede a PicoChess un suggerimento nella posizione attuale.

### Annulla mossa

Annulla la mossa precedente. Ripetendo il comando puoi tornare indietro nella
partita.

Su una scacchiera elettronica fisica, mantieni i pezzi allineati alla posizione
a cui sei tornato.

### Salva

Salva la partita in corso in uno slot.

### Carica

Carica una partita salvata da uno slot, oppure carica l'ultima partita.

### Termina partita

Imposta manualmente il risultato della partita:

- Vince il Bianco
- Vince il Nero
- Patta

Usalo quando il risultato è noto ma non è stato rilevato automaticamente.

### Mossa alternativa

Richiede una mossa alternativa al motore quando una sua mossa è disponibile o
in attesa.

Usala se non vuoi giocare la prima proposta del motore.

### Continua ultima

Riprende dall'ultima partita o dall'ultima posizione memorizzata, dove questa
funzione è supportata.

### Cambia lato

Cambia il colore con cui gioca l'utente. Anche l'orientamento della scacchiera
nel client web può invertirsi.

### Abbandona

Abbandona la partita in corso. È disponibile solo quando c'è una partita
attiva.

### Muovi ora

Ferma la ricerca del motore e gli chiede di giocare subito. È disponibile solo
quando il motore sta pensando.

### Giocatore

Imposta il nome e l'Elo del giocatore. Queste informazioni possono essere usate
nelle intestazioni PGN.

### Scarica PGN

Scarica dal browser la partita in corso come file PGN.

### Carica PGN

Apre la pagina di caricamento PGN, per caricare un PGN in PicoChess.

## 12. Menu Sistema

Il menu Sistema contiene le impostazioni relative a dispositivo, audio, lingua,
voce, retro e manutenzione.

### Alimentazione

Contiene le azioni di sistema:

- Spegni
- Riavvia
- Esci da PicoChess
- Aggiorna PicoChess

Usale con attenzione. Lo spegnimento e il riavvio riguardano il Raspberry Pi o
il sistema host.

### Info

Mostra informazioni di sistema come la versione di PicoChess, lo stato di git,
gli indirizzi IP, la posizione e, dove disponibili, i dati della batteria.

### Picochess.ini

Apre la pagina delle impostazioni per modificare la configurazione di
PicoChess.

### Suono su questo dispositivo

Solo i telefoni e i computer della rete hanno questo tasto. Fa lo stesso del
tasto "Suono" della pagina della partita: quando è attivo, questo dispositivo
parla con la voce scelta in Voce computer e Voce giocatore. Se lì non ne è scelta
nessuna, il browser parla con una voce propria nella lingua impostata. Il browser
ricorda l'impostazione; dopo aver riaperto la pagina spesso parla solo dopo il
primo tocco. Finché non hai usato il tasto, il suono si attiva da solo quando
giochi contro il motore sullo schermo di questo dispositivo.

### Voce solo su telefono/PC

Disattivo: il computer scacchistico parla, e i dispositivi con il suono
attivo parlano anch'essi. Tace soltanto finché il suono del dispositivo su cui
giochi si è attivato da solo e la pagina è visibile. Attivo: finché è collegato almeno un dispositivo con il
suono attivo, l'altoparlante del computer scacchistico tace.

### Backend audio

Seleziona il backend audio locale:

- Native: pensato per i sistemi Wayland/PipeWire.
- SoX: percorso di riproduzione per i sistemi X11 meno recenti o per
  configurazioni legacy.

È un'impostazione tecnica e può richiedere il riavvio di PicoChess.

### Segnali sonori

PicoChess può emettere bip o suoni per le mosse, le conferme e una posizione sbagliata. Disattivo, Alcuni bip e Tutti
i bip riguardano l'orologio DGT. I quattro suoni escono dall'altoparlante, sostituiscono i bip e valgono subito:

- Disattivo
- Alcuni bip
- Tutti i bip
- Legno
- Marimba
- Campane
- Toni semplici

### Lingua

Imposta la lingua di PicoChess. Le scelte attualmente presenti nel menu
comprendono inglese, tedesco, olandese, francese, spagnolo e italiano.

### Voce computer

Seleziona la voce del computer/motore per gli annunci parlati delle mosse e per
l'audio di PicoTalker. Muto disattiva questa voce.
Le voci `clara` e `kristin` (inglese) e `thorsten` (tedesco) fanno parte di PicoChess e
hanno tutti gli annunci. Se la voce scelta non esiste più, la sostituisce una
di queste o un'altra voce della lingua. Un asterisco indica le voci aggiunte
da te; sei responsabile del diritto di usarle. Vedi `docs/voices.md`.

### Voce giocatore

Seleziona la voce per l'utente. Muto disattiva questa voce.

### Annunci

Le preferenze per le mosse annunciate a voce. Ogni scelta vale subito e resta
salvata.

- **Mosse annunciate**: nessuna mossa, solo quelle dell'avversario (in origine) o
  entrambe le parti. Scacco, matto, stallo, patta e offerta di patta, la fine della
  partita, il tempo scaduto e le mosse non valide vengono sempre annunciati. Con
  «nessuna mossa» PicoChess non fa nemmeno commenti. I suggerimenti non cambiano.
  Quando si muovono entrambe le parti su una scacchiera, nessuna mossa è di un
  avversario: vengono annunciate tutte solo con «entrambe le parti». Quando si
  rivede una partita viene annunciata ogni mossa, tranne con «nessuna mossa». Due
  giocatori all'orologio dello schermo non vengono disturbati.
- **Dire «pedone»**: in origine «pedone, E quattro», altrimenti solo «E
  quattro».
- **Annunciare le catture**: per esteso («donna cattura la torre in F tre») o in
  breve («donna cattura torre, F tre»). Se possono catturare due pedoni, viene
  detta anche la colonna.
- **Dire la casa di partenza**: disattivato in origine. Se attivo, ogni annuncio
  nomina la casa da cui viene il pezzo («cavallo da G uno in F tre»). Se due
  pezzi uguali possono andare su una casa, viene sempre detta.
- **Nome degli arrocchi**: corto e lungo, o piccolo e grande.
- **Pronuncia dell'arrocco**: come si dice la parola tedesca.

Gli ultimi cinque riquadri appaiono solo se la voce scelta ha le registrazioni:
tutti con "thorsten" (tedesco), tutti tranne l'ultimo con "clara" e "kristin"
(inglese). Dopo un tocco si sente un esempio. Se non è
scelta alcuna voce e parla il browser, appaiono tutti tranne l'ultimo.

Se la voce giocatore è muta, dopo le tue mosse non viene detto nulla. Quando
nessuno pronuncia un annuncio necessario, per esempio perché la voce è muta o il
volume è a zero, appare per un momento a grandi lettere nella pagina. Un telefono o
un PC lo mostra quando il suo audio è spento.

### Velocità voce

Cambia la velocità di riproduzione della voce. I valori più bassi sono più
lenti e quelli più alti sono più veloci.

### Volume

Cambia il volume della voce.

### Velocità retro

Controlla la velocità di riproduzione dei motori retro. Riguarda i motori
retro/in stile MAME e può andare da percentuali lente fino alla velocità
massima.

### Audio retro

Attiva o disattiva l'audio dei motori retro, dove supportato.

### Schermo retro

Attiva o disattiva il supporto per lo schermo o la grafica dei motori retro,
dove supportato.

### Finestra retro

Sceglie se la grafica retro si avvia in finestra o a schermo intero, dove
supportato.

### Vista retro

Mostra la vista successiva dell'illustrazione del motore retro. Tocca di nuovo per quella
seguente. Su una scacchiera elettronica, solleva entrambi i re e rimettili a posto per lo
stesso effetto. La vista resta memorizzata per il prossimo avvio di quel motore.

### Info retro

Mostra gli indicatori delle funzionalità del motore retro in uso.

### Preferenze

Contiene le preferenze di visualizzazione e notazione:

- Lato orologio: scegli se il display dell'orologio appare a sinistra o a
  destra.
- Notazione: scegli la notazione delle mosse corta o lunga.
- Conferma: attiva o disattiva i messaggi di conferma.
- Maiuscole: mostra il testo dell'orologio in maiuscole o normalmente.
- Nome motore: mostra o nascondi il nome del motore.

### Scacchiera elettronica

Seleziona il tipo di scacchiera fisica:

- DGT
- Certabo
- ChessLink
- ChessNut
- iChessOne
- Nessuna

Scegli Nessuna per l'uso solo via web.

### WiFi/BT

Contiene le azioni di supporto per la rete e il Bluetooth:

- Attiva/disattiva hotspot
- Attiva/disattiva Bluetooth
- Ripara Bluetooth

Usale per configurare o ripristinare la connettività.

## 13. Menu Schermo

Il menu Schermo cambia l'aspetto del client web.

### Scacchiera

Seleziona il colore o il tema della scacchiera. Alcuni esempi sono Blu, Verde,
Metallo, Legno naturale, Giornale, Tenue e Legno.

### Pezzi

Seleziona il set di pezzi: Cburnett, Chessnut, Fantasy o Merida (quello
predefinito).

### Tema

Seleziona il tema dell'interfaccia web:

- Scuro
- Chiaro
- In base all’ora
- Automatico

### Orologio a lancette

Con l'aspetto "Avorio e nero" gli orologi della pagina della partita possono
avere lancette e bandierina, con piccole cifre sotto oppure senza. Serve un
tempo fisso per tutta la partita, per esempio 15 minuti; con ogni altra cadenza
restano le cifre. Alle 6 il tempo è scaduto: la bandierina cade, l'anello
diventa rosso e il computer da scacchi suona un gong. "Suoni dell'orologio a lancette" permette di
scegliere gong, ticchettio, entrambi o nessuno.

### Schermo acceso durante la partita

Solo su telefoni e computer della rete. Finché una partita è in corso e questa
pagina è visibile, lo schermo non si spegne e non parte il salvaschermo. Finisce
dopo un'ora senza mosse e senza tocchi. Il browser ricorda la scelta per questo
dispositivo. In Safari e su iPhone o iPad non è possibile senza HTTPS; il
riquadro in quel caso lo dice.

## 14. Procedure comuni

### Continuare da una posizione PGN su una scacchiera elettronica fisica

1. Carica o gioca una partita, in modo che sia visibile l'elenco delle mosse
   PGN.
2. Fai clic sulla mossa PGN che porta alla posizione desiderata.
3. Apri Posizione > Imposta posizione.
4. Disponi i pezzi fisici in modo che corrispondano alla posizione selezionata.
5. Aspetta che PicoChess confermi la posizione.
6. Scegli Gioca, Analisi o un'altra modalità.

### Partire da una posizione già presente sulla scacchiera elettronica

1. Disponi la posizione sulla scacchiera fisica.
2. Apri Posizione.
3. Imposta lato al tratto, lato scacchiera, Chess960 e diritti di arrocco.
4. Scegli Scansiona.
5. Continua a giocare o ad analizzare dalla posizione scansionata.

### Analizzare una partita conclusa

1. Apri o concludi una partita.
2. Fai clic sulle mosse nell'elenco PGN per esaminare le posizioni.
3. Scegli Modalità > Analisi per l'analisi del motore dalla posizione
   selezionata.
4. Usa l'area di analisi e l'elenco PGN per muoverti nella partita.

### Salvare o esportare una partita

1. Usa Partita > Salva per salvare in uno slot di PicoChess.
2. Usa Partita > Scarica PGN per scaricare il PGN tramite il browser.
3. Se devi impostare manualmente il risultato, usa prima
   Partita > Termina partita.

## 15. Risoluzione dei problemi

### La scacchiera web e quella fisica non corrispondono

Usa Posizione > Scansiona se è corretta la scacchiera fisica.

Usa Posizione > Imposta posizione se è corretta la posizione web/PGN e vuoi
sistemare la scacchiera fisica in modo che corrisponda.

### Il motore non muove

Controlla di essere in una modalità di gioco come Gioca o Allenamento. In
Analisi, Inserisci mosse · Suggerimenti, Inserisci mosse · Valutazione, Partita
a due e Riproduci PGN, il motore può analizzare o osservare senza giocare come
tuo avversario.

### L'elenco delle mosse PGN sembra sbagliato

Esegui una mossa solo dopo che PicoChess ha sincronizzato la posizione. Se stai
usando Imposta posizione, aspetta la conferma dell'impostazione della posizione
prima di continuare.

### Non si sente alcun suono

Controlla Sistema > Volume, Voce computer, Voce giocatore, Suono su questo dispositivo e Backend audio. Se usi l'audio Native su Wayland/PipeWire, il sistema
potrebbe richiedere il necessario supporto ALSA di PipeWire e un riavvio di
PicoChess.

### Un telefono remoto sembra riprodurre l'audio sul Raspberry Pi

Se il telefono è collegato al Raspberry Pi tramite Bluetooth, l'audio del
telefono potrebbe essere reindirizzato agli altoparlanti del Pi. Disconnetti
l'audio Bluetooth prima di provare l'audio web remoto.

## 16. Glossario

### Backend

Il programma PicoChess in esecuzione sul Raspberry Pi o sul computer host.

### Scacchiera elettronica

Una scacchiera elettronica come DGT, Certabo, ChessLink, ChessNut o iChessOne.

### Motore

Il programma di scacchi che calcola le mosse o l'analisi.

### FEN

Una descrizione testuale di una posizione scacchistica, comprendente i pezzi,
il lato al tratto, i diritti di arrocco, la casa per la presa en passant e i
contatori delle mosse.

### PGN

Un formato di testo per registrare una partita a scacchi e il relativo elenco
delle mosse.

### Ply

Una semimossa. La mossa del Bianco è un ply; la risposta del Nero è un altro
ply.

### PicoTutor

Il componente tutor di PicoChess, che può osservare le partite, fare da
allenatore, valutarle e commentarle.
