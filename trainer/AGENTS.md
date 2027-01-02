<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Picochess Chess Trainer Agent Notes

These rules belong to the root [`AGENTS.md`](../AGENTS.md) and apply wherever its code is
touched, also outside this folder.

## Chess Trainer (Fork Feature)

The package `trainer/` is the chess trainer: it knows chess, the lessons and the
players, and lets a lesson run on the board and the display; the lessons are the
JSON files in `lektionen/`. The guide is [`docs/trainer.md`](../docs/trainer.md).
Its page is `/trainer`. Its words are German (`regeln`, `lektion`,
`pruefe_zug`) because the lesson files are; comments and docstrings are English.

- Lessons use positions that no game can reach: one rook, no kings. Whoever needs
  to know in the trainer whether a move is allowed asks `trainer/regeln.py`
  (`pruefe_zug`, `erlaubte_zuege`, `Alleingang`), never `board.legal_moves`,
  `is_legal()`, `is_valid()`, `is_game_over()` or `is_checkmate()`: python-chess
  takes the capture of a king for a legal move and "king takes own rook" for
  castling, and calls every position without kings invalid. A test looks for
  these words in the package.
- A move that the generator of python-chess (without king captures) gives is
  allowed. `_grund()` only explains a move that is not among them; it must never
  decide that a move is allowed. Every explained move has exactly one reason of
  `GRUENDE`, in the order of that list, or one hint of `HINWEISE`.
- `tests/trainer_referenz.py` is a second implementation of the rules without
  python-chess. Change a rule only together with it; the tests compare both on
  random positions, with and without kings.
- Go on from `Aufgabe.brett()` and copies of it, not from a FEN that python-chess
  wrote: `board.fen()` leaves out an en passant square that cannot be used, and
  a task may be about that square.
- `Alleingang` is "the other side never moves" (`weg`, `sammeln`): the turn goes
  back to the same side, only the piece of the task moves, the own king is still
  never left in check.
- `trainer/lektion-v1.schema.json` is the only description of the form of a
  lesson. `trainer/schema.py` reads it and refuses a schema word it does not
  know; do not copy a rule of the schema into Python. A test compares the reader
  with the library `jsonschema`, which is a test dependency only.
- Reading a lesson recalculates it: squares, moves, the smallest number of moves
  (`zuege_min`) and the reason of a forbidden move. A file with one mistake is
  left out as a whole. `lade_ordner()` never raises; whatever goes wrong ends in
  its second result. Keep it so: a broken lesson must not stop PicoChess.
- A lesson file may come from anybody, so reading the folder ends in a time that
  does not depend on what the folder holds. A file has at most 1 MiB, 200 tasks
  and at most 100 moves in a solution (the schema says so), `RECHENBUDGET`
  moves to try and `DATEI_SEKUNDEN`. The lessons of `MITGELIEFERT` (a new file
  in `lektionen/` belongs there, a test compares) are read first and no limit of
  the folder touches them, so that no other file can push them out. Beside them
  `MAX_DATEIEN` lesson files with together `ORDNER_BYTES` are read, with
  `ORDNERBUDGET` moves and `ORDNER_SEKUNDEN`; a folder with more than
  `MAX_EINTRAEGE` entries is not looked through. The time is checked between
  files, tasks, moves and steps of a search, not while one file is read and its
  form checked (up to 2.5 s on a Pi 4), so the bound has that much slack.
  Whatever calculates for a file takes its moves from the `Rechenbudget` it is
  given. A search for a shorter way runs only when the solution of the file was
  played through and found right, and only up to one move less; never search in
  a task that is already known to be wrong.
- One entry of the folder that cannot be read (a broken link, a failing card)
  leaves out that entry only: ask the file system inside the `try` of that file.
- What is said about a file quotes the file, and it goes to the log: at most
  `MAX_MELDUNGEN` messages, each one line of at most `MAX_ZEICHEN` characters
  (`LektionsFehler` sees to it). The name of a file need not be text; show it
  through `_zeigbar()`.
- The texts of a lesson are plain text. The reader refuses control characters
  and halves of characters, but `<b>` and `&` are text like any other: a page
  that shows a title, a task, a hint or an error message has to escape it, every
  time. Never put a text of a lesson into a page as HTML.
- The id of a task stays for ever (the progress of the players will be saved
  under it). A test holds the ids of the first five lessons.
