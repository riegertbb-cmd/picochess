# Chess clock on the display (fork feature)

The package `chessclock/` is a chess clock for two players. It is meant to
replace the DGT 3000 on request: on the display of the chess computer, with or
without an electronic board. `clockview/` shows it on the display. `twoplayers/`
lets the electronic board work it and writes the game down.

Licence: GPL-3.0-or-later, like PicoChess. Authors: Andreas Rieger and Claude
(AI by Anthropic).

## Parts

| File | What it does |
|---|---|
| `chessclock/settings.py` | What a clock is set to: `Side`, `Method`, `Period`, `ClockSettings` |
| `chessclock/core.py` | `ChessClock`: the only place where time is calculated |
| `chessclock/presets.py` | Settings 01 to 18 and 22 to 24 of the DGT 3000, the times of the PicoChess menu, plain-word labels (English, German) |
| `chessclock/store.py` | `ClockStore`: the state in a file that survives a crash or a power cut |
| `chessclock/service.py` | `ClockService`: the clock inside PicoChess' asyncio loop |

The package imports nothing but the standard library.

## Using the clock

Open **Chess Clock** in the System menu of the web page (or Display, Clock
Only, Chess clock for two players), or the address `/chessclock`. It works
without a board and on any device of the network; on the kiosk it fills the
display. Without an electronic board PicoChess goes on beside it. With one, the
board belongs to the two players while their game is under way, see "The
electronic board".

From another device a press, Start, Pause and Continue need no password.
Everything else (time control, corrections, a new game, sound) needs an
administrator who has signed in, like the settings of PicoChess, see
[accounts.md](accounts.md). On the
computer itself nothing is asked.

- **Before the start** choose the time control. Black taps their own side; this
  starts the clock of White and puts Black on that side. With different times
  for the two players the colours stay. "Start" starts the clock of White.
- **In the game** each player taps their own side after the move. "Pause" stops
  both clocks; only "Continue" starts them again. The way back to the board is
  shown while the clock stands, so that a hand that slips does not leave it.
- **In the pause** times (1 s to 2 min) and move counters can be corrected, and
  the side to move changed.
- **Keyboard**: left and right Shift, arrow keys or A and L press the two
  sides, space is pause and continue, Enter starts.
- **Sound** (played by the computer of the clock): never, when a time is up
  (factory setting), or as the DGT 3000 does it (10 s before, each of the last
  5 s, and at the end; also before a period that ends at 0.00). The three
  levels of the volume are parts of the volume of the computer, which is set as
  the voice volume of PicoChess: with that at 0 the clock is silent as well.

The clock keeps its state in `chessclock.json` and the view its settings in
`chessclock-view.json`, both beside `picochess.py`; the game under way on the
electronic board is in `chessclock-game.json`. After a restart or a power
cut the clock comes back paused.

## The electronic board

With a connected board the game is written down with its times. The players press
the clock as usual, or, if they choose so, it switches by itself as soon as a move
stands on the board. No engine works meanwhile and nobody gets a hint: the board
only records.

Set the pieces up and start the clock. That is all; the sheet "Game" (German:
"Partie") says beforehand whether the pieces stand ready. The board may stand
either way round (a Certabo Sentio and a Novag Citrine cannot tell that way).

- **What the board does** is chosen in that sheet: write down only (factory
  setting), switch the clock and write down, or nothing. The choice is kept.
