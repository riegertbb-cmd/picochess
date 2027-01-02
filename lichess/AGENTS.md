<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Picochess Lichess Agent Notes

These rules belong to the root [`AGENTS.md`](../AGENTS.md) and apply wherever its code is
touched, also outside this folder.

## Lichess Online Play (Fork Feature)

This fork can play games on lichess.org from the board through the Lichess
Board API. The user guide is [`docs/lichess.md`](../docs/lichess.md). The code is
the `lichess/` package plus small hooks in upstream files; keep those hooks
small, because upstream is merged into this fork by merge commit.

- `lichess/http.py` is a minimal asyncio HTTP client, `lichess/session.py`
  talks to Lichess and reconciles the server's move list with the local move
  stack, and `lichess/host.py` (`LichessHostMixin`, mixed into `MainLoop`)
  connects the session to PicoChess. Everything runs on the shared event loop;
  do not add threads or blocking HTTP libraries.
- Use the Board API only (`/api/board/...`, `/api/stream/event`, scope
  `board:play`). Never call the Bot API: upgrading an account to a bot account
  is permanent. A test asserts that no `/api/bot` path is requested.
- Fair play is the first rule. While Lichess is switched on, with or without a
  running game, no engine may search or analyse and no hint may reach the
  clock, the browser or the voice. `FairPlayLock` in `uci/engine.py` refuses
  `UciEngine.go()` and `UciEngine.start_analysis()` for every engine instance,
  including both PicoTutor engines. `online_mode()` is true, so the existing
  online gates (no book, no tutor, no takeback) apply. `lichess_blocks_event()`
  refuses engine, mode, position, takeback and tutor events. The web server
  returns no book moves, and `app.js` stops browser Stockfish and games-database
  lookups. Switching Lichess off during a game ends that game first (`lichess_leave()`). Any new feature that
  shows chess knowledge must respect this lock.
- The Lichess server owns the position, the clock and the result.
  `PicochessState.server_clock_provider` makes `start_clock()` take over the
  server times and keeps the clock stopped while the server clock is not
  running for the side to move, and as long as there is no game: the board may
  still finish the last move of the engine game that Lichess has ended. Do not
  let the local clock decide a Lichess game on time. `ModeInfo.online_mode`
  prevents that and has to stay True while Lichess is on; `switch_online()`, which
  every `NEW_GAME` calls, and the `NEW_ENGINE` handler set it to
  `lichess_online(self)`, not to False.
- Opponent moves enter the normal flow as `Event.BEST_MOVE`. The player's own
  moves are sent from `think()`, which returns early instead of searching.
  A game that ends on the board is announced by the normal move flow, except
  for the player's own final move, which `lichess_game_finished()` announces.
- `LichessSession._reconcile()` sends a local move only when it is certain that
  it was made in the running game. Moves that were on the board before the game
  was attached are replaced by the server position, even if they would fit.
  When the server's move list loses moves (a takeback),
  `_forget_exchanged_moves()` clears what was sent and announced, because the
  next move can have the same number or be the same move. A move that got no
  answer is repeated. A refused move is judged by the present state of the game
  only, for which the game stream is opened anew: the first attempt may have
  arrived, or the game may be over. `_refused_at` is cleared as soon as the
  server's list has the move; the next own move would count as refused
  otherwise. One game is followed at a time: a further `gameStart` waits.
  Correspondence games, too fast games and variants are left to the Lichess app.
  A game without a clock is correspondence for Lichess, and it is what Lichess
  proposes against its computer and against a friend. `_leave_to_the_app()`
  therefore says on the clock and on the page why nothing happens. It says so
  only when such a game begins (`RUNNING_GAMES_WITHIN`), because the running ones
  are reported at every connection, and not while a game is played.
  An event that cannot be handled is skipped without ending the connection:
  Lichess repeats what is going on at every connection, so the next one would
  end the same way. A game whose stream is refused or not understood
  `REFUSED_STREAM_LIMIT` times in a row is given up (`_give_game_up()`); with
  the game kept, Lichess could never be switched off again.
  After a takeback only a board that has followed (`_install()` checks the
  local position afterwards) may send moves again; if the setup failed, the
  move that was taken back must not be sent as a new one.
