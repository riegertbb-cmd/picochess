# Picochess Agent Notes

## Purpose

This file captures repo-wide architecture, design decisions, policies, and
behavioral constraints for AI-assisted work.

All AI coding assistants, including Codex, Claude Code, and GitHub Copilot,
must read and respect this file before working in the repository. Before
changing files in a subdirectory, also read and respect any applicable local
`AGENTS.md` files along that path.

Keep shared AI guidance about architecture, design, project information, and
policies in `AGENTS.md` files. Update them when those decisions change.
Start with this top-level file. Add local `AGENTS.md` files only for rules
specific to a subsystem. Keep `CLAUDE.md` and
`.github/copilot-instructions.md` as short entry points to this shared guidance
rather than maintaining separate copies of project rules.

## MCP Server For Integration Testing

The experimental MCP server lives in `mcp-server/`. Read
[`mcp-server/README.md`](mcp-server/README.md) for setup, available tools, and
limitations. Compatible AI clients can use it to inspect a running PicoChess,
play moves, and exercise game, analysis, engine, and Tutor workflows through
the same HTTP and WebSocket interfaces as the browser.
[`docker-testing.md`](docker-testing.md) describes Docker containers that run a
`noeboard` PicoChess for `aarch64` and `x86_64` for this purpose.

Consider these tools for integration testing alongside the regression checks
below. They require a running PicoChess instance; `make_move` requires
`board-type = noeboard`. With a physical eboard, moves are made on the board.
Use a test game for actions that replace or end games, overwrite save slots,
or change persistent settings. MCP checks complement unit tests and do not
replace physical board/clock testing.

## Emulated E-Boards

[`tools/dgt_bt_poc/README.md`](tools/dgt_bt_poc/README.md) describes emulated
DGT boards (USB and Bluetooth) and Bluetooth LE boards (ChessLink, Chessnut,
iChessOne) that run PicoChess's unmodified drivers in a Linux VM, amd64 or
arm64 (a Lima VM on Apple Silicon). Use them for installer, service and
eboard-connection changes; they do not cover real radio, the DGTPi clock or
Raspberry Pi kernels.

## Wayland And Artwork

Preserve the current X11 and Wayland split for retro/MAME artwork handling.

- Keep X11 backward compatible. `xdotool` remains the X11 window-control path.
  Wayland work must not break the old X11 behavior.
- The NOEBOARD XWayland and native labwc overlays are exceptions to the next
  two rules. With artwork active and a supported overlay, launch MAME with
  `-window` and let the desktop manage fullscreen. On native labwc, entering
  fullscreen uses `wlrctl`, and returning to windowed mode takes effect when
  the MAME engine restarts. Native MAME fullscreen captures the pointer and
  interferes with normal mouse and touchscreen events on the overlay.
- Otherwise MAME startup window mode is controlled by `rwindow` passed as `-window` or
  `-nowindow`, on X11 and Wayland alike: `-nowindow` starts MAME fullscreen
  (confirmed on X11). Do not add a key-based fullscreen toggle after
  startup; the old X11 Alt+F11 fallback only toggled MAME's FPS readout and
  was removed. This startup behavior must not depend on `ydotool` or
  `xdotool`.
- The runtime Retro Window toggle focuses the MAME window by name
  (`xdotool search --class mess` on X11, `wlrctl toplevel focus app_id:mess`
  on Wayland, Alt+Tab only when `wlrctl` is missing) and then sends
  Alt+Enter, MAME's fullscreen toggle. If focusing fails, the command must
  stop with a nonzero exit before any key event, so the kiosk never gets
  Alt+Enter.
- `rdisplay = true` is the guard for artwork-related window switching.
  `rwindow` only controls whether MAME starts windowed or fullscreen.
- Runtime artwork window control uses `window-control-backend` with values
  `auto|xdotool|ydotool|swaymsg|none`. Prefer that override instead of trying
  to infer too much from the service environment.
- Do not assume `picochess.service` can reliably detect a desktop Wayland
  session from environment variables alone. Avoid service-level Wayland
  changes unless there is a clear deployment need.
- `install-ydotool.sh` is the preferred helper for Wayland users who need
  runtime window switching. It may add `trixie-backports`, add the install
  user to the `input` group, and enable `ydotool.service`.
- Honor `YDOTOOL_SOCKET` when using `ydotool`, so custom socket setups can
  work without changing the default-socket behavior.
- Raspberry Pi OS Trixie defaults to Wayland with `labwc`, not Sway. Do not
  assume `swaymsg` is the default backend on Raspberry Pi.
- Local NOEBOARD artwork gestures are independent of physical scan handling.
  A deliberate web drag and return with any piece shows the current artwork.
  Only enable switching when the helper identifies both windows. The MAME
  overlay returns to the web client or advances the artwork view in place.
  Keep GTK and desktop commands outside the shared asyncio loop.
- Every physical or software `Message.DGT_FEN` carries `timestamp`, the local
  monotonic time in seconds at message creation. Use this for scan intervals
  so time spent in display queues does not affect gesture detection.
- Preserve the artwork-switch and coach/evaluation timing split:
  a board-driven switch requires consecutive changed physical scans showing
  one piece lifted and returned to its original square, with the rest of the
  board unchanged and 120 ms to 15 s between the scans. Repeated scans,
  software positions, and reconnects must not trigger the switch.
- Before the `set pieces` message is shown, a confirmed lift-and-return of any
  piece switches artwork/web, including the king. This keeps window switching
  available when the human player only has a king left.
- A king lift-and-return triggers coach/evaluation only after the user has held
  the king long enough for the `set pieces` message to be shown. If the king is
  returned before that message, treat it as an artwork/window switch instead.
- Post-`set pieces` non-king corrective lift-and-return should continue to
  switch artwork/web.

## Start Position And `NEW_GAME` Rules

Preserve the current distinction between physical eboard start-position scans
and explicit takeback handling.

- On a physical eboard, a return to the standard start position is still
  treated as `NEW_GAME`.
- This includes the case where a user takes back all moves one-by-one until the
  board reaches the start position on the eboard.
- Picochess deliberately does not use ply-counter logic to distinguish
  “last takeback back to start” from “user reset pieces for a new game” on the
  eboard path. Do not add that complexity unless the policy is intentionally
  changed.
- Explicit takeback from the web/menu path remains normal takeback even when
  the move stack becomes empty; it does not fire `NEW_GAME` just because the
  game returns to move 0.
- Takeback to a non-starting base position remains normal takeback and must not
  fall through to `NEW_GAME`.
- Start-position restore guards for lift-and-return and post-`set pieces`
  correction must continue to route through `Event.FEN` so same-position
  handling, including artwork/window switching, is preserved.

## DGT Takeback Play-Mode Rule

Preserve the existing physical DGT eboard takeback behavior.

- Physical eboard takeback may be repeated for any number of plies.
- After a physical takeback sequence, Picochess may infer play mode from the
  resulting side to move, leaving the position ready for the user to move.
- This is intentional: a typical correction flow is to take back the engine
  move, take back the user move, then enter a better user move.
- Do not force physical takeback to preserve the previous
  `PlayMode.USER_WHITE` or `PlayMode.USER_BLACK`.
- If the user wants the engine to move after a physical takeback sequence, the
  existing switch-sides mechanism is the explicit control for that.
- This rule is separate from web/menu explicit takeback behavior and from scan
  side-to-move correction.

## Eboard Type Changes

- The web and DGT menus save the selected eboard type for the next PicoChess
  start. Keep the active board type tied to the interface initialized at startup.
- On Windows and macOS, prompt the user to stop and start PicoChess through
  its control panel when the saved type differs from the active type.
- On Linux and Raspberry Pi, a changed eboard type fires `Event.RESTART`,
  which runs the reboot cleanups and then exits with status 75 instead of
  rebooting (issue #573). `RestartForceExitStatus=75` in `picochess.service`
  makes systemd start PicoChess again without sudo. After the cleanup,
  `picochess.py` ends the process with `os._exit()`: a board search thread,
  for example for a missing Chessnut board, would otherwise keep it alive and
  systemd would never restart it. When the main process
  exits, systemd also ends the `rfcomm` child, so the next start pairs and
  connects the board from scratch.
- Before firing `Event.RESTART`, the web and DGT menus check with
  `systemctl show` that `picochess.service` has that setting and that its
  `MainPID` is this process. If either check fails (an older unit file or a
  manually started PicoChess), keep running with the active board and show the
  same "stop and start PicoChess" message as on Windows and macOS.
- Leave the legacy kiosk browser open across the restart: it reconnects when
  PicoChess is back.
- The DGT Pi keeps the full reboot for eboard changes until a service restart
  has been tested with its clock. System Restart, updates and engine updates
  keep their own reboot or restart paths.

## Async Architecture

Picochess has been ported from a thread-based design to one shared `asyncio`
event loop used throughout the program. Preserve that architecture.

- Do not add new threads for normal Picochess work.
- Do not add blocking calls in the main flow, event handlers, analysis timers,
  engine routing, web handling, or display handling.
- Long-running or waiting work must run as async tasks and must yield with
  `await`, `asyncio.sleep()`, queues, events, or other non-blocking async
  primitives.
- Engine analysis and engine-thinking work should follow the existing pattern
  used by the two UCI analysis sisters: they run as background async tasks and
  expose cached state for the main loop to read.
- If a library API is blocking, isolate it behind an async boundary rather than
  leaking blocking behavior into `mainloop.py` or `picochess.py`.

## Engine Ponder And Legacy Ponder-Hit State

PicoChess V4 does not use a meaningful classic UCI ponder-hit transition in
its primary modern-engine path.

- `PlayingContinuousAnalysis` normally uses `engine.analysis()` to obtain the
  engine move and live thinking information. It does not start a classic UCI
  ponder search and later send `ponderhit`.
- The `ponder_hit` calculation, parameter, logging, and related comments still
  present in `mainloop.py` are legacy plumbing. Do not build new behavior or
  tests around a supposed V4 ponder-hit optimization.
- `Mode.BRAIN`, stored ponder moves such as `pb_move`, and the user-facing
  Brain mode are broader PicoChess concepts. Do not assume their names prove
  that a protocol-level UCI ponder/ponder-hit exchange is taking place.
- MAME/retro catalog entries normally declare `ponder/brain = n`, and Brain
  mode is rejected when the selected engine does not advertise Ponder support.
  Do not require MAME workflows to exercise engine pondering.
- Removing the remaining legacy state may be done as a focused cleanup, but it
  is not currently a priority. Before deleting it, audit the nonstandard
  `engine.play(..., ponder=...)` fallback used when the normal analysis info
  loop is disabled, along with mode-menu compatibility and existing tests.

## Clock Timing Pitfalls

Clock drift regressions have occurred before. Preserve these timing-specific
rules when changing DGT board or web clock code.

- Do not reintroduce blocking delay on the `DGT_RETURN_SERIALNR` keepalive path
  in `dgt/board.py`; that previously caused web clock drift.
- The web clock in `server.py` intentionally keeps fractional elapsed-time
  carry between `_runclock()` ticks. Do not replace it with per-tick rounding
  or "subtract exactly 1 second per callback" logic.
- Fork: a running clock that comes back with the board can tell its time before
  its version. It is then asked twice and answers twice. The board can answer twice
  as well, when a retry crosses its first answer. `dgt/board.py` sets the clock up
  once only; a second set of welcome texts would keep it from starting for ten
  seconds (`tests/test_dgt_board_clock.py`).

## PicoTalker Web Audio Routing

Native/SoX PicoTalker audio has a special remote web-client path. Preserve this
routing when changing audio, server, or web-client code.

- `PicoTalkerDisplay` owns the sound queue and plays one clip at a time.
- Fork: the sound key of a page (`static/js/page-sound.js`) is all it takes for that page to speak. The page tells
  the server over its websocket (`{"sound": true}`, again after every reconnect), and `EventHandler.write_sound()`
  sends the clips to those pages only. Pages on localhost never ask: at the chess computer its own speaker speaks,
  controlled by the normal voice, volume, and audio-backend settings.
- Fork: without a choice of the key the page speaks by itself (`byItself()`) on the device on whose screen a game against the
  engine is played; `Control.speaks()` in `gamecontrol.py` decides that, never for who watches, a board, the display, Lichess or
  the trainer. Such a page says so (`{"sound": true, "by_itself": true}`), and the chess computer is silent while it does
  (`page_speaks_by_itself()`), or everything would be said twice without anybody asking for it. What was chosen with the key
  always counts more, and only the key may save it. Switched on again in such a game, the key forgets the choice.
- Fork: what a page has said once never silences the chess computer. A phone that was put away keeps its connection and
  says nothing more, and any page in the network could claim it. `page_speaks_by_itself()` counts a page only while
  `Control.page_speaks()` says that the game is played on its device, and only for `SPEAKS_BY_ITSELF_FOR` after the
  page has said so: it repeats it every five seconds (`SAY_AGAIN`). A page that nobody sees goes off if it came on by
  itself (`rest()`), and comes on again when it is seen. A page that was switched on with the key speaks hidden as well.
  `EventHandler.speaks()` applies that time everywhere: a page that is asleep gets no clips and does not count for
  `web-audio-backend-remote` either.
- Fork: a browser that cannot play Ogg Vorbis (Safari and every browser on an iPhone or iPad before 18.4) never speaks
  while PicoChess has a speaker (`isDeaf()`), by itself or with the key, or nobody would: with "Only phone/PC speaks" the chess
  computer relies on it. The key stays off and a line says why (`sound.cannot`). Without a speaker the voice of the browser
  works there as everywhere. Nothing else tells: the silence that asks for permission is a WAV.
- Of several pages that one browser has open, only one speaks: the one turned on or looked at last.
- `web-audio-backend-remote` (menu: "Only phone/PC speaks") only decides whether the chess computer is silent while a
  page speaks. It defaults to `False`, and it never turns the sound of a page on or off when it is merely repeated.
- Audio routing scenarios in `PicoTalkerDisplay.sound_player()`:
  1) no page with its sound on: local native/SoX playback only.
  2) such a page and `web-audio-backend-remote` disabled: emit `WebAudio` and play the clip locally as well.
  3) such a page and `web-audio-backend-remote` enabled, or a page that speaks by itself: emit `WebAudio` and skip local
     playback for that clip.