- **While somebody plays against PicoChess** the board belongs to that game. The clock
  says so and is pressed by hand ([who controls a game](accounts.md#wer-die-partie-steuert)).
- **A piece in the air** or a move that cannot be: after 6 s a line on the page
  names the squares, until the board shows a legal move. The clock runs on.

Write down only:

- **The players press the clock**, as they do without a board. It switches at
  once, whatever stands on the board, and the board never changes the clock
  (except that it stops at the end of a game, see below).
- **A press that was forgotten**: the time of that player runs on, as with any
  chess clock. When the opponent replies all the same, both moves are written
  down; the clock is right again after both have pressed, one after the other.
  They may as well play on: with the next press after a move, clock and board
  agree again. The moves without a press have no time in the PGN then.
- **A reminder** can be switched on in the sheet "Game" (factory setting: off):
  "The clock was not pressed" appears when a move has stood on the board for 10 s,
  until the press.

Switch the clock and write down:

- **A move counts from the moment it stood on the board.** What the board and
  the program need after that to be sure of it is given back. A move made just
  before the time is up saves the time, if it still stands there: a flag
  therefore waits 0.3 s, or up to 1 s after a press by hand, which counts as the
  moment of the move. A piece that only touched a square and is in the hand when
  the time is up has not moved.
- **Nobody needs to press.** Pressed out of habit after the move, the clock
  ignores it. Pressed without a move, it says that the board shows none; pressed
  a second time within 10 s it believes the player and goes on by hand, without
  the board, until the end of the game.
- **A move that was not finished.** A piece picked up again within 3 s after the
  clock was switched, and put on another square or back: it is as if the clock had
  not been switched, however long the piece was in the hand. Later, a move taken
  back goes out of the record, the player is on the move again, the move counters
  go back and a bonus is taken off again; the time used stays used.

At the end:

- **Mate, stalemate, too few pieces** stop the clock and the page asks for the
  result, as of the moment of that move. The program never enters one by itself.
  "Continue" goes on.
- **The pieces set up again** while the clock runs: it stops and asks for the
  result. What looked like moves on the way home is taken out of the record.
- **Result and names** are entered in the sheet "Game", names from a device with
  a keyboard. On another device only an administrator may do that.
- **The record**: `games/last_clock_game.pgn` is the last game,
  `games/clock_games.pgn` all of them. A game goes to the collection when the
  next one is prepared, with `[%clk]` (time left) and `[%emt]` (time used) of
  each move. "Look at it in PicoChess" loads it there, to go through it with an
  engine. That works only after the result was entered; a game that somebody has
  looked at goes on by hand only and is not written on.
- **"Continue" after a result** keeps the result until the next move.
- **After a restart** the game is still there. Press "Continue" with the pieces
  standing as before. The page works some seconds before the rest of PicoChess;
  the board joins in as soon as it is ready, also when the clock already runs.
- **"Continue" while PicoChess has the board** (the pieces were set up again,
  perhaps for a game against the engine) takes it only if it shows the position of
  the game; otherwise the page says so and the clock is pressed by hand.

While they play, PicoChess refuses whatever would need the board (a new game,
another engine, Lichess); the clock on the table shows "zu zweit" or "for two".
The other way round the clock is pressed by hand while Lichess or an app has the
board. A game against the engine that was under way rests; it does not go on
afterwards. When the game is over PicoChess takes the board back as soon as the
pieces are set up. A pause that nobody comes back from ends it after 30 min.

| Board | How a move is dated |
|---|---|
| DGT (USB, Bluetooth) | at the change of the last square |
| Chessnut, Millennium (ChessLink), Certabo, iChessOne | at the first report of the position, before the 0.2 to 0.4 s in which the driver waits |
| Certabo Sentio (*) | when the driver has understood the move; it knows no pieces, so the page asks what a pawn becomes |
| Novag Citrine (*) | when it reports the move; it reports moves, not positions |

Limits: what a board needs before it reports anything (Bluetooth, its own
scanning) is not known and not given back; with the boards marked (*) a move
just before the time is up is lost unless the player also presses. A Certabo
keeps the chips of its pieces over a restart. A Citrine takes the pieces to be
set up when it is switched on, so after a restart in the middle of a game the
clock goes on by hand, and it may stop once more ("Continue"). A new game asked for on the main
page looks on a Citrine like pieces set up: "Continue" goes on. Only games from
the usual starting position are written down.

| File | What it does |
|---|---|
| `twoplayers/feed.py` | What the board showed and since when; the drivers write into it |
| `twoplayers/follow.py` | Which moves lead from one position to the next |
| `twoplayers/record.py` | The game, its PGN, the files |
| `twoplayers/table.py` | Clock, board and game together: when a move counts, a press, a mate |
| `twoplayers/host.py` | PicoChess steps aside and comes back; the functions behind the hooks |

The unit tests use a simulated player and board. Beside them whole games were
played with the real program and all these boards simulated at the level of their
connection; that rig is not part of the repository. Not yet tested with a real board.

## Classic clock with hands

"Sound & look" (German: "Ton & Aussehen") offers a second look beside the
digital one: a wooden case with two dials, a red compass star
at 3 o'clock of each dial that steps on to the right with every second of the
running side (large enough that the hands never hide it), and a red flag. It is
drawn by the page itself; it carries no name and no mark of a real clock. No
pushers are drawn: the lever sits on top of the case and works this view as it
works the digital one (see "The lever of the case"); without a lever, tap a half.

- **The time is up at 6 o'clock.** 5 minutes start at 5:55, 1 h 30 at 4:30.
  The hands of a side go on after its flag, as on a mechanical clock.
- **Flag**: it hangs from a pivot at the outer edge of the white dial, left of the 12.
  5 minutes before every full hour the tip of the minute hand catches it from
  the left and lifts it; until then, and for the first moments, the hand passes
  behind it. Then the flag lies on the tip, which slips out at the step in the
  flag exactly at the 12. Pivot and length follow from those 5 minutes, the angle from where the
  hand is (`swing()` in `analog.html`).
- **Time forfeit**: only the fall that means a time is up is marked, with a red
  ring and plate and the gong. The fall of the other side's flag, if its time
  is up too, gets neither, so it stays clear who was first. Red can be switched
  off; the fallen flag and the sign on the plate remain.
- **A fall that the game goes on after** (the end of a period of DGT 06/08 or
  of an own setting with several times) gets no gong and no red: the flag
  falls and the clock runs on. A period with a number of moves is not shown by
  hands at all; in the digital view, running out of time before those moves
  are made is a forfeit.
- **Only fixed times.** With a bonus, a delay or a period that ends after a
  number of moves the digital clock is shown, whatever look was chosen. While
  the clock with hands is chosen, "Time control" offers from the same list only
  what it can show: DGT 3000 options 01 to 09 and the times of PicoChess
  without bonus, and own times without bonus or delay. Fischer, Bronstein delay
  and US delay (DGT 10 to 18 and 22 to 24) are left out: hands cannot show
  what a move adds or waits. To play them, choose the digital clock.
- **Further periods**: a whole number of hours does not move the hands, its end
  lies that much later on the dial (7 o'clock after a further hour). The rest
  of a period turns the hands back at the control, as an arbiter does with a
  mechanical clock, so that a flag falls at its end too: in DGT 06 (2 h + 30
  min) they go back from 6:00 to 5:30. The hands of both sides are turned
  then; those of the other side glide, as when set by hand.
- **Set hands** (German: "Zeiger stellen"), before the start or in a pause
  (then after a question): turn a minute hand with a finger, in full minutes,
  or use the buttons -10, -1, +1, +10 (exactly so many minutes more or less, within 1 to 600),
  the quick times (before the start only), or "Both like White".
  While turning, the plate shows how much time that is. A time set by hand
  before the start is a setting of one period; in a pause it is a correction
  like any other. Never while the clock runs.
- **Gong**: three to choose from, or off; factory setting is the bright one. It
  has a switch of its own, separate from the tones of the digital clock, and
  there are no warnings before the end. Volume as for the other tones.
- **Ticking**: with every step of the star the clock ticks like a mechanical
  movement (made by `make_sounds.py`: three tiny impacts and the ring of a
  wooden case, tick and tock in turn, four strokes that differ a little). Only
  while a clock runs and no time is up, silent in a pause. The clock on the
  left ticks from the left loudspeaker, the one on the right from the right
  (the files are stereo with one silent channel), also with the colours
  swapped. It has a player of its own (`aplay` first), so it takes no place
  from the other tones. Factory setting: on.
- **The second of a side**: the tick sounds when that side's remaining time
  completes a second. A press rounds nothing: what was begun is kept, and the
  side ticks again when its second is full. A press brings no tick of its own.
- **Star and sound**: a player takes a moment until it is heard, so the star
  waits before it steps (factory setting 100 ms, 0 to 300 ms in "Sound &
  look"). The right value depends on the device and is set by ear and eye.
- **Switches**: ticking, gong and red can be switched off one by one.
- **Figures**: the remaining time can be shown in figures on the plate as well
  (factory setting: off). The last minute is hard to read from hands.

| File | What it does |
|---|---|
| `web/picoweb/static/js/clock-dial.js`, `css/clock-dial.css` | One dial: face, star, hands and flag. The main page draws its clocks with it as well |
| `clockview/analog.html` | What stands around the two dials, and setting the hands; included in `chessclock.html` |

`view.py` says where the hands stand (`dial`: seconds after 12 o'clock); the
page turns them there and counts no time. `suits_analog()` decides which
settings can be shown.

## The view

| File | What it does |
|---|---|
| `clockview/controller.py` | `ClockController`: commands, the lever, tones, what the views are told |
| `clockview/view.py` | The strings of the display and when they change next |
| `clockview/sounds.py` | When a tone is due; playing it with SoX (`play`), else ALSA (`aplay`) |
| `clockview/lever.py` | Reads the two pins of the lever and dates its presses |
| `clockview/rocker.py` | Two levels of the Hall sensors to "this end went down" |
| `clockview/lever_check.py` | Shows live what the sensors report, to check the wiring |
| `clockview/web.py`, `chessclock.html` | The page and its WebSocket `/chessclock/ws` |
| `clockview/make_sounds.py` | Makes the WAV files (own work, nothing taken from elsewhere) |

The page only draws. The controller sends a new state when a string changes:
once a second, ten times a second in the last ten seconds where figures are
shown, and not at all while
the clock stands. A tap carries how long ago the finger touched the glass (at
most 0.5 s is given back) and what the page showed of that side then (`seen`:
phase and number of moves). When this has changed since, the tap is left out: a
second tap by mistake, held up in the network, would count as the next move.

`/chessclock/ws` takes the commands of playing (`PLAYING` in `controller.py`),
`/chessclock/command` (POST) takes all, from other devices only for an administrator.
While the clock stands the page asks every second whether the connection lives
(`here`). After 5 s without an answer, or 3 s without news of a running clock,
it says "No connection" and connects anew. With `here` it also says whether the
hands are being set on it (`setting`); the server believes that for 3 s, so a
page that fell silent does not hold the lever.

A clock in a pause without a command for 30 min, or one that has run on for
30 min after the time of the side to move was up, was left behind and no longer
holds back updates of the appliance.

## The lever of the case

Two Hall sensors report which end of the lever is down. Switch it on once in the
sheet "Sound & look" (German: "Ton & Aussehen"), under "Lever of the case". The
sheet then shows live which end is down, or why the lever cannot be read. It is
off from the factory, because on a computer without a lever the pins may serve something
else. On another device only an administrator may switch it.

"The signal does not come to rest" means a loose contact, a magnet that is too far
away or a disturbance. Check the wiring and the distance of the magnets. Presses count
all the same.

The lever works the clock with figures and the one with hands alike. Its end
stays down, so the clock of the end that is up runs next:

- **Before the start** the first press starts the clock of the other end, whose
  player becomes White. Both keep the times of their seats. If the lever is
  already down at the end of Black, tap "Start" instead.
- **In the game** every press ends the move of that end. A press out of turn
  changes nothing.
- **In a pause** the lever chooses who is on the move, which the page shows at
  once. No move is counted.
- **While the hands are being set** before the start it starts no game, and the
  page says so. Tap "Done", then press.
- Before the start and in a pause it works only while a page shows the clock, so
  that a lever moved in passing does not start a clock that nobody sees.
- Where the lever stands when PicoChess starts is not a press. When it does not
  fit the side to move (after a restart, or a correction on the page), press it
  once in the pause. In a running game move it away and back.

| Pin | GPIO | Use |
|---|---|---|
| 29 | 5 | left sensor, pressed is 0 |
| 31 | 6 | right sensor, pressed is 0 |

Each signal has 10 kOhm to 3.3 V, never to 5 V. The internal pull-up is switched
on as well, so a cable that is off reads as "no end is down". No other part of
the device uses these pins: the WM8960 Audio HAT takes GPIO 2, 3, 17, 18, 19, 20
and 21 ([Waveshare](https://www.waveshare.com/wiki/WM8960_Audio_HAT)), the Touch
Display 2 takes only 5 V and ground
([Raspberry Pi](https://www.raspberrypi.com/documentation/accessories/touch-display-2.html)),
the fan GPIO 14 or, with four wires, GPIO 12.

To check the wiring and the adjusting screws, watch the sheet of the page (the
first press starts the clock behind it; pause it and set it anew afterwards), or
switch the lever off there and run in the folder of PicoChess:

```
venv/bin/python -m clockview.lever_check en
```

It prints every change with its time, counts the presses and names what looks
wrong (`de` for German).

`clockview/lever.py` asks the kernel for the edges with the library
[gpiod](https://pypi.org/project/gpiod/) (LGPL-2.1-or-later). They arrive in the
event loop, without a thread, and carry their moment on the clock of
`time.monotonic_ns()`. A press counts when the position has held for 5 ms and is
dated back to the first touch, so neither this, nor a contact that bounces, nor
a busy PicoChess takes time from a player. Before every command and before a
flag falls, waiting edges are read first and a press that has not held for 5 ms
yet counts at once: a press made before zero or before "Pause" is a move with
its bonus, one made after zero is too late. Both sensors at once are a fault and
no press. The first end seen down is where the lever stands, also when the cable
is plugged in later. More than 1000 edges in a second are no lever: the pins are
given back and the sheet says so.

The user of PicoChess has to be in the group `gpio`. The first user of Raspberry
Pi OS is; the appliance adds its user. The library is installed on Linux with a
64-bit kernel (`requirements.txt`). Without it, on a PC, a Mac or Windows, the
sheet says why there is no lever and the clock works as before. The pins of the
Raspberry Pi 5 are known to the program, but were never tried.

Tested with pins simulated by the Linux kernel (`gpio-sim`), not yet with real
sensors.

## How the time is calculated

`ChessClock` reads no clock and has no timer. Every command gets the moment it
happens at, in nanoseconds of `time.monotonic_ns()`, and the state is worked
out from the last command and the time passed since. Whole numbers only.

- A press stops one side and starts the other at the same nanosecond. Nothing
  adds up over hours, however late the program handles a press.
- What the clock does by itself (a period ends, a flag falls) happens at its
  exact moment, even if nobody looked then. `poll(now)` returns these events,
  `next_event_ns()` says when the next one is due.
- `snapshot(now)` changes nothing. Any number of views (digital, analogue)
  read the same state.
- Moments never go back; an earlier one counts as the last one given. Because
  reading changes nothing, a press may carry an earlier moment than "now" as
  long as no later command or `poll` came first. That is how a board gives the
  player back the time it needed to be sure of a move. `ClockService` therefore
  calls `poll` only when the clock has something to do, not at every wake-up.
- A command that raises `ValueError` (a value that cannot be) leaves the clock
  exactly as it was: nothing is half set, and what the clock did by itself up
  to that moment is reported by the next command or `poll`.

```python
from chessclock import ChessClock, Side
from chessclock.presets import dgt_preset

clock = ChessClock(dgt_preset(10).settings)       # 3 min + 2 s per move
clock.start(now)                                   # White's clock runs
clock.press(now, Side.WHITE)                       # White has moved
view = clock.snapshot(now)                         # view.side(Side.BLACK).main_ns ...
```

## Rules

As on the DGT 3000 unless said otherwise. The options 01 to 18 and 22 to 24 in
`presets.py`, the factory settings of freeze and the rules below were compared
with the English manual of the DGT 3000 (DGT, "DGT 3000 manual", option list
and descriptions of the options; read on 2026-12-25 in the copies at
`fpx.pt/web/files/formacao/Manual-DGT3000.pdf` and
`swisschess.ch/tl_files/ssb/srk/manuals/clocks/DGT-3000-qg-en.pdf`). Only the
facts were taken from it, no text.

- **TIME**: the time runs down.
- **FISCHER**: the bonus of the first move is on the clock from the beginning;
  the bonus of each further move is added when the move before it is completed.
- **DELAY** (Bronstein) and **US_DELAY** count the same: a move first uses its
  delay, then main time; an unused rest of the delay is lost. The snapshot gives
  `main_ns` and `delay_ns` separately; `display_ns` is their sum (the DGT 3000
  shows DELAY that way, US-DELAY in a field of its own).
- **Periods**: up to eight. A period with `moves == 0` ends when a clock in it
  reaches 0.00, and then for every side that is in it (DGT 3000). The side that
  reached 0.00 is kept as `period_flag`. A period with `moves > 0` ends for each
  side by itself after that many moves; reaching 0.00 before is the end.
  A side that enters a FISCHER period at 0.00 from another kind of period gets
  the bonus of its next move together with the time of the period (manual:
  the bonus is there for the first move of a Fischer period).
- **Zero**: the time is up when it reaches 0, not after. A press at that very
  nanosecond is too late.
- **Flag and freeze**: the first side whose time is up for good gets the flag,
  a second one gets none. With `freeze` the clock stops there and accepts only
  a correction or a reset. Without it the game goes on, the side stays at 0.00
  and `overtime_ns` counts what it goes over. Factory setting as on the DGT
  3000: on for FISCHER and DELAY, off for TIME and US_DELAY.
- **Pause, corrections**: `pause`/`resume`; in a pause `set_time`, `add_time`,
  `set_moves`, `set_period` and `set_turn` (a press was forgotten: the move goes
  to the other side without a move being counted). Each correction is kept in
  `corrections` for the game record. Time given to a side whose time was up
  takes its flag back.
- **Sides**: commands take `Side.WHITE` or `Side.BLACK` and nothing else. A
  colour of python-chess is refused, because `chess.WHITE` is `True`, which as
  a number would mean Black here; `Side.from_chess()` converts.
- **A press that was none**: `retract()` takes the last press back as long as the
  other side has not moved and nothing else has happened. The time since goes to
  the side that pressed, as if it had not. The board uses it for a move that was
  changed at once.
- **Move counter**: one press is one move. With a board the caller presses for
  real moves only. `set_moves` shifts the moves of the period by the same
  amount, so a period still ends with the same move of the game. After a
  correction downwards past the beginning of the period `period_moves` is
  below 0: so many more moves are to be made in it. After a correction upwards
  past the end of the period the next press enters the next period and the
  moves beyond the end count there.
- The clock never decides a game.

Assumptions where the manual is silent; they only concern own settings:

- A delay period entered at 0.00 from another kind of period gives the side on
  the move the delay for the move under way.
- A side that reaches 0.00 before it has made the moves of its period has used
  up its time for good (the DGT 3000 has such periods for FISCHER only and
  does not say what it does then).

Both are to be compared with a real DGT 3000.

## Saved state

`ChessClock.to_dict(now)` gives plain values that do not depend on the system
clock; `ClockStore.save` replaces the file as a whole (write beside it, fsync,
rename). `ChessClock.from_dict` brings a clock that was running back **paused**,
with `restored` set until it is resumed. A file that cannot be understood is
set aside as `<name>.bad` and the clock starts fresh.

`ClockService` saves after every command (not more often than every 0.5 s) and
every 5 s while a time runs down (not after it is up: a clock left behind must
not write to the card for ever). A power cut therefore costs the side to move at
most about 5 s on the saved clock.

Use one `ClockStore` for a file. It numbers the states (`number()`), so that a
save that arrives late never replaces a newer one, whichever service it comes
from.

## Listeners

`ClockService.subscribe(listener)` calls `listener(event, snapshot)` in the
event loop. A listener may give the clock a command; what that command does is
told after the event being told, to all listeners in the same order. The last
snapshot a view gets is therefore the latest state. A listener that answers
every event with a command is stopped after 1000 events (they are dropped and
logged).

## What comes later and where it fits

- **Not on the display yet**: own settings with several periods and names, the
  change of a period by hand, a list of the corrections.
- **More modes** (hourglass, time per move, gong game, stopwatch, byo-yomi) are
  further values of `Method`. Each needs its rule in four places of `core.py`:
  `_begin_move` (what a move starts with), `_advance` (whom passing time is
  taken from), `_reached_zero` (what happens at 0.00) and `press`.

## Tests

`venv/bin/python -m unittest tests.test_chessclock tests.test_clockview tests.test_lever tests.test_twoplayers`

The tests need the standard library only and were also run with Python 3.11
and 3.12 (`python3.11 -m unittest tests.test_chessclock`); the automatic checks
on GitHub use one version. `asyncio` differs between these versions where a
task is cancelled, which is what `close()` does.

Besides tests of each rule there is a second clock, `tests/chessclock_reference.py`,
written the slow way: it takes one tick off one clock at a time. Random games
(presses, pauses, corrections, commands with values that cannot be, restarts
after a "power cut") run on both, and the states must be equal after every
step. After every step the state must also be one that can be saved and read.

`tests/test_twoplayers.py` plays random games on a simulated board: slow and
fast hands, pieces pushed or lifted, captures and castling in every order, slow
reports, the board turned round. Every move must be read and every nanosecond
be taken from the right side.