- The host knows which Lichess game the board holds (`_lichess_board_game`).
  `lichess_install_position()` for that same game is a correction inside a
  running game (takeback, refused move): it sets `state.game_declared` while
  the `SETUP_POSITION`/`NEW_GAME` handler runs, so that the handler neither
  announces nor saves the game as aborted, and clears it afterwards. For
  another game the moves on the board are from before it: they end under the
  PGN names they were played with, and the new names are published only after
  the handler (`_lichess_apply_setup()`).
- `_lichess_apply_setup()` never relies on what the last game left behind: it
  sets `legal_fens` itself (they are empty after a game with Black), says the
  colour at every new game, and takes over the clock. The player's own time
  control is remembered when Lichess is switched on (and when the player
  changes it between games) and is restored by `lichess_disable()`.
- The colour of a Lichess game is said once and after the time control. The
  time text (`N00_oktime`) does not wait for its turn on the clock and deletes
  waiting texts, so a colour shown before it is lost. The `NEW_GAME` handler
  turns the board to White and says so; `lichess_install_position()` therefore
  turns it quietly beforehand when the handler has no unfinished game to save,
  and passes the colour the board had to `_lichess_apply_setup()`, so that a
  correction inside a game says no colour at all.
- While Lichess is on, `picotutor_mode()` is false: the tutor is told of no
  move and no new game. `_lichess_apply_setup()` calls `picotutor.newgame()`
  for a game that is new on the board, because `evaluated_moves` of the last
  engine game would otherwise be written into the PGN of the Lichess game (they
  are matched by move number, move and turn only). `lichess_disable()` puts the
  tutor on the position of the board before its analysis may run again.
- Before the result of a finished game is declared, `lichess_game_finished()`
  adds the server's moves that never reached the board (an announced opponent
  move that was not executed), so the saved PGN is the game that was played.
  It only does so when the local moves are a prefix of the server's. An own move
  that was on its way when the opponent resigned or the time ran out never
  counted at the server and is taken off again before the game is saved.
- A game can end at the server by a move of the opponent that the player never
  makes on the board (mate, then the pieces are set up again). The host keeps
  that game in `_lichess_open_end`; `_lichess_close_open_end()` adds the moves
  and announces the end before a `NEW_GAME` passes `lichess_gate_event()`,
  before the position of another game is installed and before Lichess is
  switched off. It must not await between pushing the moves and the
  announcement: a New Game handled meanwhile would announce and save an open
  game as aborted, under the names of an engine game.
- Up to two rounds of the session lie between the end of a game at the server and
  its declaration here (`_lichess_end_is_due()`). A `NEW_GAME` in between is
  dropped, or the game would be saved as aborted under the names of an engine
  game, and switching Lichess off waits for the declaration. After it
  `_lichess_begin_new_game()` fires the `NEW_GAME` when the pieces already show the
  starting position. The board has reported that position before and will not do
  it again. That happens when a game is aborted before the player's first move,
  when the pieces were set up during a network outage, or after a draw by
  repetition that leads back to the start. Without it PicoChess keeps the old game
  and does not react to the first move against the engine. With the clock menu open
  it waits until Lichess is switched off: the player is choosing the next search
  there, and a new game closes the menu.
- `MainLoop` asks `lichess_gate_event()` for every event while Lichess is on.
  A refused event shows "Lichess" and then `Message.EXIT_MENU`: a clock that
  stands keeps its last text, and the word would stay in place of the announced
  move. The same `Message.EXIT_MENU` takes off the clock what is over
  (`lichess_text_over()`): a challenge that was withdrawn or declined on the page,
  "login..." once the connection stands, "seeking" when the player stops the
  search. As long as Lichess is connecting or searching, `_exit_display()` shows
  these texts (`waiting_text_id()`) where it otherwise shows the times, so the
  clock always tells whether something is going on. A connection that is back
  (`lichess_connected()`) takes only "login..." away, and only when that was shown
  since (`login_text_is_over()`): a game may have ended during the outage, and its
  result has to stay on the clock. A `NEW_GAME` that only means that the pieces
  were set up for the running game is confirmed with "Position ok" instead.
