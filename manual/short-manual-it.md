# Guida rapida di PicoChess

Scritta per questa versione di PicoChess da Andreas Rieger e Claude (IA di Anthropic), 2026. Licenza: CC BY-SA 4.0.

Quasi tutte le impostazioni si fanno solo con i pezzi: disponi la posizione iniziale e metti una **seconda donna** su una delle case qui sotto, poi toglila. La pagina web e il menu dell'orologio fanno lo stesso.

## Nuova partita

Metti tutti i pezzi nella posizione iniziale, scegli le impostazioni e fai la tua mossa. Per giocare con il Nero premi la leva dell'orologio prima della prima mossa, oppure scegli il colore con Nuova partita nella pagina web.

## Forza di gioco (donna nera)

a5 è il livello più facile, h5 il più forte. Non tutti i motori hanno livelli; alcuni hanno valori Elo o personalità.

## Motore (donna nera)

a6 fino a h6 scelgono uno dei primi otto motori del tuo elenco.

## Libro di aperture (donna nera)

a3 fino a h3 scelgono i libri da 1 a 8 del tuo elenco, a4 fino a h4 i libri da 9 a 16.

## Controllo del tempo (donna bianca)

- **Tempo fisso per mossa, da a6 a h6**: a6 = 1 s, b6 = 3 s, c6 = 5 s, d6 = 10 s, e6 = 15 s, f6 = 30 s, g6 = 60 s, h6 = 90 s
- **Tempo per tutta la partita, da a4 a h4**: a4 = 1 min, b4 = 3 min, c4 = 5 min, d4 = 10 min, e4 = 15 min, f4 = 30 min, g4 = 60 min, h4 = 90 min
- **Fischer: tempo della partita più incremento in secondi, da a3 a h3**: a3 = 1 min + 1 s, b3 = 3 min + 2 s, c3 = 5 min + 3 s, d3 = 10 min + 5 s, e3 = 15 min + 10 s, f3 = 30 min + 15 s, g3 = 60 min + 20 s, h3 = 90 min + 30 s

## Modalità (donna bianca)

- a5 **Normale**: giochi contro il computer (modalità normale)
- b5 **PGN Replay**: rigioca una partita salvata
- c5 **Suggerisci le mosse**: suggerisce mosse mentre muovi per entrambi
- d5 **Valutazione**: mostra la valutazione della posizione
- e5 **Osserva partita**: osserva e mostra il tempo rimasto
- f5 **Analisi**: analizza la posizione, con mosse e valutazione
- g5 **Allenamento**: giocare con suggerimenti e commenti
- h5 **Avversario remoto**: giocare contro qualcuno in rete

## Abbandono o patta (re al centro)

Gli altri pezzi possono restare; libera solo le due case di arrivo. Se sulla 4ª e sulla 5ª traversa ci sono altri pezzi, lascia i re per un momento e gli altri pezzi come nella partita. Se un re era già al centro e all'altro basta un passo per affiancarlo, queste due traverse devono essere per il resto vuote.

- Vince il Bianco: re in d5 ed e4
- Vince il Nero: re in d4 ed e5
- Patta: i re affiancati in d4 ed e4, oppure in d5 ed e5

**Abbandonare solo con il proprio re** (contro il computer): mettilo su una casa in cui non può andare. Dopo circa quattro secondi il display e l'orologio indicano un'altra casa. Metti lì il re e lascialo per tre secondi: hai abbandonato. Se lo rimetti al suo posto, la partita continua.

Nessuna delle due cose funziona con il menu dell'orologio aperto. Su Lichess nessuno abbandona così; solo il segno di patta, con la 4ª e la 5ª traversa per il resto vuote, funziona anche lì: offre la patta o accetta l'offerta dell'avversario.

## Spegnere e riavviare

- **Spegnere:** sostituisci il re bianco in e1 con una seconda donna bianca.
- **Riavviare:** sostituisci il re nero in e8 con una seconda donna nera.

Stacca la spina solo quando il computer si è fermato.

Finché Lichess è attivo, la donna non cambia né motore, né livello, né modalità. Finché un'app di scacchi, l'allenatore o due giocatori all'orologio usano la scacchiera, una donna non fa nulla, nemmeno spegnere; per questo usa la pagina web.
