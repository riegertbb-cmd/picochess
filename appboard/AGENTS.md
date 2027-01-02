<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Picochess App Board Agent Notes

These rules belong to the root [`AGENTS.md`](../AGENTS.md) and apply wherever its code is
touched, also outside this folder.

## App Board: Chess Apps Use The Board (Fork Feature)

PicoChess can lend the electronic board to a chess app on a phone. It shows
itself over Bluetooth as one of three boards that apps know (DGT Pegasus,
Millennium ChessLink, Chessnut Air). The user guide is
[`docs/appboard.md`](../docs/appboard.md). The code is the `appboard/` package
plus small hooks in upstream files; keep those hooks small, because upstream is
merged into this fork by merge commit.

Processes and packages:

- Only `appboard/helper.py`, `radio.py` and `adapter.py` import Bumble, the
  Bluetooth stack. They run in a process of their own with its own environment
  (`appboard/venv`, `install-appboard.sh`). PicoChess talks to it through
  `appboard/link.py`: one JSON object per line over the Unix socket
  `/run/picochess-appboard.sock`. Do not import Bumble anywhere else; PicoChess
  must run without it.
- The helper takes the adapter through the HCI user channel of the kernel
  (`CAP_NET_ADMIN`) and gives it back by closing the socket. Do not register the
  boards with BlueZ over D-Bus: BlueZ 5.82 with kernel 6.18 or newer (Raspberry
  Pi OS Trixie) cannot advertise that way. While the mode is on, everything else
  on the computer that uses Bluetooth pauses.
- When the helper dies, `AppBoard._revive()` starts it again, a few times in a row with growing pauses; only then the
  error stays. What Bumble needs is pinned in `appboard/requirements.txt` as well.
- The helper serves one client at a time; the next one waits a few seconds for
  its turn. It is started by its systemd socket and ends when nobody needs it.
  The units in `etc/` take every other right away from it.
- `appboard/environment.sh` makes the Python environment as the user of PicoChess, beside
  the old one, and changes nothing without a reason. `install-appboard.sh` calls it. On an
  appliance nobody runs that script: `install_app_board()` in `appliance/system.py` writes
  the units, and `picochess-appliance-appboard.service` gets the packages in the background
  and then opens the socket. So other units or packages reach an appliance with a normal
  update. No target may want that service at the start: PicoChess starts after
  `multi-user.target` and would wait for the download.
- Raspberry Pi OS comes with Bluetooth blocked (rfkill). The service lifts that at
  every start (`ExecStartPre` in its unit), the test program only while it runs.
- Every board has a static random address of its own, made from a seed in the
  state directory. It must stay the same, and it must also be the identity that
  is given out when a phone pairs, or the phone does not find the board again.
- The emulated boards (`pegasus.py`, `millennium.py`, `chessnut.py`) know nothing
  about the radio or about PicoChess. Their module texts name the sources of the
  protocols. Do not decompile chess apps to learn more: some terms of use forbid
  it. What an app sends to our own board may be looked at.

Behaviour inside PicoChess (`appboard/host.py`, mixed into `MainLoop`):

- While it is on, PicoChess is a board, a clock and a voice and nothing else. The
  app holds the game, its rules and its clock. The game in PicoChess rests
  unchanged: engine, clock and timers are stopped. When the mode ends, the
  current pieces are looked at once (`NEW_GAME` for the starting position, `FEN`
  otherwise), and the middle button lets the old game go on.
- Fair play is the first rule, as for Lichess: the app may be playing against a
  person. `FairPlayLock` is on, `appboard_on()` stops the analyser, the tutor and
  `analyse()`, `/channel` refuses everything that concerns a game (HTTP 409; the
  list is `APPBOARD_REFUSES` in `server.py`, new game actions of the original
  belong there too), and the browser help is locked.
- `appboard_gate_event()` sees every event first. A position goes to the app
  board; nothing in it is a command for PicoChess, so `DgtDisplay` skips its maps
  of special positions. New events of the original that start or change a game are
  refused by default; add an event to `PASSED_ON` only if it has nothing to do
  with a game.
- Lichess, a game of two players beside the chess clock, a lesson of the chess trainer and
  the app board exclude each other, and say why. All of them use the one `FairPlayLock`.
- A board that needs the Bluetooth adapter itself is refused
  (`_appboard_board_is_on_bluetooth()`). Boards with lamps get the move of the app
  through `Dgt.LIGHT_SQUARES` (`_appboard_light()`).
- A DGT board has no lamps. `appboard/moves.py` reads the move of the opponent
  from the lamps of the emulated board, because that is all an app tells a board,
  and `Message.APPBOARD` brings it to the clock and the voice. Lamps that are not
  a move are shown as squares after a short wait. Lamps show only squares, so a pawn
  is taken to have become a queen, unless the moves after it are not possible then.