- A refusal leaves no trace. The clock menu, a queen put on the board and the main
  page note a choice before the main loop is asked, and a choice left there takes
  effect all the same: after a refused engine every button of the clock waits for
  the new engine, after a refused mode the clock shows evaluations (of which there
  are none) instead of the times. `_lichess_forget_choice()` puts back what the
  menu and `picochess.ini` held; a further setting that Lichess refuses needs its
  line there. `MenuState.POS_READ` turns the board round before it asks, so
  `dgt/menu.py` keeps the side while Lichess is on. Events that only prepare a
  refused one (`LICHESS_FORERUNNERS`) are dropped without a word.
- Every change of the mode is refused, even to `Mode.NORMAL`, which it is already:
  the handler stops the clock and takes the side to move for the player's colour,
  so that the opponent's next move would never be announced.
- An event that passes and stops the clock on the table (`Event.SAVE_GAME`) has to
  call `clock_stopped()` of the session, whose next round starts the clock again:
  time goes on at the server. `Event.PICOCOMMENT` with a `PicoComment` is a setting
  of the tutor and refused; with a text it only makes the voice say "ok" to
  something harmless and passes.
- The lever of the clock and its middle button mean nothing on Lichess.
  `dgt/display.py` asks `lichess_is_on()` (`lichess/texts.py`, fed by the same
  status as the clock menu) before it acts: the lever does nothing, the middle
  button shows the announced move again. Both would otherwise delete
  `play_move` first and fire an event that is refused afterwards.
- The clock on the table follows the server through `_clock_dirty` in the
  session. It is cleared only when the host has taken the reading:
  `lichess_clock_changed()` returns False while a move or a position waits to
  be made on the board, and the session asks again; `_install()` marks the
  clock as dirty, because the handler leaves it stopped. When `start_clock()`
  starts the clock on the server's times, the provider tells the session
  (`clock_shown()`), so that no second stop and start follows a move made on
  the board. `stop_clock()` pauses for most of a second: check the board again
  after it, and do not stop a clock that stands at the server and here.
- A text with a time of its own (a notice, the last move after a button) makes the
  clock on the table start late: `Dgt.CLOCK_START` waits in the dispatcher until the
  text is over, and starts the clock on times that are up to four seconds old by
  then. While such a text is shown (`_lichess_text_is_shown()`),
  `lichess_clock_changed()` waits, and a start by the board does not count as up to
  date (`clock_shown(at_once=False)`).
- The clock menu stays open underneath whatever covers it, and the next button
  acts on the entry that nobody sees any more. In a Lichess game something can
  arrive at any moment, so nothing may hide an open menu:
  `lichess_clock_changed()` returns False while the menu is open,
  `lichess_notice()` brings the entry back (`_lichess_uncover_clock_menu()`), so
  do switching on and starting a search on the page, and so does
  `DgtDisplay._process_message()` at once when a correction of the clock that
  was already under way starts it. What stays on the clock (an announced move, a
  result, a new game) closes the menu there. So does `Message.CLOCK_STOP`: it
  shows the times, most of a second before the move or the result. Without that,
  one press of the menu button while the clock showed the opponent's move
  offered a draw. A correction of the clock stops it as well, but only to start
  it again: `set_clock_correction()` tells the display, which then leaves the
  menu open. A menu opened in that second, for example to answer the opponent's
  request for a takeback, was closed at once otherwise.
- A DGT board reports a position once, when the pieces have come to rest. A
  move that stands on the board at a moment when PicoChess cannot use it would
  wait until a piece is touched again, with the clock running at Lichess. Two
  things take it again. `_retry_early_user_fen()` in `mainloop.py`
  notices an own move that arrived while the opponent's move was still being
  taken over (the half second of `start_clock()`) and calls
  `lichess_early_move()`, which fires `Event.FEN` at once. And every round of
  the session calls `lichess_look_at_board()`: it fires `Event.FEN` once for a
  position that has stood unnoticed for `ANNOUNCED_MOVE_REST` (the announced
  move, alone or with the player's answer, for example made before the clock
  announced it because the Lichess app was open too) or for `OWN_MOVE_REST` (a
  legal own move). It only takes what `process_fen()` would accept; any other
  position is left to PicoChess' own messages. While a position is being set up
  (`set_position_ack_pending`), every placement counts as setup, and it takes
  one thing only: the opponent's next move, made in one go with a position that
  PicoChess had already asked for. An own move is not taken then. After a castling
  that was taken back the king on e1 with the rook still on f1 would otherwise be
  sent as Rh1-f1. Keep `OWN_MOVE_REST` above the
  time an own move normally needs: the clock is stopped first, which takes most
  of a second. In engine games `_retry_early_user_fen()` of the original program
  does the same since v4.4.2.