- Emission is intentionally sequential (`await`), not fire-and-forget, to preserve clip order.
- Encoding audio files for the web and native/SoX playback may use
  `asyncio.to_thread()`, but the shared async loop must not be blocked.
- The browser speaks with a voice of its own only when PicoChess has no speaker (`recorded_voice` in the system
  info), in the language of the page and with the words of `web/sound_texts.py`. Two voices at once must not happen.
- Preferences for what is said and how are in `announcements.py` (menu Sound > Announcements). A new one belongs there: it
  counts at once, is kept in `picochess.ini` and reaches the pages as `announcements` in the system info. Moves are
  said through `say_move()` only, which asks `move_is_spoken()` (`announce-moves`: none, opponent, both).
  `page-sound.js` follows the same rule for the voice of the browser. `announce-own-moves` is the line of older files and
  counts only without the new one.
- What everybody has to know (check, mate, stalemate, draw, time, illegal move, result, draw offer; `NEEDED`) goes through
  `say_needed()`, whatever was chosen. It also tells the pages (`Needed`), and `game-notice.js` shows it where nobody hears
  it: on the display when PicoChess is silent, elsewhere when the page is. A new announcement of that kind belongs there.
- `Message.ILLEGAL_MOVE` comes when exactly one piece has rested where no legal move brings it, once for a placement
  (`IllegalMoves`), also while PicoChess already names wrong squares. It must not come for a legal move that is not complete
  yet, for a move on its way back, or for the last wrong piece of several.
- Several recordings of the same words: `check.2.ogg` beside `check.ogg`, see `takes.py`. `pick()` is the last step before the
  queue; everything before it knows the plain names only. Whoever counts or lists clips leaves the others out
  (`is_further_take()`).
- In the browser a clip may never tell that it has ended (the computer was asleep). Every clip has a time limit, and
  what has waited too long is not said any more. A browser lets a page speak only after a tap; until then the key
  shows "off". `tests/page_sound_test.js` plays these cases.
- SoX playback must not block the talker queue indefinitely. Calls to `play`
  should discard stdio, use a bounded timeout, and terminate the process or
  process group on timeout.
- Keep native and SoX backend behavior separate. SoX changes should not alter
  native playback except when native playback already falls back to SoX.

## Speakers (Fork)

`speakers.py` is the only place that knows which speakers there are (guide: [`docs/voices.md`](docs/voices.md)).

- PicoChess never falls silent because a speaker is gone: `choose()` finds one who stands in. Only "mute" and the tones
  of `en:beeper` have nobody. The setting itself is not changed, so that the speaker is back when the folder is.
- `FREE` names the speaker of a language who stands in. These have a free licence and all clips, as `en/kristin` has, and
  belong to every installation. A new clip that `picotalker.py` asks for needs its line in `texts.txt` of `thorsten`,
  `clara` and `kristin`; tests compare them.
- `voices.ini` is written once at the installation. Read the menu from `menu()`, never from that file alone.
- A speaker that is not in `licenses/components.json` was added by the user; the page shows a note about the rights.
- The tones are calculated by `build/make_tones.py`. Do not add recorded ones. Their sound (`beep-sound`, menu Sound >
  Beeps and tones) is a choice of `announcements.py`: wood has the plain names, the others are variants
  (`confirm_marimba.ogg`). An announcement waits until a tone has ended, so keep them short.
- `build/make_voice.py` needs a row in `WORDING` for each language that has whole moves in one clip.

## Audio Debug Runbook (Trixie/PipeWire)

Use this short runbook before changing audio code:

- Verify runtime path first, then change code. Do not assume where sound is
  played from.
- Startup clips may play locally before a remote web client websocket is
  connected; this is expected.
- After a page has turned its sound on and
  `web-audio-backend-remote=true`, move clips should route to `WebAudio` only.
- CPU starvation can look like fading/clipping. Avoid max-load defaults for
  fresh installs by keeping explicit `engine-level` values in example ini files.
  For `a-stockf`, use a level that keeps startup `Threads=1` (for example
  `Elo@2200`).

When debugging routing, use these log markers:

- `audio routing clip=... target=web|local`
- `web audio emitted clip=...`
- `web audio broadcast websocket_clients=...`
- `websocket client state: has_remote=...`

Known test pitfall:

- Phone Bluetooth loopback can mislead tests. If the phone is paired to the Pi,
  web audio from the phone may be routed back to Pi speakers/jack, which can
  look like local backend playback even when routing is correct.

## Analysis Cycle CPU Rules

`analyse()` has two analysis outputs:

- Clock/DGT output through `send_analyse()`, depth-gated by
  `best_sent_depth`.
- Web client output through `send_web_analysis()`, tagged as engine or tutor
  analysis.

Analysis routing has four main cases:

- Engine is playing and tutor is on:
  - On the engine turn, use engine `PlayingContinuousAnalysis` for
    engine-thinking information.
  - On the user turn, stop selected-engine `ContinuousAnalysis`; PicoTutor is
    the only deep analyser. Keep the latest clock/DGT snapshot delivered by the
    completed playing search rather than replacing it with Tutor output. Send
    current Tutor information to the web client without continuously refreshing
    the web Engine line.
- Engine is playing and tutor is off:
  - On the user turn, use engine `ContinuousAnalysis` for clock updates.
  - On the engine turn, use engine `PlayingContinuousAnalysis`.
- Engine is not playing and tutor is on:
  - Tutor `best_engine` `ContinuousAnalysis` drives clock and web client
    output.
- Engine is not playing and tutor is off:
  - Engine `ContinuousAnalysis` drives clock and web client output.

CPU-saving invariant: the design is intentionally built around only one deep,
clock-driving analyser at a time. That analyser is either the selected main
engine or the tutor `best_engine`; do not let both run deep analysis for the
same cycle.

- `picotutor` `best_engine` `ContinuousAnalysis` for tutor-driven analysis paths,
  including the user turn in playing modes when Tutor is active.
- Engine `ContinuousAnalysis` for tutor-off analysis paths, especially when the
  engine is not playing and Picochess analyses both sides.
- Engine `PlayingContinuousAnalysis` for the engine-thinking path when it is
  the engine turn, regardless of whether tutor is on or off.

Ignore `picotutor` `obvious_engine` for this invariant; it is shallow helper
analysis.

## Startup CPU Rules

Picochess normally starts in `Mode.NORMAL`. Preserve the startup CPU-saving
behavior for that default path:

- On initial startup in `Mode.NORMAL`, do not spend CPU on deep analysis while
  the board is the untouched standard starting position and `game_started` is
  still `False`.
- The startup-idle guard should be tied to the playing-mode lifecycle
  (`eng_plays()` and `game_started`), not to a broad "starting position is never
  worth analysing" rule.
- Starting analysis after the user clicks play/pause is intentional: the
  play/pause action marks the game as started, even if no move has been made.
- Starting analysis after a user move is intentional.
- Switching from startup `Mode.NORMAL` into a non-playing analysis mode is also
  an explicit user action. `Mode.PONDER`, `Mode.ANALYSIS`, and `Mode.KIBITZ`
  may start analysis immediately after such a switch, including from the
  standard starting position.
- Do not add a blanket start-position suppression for non-playing modes just to
  save CPU. In `Mode.PONDER`, the starting position may be a deliberate analysis
  position or a base for flexible setup. In `Mode.ANALYSIS` and `Mode.KIBITZ`,
  positions are entered move-by-move, but entering those modes is still
  user-initiated rather than startup-automatic.

## Engine Search Result Ownership

`state.engine_search_revision` identifies which playing search still owns its
result. It is separate from `state.game_generation`, which tracks game lifecycle
changes. A search can become obsolete within the same game.

- `think()` increments the search revision and captures it locally before
  starting work. Starting another search supersedes the earlier revision.
- `_invalidate_engine_search_results()` increments it when an accepted user
  move or sliding correction supersedes the current search, and before
  discarding a MAME search for New Game. Leaving a playing mode for a
  non-playing mode also increments it.
- Immediately after `result_queue.get()`, compare the captured revision with
  the current value. A mismatch means return immediately, including for a
  `None` result. Do this before engine health probes, cached failure or
  resignation results, clock/web feedback, events, or changes to shared flags.
- Preserve the revision on `Event.BEST_MOVE` and keep the event handler's
  existing revision and position checks. Those checks protect event delivery;
  they do not replace the earlier check before result-processing side effects.
- A matching revision passes this ownership check; it does not replace normal
  position, legality, or engine-failure handling. Do not use game generation or
  FEN equality as a substitute for search revision, since an obsolete search
  may belong to the same game and even the same position.

## `mainloop.py` Analysis Driver

`analyse()` in `mainloop.py` is the main Picochess policy layer around
`UciEngine` analysis. It is called periodically by the background analysis
timer and decides which already-running analysis buffer should be read, where
that information should be displayed, and whether the engine analyser should be
started or stopped for the next cycle.

Keep this boundary intact when changing analysis behavior:

- `UciEngine` owns engine communication, `ContinuousAnalysis`, and
  `PlayingContinuousAnalysis`.
- `mainloop.py` owns mode policy, tutor-versus-engine routing, clock/web
  output decisions, PGN replay side effects, and `best_sent_depth` filtering.
- `analyse()` should usually call `get_analysis()` or `get_thinking_analysis()`
  to read buffered data. Those calls are not the place to start another deep
  analyser.
- `UciEngine` exposes cached analysis snapshots to callers. See
  `uci/AGENTS.md` before changing `uci/engine.py` analysis internals.
- `_start_or_stop_analysis_as_needed()` is the reconciliation point for the
  selected engine analyser. It uses `need_engine_analyser()` and
  `state.get_move_check_board()` to start engine `ContinuousAnalysis` with
  `FLOAT_ENGINE_MAX_ANALYSIS_DEPTH`, or to stop it when tutor, PGN mode,
  engine-thinking, startup-idle, or stale-position rules say it is not needed.
- Tutor analysis is managed by `picotutor`; `_start_or_stop_analysis_as_needed()`
  only starts or stops the selected main engine analyser.
- Do not start engine `ContinuousAnalysis` while the playing engine is thinking
  about its move. Use `get_thinking_analysis()` / `PlayingContinuousAnalysis`
  for that path.
- In the normal user-turn path with Tutor active, `analyse()` reads Tutor output
  for the web Tutor line and leaves selected-engine `ContinuousAnalysis`
  stopped. The web Engine line retains the final snapshot published directly by
  `PlayingContinuousAnalysis` when the engine selected its move. With Tutor off,
  selected-engine `ContinuousAnalysis` supplies current engine analysis normally.
- `best_sent_depth` is a clock/DGT display optimization, not an analysis or CPU
  control. It remembers the depth, half-move number, and continuation move from
  the latest accepted clock analysis. When analysis restarts after a move, it
  prevents the new shallow results from immediately overwriting the deeper,
  still-useful continuation already shown on the clock. If no usable
  continuation is cached, new analysis is accepted immediately. As subsequent
  half-moves are entered, the comparison reduces the cached depth threshold by
  one per half-move so that fresh analysis can progressively replace it.
- Keep `best_sent_depth` limited to clock/DGT output. Web analysis is an
  independent, ungated stream intended to show the current Tutor or selected
  engine search growing in real time, with the correct source tag.
- Web analysis may publish up to three MultiPV lines from the selected source.
  Keep the compatibility fields and all clock/DGT output tied to the first PV;
  additional PVs belong only to the web ANALYSES tab.
- Once `WEB_ANALYSIS` is active, do not rebroadcast the clock/DGT
  `NEW_DEPTH`/`NEW_PV`/`NEW_SCORE` assembly as a second web payload. That
  legacy PV1 payload would overwrite MultiPV state and make the row flicker.