- Lamps whose move was made on the board mean nothing more until the app changes
  them. Not every app switches them off, and nearly every piece could go back the
  way it came, so reading them again would announce moves that nobody has made.
  An app that lets its lamps blink gets `STALE_TIME` to stop. The same lamps again
  within `BLINK_TIME` are blinking only if no piece was moved while they were off;
  after such a move they answer it and are read anew, with the pieces as they stand
  now (`tests/test_appboard_lamps_again.py`). Before changing
  `LampReader`, think of apps that keep lamps on, blink, light one square after the
  other, or add the last move, and of a player who answers at once.
  `tests/test_appboard_habits.py` plays games with such habits.
- A program may switch all lamps off just before it lights others. That says nothing: lamps
  that come on within `CLEARING_TIME` and have a square in common with the last ones count as
  if those had never been off, also when a piece was moved meanwhile (`_before_dark`). A longer
  pause does say something. WhitePawn and the app of Chessnut are dark for 0.2 seconds between
  taking over a move and answering it.
  `Table.clears_first` gives the apps of the tests that habit.
- Some apps light the two squares of a move one after the other, or in turns. That is
  no answer to the hand, even if the hand moves something meanwhile (`_told_by`), and
  the second square may be the one on which the last move ended (`_with_other_square()`).
  A single lamp can also be a mark on a king in check (`_marked_king()`).
- Some apps keep both squares of their move lit until it is made, whatever the hand does,
  and light wrong squares besides (`_still_shows_move()`). MoveAPiece does so.
- WhitePawn and the app of Chessnut light every square on which their game and the
  pieces differ. When moves are made on the phone, these are the squares of several
  moves together. `LampReader` keeps such moves in a `Line` and says them one after
  the other, each when the one before stands on the board. Lamps do not tell what
  stands on a square, so there can be several ways to understand them. Only what all
  ways have in common is said, and every new picture has to fit the line with a few
  moves more or less; otherwise the squares are shown. No move is said either while
  another piece stands on the square that it starts from: that one has to go first.
  Ways that nobody can tell apart yet are kept (`MOST_WAYS`): what the hand does next
  shows which one is right. A player was once 56 half-moves ahead.
- Such an app also lights the squares of moves that it has taken back. They would pass
  for its last move and a piece that goes back to where it was. `LampReader.earlier` is
  the position that the app is at then, `later` is what it has played from there, and
  `undone` are the moves on the board that have to go back. Until the pieces have
  followed no move is said, only the squares are shown, in the order in which the moves
  were made: with only the answer taken back, the app would take the player's move for
  a new one. What the hand does meanwhile is no move either, and no new game that starts
  with it: taken for one, it would cost the right to castle and the moves before it.
  Moves that a hand has taken back may still be in the app; they are a guess
  (`_perhaps`) until its lamps show them.
- `_mirrors` means that the app has lit all differences before: it was two moves ahead, or
  its lamps have followed the hand (`_answers_hand()`). `_goes_dark` means that it lights
  nothing when there are none. With both (`_shows_all`), a square that differs and is not
  lit proves that the app has another position. Lamps on the last move mean then that the
  app does not have it: it was taken back there (`LATENCY`), or, if nothing has shown yet
  that the app has it, it was not taken over from the board within `TAKEOVER_TIME`. That
  the other side is to move is the last thing to think of. An app that only lights the
  last move as well looks the same while it is ahead. Its next lamps fit nothing else, and
  `_read_two_moves()` then forgets that it was taken for such an app.
- Pieces come back to where they were, above all in endings, so the same lamps can mean
  that moves were taken back or that new ones were made. What takes the fewest changes
  counts (`_leads_back()`), and more than a move and its answer are only taken for undone
  in the app if no new moves explain the lamps. A phone is quick: both moves of a pair are
  often taken back while the hand is still making the second one
  (`tests/test_appboard_meanwhile.py`).
- The squares of the last two moves can mean that both were taken back, or that a piece
  of the app goes back and the last move of the player is lit as well. Only some apps do
  that. So it counts as taken back until the app has shown this habit
  (`_adds_last_move`), but not in the first moment after the move, nor for a single lamp,
  which may be the first of two.
- An app can begin with an opening book or a ready-made position. The clock says
  "position?" then, and somebody sets up the pieces. Nothing is guessed meanwhile, although
  many changes look like moves. Once an app that lights all differences has gone dark, the
  pieces on the board are the new position (`Pieces.AGREED`). `_agreed_on` holds what they
  were like in that moment, until a move is made or said. Nobody knows whose turn it is
  (`turn_known`): lamps that fit moves of both sides are only shown as squares
  (`_other_side_may()`). Lamps that are older than the pieces of such a position are not read
  as a move before nothing has changed for `LATENCY`: the app may switch the last one off a
  moment after the piece has come. `tests/test_appboard_set_up.py` and the evening game in
  `tests/appboard_records.py` are about that.