- The rounds of the session come every `RECONCILE_INTERVAL`. While PicoChess
  could not take something yet, the next round comes after `RETRY_INTERVAL`:
  `lichess_opponent_move()` or `lichess_clock_changed()` returned False, an
  announcement is on its way, or `lichess_look_at_board()` returned True. A
  move that the board could not take (a position is being set up) is offered
  again at once; `REDELIVER_AFTER` is only for a move that was handed over and
  got lost on its way.
- A position set up inside a running game (takeback, refused move) is no new
  game for the speaker. The host leaves a note with `expect_correction(fen)`,
  `PicoTalkerDisplay` reads it once with `is_correction()`. No
  `Message.TIME_CONTROL` is sent for it either.
- After a restart in the middle of a game the pieces may show the position
  before the opponent's last move. `lichess_install_position()` then sets up
  that position, and the move is announced by the normal flow instead of a
  bare "set pieces".
- Besides the unit tests there is a check with the real program: PicoChess with
  `board-type = dgt` on a pseudo terminal, against a script that speaks the
  serial protocol of a DGT board with a DGT 3000 behind it, and against
  `tests/lichess_fake.py`. It found what the unit tests could not: races
  between handlers (one task per event), texts that stay on a stopped clock,
  and what the voice says. The same was done against the real server software in
  a local container (`ghcr.io/lichess-org/lila-docker`, with its test accounts)
  and through proxies that lose, delay and cut connections. These scripts are
  not part of the repository.
- Server behaviour that the fake server cannot prove was read in the source of
  the Lichess server (`lichess-org/lila`: `GameStateStream.scala`,
  `BotPlayer.scala`, `Drawer.scala`, `Takebacker.scala`, `RoundAsyncActor.scala`,
  `EventStream.scala`, `BoardApiHookStream.scala`). Keep to what was found:
  `opponentGone` is repeated every five seconds while the opponent is away, so
  it is reported on a change only, and it expires after `OPPONENT_GONE_FOR`,
  because the return of an opponent who plays through the Board API is never
  told; `draw/yes` and `takeback/yes` answer "ok"
  even when nothing was offered, so only the game stream confirms an own draw
  offer; a game from a seek is aborted by the server when a first move takes
  longer than about 30 seconds; the streams send an empty line every 7 seconds
  (events, games) or 10 seconds (seek), and an event stream without news sends
  nothing before that, so `connected` is set as soon as the server accepts the
  stream. `tests/lichess_fake.py` follows these rules.
- Lichess compares the whole `Accept` header. Send exactly one format:
  `application/x-ndjson` for streams, `application/json` otherwise. With a list
  of formats every refusal (a play ban, too many requests) arrives as HTTP 406
  without its reason. The reason of a refused search is kept in `seek_error` and
  shown on the page; give a new one its wording in `REASONS` of `lichess/page_texts.py`
  (`{n}` stands for a number). `LichessHttpError.reason` is what the player gets,
  `message` with the technical details belongs in the log.
- The main page knows of the lock from its first moment: `server.py` writes it into
  `clock.html` (`picoWebConfig.lichessLock`), and `app.js` uses that until the first
  status arrives. When the lock begins on an open page, `app.js` empties the book
  and games tables by loading them again. Raise the number behind `app.js?v=` in
  `clock.html` with every change of `app.js` in this fork, because browsers keep the
  old file otherwise.
- An HTTP answer outside 200-299 is an error, a redirect included. Connections
  use `happy_eyeballs_delay` so that a dead IPv6 route does not block IPv4.