- `lektionen/` is teaching content under CC BY-SA 4.0, the program is GPL. Do not
  copy GPL text (the PicoChess manual, opening names) into a lesson, and take
  nothing from a book before its rights were checked; every task names its
  source in `quelle`. `python -m trainer.lektion` checks the folder.
- `trainer/umwandeln.py` made the first lessons from
  `lektionen/entwurf/stellungsliste-7a.json`. Authors now work in the lesson
  files; the tool never overwrites one, and it leaves no half-written file.
- The package imports the standard library, `chess` and itself only (a test
  checks it), apart from `host.py` and `web.py`, which connect it to PicoChess.
  No other module of the package imports those two. `gate.py` imports nothing:
  the original files, Lichess and the app board ask it (`trainer_on()`), so that
  no import goes in a circle.
- `brett.py` reads a move from two positions, `ablauf.py` leads through one task,
  `sitzung.py` through a lesson. None of them reads a clock or knows PicoChess:
  they are told what the pieces show and when (`stellung(steine, jetzt)`,
  `tick(jetzt)`), so that tests play whole lessons without waiting. A position
  counts when it has rested for `RUHE`; a piece in the hand, the captured piece
  taken off first and a castling with only the king moved are no mistake.
- While a lesson runs the game of PicoChess rests, as for the app board:
  `TrainerHost._lasse_ruhen()` sets the `FairPlayLock` before its first `await`,
  `trainer_take_message()` keeps every position of the board from `DgtDisplay`
  (the starting position is no new game, two queens switch nothing off), and
  `trainer_take_event()` refuses every event that is not in `PASSED_ON` or
  `DROPPED`. A new event of the original that starts or changes a game is refused
  by default. Lichess, the app board and two players at the clock refuse to start
  meanwhile, and no lesson starts while one of them holds the lock, while the
  engine thinks or while its move is not made on the board yet (`warum_nicht()`).
- At the end the pieces go back first (`RUECKBAU`), and only then PicoChess looks
  at them: once, as when the app board ends (`_gib_frei()`). Nothing is fired on
  the way. Pieces that show the game again fire nothing at all, with one exception:
  the starting position, if the display had not seen it before the lesson (`_davor`).
  A new game asked for on the page waits for it, and so does the wish for Black
  (`gamekeys.py`). The clock is not
  started again; the player does that. `_gib_frei()` switches the trainer off
  before it waits for anything; what the board reports from then on goes to
  PicoChess itself, so afterwards it fires its position only if that is still the
  one the display knows.
- The clock menu notes a choice before the main loop is asked (the tutor's settings
  go to `picochess.ini`, "read position" turns the board round), and
  `_lichess_forget_choice()` puts back what was noted when Lichess was last
  switched on. So the menu is closed while the trainer is on: `takes_message()`
  takes the buttons and the lever of the clock (`KNOEPFE`) as it takes the
  positions, and a menu that is open when a lesson begins is left. Do not open it
  again by refusing single entries.
- The game that rests can still change in the first second: a move that PicoChess
  was taking when the lesson began gets into the game, and its answer starts a
  clock. `_zug_kommt()` refuses a start for `ZUG_KOMMT` seconds after the pieces
  have changed, only that long, or it could keep the trainer out for ever. The way
  back is read from the game every time (`_vorher`), and the watch stops a clock
  that runs.
- Two players at the chess clock keep every position while their pieces stand
  (`Stage.OVER`), also from the trainer, which comes after them in the display. A
  lesson that begins then takes the pieces over with `two_players_let_go()`. Since
  PicoChess has never seen them, it looks at them at the end even if no piece was
  touched.
- The number of hand moves comes from `boardview.plan()`, never from the estimate
  in `umwandeln.py`. The picture for the board view is made by the host
  (`ansicht()`) and replaces that of `BoardHelp` while the trainer is on; it is a
  new object only when it has changed, because `BoardHelp` compares by identity.
- Tasks are solved on the board only when the board tells its pieces
  (`_hat_figuren()`): not without a board, not on a Citrine or OSA, not on a
  Sentio. Everything works on the display alone. A Sentio is driven as a
  Certabo. It is one when the driver has taken a line without chips
  (`initial_position_received` without `piece_recognition`); the object `sentio`
  of the driver says nothing, every Certabo has it.
- Only the driver of the DGT board fires an event when its board is gone. While
  the trainer is on, it reads `connected` of the driver once a second
  (`_beobachte_brett()`): a value, no call, nothing that could wait.