- When the phone disconnects (`app_left()`), only the position is kept. The next app may
  have other habits.
- `AppBoard.take_over()` asks an app for its position where no real pieces have to be
  moved (test program, page). `PositionFinder` shows it other pieces on the lit squares
  until all lamps are off. No try may look like a legal move, or the app would play it.
  The reader never sees the tries. Lamps on corners and a board that only knows occupied
  squares do not tell enough for that.
- What such an app shows may be about pieces as they stood up to `LATENCY` ago, so for
  that long the squares of the last move may be lit beside the next one. That value was
  found by measuring: with a longer one, late lamps of an app that blinks pass for new
  moves when somebody plays blitz. Both apps need up to 1.2 seconds to take over a move
  from the board and light its squares until then. This is never a move of the app, not
  even back.
- The search for the ways runs in the shared event loop, several times for each
  picture. Keep it quick (`MOST_CHANGES`, `MOST_WAYS`): a Raspberry Pi 4 needs five to six
  times as long as a PC. All searches of one `look()` share `MOST_TRIED` positions, about
  half a second there. A `Step` keeps the position after its move, so that long lines are
  not played through again for every picture.
- Hands make mistakes: a wrong square, an illegal move, a second try, everything
  back. Some apps then light what is wrong on the board. Such lamps are never read as
  a move (`_corrects()`), nor are lamps that are older than the last move on the
  board. The move that the app has shown stays wanted until the right piece stands on
  the right square, and the left button of the clock brings it back meanwhile
  (`instead` in `Message.APPBOARD`). Random games in which many moves go wrong at
  first, or are taken back, found all of this; play some after a change
  (`TestWholeGames` in several test files, and scripts that are not part of the
  repository).
- A real Pegasus switches its lamps off by itself when a piece leaves or reaches a
  lit square, and apps rely on that: some never switch them off, others light them
  again after every report. The emulation does the same. It reports no lamps with
  `Lights.brief` set, which means that the board did it and not the app. For an app that
  lights all differences they are still on (`look()`), until it switches them off itself,
  which counts although nothing is lit any more (`set_lights()`).
- A Pegasus tells its app only which squares are occupied, one square after the other, and
  those that became empty first. An app that lights all differences can only light what it
  knows of (`Lights.occupied_only`, `shows_rest()`): of its own capture just the square
  that the piece leaves. That may mean anything, so a new capture is only shown as squares
  then. Dark lamps mean nothing there while a piece is in the hand (`_half_made()`). When
  the board has switched the lamps off because of a piece and the app lights them again,
  it has answered that piece.
- The lamps of a Millennium are on the corners of the squares, and all those of f6 belong
  to f5 or f7 as well. To ask whether lamps show nothing but some squares, use
  `shows_only()`. That the lamps are among those of the squares is not enough: f2-f3 would
  pass for a part of f2-f4.
- Commands from the page and the clock run one after the other. `MainLoop` starts a
  task for every event, and switching on or off takes a moment each.
- `appboard/clock.py` (`AppBoardClockMixin`) owns the clock while the mode is on:
  it always shows the last move or how things stand, and the whole clock menu is
  replaced by a small one of its own. Lever and middle buttons do nothing.
- Texts live in `appboard/texts.py`: clock texts in four lengths, reasons and
  answers in English and German, and what the voice says to some of them (`CLIPS`).
  Tests keep them in step with the code.
- `--app-board` switches the mode on at the start, `app-board-announce` keeps how
  moves are announced.

Tests: `tests/test_appboard*.py` and `tests/test_install_appboard.py`. The phone in
`tests/appboard_phone.py` follows what real apps are known to send.
`tests/appboard_records.py` holds what real apps have said, written down by the test
program. Take the habits of apps from such records and add new ones; what was only
imagined had missed the most common habit. `Mirror` in `tests/appboard_table.py` is an
app that lights all differences, `Guide` one that guides the hand to its move like
MoveAPiece. Let their stories run on all three boards (`ALL_BOARDS`): lamps on corners,
lamps that go out by themselves and a board that only knows occupied squares have led to
mistakes of their own.
The radio tests need Bumble (`test-requirements.txt`) and are skipped without it.
`test_appboard.py` notices when any of the hooks in the upstream files is missing
(`HooksTest` holds those that no other test needs). When it fails after a merge from
upstream, put the hook back; do not adapt the test.
`python -m appboard.tryout --check` shows each board for a moment on a real
adapter; without `--check` it offers a virtual board, which is the quickest way to
find out whether an app works.