- Selected-engine MultiPV is enabled in the non-playing analysis workflows
  `Mode.PONDER`, `Mode.ANALYSIS`, `Mode.KIBITZ`, and `Mode.PGNREPLAY`. Do not
  make `ContinuousAnalysis` default to MultiPV 3, because it is also used in
  playing-mode and Tutor lifecycles. Tutor may expose the first three lines
  from its already-wider analysis without changing its requested width.
- On `aarch64`, the selected main engine's `ContinuousAnalysis` is capped at
  depth 30 whenever `eng_plays()` is false, including REMOTE and OBSERVE, to
  avoid indefinite Pi CPU load. All other selected-main-engine
  `ContinuousAnalysis` paths are capped at depth 40. Keep PicoTutor's
  separately configured depth policy unchanged.
- In `Mode.KIBITZ` and `Mode.ANALYSIS`, an entered move may match a move in the
  analysis calculated for the preceding position. Picochess then reuses that
  deeper continuation for the clock/DGT display, including its reply, score,
  and depth, while the Tutor or selected engine restarts analysis for the new
  position. The web ANALYSIS `T` or `E` line shows that fresh search growing
  from a lower depth, so it may temporarily report a lower depth than the
  physical clock. This difference is intentional; do not reset
  `best_sent_depth` merely to make the two displays agree. A deviation from the
  analysed lines and the existing position/lifecycle reset paths still clear
  the optimization.
- PGN replay autoplay currently piggybacks on this once-per-second analysis
  cycle. Analysis refresh calls that are only for engine switching must pass
  `allow_autoplay=False`.

## `picotutor.py` Analysis Driver

`PicoTutor` also uses `UciEngine`, so it has its own analyser lifecycle guard:
`_start_or_stop_as_needed()`. Treat it as the tutor-side equivalent of
`mainloop.py`'s `_start_or_stop_analysis_as_needed()`.

The tutor-side rule is:

- `set_mode()` and `set_analysis_enabled()` must reconcile tutor analysis by
  calling `_start_or_stop_as_needed()`.
- `_start_or_stop_as_needed()` must be the common path that starts tutor
  analysis when `_should_run_tutor()` is true and stops it otherwise.
- `_should_run_tutor()` should stay cheap and policy-focused: tutor analysis
  runs only when analysis is enabled, coach or watcher is on, and PicoTutor is
  either analysing both sides or it is the user's turn on the tutor board.
- PicoTutor analyses standard chess only. `tutor_analysis_allowed()` in
  `analysis_policy.py` combines that rule with the PONDER exclusion. With a
  chess variant selected, the selected engine supplies clock and web analysis;
  switching back to standard chess resyncs Tutor to the current game before its
  analysis resumes. Coach and Watcher menu settings stay unchanged.
- `PicoTutor.start()` may start `best_engine` deep analysis and the shallow
  `obvious_engine` helper when tutor is active. The architecture rule is that
  tutor `best_engine` replaces the selected engine's deep `ContinuousAnalysis`
  in tutor-driven paths.
- `PicoTutor.get_analysis()` should read the tutor `best_engine` buffer only if
  tutor analysis is enabled and the analyser is already running. It should not
  be used as a back door to start tutor analysis.
- When an announced engine move is still pending on a physical eboard and the
  user requests an alternative, roll the announced move back out of PicoTutor
  before starting the replacement search. Push the replacement into PicoTutor
  when it is announced so Tutor analysis owns the resulting user turn; a
  fallback resync must use the replacement position, not the still-unadvanced
  physical-board game.

If `UciEngine` analysis internals are updated again, preserve both lifecycle
guards: `mainloop.py` decides whether the selected main engine analyser should
run, and `picotutor.py` decides whether the tutor analyser should run. The CPU
saving behavior depends on those two decisions staying coordinated.

## `picotutor.py` Color-Side State

PicoTutor is designed to understand both sides of the board. Important tutor
analysis state is keyed by chess color (`chess.WHITE` / `chess.BLACK`) rather
than being stored as one global "user" value.

Preserve this color-side design:

- Keep important analysis snapshots, move lists, histories, PVs, hints, and
  alternative-best-move state separated by color.
- `analyse_both_sides=True` allows the tutor to evaluate both White and Black.
  This is required for non-playing analysis modes such as `Mode.ANALYSIS`,
  `Mode.KIBITZ`, and similar modes where there is no normal user-versus-engine
  split.
- `user_color` still matters when the engine is playing. With
  `analyse_both_sides=False`, tutor evaluates the user side and keeps the
  engine side in history with a fake/dummy tuple so pop/history logic remains
  color-consistent.
- Do not collapse color-keyed tutor state back into user-only state. That would
  break tutor-driven analysis modes where the tutor must analyse both sides.
- When adding new tutor state that follows analysis, move history, PV, hint, or
  evaluation data, prefer the existing `{color: ... for color in
  [chess.WHITE, chess.BLACK]}` pattern unless the value is truly global.

## Tutor Evaluations And PGN Save

Tutor move evaluations are persisted in `PicoTutor`, not recomputed during PGN
save. `get_user_move_eval()` both produces live feedback and records
PGN-facing evaluation data in `evaluated_moves`.

- `MIN_WATCHER_EVAL_DEPTH` is the inclusive quality gate for authoritative
  Tutor move evaluations. Its current value is 10, twice the obvious Tutor
  depth of 5: depth 10 is accepted and depths 0-9 are insufficient. Keep
  insufficient-depth results out of WATCHER, saved PGN NAGs/comments, and the
  up to three Tutor PV sidelines added to PGN nodes. Authoritative marked moves
  such as `!` and `!!` remain visible in WATCHER even when their CPL is zero.
- Preserve the retro/MAME exception to the minimum WATCHER evaluation depth.
  An exact deep-line `??` below `MIN_WATCHER_EVAL_DEPTH` must still be returned
  while playing a retro engine because the pre-send automatic-takeback path
  depends on that verdict. Mark it as insufficient-depth so it is not treated
  as an authoritative WATCHER row or saved PGN annotation. Do not extend this
  exception to non-retro engines or to other low-depth evaluation symbols.

Preserve this data flow:

- `evaluated_moves` is reset only for a new game and then accumulates evaluated
  move data during play or analysis.
- Its key is `(halfmove_nr, move, turn)`, where `turn` is the board turn after
  the move. PGN saving uses the move and turn as a checksum before annotating a
  node.
- Values may include NAG, CPL, score, mate, best move, user move,
  `deep_low_diff`, and `score_hist_diff`.
- `PgnDisplay.add_picotutor_evaluation()` consumes `picotutor.get_eval_moves()`
  at save time and writes tutor NAGs/comments into the PGN.
- Do not move this evaluation persistence into `PgnDisplay` or try to
  recompute tutor evaluations while saving. PGN saving should consume the tutor
  snapshot gathered during the actual game or analysis session.
- Keep `get_eval_mistakes()` based on the same stored data so the web UI and
  saved PGN stay consistent.

## Position Setup And PGN Save/Load

Position setup and persisted PGNs must preserve Picochess game history while
also honoring the timing-sensitive setup sequence required by MAME.

- `Position -> Scan` treats the physical eboard placement as a fresh position
  root. The placement supplies no move history.
- Browser `Position -> Set Pos` normally promotes the selected PGN prefix,
  including its move stack, into the live Picochess game.
- MAME Set Pos preserves the selected PGN prefix only when its Lua interface
  reports the `edit` capability. With `pos` but without `edit`, use the selected
  final FEN as a fresh live-game root so the adapter is not asked to
  batch-replay history.
- Scan and Set Pos with MAME use the eager setup sequence documented in
  `uci/AGENTS.md`; do not defer that position setup to the first search.
