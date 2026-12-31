# PicoChess short manual

Written for this version of PicoChess by Andreas Rieger and Claude (AI by Anthropic), 2026. Licence: CC BY-SA 4.0.

Most settings can be made with the pieces alone: set up the starting position and put a **second queen** on one of the squares below. Then take it away again. The web page and the clock menu can do the same.

## New game

Put all pieces on their starting squares, choose your settings and make your move. To play Black, press the lever of the clock before the first move, or choose the colour with New game on the web page.

## Playing strength (black queen)

a5 is the easiest level, h5 the strongest one. Not every engine has levels; some have Elo levels or personalities instead.

## Engine (black queen)

a6 to h6 choose one of the first eight engines of your engine list.

## Opening book (black queen)

a3 to h3 choose the books 1 to 8 of your book list, a4 to h4 the books 9 to 16.

## Time control (white queen)

- **Fixed time per move, a6 to h6**: a6 = 1 s, b6 = 3 s, c6 = 5 s, d6 = 10 s, e6 = 15 s, f6 = 30 s, g6 = 60 s, h6 = 90 s
- **Time for the whole game, a4 to h4**: a4 = 1 min, b4 = 3 min, c4 = 5 min, d4 = 10 min, e4 = 15 min, f4 = 30 min, g4 = 60 min, h4 = 90 min
- **Fischer: time for the game plus increment in seconds, a3 to h3**: a3 = 1 min + 1 s, b3 = 3 min + 2 s, c3 = 5 min + 3 s, d3 = 10 min + 5 s, e3 = 15 min + 10 s, f3 = 30 min + 15 s, g3 = 60 min + 20 s, h3 = 90 min + 30 s

## Mode (white queen)

- a5 **Normal**: you play against the computer (usual mode)
- b5 **PGN Replay**: replays a saved game
- c5 **Move hint**: suggests moves while you make the moves of both sides
- d5 **Eval.Score**: shows the score of the position
- e5 **Observe**: watches and shows the remaining time
- f5 **Analysis**: analyses the position, with moves and score
- g5 **Training**: play with hints and feedback
- h5 **Remote**: play against someone over the network

## Resign or draw (kings in the middle)

Other pieces may stay; only clear the two target squares. If other pieces stand on ranks 4 and 5, leave the kings there for a moment and the other pieces as in the game. If one king already stood in the middle and the other only needs one step to stand next to it, those two ranks must otherwise be empty.

- White wins: kings on d5 and e4
- Black wins: kings on d4 and e5
- Draw: the kings side by side on d4 and e4, or on d5 and e5

**Resigning with your own king only** (against the computer): put it on a square that it cannot move to. After about four seconds the display and the clock name another square. Put the king there and leave it for three seconds, and you have resigned. Put it back and the game goes on.

Neither works while the clock menu is open. On Lichess nobody resigns this way; only the draw sign with ranks 4 and 5 otherwise empty works there: it offers a draw or accepts the opponent's offer.

## Switching off and restarting

- **Switch off:** replace the white king on e1 with a second white queen.
- **Restart:** replace the black king on e8 with a second black queen.

Wait until the computer has stopped before you pull the plug.

While Lichess is on, the queen changes neither engine, level nor mode. While a chess app, the chess trainer or two players at the chess clock use the board, a queen does nothing, not even switching off; use the web page for that.