- Without a network a name lookup can hang for half a minute, in one of the few
  worker threads that the board, its clock and the voice need as well.
  `LichessHttp._connect()` therefore keeps all attempts waiting for one lookup and
  needs none for the address that answered last.
- A connection can be dead without a word (router restarted, new address at
  home). `STREAM_IDLE_TIMEOUT` ends a stream that skipped an empty line, and
  `_expect_news()` ends the game stream when it does not show an accepted move
  within `MOVE_SHOWN_WITHIN`. The answer to a move can get lost in the same way.
  Nothing else is done while a move is being sent, so the opponent's next move
  would wait with it: `_answer_not_needed()` ends the wait `ANSWER_AFTER_NEWS`
  after the game stream has shown the move (or the end of the game), and without
  any news the move is sent once more after `MOVE_ANSWER_WITHIN`. A dead event
  stream never shows the game that a search or an accepted challenge has just led
  to: `_expect_game()` connects it anew when nothing comes within
  `GAME_SHOWN_WITHIN`, and only `NO_GAME_AFTER` the end of a search the player
  hears that nobody was found.
  `CONNECT_TIMEOUT` is short on purpose: the system repeats a request for a
  connection after 1, 3 and 7 seconds and then not before 15, and the network
  may be back in between.
- A lost connection is tried again after a pause that doubles with every
  failed attempt. For the stream of a running game the pause ends at
  `GAME_RETRY_MAX` (four seconds): time goes on at the server, and with a
  longer pause the opponent's move was announced up to 15 seconds after the
  network was back. The event stream, which a running game does not need,
  keeps its longer pauses. After a 429 both wait a full minute, as Lichess
  asks.
- The legacy "Online engine" code paths in `mainloop.py` are left in place but
  guarded with `self.online_mode() and not lichess_online(self)`. Use the
  module function `lichess_online(main)`; tests call `MainLoop` methods on
  duck-typed stubs that have no mixin attributes.
- Exactly one of two counts at any time: the electronic board or the screen (`lichess/screen.py`). The screen counts only
  after the player has asked for it (`screen` of "on", `play_screen`). `board_type` is `NOEBOARD` then, and
  `_lichess_board_kind` keeps the board that is set. What that board reports is noted and moves nothing, and a move of a
  page passes `_lichess_screen_may_move()`. `lichess_board_problem()` tells whether the board is there. It reads the
  values of the drivers and never calls `is_connected()`; a board that is switched off behind its adapter is noticed
  by the DGT driver only. Only at the start (`at_start`) Lichess is switched on before the board has answered: the
  engines have to be locked before the first position arrives.
- `_lichess_watch()` changes nothing by itself while a game runs. A board that is gone or there again leads to a question
  (`LOST`, `WAITING`, `BACK`, `MOVING`), drawn by `lichess-view.js`; a search ends first. In `MOVING` the page names the
  squares that differ, and the board counts only when all pieces have stood as in the game for a moment. Boards in
  `KEEPS_ITS_OWN_GAME` cannot join a running game.
- After `IDLE_OFF_AFTER` without game, search and challenge Lichess switches off. A pending challenge is declined when
  Lichess is switched off. The file `running` beside the accounts brings a game back after a restart (`resume`), never
  a token in it; Lichess goes off again when that game is over by then, and the engine answers a move that was made
  meanwhile (`_lichess_engine_answers()`), or a game that was begun at once would stand still.
- `connect_anew()` of the DGT driver closes the port and lets the search begin again. It must not wait.
- While Lichess is on, the main page shows Lichess and nothing else in both looks: `lichess-view.js` (`PicoLichess`) has
  the search, "Lichess off", all questions and the check of a move before it is sent; the words are in
  `lichess/view_texts.py`. A page that belongs to somebody else shows no keys. A new key of the main page has to be hidden
  there. An end of PicoChess, of the computer or a change of the board asks `ends()`; clock and board (two queens) have
  to want it twice (`lichess_refuses_end()`). Only a page may send such an event with `dev="web"`.
- The page shows a move on the screen before PicoChess has taken it. `checkMove()` looks a moment later whether it was
  taken, or a dropped move would stand there as made while the player's time runs.