- As a temporary safety guard, browser Set Pos is rejected for a MAME engine
  while it is the engine's turn in a playing mode. The request returns `Set Pos
  is only for your turn` and requests the current engine move when the engine is
  still thinking. If an announced engine move is already pending on the
  physical board, reject Set Pos without requesting an alternative. This guard
  may be removed only after MAME setup explicitly cancels and awaits the old
  playing search without emitting a stale engine-failure result.
- An accepted Scan establishes a fresh root with no earlier history to restore.
  Clear any cached browser MAME-history snapshot instead of preserving the
  scanned FEN as a restore anchor.
- MAME Scan announces `please wait` while that eager engine setup completes,
  followed by `new position` and one `POSOK`. It does not announce `set
  pieces`, because the scanned eboard placement is already the target.
- With a physical eboard, Set Pos immediately arms
  `set_position_ack_pending` when the physical placement differs. Announce
  `please wait` during backend and engine setup, then announce `new position`
  followed by `set pieces` once setup is ready for the user. Keep the pending
  state until the board matches and emit one `POSOK` acknowledgement when
  synchronization completes. MAME engine selection also arms this guard when
  the last physical scan differs from its start position. Intermediate scans are
  setup input until the target is reached, even if they look like legal moves.

Explicit user-requested PGN saving is also a position-storage operation:

- Honor `Save Game` even when the move stack is empty. A custom root position
  without moves is still useful saved state, especially after MAME Set Pos.
- Build normal-chess saves with `chess.pgn.Game.from_board()`. It records a
  non-standard root with `SetUp "1"` and `FEN`, whether or not moves follow.
- An unfinished saved game retains `Result "*"` and the terminal `*` marker.
- Preserve the shared-header merge used by PGN saving. The constructed game
  does not independently contain all live user, engine, time-control, and
  other Picochess headers.
- Automatic end-of-game saving may retain its existing move-stack and mode
  guards. The empty-stack rule above applies to the explicit user Save Game
  action.

PGN loading has separate position, history, and mode rules:

- `PicoStop` absent means load all applicable mainline moves; a positive value
  loads that many half-moves; `PicoStop "0"` deliberately loads no moves and
  leaves the board at the PGN root.
- For ordinary Read Game, publish the PGN only through the loaded ply so
  browser live move entry and MCP agree with the live FEN. Consume `PicoStop`
  on this live copy so it does not truncate a later saved continuation.
  Keep the original game and stop tag in `state.loaded_pgn_game` for replay.
- A custom `FEN` must not by itself suppress moves. Start from the FEN and apply
  the mainline according to `PicoStop`, regardless of the selected engine.
- Read Game applies the selected mainline moves for modern engines and MAME
  engines that report `edit`. For MAME with `pos` but without `edit`, it first
  calculates the requested final position and then makes that FEN a fresh live
  root, keeping the backend, Tutor, and engine stackless together. The browser
  may still receive the preserved prefix through the presentation-only history
  projection described below.
- Normal Read Game with MAME uses the same eager `ucinewgame`, position, and
  readiness synchronization as Scan and Set Pos. Non-MAME loading keeps the
  normal python-chess-controlled command path.
- After a MAME process is reopened following a playing-engine failure,
  immediately repeat that eager synchronization. Preserve history for an
  `edit` interface. For `pos` without `edit`, synchronize the reopened process
  from the current final FEN and rebase the live game at the automatic-takeback
  completion or, as a fallback, immediately before the next search. This lets
  the takeback transaction consume its expected move before history is cleared.
- For pos-without-edit MAME, preserve the selected prefix on the server when
  Set Pos installs its validated board. Read Game truncates at its selected
  position; recovery composes any existing prefix before rebasing again.
- `web_history.py` projects that prefix plus the raw live PGN for browser
  transport only. Scope (game identity and rebase revision), matching root,
  variant and legal PGN validation guard the join. Keep backend caches raw.
- Activate that projection only when the selected engine is MAME, supports
  `pos`, lacks `edit`, and has a preserved snapshot in the current history
  scope. For modern engines, edit-capable MAME engines, missing snapshots, or
  stale game identity/revision, return the original raw message unchanged.
- Treat the projected PGN as a browser presentation model only. The backend
  starting position and move stack remain authoritative and must exactly match
  the engine; never alter either one merely to reproduce the longer browser
  history or its displayed move numbers.
- The browser receives one live presentation tree. Only its current endpoint
  permits live move entry under the existing board authority rules; historical
  navigation remains review and Set Pos explicitly promotes a selected node.
- New Game, Scan, root Set Pos and successful engine selection clear the prefix.
  Read Game establishes a new history scope. Engine recovery retains history.
- Server-side PGN saving, Tutor and engine boards do not use the projection.
- A successful explicit engine selection also clears preserved MAME history.
  A failed selection that falls back to the existing engine and automatic MAME
  crash recovery retain it.
- An unfinished loaded PGN (`*`, `?`, or no result) returns to the previous
  playing mode when possible, otherwise `Mode.NORMAL`, and must update
  `game_started`. A valid custom FEN does not override unfinished status.
- A completed custom-FEN PGN opens in `Mode.KIBITZ`. An explicit built-in replay
  request takes precedence and uses `Mode.PGNREPLAY`.
- Selecting a game or historical node only in the browser remains review-local;
  `Position -> Set Pos` is still required to promote that browser position to
  the backend. This is distinct from backend `Read Game`, which updates the
  live Picochess game directly.

## PONDER Position Checkpoints

Position checkpoints extend `Mode.PONDER`; they do not extend browser Explore.
The checkpoint mechanism is backend state and is deliberately board-independent,
but its demonstrated user-facing value is temporary analysis on a physical
eboard. In NOEBOARD/web-only use, browser Explore already provides the normal
disposable legal-variation workflow and should remain the primary control.

- Treat browser Explore as the browser-local equivalent of temporary PONDER
  analysis: it preserves the backend game while the browser follows a
  disposable legal variation. The contextual PONDER return command is still
  exposed in NOEBOARD for functional symmetry, testing, and any broader
  backend-analysis workflows users may discover.
- Keep browser Explore and PONDER checkpoints independent. Browser Explore may
  remain active while the backend and physical eboard are being used in
  `Mode.PONDER`.
- The current checkpoint implementation may continue to work in NOEBOARD mode.
  In that case logical restoration completes immediately; there is no physical
  `set pieces` synchronization phase.

- Every real transition from another interaction mode into `Mode.PONDER`
  automatically creates a fresh checkpoint and records the previous mode.
  Re-selecting PONDER while already there must not replace the checkpoint.
- Do not expose a separate Save Checkpoint command. The web UI exposes one
  contextual return command in the Mode menu only while PONDER has a compatible
  checkpoint, with or without a physical eboard.
- There is one session checkpoint. Restoring may reuse it while physical
  synchronization is in progress; leaving PONDER ends and clears it.
- Preserve the exact game position, move stack, active variant board, play
  mode, game lifecycle state, and stopped clock values.
- Treat restore as a single-owner transaction. Duplicate return commands and
  repeated matching eboard scans must not emit multiple `POSOK` messages or
  start more than one return-mode transition.
- An ordinary mode change out of PONDER means that the user accepts the current
  analysis position. Synchronize Tutor to that retained position, clear the
  checkpoint, and continue the requested transition without a confirmation
  prompt.
- The contextual return command restores the logical checkpoint first. With a
  physical eboard, then enter a protected physical-sync state: no board scan or
  analyser output may escape while the pieces still show the later PONDER
  position. Complete restoration only when the physical board matches, then
  emit `PICOTUTOR_MSG("POSOK")` and automatically return to the interaction
  mode saved by the checkpoint. With NOEBOARD, synchronization finishes
  immediately and the same contextual return control remains available.
- New Game, loading another game, changing variant, setting a live position
  outside PONDER, and ending a real game outside PONDER clear the checkpoint.
  Flexible setup and game-ending positions inside PONDER preserve it.
- `Mode.ANALYSIS` and `Mode.KIBITZ` have no checkpoint-specific behavior and
  continue to preserve and save their normal PGN move stacks.

Treat this lifecycle as a temporary analysis session. `Temporary analysis
active` means both that the backend has entered `Mode.PONDER` and that its
automatic checkpoint exists. Entering PONDER and saving must remain one ordered
backend transition, not independent browser requests. The return command is the
explicit rollback path; an ordinary mode change is the implicit commit path.

Selecting a historical PGN node in the web client is browser review only.
`Position -> Set Pos` is the explicit promotion path: it replaces the active
game with the selected PGN prefix and its move stack, so the original suffix is
no longer part of the live session. That is a new-continuation workflow, not a
temporary full-loaded-game checkpoint.

## PGN Replay Architectures

There are two PGN replay mechanisms. They serve a similar purpose but are not
the same code path.

- `Mode.PGNREPLAY` is the built-in replay mode added to step through a loaded
  PGN game. It uses PicoTutor's PGN game state to find the next move, supports
  autoplay, and may eventually replace the historical replay engine.
- The selected `"PGN Replay"` engine is the legacy replay engine. It behaves
  like a UCI engine from Picochess's point of view, but its purpose is to return
  moves from a PGN file rather than calculate chess moves.
- The legacy PGN replay engine does not provide normal analysis. Do not expect
  it to feed the analysis cycle like a real chess engine.
- When asking `UciEngine` for a new move from the legacy PGN replay engine, keep
  the special error/end-of-game handling. An engine error, `bestmove 0000`, or
  `ABORT`-like result may mean "the PGN game is ended", not necessarily "the
  engine crashed".
- Picochess reads PGN replay-engine metadata from the configured
  `pgn_game_file` so it can track headers, total halfmoves, and the PGN result.
  Preserve that metadata path when changing engine startup or level switching.
- Built-in `Mode.PGNREPLAY` end handling is separate from the legacy replay
  engine's `PGN_GAME_END` path. Do not merge those branches unless the legacy
  engine is intentionally removed.
- `Mode.PGNREPLAY` must not overwrite the normal `last_game.pgn`; it saves replay
  output separately as `last_replay.pgn`.
- Keep `allow_autoplay=False` on analysis refreshes that are only meant to
  restart analysis after engine changes. Those refreshes must not accidentally
  advance built-in PGN replay.

## Mode.PONDER Analysis Rules

- `Mode.PONDER` is analysis-only. It does not save a PGN move stack.
- In `Mode.PONDER`, analysis must always come from the currently selected main
  engine. A pending physical checkpoint restore temporarily suppresses stale
  analysis until the eboard matches the restored position.
- Tutor analysis must never be used in `Mode.PONDER`, even if watcher/coach is
  enabled.
- Do not push, pop, or reset Tutor for ordinary PONDER moves. Keep Tutor frozen
  at the checkpoint anchor. If a checkpoint is saved after the PONDER position
  has already changed, synchronize Tutor to that new anchor once; if PONDER is
  left without restoring, synchronize Tutor to the retained live position
  before the destination mode may enable it. Compare both FEN and move stack
  when deciding whether that synchronization is necessary.
- Entering `Mode.PONDER` must prevent tutor analysis from starting and must
  clear any stale tutor analysis shown in the web client.
- Web client and clock analysis shown in `Mode.PONDER` must reflect the
  selected engine, not tutor.
- In PONDER, `Position -> Side to move` and the quick switch-sides command
  change the current analysis position without clearing the checkpoint. They
  deliberately reset the current move stack and en-passant state.
- Takeback is always allowed in PONDER. The normal MAME, online-engine, and
  takeback-lock restrictions apply to playing modes, not flexible analysis.

## Pending Moves During Engine Selection

A standard engine switch in the same game and variant keeps an announced
physical-board move pending, including when startup falls back to the old
engine. Preserve the clock move, LEDs and web confirmation until the board
matches. Restore the clock move after setup only if still pending. Discard
the previous engine's predicted reply.

## Selecting A MAME Engine Starts A New Game

Switching to a MAME/retro emulation engine intentionally starts a new game
instead of continuing the current position and move history. This also applies
when switching from one MAME engine to another. For standard chess, the board
returns to the starting position with White to move and the user playing White.

- When a MAME selection resets the game, immediately guard a known mismatch
  on a connected placement-reporting board. Delay the Set Pieces prompt for
  four seconds and release input silently if the board matches before then.
  Skip this check for move-only Citrine and OSA boards and for noeboard. A later
  engine selection cancels the previous check and clears its correction state.
- This is expected behavior, not an engine-switch regression. AI agents doing
  manual, browser, or MCP testing must account for this reset and must not flag
  it as a bug or add tests that require the current game to survive selection
  of a MAME engine.
- Keep this behavior even when the selected MAME engine supports position
  setup. Explicit Scan, Set Pos, and Read Game are separate workflows; their
  position/history rules do not imply that engine selection preserves a game.
- MAME position setup can be slow on some hardware, particularly Raspberry Pi
  3, because adapters may set pieces one by one through Lua. Automatically
  restoring the current position during engine selection adds timing and
  compatibility risks. Do not change this policy or add a continue-game option
  unless the project owner explicitly requests it.
- A failed engine selection that falls back to the previous engine and
  automatic MAME crash recovery are separate paths. Do not apply this
  intentional new-game reset to recovery.

The decision in [issue #521](https://github.com/JohanSjoblom/picochess/issues/521)
is to retain the existing behavior and document it, with no code change.

## Non-Playing Mode Engine Switch Rules

- `eng_plays()` is false outside `NORMAL`, `BRAIN`, and `TRAINING`.
- When `NEW_ENGINE` happens in a mode where `eng_plays()` is false, analysis
  should continue after the engine switch.
- In `Mode.PONDER`, that means the newly selected engine must restart analysis
  and become the visible analysis source.
- Stale engine analysis from the previous engine should be cleared for the web
  client and clock display before fresh analysis arrives.
- The `best_sent_depth` optimization must be reset on engine switch so the new
  engine can send fresh depth updates immediately.

## Saved Engine Level (Fork)

`picochess.ini` keeps `engine` and `engine-level` as a pair. Only the main loop
writes them: both after a successful engine change, the level alone for
`Event.LEVEL(save=True)`, which a queen on the board sends. Nothing writes the
level before an engine change. While another engine stands in for the saved one
(`MainLoop._engine_stands_in`), or a remote, old online or PGN engine runs, no
level is saved on its own. Lichess does not count here: it leaves the engine as
it is. A queen can choose a level while another engine is still loading. The event
waits until that is over and names its engine (`engine_file`); when that one failed,
the level is dropped.

## New Game After A Result (Fork)

A result can be set before the first move. The board is untouched then, but the game is
over: `Event.NEW_GAME` must still start a new one (`game_already_ended` in the `newgame`
condition of `mainloop.py`), or every move stays refused. `game_declared` can stand
without a result (restored PONDER checkpoint) and counts too, except on Lichess, which
sets it itself.

Whatever puts the game away clears both, `state.game_declared` and
`ModeInfo.set_game_ending("*")`: loading a game, a retro or PGN engine, the restart of a
retro engine. A new such place in the original needs the second line too.
`tests/test_new_game_after_result.py` checks it.

## Engine Manufacturer Menus

- Parse strict `; Manufacturer: <name>` directives in every engine INI, not
  only `retro.ini`. This also applies to future engine catalogs read through
  the common INI loader.
- Manufacturer grouping is decided independently for each catalog. If no
  engine in a catalog has manufacturer metadata, preserve the original flat
  engine list.
- If at least one engine in a catalog has manufacturer metadata, group entries
  without metadata under `Other`.
- Presentation sorting and grouping must retain stable indexes into the
  original engine catalogs; engine selection and persisted paths depend on
  those indexes.
- Keep the web menu and DGT/clock menu behavior aligned for Modern, Retro, and
  Special/Favorites catalogs.

## Engine Favorites

- `favorites.ini` remains the legacy Special catalog. Do not rename it or use
  it to persist the user's starred engines.
- Persist user favorites separately as the ordered `engine-favorites` list of
  exact INI section names (`profile_id`). Unknown saved IDs are ignored.
- Resolve duplicate profile IDs by catalog order (Modern, Retro, Special); the
  first occurrence wins. Different IDs remain distinct even when they point to
  the same executable.
- Favorites is a flat read-only selection list on the DGT clock. Edit it with
  the web star control without changing engines or resetting the game.
- Keep the dynamic Favorites list in user order and omit its empty DGT menu
  entry. Empty legacy `retro.ini` and `favorites.ini` files retain their
  existing Modern fallback behavior.

## Tutor Behavior Outside PONDER

- Non-`PONDER` modes keep their existing tutor behavior.
- If tutor is active in other non-playing modes such as `ANALYSIS`, `KIBITZ`,
  `OBSERVE`, or `PGNREPLAY`, tutor may remain the active analysis source.
- A selected-engine change in those tutor-driven modes should not be treated as
  a tutor policy change.
- A brief display reset is acceptable there; avoid adding complex branching just
  to preserve the previous display continuously.

## PGN Replay Guard

- Forced analysis refresh after `NEW_ENGINE` also applies to non-playing modes
  such as `PGNREPLAY`.
- Do not let that forced refresh trigger PGN autoplay side effects.
- Calls to `analyse()` made only to refresh analysis after `NEW_ENGINE` should
  use `allow_autoplay=False`.

## Engine Resource Updates

- Keep Linux runtime selection in `install-engines.sh` so fresh installs and
  staged updates use the same archives. Older glibc or libstdc++ selects
  v4.2.0 for small on both architectures and large including MAME on aarch64.
  Retain the four historical assets listed in `install-engines.md` during cleanup.
  Keep the updater's MAME startup check even for historical builds.
- On older x86_64 runtimes, resolve a requested `large` package before backup
  or download. Default to `small` interactively and reject unattended `large`.
  Confirmed x86_64 large uses the same current engine and MAME archives as Trixie.
  The main installer can run before cloning the repository. Keep its early
  selection function in sync with the standalone engine installer.
- Reject detected runtimes below glibc 2.34 or GLIBCXX_3.4.30 before
  installing engines. Web and DGT engine updates must check the unattended
  large selection before moving any resources. Only the main loop requests
  reboot, after successful backup and scheduling of the engine update.

- In `install-picochess.sh`, default/explicit `small` is for a fast initial
  installation. It must not back up, replace or downgrade existing engine
  resources. Only explicit `large` (including the legacy `lite` alias) requests
  the main installer's broad backup and reinstall. `noengines` skips both.
- `install-engines.sh` installs missing resource directories. A clean reinstall
  using `move-engines-to-backup.sh` requires manual restoration of user data.
  Roll back partial backup moves before returning failure. Keep the previous
  backup separate so optional resources cannot leak into a later small backup.
  Restore-all requires the architecture directory and skips absent optional
  resources. Explicit single-resource restores still require the requested backup.
- `update-engines.py` is the preservation workflow for existing Linux engine
  installations. Stage downloads before replacing live directories; preserve
  ROMs and artwork absent from the package, software-list subfolders, MAME
  settings, locally added engine binaries and their `engines.ini` entries,
  and selected retro/favorites menu entries, including older entries absent
  from the package. Refresh those menu entries from packaged catalog metadata
  without expanding or reducing the user's selection. Packaged engine and
  artwork files replace installed files at the same path, including Stockfish
  and LC0; do not add version-based exceptions for local builds. Fork: no
  installed ROM is replaced and none is added, unlike in the original; recommend
  `./mess -verifyroms` after updating. Preserve installed
  per-entry comment lines in retro/favorites menus, including `; Comments:`
  notes, and include packaged comments for those selected entries.
- Keep unique backups of replaced directories and roll back a failed directory
  replacement. Do not silently overwrite previous update backups, prune ROMs,
  or replace a user's retro selection with the pack's default/full catalog.
- Packaged engine settings may be refreshed; retain their previous versions in
  the backup. Keep the preservation updater separate from clean installation.
- The Windows and macOS installers install official prebuilt Lc0 as an
  optional `Lc0` resource: the Windows CPU OpenBLAS build and, on macOS, the
  universal binary with `Backend = blas` (Apple Accelerate). Keep OpenBLAS
  as the installer default; an NVIDIA build is an explicit user choice in
  `update-engine-resources.md`. Install the same catalog entries as Linux. On
  Windows the extra entries are copies of `lc0.exe`, because symlinks need
  administrator rights; macOS uses symlinks. Validate every entry with a real
  search before installing, append catalog sections after Stockfish, and
  treat a failed Lc0 step as a warning that leaves Stockfish usable.
- Release archives are pinned by SHA-256 in the Linux, macOS and Windows
  installers and verified before unpacking. Publish `SHA256SUMS` with every
  release, and update the pinned values whenever an asset is added or
  re-uploaded under an existing tag; never add a bypass for the check.
- LC0 network weights are shared across architectures and operating systems.
  Install the complete archive only when the weights directory is missing.
  Do not inspect or repair individual networks. Refreshing weights requires
  moving the whole directory to backup first; existing collections are reused.

- Fork: no script of this repository installs ROMs. `install-engines.sh` excludes `roms/`
  when it unpacks MAME, and then puts back the ROMs that are in the backup
  (`restore-engines-from-backup.sh roms`). ROMs are copied with `keep_roms.py` only: it replaces
  nothing and a file gets its name when it is complete. Do not use `cp` or `tar` for them.
  A saved retro computer without ROMs must not keep PicoChess from starting. The documentation
  says where the player's own ROMs go; it names no source of non-free ROMs. ROMs that are on a computer are never removed
  or replaced; `move-engines-to-backup.sh` keeps those of the earlier backup. MAME does not
  end by itself when ROMs are missing: keep `MameUciProtocol` (`retro_roms.py`) for local
  MAME engines, or the start of such a computer never finishes.

## Piece Sets And Boards (Fork Feature)

The web page offers only piece sets under a free licence: `merida`, `cburnett`, `chessnut`
and `fantasy`. The list is `WEB_PIECE_SETS` in `server.py`; the style sheets
(`base.css`, `custom.css`, `theme.css`), `app.js`, `clock.html`, `settings.html` and
`configuration.py` name them too. A saved name that is gone falls back to `merida`, an unknown
board (`WEB_BOARD_THEMES` in `server.py`) to `natural_wood`. The board
pictures and `favicon.ico` are drawn by `build/make_boards.py`; change them there. A merge from
upstream must not bring the old sets back (`tests/test_web_pieces.py`).

The web pages have a look of their own, "Ivory and Black" (`WEB_LOOKS`, setting `web-look`), in files
of its own. It is the default (`appliance.common.web_look()`, the only place that says so); `classic` is the page of
the original program. As long as nobody has chosen, a board in natural wood is drawn in ivory (`picochess.py`). Its rules are in [`web/AGENTS.md`](web/AGENTS.md).

## Lichess Online Play (Fork Feature)

This fork can play games on lichess.org from the board through the Lichess
Board API. The user guide is [`docs/lichess.md`](docs/lichess.md). The code is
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

## App Board: Chess Apps Use The Board (Fork Feature)

PicoChess can lend the electronic board to a chess app on a phone. It shows
itself over Bluetooth as one of three boards that apps know (DGT Pegasus,
Millennium ChessLink, Chessnut Air). The user guide is
[`docs/appboard.md`](docs/appboard.md). The code is the `appboard/` package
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

## Appliance: Kiosk, Updates And Switching Off (Fork Feature)

`install-appliance.sh` turns a Raspberry Pi OS Lite into a chess computer: PicoChess
fills the connected display, and is updated and switched off from there. The user guide
is [`docs/appliance.md`](docs/appliance.md). The code is the `appliance/` package plus
small hooks in upstream files. Every hook asks `appliance.common.installed()` first, so
that a computer without the appliance behaves as upstream does.

- Rights are narrow on purpose. The user of PicoChess may run exactly the six commands
  in `appliance.common.COMMANDS` without a password. None takes an argument, and
  `reboot` is allowed only without one (`""` in sudoers). Do not add a command with a
  free argument, a script that the user can write to, or a general `NOPASSWD`.
- Root never runs or reads as code anything from the PicoChess folder, which belongs to
  the user, and does not trust what a process of the user printed: `installed()` accepts
  a commit hash only. The units run the copy in `/usr/local/lib/picochess-appliance`;
  the updater takes new system files from its own mirror in
  `/var/lib/picochess-appliance`. What it does inside the PicoChess folder it does as
  that user (`as_user=True`).
- So the boot updater of the original program (`picochess-update.service`) is not there on an appliance. Its unit has to be
  gone, not only disabled: `picochess.service` wants it. `install-picochess.sh` leaves it out there, `remove` brings it back.
  Every other computer needs it. A merge from upstream must keep both branches in `install-picochess.sh`.
- `gamesdb.service` has `DynamicUser=yes` on every computer, never `User=`: an older `install-picochess.sh`, which goes on
  running while it updates itself, would not put the name of the user in. The database has to be readable for everybody;
  the installers see to `gamesdb`, never to `/opt/picochess` itself, which the owner may have closed (then no games are shown).
- Whatever a later version needs in the system goes into the repository in a form that an
  update applies by itself: Debian packages into `appliance/packages.txt`, units into
  `appliance/units/`, everything else into `appliance.system.refresh()`. A change that
  asks the player to run a command by SSH is not finished.
- `appliance/wifi.py` is the one command that reads what to do: a JSON object on its standard input, never on the
  command line, where everybody could read a password. It checks every part itself, touches saved Wi-Fi networks only, and
  imports the standard library only (`python3 -I`). Do not let it take a path, a command or another setting of
  NetworkManager. A password never goes into an argument, a log, an answer or the state of `network.py`.
- A new network is on trial in `/run` with `autoconnect=false` until it has worked; only then it is written to `/etc`
  and what was saved for the same name goes. Keep that order: whatever dies in between, NetworkManager then finds the old
  network. `nmcli` says "could not be found" when a router with WPA3 refuses a password (`rejected`).
- `appliance/health.py` only reads, has no timer and starts at most one `vcgencmd` in ten seconds: it looks when a page
  asks for updates, which the display does every 20 seconds. A value that a computer does not tell is left out. Its
  warnings never come during a game (`game` of `update_status()`), and a page that shows one asks every few seconds, so
  that it goes when a game begins. A new problem needs its words in `network.html` and `appliance.js`.
- PicoChess imports `appliance/common.py`, `health.py`, `network.py`, `proxy.py`, `web.py` and `wifi.py` on every computer,
  Windows included: no module or function there that only Unix has, except inside a function that only an appliance calls.
- `appliance/proxy.py` is the only place that knows the proxy. Its file `proxy.env` belongs to the user, holds a password
  and is read by a shell too, which never runs it (`appboard/environment.sh`): everything in it stays percent-encoded and
  checked (`variables()`, `parse()`). Root reads it as that user, never as systemd's `EnvironmentFile`, which would open
  what a link points to. A saved password is not sent to another proxy. A new connection of PicoChess that does not use
  `urllib` has to ask `proxy_for()`. What comes after the answer to `CONNECT` and before TLS must not get into the reader of
  the encrypted connection: `encrypt()` makes a new one.
- The page `/network` needs an administrator on other devices, for reading as well. On an appliance the open page `/onboard`
  of the original program is closed (`_allow_onboard_without_auth()`), and `/onboard/wifi` and `wifi-hotspot` refuse.
- Updates are looked for by a timer and only announced. Nothing is installed without a
  tap, and neither a notice nor an installation may come during a game.
  `appliance.web.game_running()` decides that; when it cannot tell, a game is running.
  Lichess and the emulated boards for other apps count as a game as long as they are
  switched on. A new feature with games of its own has to be added there.
- The power can go at any moment, also during a mere search. `recover()` removes the locks
  that a Git which was cut off leaves behind, all Git commands of the updater wait for the
  disk (`core.fsync=all`), and a folder gets its final name only after `os.sync()`. Keep to
  this for new steps: whoever finds the final name trusts that the content is complete.
- The updater prepares and tests the new version beside the running one, and stops
  PicoChess only to exchange them. From then on `journal.json` says how to get back;
  `take_back()` is used when the new version does not start and, after a power cut, by
  `picochess-appliance-recover.service` before PicoChess starts. A new step between
  writing and deleting the journal has to be undone there. An updater that was killed is
  cleaned up by `ExecStopPost` (`tidy`) of its unit, and by the next one before it begins.
  A power cut can hit Git itself while it writes: `reset_after_a_break()` removes the locks
  that such a Git leaves (`index.lock`, `HEAD.lock`, the lock of the branch) and an index
  that cannot be read, before it resets.
- The way back first makes room, because a full card is what it fails for. The journal goes only when all of it has
  worked; otherwise the next start of the computer and the next update try again (`WAYS_BACK` times), and no update is
  installed meanwhile. That it failed is counted by writing over one digit of the journal, which needs no room; without the
  count every search would stop PicoChess for it. `way_back` in the result keeps the page from saying that the old version
  runs while it is not complete. Files that only the new version had are named by `git diff` and removed, before the backup is copied.
- When PicoChess is on the display while an update begins, the new version has to get
  there too: the kiosk is started again, and its page has to touch the file
  `common.page_seen_file()` (`wait_for_display()`). A player without SSH could not get
  out of a broken kiosk otherwise.
- A version that failed is remembered as `refused` and not announced again. The update
  page still offers it.
- An appliance keeps its engines. The engine update of the original program
  (`Event.UPDATE_ENGINES`: clock menu, `sys_update_engines` of `/channel`) moves the engine
  folder with the user's own entries to a backup and fetches the large package, which
  contains ROMs, at the next start. On an appliance `update_pico_engines()` does nothing,
  the clock shows `not here` (`appliance/texts.py`), and the computer is not restarted. Nothing on an appliance
  fetches the large package by itself. The guide tells how the owner gets it if he decides
  to: with `update-engines.py large`, which keeps what is there.
- The operating system is updated with `apt-get --with-new-pkgs upgrade`, never
  `dist-upgrade`, and without removing anything. Packages of Python lose the file
  capabilities that `install-picochess.sh` gives it, so `after_system_update()` puts
  them back.
- `appliance/kiosk.py` and `appliance/update.py` are programs of their own. They run
  outside of PicoChess and its event loop, may block and use a thread, and must not
  import modules of PicoChess that do more than `appliance/common.py`. In
  `appliance/web.py`, which runs inside PicoChess, the rules of the event loop apply.
- The kiosk waits for a connected display and must never keep PicoChess or SSH from
  running. It opens the browser anew when the page has gone silent (`page_silent` in
  `/update/status`), when PicoChess was restarted, or when it does not answer.
- Chromium may show only `127.0.0.1`, by policy. A page that needs another address will
  not work on the display; neither will a file dialog, a new tab or a download.
- `appliance.js` is added to every page by `ApplianceTransform`. jQuery may run a script
  again when it moves the page around; the guard at its top is needed.
- The on-screen keyboard writes its height into `--pa-keys` while it is open. A part of a
  page that is fixed to the screen and has something to type in ends above it:
  `bottom: var(--pa-keys, 0px)`.
- Every reason and step that `update.py` reports needs its wording in `update.html`; a
  test compares them.
- `config.txt` and `cmdline.txt` are changed by `appliance/boot.py` only: a marked block,
  a backup beside each file, and the same result however often it runs. One exception: when somebody chooses the country
  for the Wi-Fi, `raspi-config` (called by `appliance/wifi.py`) puts its word into `cmdline.txt`; `boot.py` leaves it there.
- `fan=pwm` is controlled by the kernel through `appliance/picochess-fan.dts`, never by PicoChess, so that it works without
  it. Whatever goes wrong there has to end in full speed: the firmware sets GPIO 12 high, and the overlay is
  asked for only when it is there. Level 0 switches the PWM unit off, which leaves the pin low, so an inverted signal
  is not offered. `refresh_fan()` brings a new overlay to an appliance with an update. The headphone jack of the
  Raspberry Pi shares the clock of the PWM unit.
- `install-appliance.sh` may break off anywhere and be run again. It checks what is
  there instead of remembering what it did, fetches engines into a folder of their own
  and moves only complete ones into place, and ends with a check of its own. Exit codes:
  0 done, 1 stopped with a reason, 2 wrong option. `install-picochess.sh` tells only some
  failed steps with its exit code, so never rely on it.
- Scripts that the user may start as root lie in `/usr/local/libexec/picochess` and belong to root. The installer puts
  them there; `install_bluetooth_scripts()` in `appliance/system.py` renews them with an update. A new one belongs into
  `HELPERS` there, and its source into `SYSTEM_PATHS` of `appliance/update.py`. Never let a sudo rule name a file in the
  PicoChess folder.
- The Python of the system gets no rights (`setcap`) any more: `picochess.service` gives them to PicoChess alone
  (`AmbientCapabilities`). `drop_python_rights()` takes the old ones away at the next start of the computer, except with a
  DGT Pi, and only when the unit has that line.
- Everything the kiosk installs comes from the package sources of the operating system,
  free software only.
- `HooksTest` in `tests/test_appliance.py` checks the hooks in the upstream files. When
  one fails after a merge from upstream, put the hook back, do not adapt the test. The
  tests use stubs for every command that needs root.

## Chess Clock On The Display (Fork Feature)

The package `chessclock/` is a chess clock that will replace the DGT 3000 on
request, on the display and also without an electronic board; see
[`docs/chessclock.md`](docs/chessclock.md). `chessclock/` calculates the times,
`clockview/` is the page `/chessclock`, its commands, the tones and the input of
the lever. The clock is used by two people; engine and Lichess games do not use
it yet.

- Time is calculated in one place only: `ChessClock._advance()` in
  `chessclock/core.py`. Views, sounds and the board read `snapshot()` and send
  commands; they never count time themselves. A test checks that no other
  function takes time off a clock.
- `ChessClock` reads no clock and starts no timer. Every command takes its
  moment in nanoseconds of `time.monotonic_ns()`. Keep whole numbers; do not
  introduce floats, `time.time()` or "subtract one second per tick" logic.
- `snapshot()` and `to_dict()` must not change the clock. A press with an
  earlier moment (time given back by the board) relies on that.
- The clock never decides a game. It reports flags; the players enter results.
- The package imports only the standard library (a test checks it). Hooks into
  the original files stay small, as for Lichess; `HooksTest` in
  `tests/test_clockview.py` checks them.
- The clock with hands (`clockview/analog.html`) shows what `dial_seconds()`
  in `view.py` says; a time that is up stands at 6 o'clock. It is offered only
  for settings that `suits_analog()` accepts. Its flag is drawn from the dial
  alone and falls at every full hour; only a time that is up (never a control
  that the game goes on after) is marked red and gets the gong. Its tick is
  played by `Ticker`, a player apart, out of the stereo channel of the seat of
  the running clock. Tick and star step come from the same second of the
  running side; the page delays the star by `tick_delay` for the start-up of
  the player. Do not start a tick ahead of its second: a press could then add
  one that was never completed. It carries no name or mark of a real clock.
- The page draws the strings it is given. It does not count time down: the
  controller sends a new state when a shown string changes. Keep it that way;
  a time counted in the browser would drift and disagree with the clock.
- The `:active` rule for the halves of the clock in `chessclock.html` keeps browsers
  from moving a touch at their edge to "Pause". It has to stay, in every look.
- A press by hand asks `Table.takes_press()` first: while the electronic board
  works the clock, a press without a move does not switch it.
- Tap and keyboard end in `ClockController.lever()`, the real lever in
  `rocker()`, everything else in a command of the same class. A new input goes
  there too, not to `ChessClock`. `rocker()` differs because a real lever stays
  down: the clock of the end that is up has to be the next one to run.
- A press of the lever that does nothing because the hands are being set is said on the pages (`lever_waits`). A signal
  that does not come to rest (`SHAKY`) is only reported; presses count as before.
- `clockview/lever.py` reads GPIO 5 and 6 with `gpiod` inside the event loop. No
  thread, no polling. Keep the moment of the kernel's edge as the moment of the
  press, and call `LeverPins.catch_up()` before anything a press may have come
  before (every command, `ClockService.before_due`). Nothing that goes wrong
  there may reach PicoChess: it ends in `LeverPins.state`, which needs its words
  (`l_...`) in `chessclock.html`. Only chips in `CHIP_LABELS` are touched, and
  only when the lever is switched on.
- Tones are played on the computer by a program of their own, never through the
  talker queue of PicoChess (they would wait behind announcements) and never in
  the browser (a phone on the network must not beep). `clockview/sounds/*.wav`
  are made by `clockview/make_sounds.py`; do not add sounds from elsewhere.
- However many tones are asked for, only a few programs run (`Player.play`), and
  a tone whose moment is over is left out. The settings of the view are written
  by one task at a time.
- Without a password another device may only play (`PLAYING` in
  `clockview/controller.py`). A new command that sets something stays out of
  that list; it then goes to `/chessclock/command`, which needs an administrator.
- A tap names what its page showed (`seen`). Keep it: a tap held up in the
  network would otherwise count as the next move.
- The clock page gives no chess knowledge. A game on it (`in_use()`) holds back
  updates of the appliance, but a clock left behind by its players does not.
- A command that raises `ValueError` leaves the clock exactly as it was
  (`_all_or_nothing`): check values before changing anything, and put the
  decorator on every new command. A state the clock can get into must be one
  that `from_dict` reads back; the random games check both after every step.
- `ClockService` runs on the shared event loop. Only the file write of
  `ClockStore` goes to the executor. A restored clock comes back paused.
- The watcher of `ClockService` calls `poll` only when the clock has something
  to do: `poll` fixes the moment, and a press that gives time back could not
  reach behind it. It does not wait with `asyncio.wait_for`, which up to
  Python 3.11 can swallow the cancellation by `close()`. Run the clock tests
  with Python 3.11 as well after a change of the service.
- Events reach all listeners in the order they happened, also when a listener
  gives a command (`_to_tell`). The numbers that put saves in order come from
  the `ClockStore`, not from its users.
- Rules where the DGT 3000 manual is silent are listed as assumptions in
  `docs/chessclock.md`. Change them only together with the tests and
  `tests/chessclock_reference.py`, which is a second, slow implementation that
  random games are compared against.
- The existing `timecontrol.py` stays the clock of engine and Lichess games
  until a later step replaces or connects it on purpose.

## Clock With Hands On The Main Page (Fork Feature)

`clockhands.py` holds the choices `web-clock` and `web-clock-sounds` and plays gong and tick in games against PicoChess;
`ivory.js` draws the hands (rules in `web/AGENTS.md`, guide in `docs/look.md`).

- Nobody counts time for it. The times are those of the web clock (`WebVr`), the tick comes from its `_runclock()`.
- The web clock counts whole seconds: it is up to a second ahead of `TimeControl`, or is stopped before its last second.
  Its 0:00 therefore does not mean that a time is up. Only `flag_falls()` says so (`fallen` in `clock_hands`), first
  thing in the `OUT_OF_TIME` handler and when Lichess ends a game on time. It strikes the gong in the same moment, before
  `stop_clock()`, which takes most of a second. Until then the page holds the hand one second before 6.
- `gong_first()` then gives the voice the rest of the time that the gong needs, and tells whether the same game still
  goes on. These two are the hooks in `mainloop.py`; with digits they change nothing that is seen or heard.
- A flag goes up again with the first second of a time that was set anew (`SET_ANEW`, also in `ivory.js`).
- `clock_times` in the system info is for pages that are opened while the clock shows a text.
- The end of a time stays a warning as in the original program: it ends no game.
- Hands are for `blitz` only (one time for the whole game). Anything else would turn them back.
- `HooksTest` in `tests/test_clockhands.py` checks the hooks. When one fails after a merge from upstream, put it back.

## Boards Other Than DGT (Fork Feature)

What this fork adds has to work with every board that PicoChess reads: Chessnut, Millennium
(ChessLink), Certabo and Sentio, iChessOne, Novag Citrine. The user guide with the limits of each
board is [`docs/boards.md`](docs/boards.md). None of it was tried with the real devices; keep
saying so until it was. The tests are in `tests/test_other_eboards.py`.

- A new feature takes positions from `Message.DGT_FEN` / `Event.FEN` and shows moves through
  `Dgt.LIGHT_SQUARES`, texts and voice. It must not ask for a DGT board or a DGT clock. Without a
  DGT clock the display is the clock: a text with `maxtime` gives way to the times there, while a
  DGT clock that stands keeps it.
- Which way round a board stands is recognized while most pieces are on it. The drivers save it in
  their `*_config.json` (`reversed`, ChessLink: `orientation`), because a program that starts in an endgame cannot see it.
- The Sentio knows occupied squares only and follows the game move by move. A position that
  PicoChess sets up by itself (restart, takeback) is told to it by `CertaboDisplay` with
  `expect_position()`; every new way to change the position has to end in `Message.START_NEW_GAME`
  or `Message.TAKE_BACK`, or the board does not follow. While the pieces are those of two players beside the chess
  clock, it is told their position instead (`two_players_position()`).
- The Sentio may assume a move only when it is the one that was announced. A guessed move of the
  player would go to Lichess, which takes nothing back. An assumed move that turns out to be a
  piece in the hand is no takeback (`_has_gone_back()`).
- The Citrine keeps the game itself and sends moves, not positions. Against the engine it fires
  `KEYBOARD_MOVE`, `TAKE_BACK` and `NEW_GAME` as in the original. While Lichess is on or a chess app
  uses the board (`serve_app()`) it reports positions like the other boards, because there a takeback
  of the player is no command and a move has to be compared with what the server or the app waits for.
  It has made a move of the opponent as soon as it shows it; the hand follows, unseen.
  The original suppresses the numbered echo of such a move since v4.4.2. This fork does not: that echo is what tells
  PicoChess that the move was made (`_handle_move_line()`). Keep it so in a merge.
- The chips of a Certabo do not tell their colour. `CertaboCalibrator._is_turned()` and
  `Protocol._colours_are_wrong()` find out who sits where; `colours_confirmed` in its settings ends
  that once White has begun with the colours that were found. Without it a black piece that is
  touched by mistake would turn the board round. With pieces from its settings it goes on looking
  for unknown ones in the starting position. While it learns the pieces, nothing else may
  switch its lamps.
- Chessnut, iChessOne and ChessLink use the Bluetooth adapter of the computer. A feature that takes
  the adapter for itself shuts them out and has to say so.

## Two Players On The Board (Fork Feature)

The package `twoplayers/` lets the electronic board work the chess clock of the
display and writes the game down; see [`docs/chessclock.md`](docs/chessclock.md),
"The electronic board".

- While `Stage.PLAYING` lasts no engine works. `TwoPlayersHost.hold()` sets the
  `FairPlayLock` before anything else, `release()` takes it off at once; the rest
  (`_follow()`) comes in the event loop, one after the other. `FairPlayLock` is a
  single switch: Lichess refuses to start while two players have the board, and
  `why_not()` keeps the board from them while anybody else holds the lock. A new
  user of the lock has to respect both.
- Positions, board moves and events pass `two_players_take_message()` and
  `two_players_take_event()` first. A new event is refused during such a game
  unless it is in `PASSED_ON` (harmless) or `DROPPED` (nobody waits for an answer).
- The drivers call `feed.note()` when a position first appears, before their own
  waiting time, some of them from a thread. It must stay cheap and never raise. A
  driver that does not call it works as well; its moves count from the report.
- Everything the table does follows from the feed and its moments, never from when
  it is called: `look()` may run at any time and as often as wanted. Keep it so;
  the random games in `tests/test_twoplayers.py` depend on it.
- In mode `write` a press can come before the board has reported the move. `ClockGame`
  finds its move by the moment since when the move stood; a press after which clock and
  board agree settles all moves before it (`_settled`). Do not decide this by the number
  of the move alone: players forget presses and play on.
- A move is pressed with `earlier_ns`, a move changed at once is undone with
  `retract()`. `ClockService.grace_ns` holds a flag back for a move that is not
  reported yet. `table.catch_up()` runs before a flag and, with `stops=True`,
  before a command that stops the clock; only a position that still stands may
  count there, never an earlier one: the piece is in the hand again. A command
  that has nothing to do with the clock must not make a move count.
- The factory setting is `write`: the players press the clock, the board never does.
- Nobody gets help before a result was entered: `show()` refuses, and a game that
  was looked at (`looked_at`) is not written on.
- The page works before `install()` is called. `Table.arrive()` takes the board
  over for a clock that was started meanwhile.
- The program enters no result and gives no chess knowledge beyond "no legal move"
  and the end by mate, stalemate or lack of pieces.
- `HooksTest` in `tests/test_twoplayers.py` checks the hooks in the upstream files.
  When one fails after a merge from upstream, put the hook back.

## Chess Trainer (Fork Feature)

The package `trainer/` is the chess trainer: it knows chess, the lessons and the
players, and lets a lesson run on the board and the display; the lessons are the
JSON files in `lektionen/`. The guide is [`docs/trainer.md`](docs/trainer.md).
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

## Signing In On Other Devices (Fork Feature)

The package `accounts/` decides who may do what from another device; the guide is
[`docs/accounts.md`](docs/accounts.md). The users are the players of the trainer.

- `Guard` in `accounts/web.py` is the only gate. `_require_auth_if_remote()` asks it for
  an administrator, the trainer for any user. A new page that is not for everybody calls
  one of them in every method, after a wait once more. A merge from upstream must not bring
  back `WWW-Authenticate`: the browser would ask for the user of the Raspberry Pi again.
  `_require_auth_if_remote()` is a plain function here and a coroutine in the original since v4.4.2: take the `await` away
  from every call that a merge brings, or the page fails with an exception.
- The display may do everything, except give rights (see below). `appliance.common.is_here()` alone decides what that is: an
  address of this computer and its name in `Host`, because a web site can lead its own name to
  127.0.0.1. Whatever would put a proxy on the computer in front of PicoChess gives
  everybody these rights.
- Playing on `/channel` is open to everybody, but the buttons of the clock and positions lead
  further: the menu, restart, two queens that switch off. `_leads_beyond_the_game()` in
  `server.py` lets others press the buttons of the game only, and those only while no menu is
  open. A new button, menu or command of that kind belongs there. `/onboard` is open only
  until there is an administrator (`_onboard_is_open()`).
- Users of the operating system count only with `web-system-login`, which is off: asking holds
  up the event loop, and the password is the one of SSH. Do not remember anywhere else that a
  request was let in; whoever signs out would still get in.
- `Guard` never waits: `who()` reads memory only. Passwords are compared in a thread, one
  at a time, and only through `Accounts._guess()`, which holds up who guesses. Compare no
  password or code anywhere else.
- At the display nobody is signed in (`Visitor.here`). Once there is an administrator, whatever gives a right asks there for
  the password of somebody who has it (`_confirm`, `_ask_for_rights`): adding users unless `everyone_adds`, the setting itself,
  `may_add`, administrators. A new action that gives a right belongs there too. Only a new password stays free, the way out
  for a forgotten one; the owner of the project decided this.
- A player is added through `Accounts.add()` only, from `/users` and from the trainer. Who may add users gets no other right:
  no rights, no password of others, no name that is taken (several of one name keep each other from signing in).
- The setup code opens everything. It is shown on the display (`/users/status` for a local
  request only) and on the terminal, never in a log, a URL or an answer to another device.
  Without an administrator it counts without limit, else for `CODE_SECONDS`.
- Only an existing player counts as administrator. The last one cannot be demoted or lose the
  password: the way in with a code would be open again. No administrator can be deleted.
  Whoever deletes a player does it through `Accounts.delete()` and tells `Accounts.went()`.
- What makes an administrator or takes from one needs the password of whoever asks
  (`_ask_again()`), except on the display: a phone left lying about must not be enough.
- A device that is limited to one player cannot take the name of another player.
- `Store` writes a new state as a whole, keeps the file of before and never writes over one
  of a later version. A new field needs a new `VERSION`; the file keeps the old number as long as nobody has used the
  field, or an update that is taken back would lock everybody out. With a file of a later version nobody adds a user
  (`Accounts.add()`): who may is in a file that this program cannot read. `python -m accounts` runs beside
  PicoChess and touches the code file only.
- On the main page `post()` in `clock.html` answers with true when a choice was refused, and `close()` waits for that
  answer: the menu stays open, `account-strip.js` says why, and `reloadSettings()` shows what is really set. Whatever sends
  a setting from the menu uses both. A new setting that needs an administrator goes into `AGAIN` of that script if it may be
  made up after signing in; nothing that ends a game or switches the computer off belongs there. `login.js` asks with
  the event `picologin` first, so that a refusal is said in one place. Only `closeNow()` closes the menu at once.
- The menu reads settings back through `ask()` only, which waits for a choice that is still on its way. What was chosen for
  the tutor stays on its tile until PicoChess has confirmed it (`tutorChosen`, up to half a second for Coach), because
  `get_current_settings` tells the old value until then. Without a confirmation the page shows what is set after three seconds.
- `[data-plain]` keeps the translation of the menu away from names.
- `PLAYER_SETS` in `server.py` (voice, its speed, volume) is all that a device may set without an administrator, and only while
  it plays. `Control.plays()` decides that. It is stricter than `may()`: no running game, a game of which nobody knows whose it is,
  the trainer, an app or two players at the clock leave it to the administrator. The owner of the project chose these three; ask
  them before another one is added. What such a command brings along comes from anybody in the network, so it has to be checked like
  the name of the speaker, which goes into `picochess.ini` and into a path. The menu of the clock stays closed.
- Names are put into pages with `textContent`. `after_login()` keeps `/login?next=` from
  leading to another web site. A changing request needs the same origin.
- Every reason of `AccountError` has its words in `accounts/texts.py`; a test compares them.
- `HooksTest` in `tests/test_accounts.py` checks the hooks in the upstream files. When one
  fails after a merge from upstream, put the hook back.

## Board View (Fork Feature)

The package `boardview/` and `web/picoweb/static/js/boardview.js` with
`css/boardview.css` show on the display where pieces have to go, and the lamps of
an app. The main page uses them (guide: [`docs/board-hints.md`](docs/board-hints.md)),
and so does the trainer.

- `boardview.plan(current, target)` gives the hand moves between two positions, no
  plan being shorter, in an order that can be followed (pieces that swap squares:
  one waits aside). `hand_moves()` counts them; `trainer/umwandeln.handgriffe()`
  gives the same number (a test compares).
- `boardview.picture()` turns this, and lit squares, into the data for the script.
  It knows only the positions it is given. `target` must be a position that is
  known to be the one the pieces should have, including an announced move; never
  one that somebody would like to see. Without it, as with an app of which only
  the lamps are certain, nothing is said about setting up. No move is suggested
  and no engine is asked, so the view stays fair in games against others.
- The script decides only when to show: hints wait (`delay`, or `wait` of the
  picture), lamps are shown at once and blink only when the app does, `stay` keeps
  the board on the screen. It draws the whole board itself (pieces as they stand,
  ghosts of the missing ones), so it can lie over any board. Call `show()` again
  after every change, also with nothing to do, or the view does not go away.
- Red solid frames mean a piece has to go, green dashed frames that one has to
  come, amber rings are lamps; every mark has a sign as well (cross, dot, plus,
  arrow), so that colour is never the only sign. No blur, shadows or gradients,
  and blinking changes in two steps only (Raspberry Pi 4).
- The package imports only the standard library, `chess` and itself, apart from
  `host.py`. Words for the six languages of the page are in `boardview/texts.py`.
- `boardview/host.py` is the connection to PicoChess and not imported by the package.
  `BoardHelp` looks at the state of `MainLoop` every 0.15 s, changes nothing there and
  sends `BoardView` to the pages when the picture has changed, `null` for nothing. Keep
  it a reader: no event, no lock, no hook in the game logic. The picture is made anew
  only when something in `_is_new()` differs; whatever else it comes to depend on has to
  be added there.
- While a game is being read (`no_hints()`, `@without_hints` in `mainloop.py`) the game of
  PicoChess is not the one on the board, and nothing is said. Whatever else replaces the
  game over several `await` needs the same.
- Nothing may get out of `BoardHelp.run()`: its task ends PicoChess when it fails.
- `boardview/follow.py` decides what counts as wrong. A lifted piece and every step of a
  legal move, of the announced move or of a takeback is no mistake (`HAND_WAIT`).
  `Follower` tells whether PicoChess has left the pieces (takeback on the page, a loaded
  game) or the hand: only in the first case are many pieces named, or any after the end
  of a game. Legal moves are used only to stay silent; what they lead to is shown to
  nobody. An answer that was made without the announced move first is kept in the target.
- PicoChess needs more than half a second to take a finished move, and seconds for another move
  than the announced one (`OTHER_MOVE_WAIT`, longer than training needs). `is_finished()` marks
  such a picture `anew`: a hint on the screen goes away and waits again, or it would ask to
  undo a right move. Not for a position that PicoChess has asked for: there a step on the way
  may look like a move, and the hint has to stay.
- For an app the target comes from `LampReader.known_game` only. It is `None` as soon
  as the lamps may mean anything else: an app that is further ahead, moves taken back
  there, a promotion, lamps that do not fit. Rather say nothing. `Mirror` in
  `tests/appboard_table.py` checks in all stories of the app board that it is always a
  position of the app; keep that check.
- `NOEBOARD`, the Citrine and the OSA boards get no hints (`WITHOUT_PIECES`): nobody
  knows where their pieces stand. Neither do two players, nor `Mode.PONDER`, except on
  the way back to the checkpoint. A board that is not connected gets none either: they would lie over the pieces of the page
  and catch the move that should lead to the question whether to play on the screen.
- `board-hints.js` puts the view into the page. A tap hides hints until the pieces were
  right once; the lamps of an app stay. The setting `board-hints` (`WAYS`) travels with
  the picture, so that it takes effect at once on every page.
- `HooksTest` in `tests/test_board_hints.py` checks the hooks in the upstream files. When
  one fails after a merge from upstream, put the hook back.

## Name In The Game (Fork Feature)

A new game started on a page carries the name of who has signed in there (`playername.py`). The request
puts it into `Event.NEW_GAME(player=…)`, `state.player` keeps it, and every `START_NEW_GAME` brings it to the
web display, whose headers the PGN takes over. `player` is empty for the display and for who has not signed in; then the
name of `pgn-user` counts. An event without `player` (the board, the clock) keeps the name as long as nothing was moved,
because setting the pieces up is a new game of its own.

- `user_name` in `system_info` is what is shown. The setting is `own_name`; the menu shows and changes that one only, or
  the name of a user would get into `picochess.ini`.
- The rating belongs to `own_name`. PicoChess says it again before every game and after a change of the engine
  (`update_elo_display()`), so what comes with `SYSTEM_INFO` goes through `playername.note_news()`.
- There is one rating, and only games of `own_name` change it (`rating_counts()`). Without a name there, every game counts.
- Names do not go into the log: `pgn.py` logs moves without headers.
- `presence.py` lends a name to a game that nobody has started on a page. It reads the state twice a second and tells it with
  `Message.PLAYER_NAME`. Whoever opens the page gets the game before its first move; a page that has only connected
  again (`/event?again=1`) does not. As long as `own_name` is "Player", the only user who has the page open stands in, also
  during a game, but not for one started on another device without signing in (`guest` of `Event.NEW_GAME`). It never
  replaces the name of a user in a game with moves or in one started on a page, and leaves finished and loaded games
  alone, because the page and a saved PGN must not contradict each other. A new way to use the board without PicoChess
  belongs in `_others_play()`.

## Ending A Game With The Kings (Fork Feature)

`kingsign.py` watches the kings on the board during a game (guide: `docs/board-hints.md`). It reads the
state like `BoardHelp` and only fires `Event.DRAWRESIGN`; the sign of the original (`_drawresign()` in
`dgt/display.py`) stays as it is and is taken at once.

- Kings in the centre among other pieces count only after a rest, and only if the other pieces stand as in the
  game (`centre_is_meant()`). A king that takes one step to the other one is no sign: it may be a wrong move. In
  `KINGS_MAY_TOUCH` only the sign of the original counts.
- The square on which the own king resigns is chosen anew each time, stays the same as long as the king stands
  wrong, and must never be one that the king could reach by a move, a takeback or castling (`squares_of_king()`).
  It counts only after it was named, and never without a running game against an engine.
- Never on Lichess: a resignation there cannot be taken back.
- The sign of the original and the one of `kingsign.py` can both come for the same kings, and stopping the clock
  takes most of a second. The `DRAWRESIGN` handler in `mainloop.py` therefore looks at `game_declared` again after
  it has stopped the clock, or the result would be declared and the rating changed twice.
- A Sentio and a Citrine do not tell where a king stands that is not part of a move: no sign there (`docs/boards.md`).
- The voice names the square once (`Message.RESIGN_SQUARE`), the clock again and again. Speakers without the clips
  (`resign-king.ogg`, `on-f-3.ogg`) stay silent.
- `dispatcher.py`: when the time of a text is over, `display_hash` is cleared. Otherwise the same text is
  swallowed the next time ("set pieces"), or stays on the clock (`tests/test_dispatcher_texts.py`).
- `dispatcher.py`: the lock of a clock is an `asyncio.Lock`, unlike in the original (v4.4.2). A command waits while it is
  handled: the text "PicoChess" reads the tags of Git in a thread. With a `threading.Lock` the next command for the same
  clock stopped the whole program for ever, for example when a board came back while another text was shown. Never hold a
  lock of `threading` over an `await`.

## Starting And Ending A Game On The Page (Fork Feature)

The main page has keys for a new game, a draw offer and resigning in both looks; guide:
[`docs/look.md`](docs/look.md). `web/picoweb/static/js/game-keys.js` asks and sends,
`gamekeys.py` holds what the main loop needs, called at four places there.

- Whatever ends a game asks first, through `PicoAsk()`: no `confirm()` (the kiosk and the
  look cannot draw it), the safe answer has the focus, and no answer counts in the first
  half second. No other place of the page may send `new_game` or `resign_game`; a test checks it.
- "Change" in the question for a new game opens a page of the menu with `picoOverlay.openAt(id, then, note)`: a choice and
  "Back" lead to `then()`, so that the question comes back with the side. While a chosen engine loads (`engineChosen()`
  until `engine_ready` in the system info, sent for `ENGINE_READY` and `ENGINE_FAIL`) no game can be started there.
- `PicoGame.isOff()` is the only place that decides which of the keys and tiles for a game do nothing now. Both looks and
  the menu ask it. While the menu of the clock is open, hint, evaluation and sides work that menu and stay alive.
- A new game always begins with White for the player. Black is reached by `Event.SWITCH_SIDES`
  at the end of the `NEW_GAME` handler, and with an electronic board only once the pieces
  stand ready: setting them up is a `NEW_GAME` of its own and would give White back.
  `state.black_wish` carries the wish from one game to the next and ends with the first move.
- `Event.OFFER_DRAW` is an offer, `Event.DRAWRESIGN` a result. The engine is not asked anew:
  `takes_draw()` uses the evaluation of the search that chose its last move, and declines
  without one. On Lichess the opponent decides; if that player has offered, the same event
  accepts and ends the game, so the page has a question of its own for it. A question goes away
  when its answer would mean something else now (`askToEnd()`, `condition`).
- `game_over` in the system info (from `ModeInfo`, `_publish_game_over()`) locks what needs a
  running game, and `Event.PAUSE_RESUME` does nothing after a result. Without both the clock
  would start again and the ended game count as running.
- Every page turns its board to the player's side when that changes (`followSide()`).
  `black_comes` tells that Black was wanted while the game still begins with White. Taking
  moves back by hand changes `play_mode` with every move, so the page waits then.
- Without an electronic board PicoChess makes the engine's move itself half a second after
  announcing it. `move_generation` in the `BEST_MOVE` handler keeps it out of a new game that
  began meanwhile.
- `OFFER_DRAW` is refused by default while an app or two players have the board. Keep it so.

## Playing On The Screen Without The Board (Fork Feature)

`screenplay.py` lets the player go on on the page when the electronic board that is set is not there; guide:
[`docs/look.md`](docs/look.md). `web/picoweb/static/js/screen-play.js` asks, words are in `web/screen_texts.py`, and in
`lichess/view_texts.py` where Lichess asks the same. It is the counterpart of `lichess/screen.py` for games against the engine.

- Exactly one counts, the board or the screen, and the screen only after the player has asked for it. `board_type` is
  `NOEBOARD` then and `_screen_board_kind` keeps the board that is set. Who needs to know which board it is asks
  `set_board()`; whether the pages take moves tells `board_counts()`, the only place that decides `has_board`.
- While the board is there nobody gets to the screen (`why_not()`), and the server refuses moves of a page.
- A move of a page must never stay without an answer: `missing` in the status makes the page ask before the move. Whatever
  closes the question without a choice puts the piece back. A new way to make moves on a page has to call `settleMove()` first
  and `checkMove()` afterwards.
- Without a board nobody moves for the engine (`_moves_for_the_engine()`): `user_move()` of the original takes such a move and
  tells no page, and the game stands still.
- Nothing changes by itself, with one exception: no page is open and somebody moves a piece on the board. A restart goes back
  to the board; nothing is saved.
- While the screen counts, positions of the board are noted only (`screen_take_message()`), and an announced move of the
  engine is made without hands. Whoever takes the board for something else calls `leave_screen()` first.
- `start_whites_clock()` (`gamekeys.py`) starts the clock only for a game that was begun with White on a page and without a
  board. Opening a page, a restart and `NEW_GAME` of a board start none. `note_new_game()` lets such a game be replaced
  although nothing was moved.
- `player-below` is about the pages only and goes through `sideBelow()` in `game-keys.js`. It never turns the board of the clock
  round (`get_flip_board()`); with that one turned, the left time of a clock is that of Black (`WebVr.black_left`).
- `HooksTest` in `tests/test_screenplay.py` checks the hooks. When one fails after a merge from upstream, put it back.

## Who Controls A Game (Fork Feature)

`gamecontrol.py` decides which device may touch a game against the engine; guide: [`docs/accounts.md`](docs/accounts.md),
"Wer die Partie steuert". The pages have `web/picoweb/static/js/control.js` (`PicoControl`), the words are in
`web/control_texts.py`. The owner of the project decided the rules; an administrator is no exception.

- The server refuses, the pages only show it. `may_control()` guards the actions of `LICHESS_PLAYERS_ONLY` on `/channel`, so a new
  action there that concerns a game belongs in that list, and into `BEGINS` if who sends it begins to play. Whatever takes the
  board away from a game (as Lichess, a chess app or the trainer) asks `may_start()`. The answer is HTTP 403 with the header
  `HEADER`; a page that sends such a command says so through `PicoControl.refused()`.
- A device is a browser with a random cookie, never an address. Only its digest is kept, no name and no cookie in the file or in
  the log. Every page that is fetched gets the cookie (`remember_device()`). The display is the device `DISPLAY`.
- The game of a user goes to the same user only. For anybody else `_end_for()` saves it with its times and ends it; nobody gets
  it to play on. A new way to a game (loading, resuming) has to keep that.
- `runs()` is the only place that says whether somebody has a game. Another way to use the board belongs into `_others_play()`.
- While a game rests (`_rests()`: analysis, a lesson, a chess app) everybody may do what those allow, and nobody becomes its
  owner by that, because most of it is refused later on. Only a game that has really taken its place (`_which_game()`) has another.
- A game that is over: anybody may begin another one, only who played it may go on with it (`GOES_ON`, `_played`).
- The name in the game follows who plays. `presence.py` lends none to a game that was begun on a certain device
  (`begun_elsewhere()`), and a lent name gives no keys there. Who begins without "new game" gets it once the game runs (`_nameless`).
- The cookies of a websocket are those of the moment in which it was opened. `_who()` therefore asks with what the browser has
  signed in last (`_logins`, in memory only), or a second window would be shut out.
- A request on the clock must not leave an open menu covered (`_say_at_board()`).
- On a board the owner says whose game it is, and `_keys` holds the devices of guests who were allowed in. Its moves, its clock
  and the display are never refused. Who carries the game to the screen (`_mover`) plays alone there.
- Whatever who plays does answers a request (`_still_there()`, `_look_at_pieces()`, a tap beside the question).
- `tell()` runs before news are sent: a page has to know how things stand before it is told that it may begin.
- After a restart the name in the headers of `last_game.pgn` decides whose game goes on, the saved owner only without one.
- While who plays types or thinks nothing may cover the board: the strip lies above the keys, not over the pieces.
- `HooksTest` in `tests/test_gamecontrol.py` checks the hooks. When one fails after a merge from upstream, put it back.

## Third-Party Components (Fork Feature)

`licenses/components.json` is the only list of third-party components. Whoever adds, updates
or removes a library, font, image, voice, book, engine or net changes it too and runs
`python3 -m licenses`, which writes `THIRD-PARTY.md` (a test compares them). Record unclear
rights as `unclear`; do not guess a licence.

- A licence that names its owner (MIT, BSD) gets a text of its own for that component, with the
  real copyright notice; never the empty template.
- `etc/dgtpicom-source/` is the source of the two programs in `etc/aarch64/`. They belong together: whoever takes other
  programs, also in a merge from upstream, needs the source of exactly those (`SOURCE.md` there tells how to compare).
- The photos of the DGT 3000, the protocol PDF of DGT, `ShortManual.pdf` and `docs/picochess_move_cycle.pdf` (the same
  text as the `.md`) were removed on purpose; a merge from upstream must not bring them back.
  `tests/test_removed_files.py` checks both rules.
- `licenses/engine_notes.py` claims the details only for the surveyed file: `sha256` in
  `components.json` holds the checksums of the files of release v4.4.1, for aarch64 and x86_64. Whoever
  takes other engine files or nets into the list updates their checksums, or the notes call them
  not surveyed. Two packages can ship different engines under one name (`a-stockf`); then only the
  checksum tells which entry counts.

## Reference Branches

- `web-client-424` is a permanent side branch for accessibility reference
  material, especially older web-client behavior that may help users with poor
  eyesight on 7" 1024x600 touch screens.
- Do not merge `web-client-424` into `master` or feature branches. When it is
  useful, inspect it with `git diff` or copy only specific design ideas or files
  and adapt them to the current codebase.

## Touch Points

- `install-appliance.sh`, `appliance/`
  - installation, kiosk, updates, boot settings (fork feature)

- `lichess/`
  - Lichess Board API client, session and `MainLoop` mixins, playing on the screen (fork feature)
- `web/picoweb/static/js/lichess-view.js`
  - the main page while Lichess is on (fork feature)
- `appboard/`
  - the boards that chess apps see, their Bluetooth helper, and `MainLoop` and
    `DgtDisplay` mixins (fork feature)
- `chessclock/`
  - chess clock for the display: core, presets, saved state, service (fork feature)
- `twoplayers/`
  - the electronic board works that clock and writes the game down (fork feature)
- `trainer/`, `lektionen/`
  - chess trainer: rules with reasons, lesson format, the lessons, players and
    their progress, lessons on the board and the display (fork feature)
- `accounts/`
  - signing in on other devices, users, setup code (fork feature)
- `boardview/`
  - shows on the display where pieces have to go, and the lamps of an app (fork
    feature)
- `clockhands.py`, `web/picoweb/static/js/clock-dial.js`
  - clock with hands on the main page, its gong and tick (fork feature)
- `playername.py`, `presence.py`
  - name of the user in the game (fork feature)
- `kingsign.py`
  - resigning with the kings on the board (fork feature)
- `movespeech.py`, `announcements.py`
  - how moves are worded, and the choices for it (fork feature)
- `gamecontrol.py`, `web/picoweb/static/js/control.js`
  - which device may control a game against the engine, requests between devices (fork feature)
- `screenplay.py`, `web/picoweb/static/js/screen-play.js`
  - playing against the engine on the screen while the board is not there (fork feature)
- `gamekeys.py`, `web/picoweb/static/js/game-keys.js`
  - new game with a colour, draw offer, resigning on the main page (fork feature)

- `mainloop.py`
  - tutor/engine routing policy
  - `engine_mode()`
  - `analyse()`
  - `NEW_ENGINE` handling
- `picotutor.py`
  - tutor analysis enable/disable gate
- `server.py`
  - web analysis clear/reset handling
- `dgt/display.py`
  - clock-side cached analysis reset
- `web/picoweb/static/js/app.js`
  - frontend handling for cleared analysis sources

## Regression Checks

- Installer tests must explicitly isolate the repository path after parsing:
  `install-picochess.sh` assigns its own `REPO_DIR`. Mock privilege commands must
  record intended actions, never execute backup or installation scripts.
- Run unit tests through the repository virtual environment. Use
  `venv/bin/tox -e unit` for the full unit suite, or `venv/bin/python -m
  unittest ...` for focused unittest runs. Do not start with the system
  `python`/`python3`, because it may miss Picochess test dependencies such as
  `chess`, `configobj`, `flask`, and `asyncssh`.
- Fork: `tox -e static` runs mypy through `tools/check_types.py` and fails on messages that
  are not in `tools/known-type-errors.txt` only. The list holds messages of the original
  program that were looked at and are harmless; they are not repaired here, so that merges
  from upstream stay easy. Repair a new message in code of this fork. After a merge from
  upstream or a new mypy version look at the new ones, then run
  `tox -e static -- --update`, which has the fixed versions.
- In `PONDER`, verify analysis comes from the selected engine and never tutor.
- In `PONDER`, switch engines mid-analysis and verify web and clock restart from
  the new engine cleanly.
- In tutor-active non-`PONDER` modes, verify existing tutor behavior still
  works.
- Good coverage modes for that regression are `KIBITZ` and `PGNREPLAY`.
