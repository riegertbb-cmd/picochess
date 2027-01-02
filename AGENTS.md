# Picochess Agent Notes

## Purpose

This file captures repo-wide architecture, design decisions, policies, and
behavioral constraints for AI-assisted work.

All AI coding assistants, including Codex, Claude Code, and GitHub Copilot,
must read and respect this file before working in the repository. Before
changing files in a subdirectory, also read and respect any applicable local
`AGENTS.md` files along that path. Before a merge from upstream, read the files in
`lichess/`, `appboard/`, `appliance/` and `trainer/`: all four have rules for it.

Before changing something that touches several areas (events, engine calls, boards, the clock, announcements,
services, network connections), search `lichess/AGENTS.md`, `appboard/AGENTS.md`, `appliance/AGENTS.md` and
`trainer/AGENTS.md` for the names concerned and read what you find.

Keep shared AI guidance about architecture, design, project information, and
policies in `AGENTS.md` files. Update them when those decisions change.
Start with this top-level file. Add local `AGENTS.md` files only for rules
specific to a subsystem; name each one here at the top level, because its rules can also
apply to files outside its folder. Put a `CLAUDE.md` holding `@AGENTS.md` beside each local one: with a
`CLAUDE.md` in the root, Claude Code does not load an `AGENTS.md` of a folder by itself. Keep every
`CLAUDE.md` and `.github/copilot-instructions.md` as short entry points to this shared guidance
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

The rules are in [`lichess/AGENTS.md`](lichess/AGENTS.md). Read that file before changing anything of
Lichess: the package `lichess/`, and every place elsewhere that deals with it (such as `picochess.py`,
`mainloop.py`, `server.py`, `dgt/`, `web/`).
Some of its rules count beyond Lichess, so read it for these as well: anything that shows chess knowledge,
a change of `app.js`, a new clock text of this fork, announcements, speaker clips and voices, a new event or a
new action of `/channel` (Lichess lets an unknown event pass), a new key of the main page, a new setting or entry
of the clock menu, a new way to end or restart PicoChess, and passwords, codes or deleting users in `accounts/`.
Also for a new way to make an engine search or analyse, starting or stopping the clock, its buttons and lever, a
text that can cover its open menu, how positions and moves of the board are taken, and a new network connection.

## App Board: Chess Apps Use The Board (Fork Feature)

The rules are in [`appboard/AGENTS.md`](appboard/AGENTS.md). Read that file before changing anything of
the app board: the package `appboard/`, and every place elsewhere that deals with it (such as
`mainloop.py`, `dgt/`, `eboard/`, `etc/`, `install-appboard.sh`).
It counts beyond the app board for every new event (an unknown one is refused, a harmless one too), a new
action of `/channel` that concerns a game, the buttons and lever of the clock, and anything that uses
Bluetooth, such as a new board.

## Appliance: Kiosk, Updates And Switching Off (Fork Feature)

The rules are in [`appliance/AGENTS.md`](appliance/AGENTS.md). Read that file before changing anything of
the appliance: the package `appliance/`, `install-appliance.sh`, and every place elsewhere that asks for
it (such as `server.py`, `mainloop.py`, `dgt/`, `install-picochess.sh`).
Some of its rules count beyond the appliance, so read it for these as well: a new or changed unit (also
`gamesdb.service` and `picochess-update.service`), a new system package or right, the engine update,
`config.txt` and `cmdline.txt`, GPIO 12, a new network connection, a page that has to work on the display,
and a new kind of game.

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

The rules are in [`trainer/AGENTS.md`](trainer/AGENTS.md). Read that file before changing anything of
the trainer: the package `trainer/`, the lessons in `lektionen/`, its page, and every place elsewhere that
deals with it (such as `server.py`, `mainloop.py`, `dgt/`, `accounts/`, `web/`).
It counts beyond the trainer for any code that asks `dgtboard` whether it is connected, every new event (an
unknown one is refused), the buttons and lever of the clock, and everything that reads, stores, shows or logs
players and their names.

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