- Incoming challenges are only offered, never answered automatically. The
  session keeps the one pending challenge that the board can play (standard
  chess, clock, start position); accepting or declining happens only on the
  player's command (`answer_challenge()`), from the page or the clock menu. An
  offer of a rematch arrives as a challenge as well. Lichess does not tell that a
  challenge was accepted in the app; a game with the same id starts. It does not
  always tell that a rematch was withdrawn either (the server forgets the offer
  before it tells of it, sometimes too early): accepting answers HTTP 404 then.
- Clock texts for Lichess live in `lichess/texts.py` (English and German, in
  the four display lengths, ASCII only in the short forms). `DgtTranslate`
  resolves every text id that starts with `lichess_` there, and notices are
  sent as `Message.SHOW_TEXT("K20_lichess_...")`. Do not add Lichess texts to
  `dgt/translate.py` itself.
  Dutch, French, Spanish and Italian for every clock text of this fork (Lichess, app board,
  trainer, missing ROMs, declined draw) stand in `dgt/fork_texts.py`; a new one needs its row there
  (`tests/test_fork_clock_texts.py`).
- The clock menu has one entry `Game -> Lichess` (`MenuState.GAME_LICHESS`)
  with a single rotating item state (`GAME_LICHESS_ITEM`) driven by
  `CLOCK_MENU_ITEMS`. The submenu opens with the likely next step
  (`menu_start_index()`), and `DgtMenu.focus_lichess()` points the menu button
  at it while Lichess is on, again whenever the menu is left. Seeks from the clock
  are always unrated. `resign`
  stands last, is never the suggested step, and opens its own question
  (`GAME_LICHESS_RESIGN_YESNO`) that always starts with "no". Keep it that way:
  a resigned game cannot be taken back.
- `resign()` aborts a game that can still be aborted, because Lichess counts no
  resignation then. The other way round is a trap: the page asks whether to abort,
  the opponent moves while the question is open, and a resignation would lose the
  game. The page therefore sends `abort` after that question, and `abort()` never
  resigns.