- The trainer never calls `is_connected()` of a driver, at the start of a lesson
  either (`_treiber_weiss()`). The driver of the DGT board takes a line that is
  not open for a lost board and then looks for one, in Bluetooth as well, until
  PicoChess is started again. PicoChess keeps that driver where no board is set
  and never starts it there. With `NOEBOARD` nothing of the driver is read: no
  board is not a board that has gone. No other code of this fork may call
  `is_connected()` on `dgtboard` without knowing that the driver was started.
- Both of these were found by running the real program with emulated boards
  (all eight kinds, a game under way, a lesson, the way back). The stubs of the
  unit tests had been written from what the code expected. These scripts are not
  part of the repository; after a change of `host.py` run such a check again.
- What the trainer says goes to the clock as `Dgt.DISPLAY_TEXT` built from
  `texte.UHRTEXTE` (four lengths, the short ones ASCII and at most 8 and 6
  characters), and to the voice as `trainer_<id>.ogg` if there is one
  (`texte.GESPROCHEN`; `thorsten` and `talker/fork-voices` have them, made by `build/make_voice.py`).
  A clock menu that is open all the same is never covered. Every sentence for a page is in
  `texte.py`, every refusal a key of `ABSAGEN`; tests compare them with the code.
- A search for help can take most of a second on a Pi 4. `hat_tipp()` never
  searches, and the host lets `rechne_vor()` run in a thread before `gib_tipp()`.
  Reading the lessons and every call of `Spielerverzeichnis` wait in a thread too.
- Commands of pages run one after the other (`_turn`), what is said and saved in
  the order it came up (`_spaeter()`). A command may name the `schritt` its page
  showed; a tap that comes late is refused instead of counting for the next task.
- The page `/trainer` (`trainer.html`, `trainer.js`, `trainer.css`) uses
  `/trainer/status`, `/trainer/lektionen`, `/trainer/spieler`,
  `/trainer/lernstand` and `/trainer/action`, and nothing else. It knows no
  chess beyond reading a FEN; the server judges every move. The state never holds a solution before the task is
  over. On another device a user has to sign in, for reading as well: the
  state names a player. Who is no administrator is limited to themselves (`nur`); a new
  command or answer of the trainer has to respect that. A lesson in use holds back updates of the appliance
  (`in_use()`), one that was left behind for `VERLASSEN_NACH` does not.
- While the trainer is on, `system_info["trainer"]` says so (`_melde_seiten()`).
  The main page then shows "To the trainer" (`game-keys.js`), and its keys for a
  new game, a draw and resigning stay alive and lead there.
- `pflege()` runs for as long as PicoChess does: it reads the players and empties
  their bin once a day, only when `uhr_gestellt()` says the clock was set from the
  network. Nothing of it may raise.
- `HooksTest` in `tests/test_trainer_host.py` checks the hooks in the upstream
  files. When one fails after a merge from upstream, put the hook back.
- The players (`spieler.py`, `lernstand.py`) are often children. Store nothing
  the trainer does not need: no birthday, address, full name or time of day.
  Names and results never go into the log, and a page that lets players be
  picked shows no progress (`Eintrag` has none).
- One file per player under `~/.local/share/picochess-trainer/` (folders 700,
  files 600), outside the program folder, so that an update takes nothing away.
  No list beside the files. A file is written beside, forced to disk and renamed,
  the one before stays as `.bak`. A damaged file is set aside and the `.bak`
  used; a file of a later `VERSION` or one that cannot be read is never written
  over. A new field needs a new `VERSION`, or an older program drops it.
- "Delete at once" leaves nothing, also no copy in the bin. Moving a player to
  the bin and back is taken back when it fails halfway.
- Nothing empties the bin by itself. Whoever connects the trainer calls
  `raeume_papierkorb(heute)` about once a day, only once the clock of the
  computer is set (a Pi starts with a wrong one), and unlinks the phones of the
  ids it returns. The seven days count from the first such call that sees the
  player. `leere_papierkorb()` empties it on request.
- A name is plain text like the texts of a lesson: a page escapes it, every time.
- A path is only ever made from a `kennung` the folder has given out, never from
  what a caller or a page sends.
- `Spielerverzeichnis` waits for the disk, `oeffne()` for seconds with many
  players: call it through `asyncio.to_thread`, never in the event loop. Use one
  for a folder. Reading 1024 players with much progress took 8 to 15 s on a
  Pi 4: read them in the background at the start and let the page show that it
  is still reading (`liste()` waits meanwhile).
- The limit is 256 players as delivered and 1024 at most; a lower limit keeps
  everybody who is there.