- During a Lichess game only `Event.LICHESS` with the action `resign` resigns. It comes from
  the Lichess page, the Lichess menu of the clock and the key "Resign" of the main page
  (`game-keys.js`), always after a question.
  `lichess_handle_drawresign()` refuses every win or loss
  declared through `Event.DRAWRESIGN` (kings in the middle of the board, the
  clock's game-end menu, the main page) and still passes a draw on as an offer.
- Speakers of en, es, fr, it and nl get the Lichess and trainer notices from
  `talker/fork-voices/<language>/` (computer voices), all but `beeper`, which only
  beeps. A new notice needs its text and clip there too (`tests/test_fork_voices.py`).
- Spoken Lichess notices are optional per speaker. `PicoTalkerDisplay`
  speaks `lichess_<id>.ogg` for a `K20_lichess_<id>` text (and `control_ask.ogg`, see `gamecontrol.py`) only when the chosen
  speaker or `talker/fork-voices` has that clip (`talk_if_recorded`); otherwise
  it stays silent without a warning. Of the speakers only
  `talker/voices/de/thorsten` and `talker/voices/en/{clara,kristin}` have these clips. They
  are computer speech made by `build/make_voice.py` from `texts.txt` in that
  folder. Before making clips with another voice file, follow its licence
  chain to the end (see the README in that folder); do not commit clips from
  a voice whose chain includes non-commercial or research-only recordings.
- A speaker may have joined clips that speak several parts of an
  announcement in one go, named after the parts with hyphens
  (`knight-f-3.ogg`, `e-4.ogg`, `on-f-3.ogg`). `PicoTalker.join_parts()`
  replaces the longest run of parts by such a clip when the chosen speaker has
  it (a leading `t_` of a part is ignored) and otherwise leaves the parts
  alone. Do not put a hyphen into the name of an ordinary clip. Only
  `talker/voices/de/thorsten` and `talker/voices/en/{clara,kristin}` have joined clips; `build/make_voice.py` builds
  them from the words in `texts.txt`.
- How a move is worded is decided in `movespeech.py` only. `say_last_move()` and
  `say_tutor_move()` still return the plain words of the original; their first word
  carries the move (`as_move()`), and a speaker who has all clips that `clips()` names says
  these instead. One missing clip means words, never half a sentence. `test_movespeech.py`
  checks that every move in every style has its clips. `page-sound.js` words moves in
  the same way for the voice of the browser; change both together.
- A sentence made of several clips is one item of the talker queue, a tuple. It is played by one
  call of SoX and goes to a page as one clip: a pause of a tenth of a second between "schlägt den
  Turm" and "auf F drei" would be heard. Such clips are cut out of a whole sentence between two
  sounds; do not record them alone. The parts have to be equally loud: `even_level()` in `build/make_voice.py`.
- A speaker may have further clips for a variant, named
  `<clip>_<variant>.ogg`. `PicoTalker.with_variant()` plays it instead of the
  ordinary clip when the variant is chosen and the speaker has the clip; other
  speakers are not affected. The variants are `roschade` (`castling-voice`), `small`
  (`castling-name`) and `small_roschade`, for the castling clips of
  `talker/voices/de/thorsten`; `clara` and `kristin` know `small` only. `PicoTalker.variant` and `PicoTalker.style` are one value for all
  speakers, taken from `announcements.py` before each announcement.
- Every user of `accounts/` has a Lichess account of their own, `lichess/links.py`. A token
  is a secret: never in `picochess.ini`, a log, an exception text, status data, a page or a
  commit. It lies in `~/.local/share/picochess-lichess/`, one file for a user, outside the folder
  of the players, so that no copy of the players holds one. `/api/token/test` checks it before it
  is kept. Plain `http` is accepted only for localhost, which the tests use.
- The first way to connect is OAuth with PKCE, because the pages of PicoChess are not encrypted:
  the token never crosses the home network, and the code that does is worth nothing without the
  verifier. Only who began may finish (`asker`). A token from there is revoked when it goes, a
  typed one is not: it may be in use elsewhere.
- `lichess/web.py` decides who may do what, `links.playing` holds whom Lichess was switched on for.
  Nobody plays with the account of somebody else, an administrator neither. `may_play()` guards
  `/channel` (`LICHESS_PLAYERS_ONLY` in `server.py`); a new action there that reaches a game
  belongs in that list. Signing in or out never touches a running game.
- At the display the password of the user is asked for, unless they allow it without (`Link.here`).
  Without a name (clock menu, `lichess = true`) only such a user plays (`clock_player()`).
- Whatever lets somebody else into an account of PicoChess (another password, the setup code,
  deleting) has to drop the link (`Accounts._drop_link`), or it would lead into the Lichess account.
  A game that is running then belongs to nobody (`GONE`): only the board and the display go on with it.
  Its token is revoked when Lichess is switched off (`Links.stopped()`).
- Whatever asks Lichess before a token is kept has to notice a link that was dropped meanwhile (`_dropped`).
- "on" and "off" run one after the other (`_lichess_switching`): every event has a task of its own, and two
  at once would open two connections or release the engines while Lichess is on.
- `lichess.token` is the token of the time before that. Nobody plays with it until an administrator
  or the display gives it to a user; the file goes only after the token is saved with them.
  `read_token_file()` must not raise, whatever the file holds.
- Reasons are plain English strings returned by `host.py`, `session.py`, `links.py` and `web.py`.
  Their wording in the six languages of the page is `REASONS` in `lichess/page_texts.py`; a test fails
  when a new one has none. The answer to a command belongs to the state it was given in:
  `lichess_status_changed()` drops it with the next change of the state, or the
  page would still say "not connected" when the connection is back.
- Every `NOTICE_TEXT_IDS` entry needs a text and a clip of the speaker
  `thorsten`, so reuse an existing notice rather than adding one without clip.
- Tests run against `tests/lichess_fake.py`, a local stand-in for the Lichess
  server. Do not write tests that contact lichess.org or need a real token.
- `LichessHooksTest` in `tests/test_lichess.py` checks the hooks in the upstream
  files one by one, above all those that keep every engine out of a game. When one
  of them fails after a merge from upstream, a hook got lost on the way: put it
  back, do not adapt the test.
