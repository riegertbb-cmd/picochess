# Änderungen dieses Forks / Changes in this fork

PicoChess is free software under the GNU General Public License, version 3 or
(at your option) any later version; see [`LICENSE`](LICENSE). This fork
(`riegertbb-cmd/picochess`) is based on
[JohanSjoblom/picochess](https://github.com/JohanSjoblom/picochess) v4.4.2.
Everything changed or added here is published under the same licence,
GPL-3.0-or-later. The copyright notices of the original authors are kept
unchanged. This file is the notice of modification that the licence asks for;
the exact changes are in the Git history.

The changes in this fork were made by Andreas Rieger (GitHub: `riegertbb-cmd`)
and Claude (AI by Anthropic). "riegertbb-cmd" in the file headers stands for
Andreas Rieger. Work taken from others stays credited to its authors.

PicoChess ist freie Software unter der GNU General Public License, Version 3
oder später. Alle Änderungen dieses Forks stehen unter derselben Lizenz.

Die Änderungen dieses Forks stammen von Andreas Rieger (GitHub: `riegertbb-cmd`)
und Claude (KI von Anthropic). „riegertbb-cmd“ in den Dateiköpfen steht für
Andreas Rieger. Übernommenes bleibt mit seinen Urhebern genannt.

## 2027-01-02: Hinweise der Ordner werden geladen / the notes of the folders are loaded

Claude Code liest die `AGENTS.md` eines Unterordners nicht von selbst, weil im Hauptordner eine `CLAUDE.md` liegt. Eine kurze
`CLAUDE.md` neben jeder bindet sie ein. Reine Textänderung, am Programm ändert sich nichts. / Claude Code does not load the
`AGENTS.md` of a folder by itself while the root holds a `CLAUDE.md`. A short `CLAUDE.md` beside each of them brings it in.

New files with a GPL-3.0-or-later header: `CLAUDE.md` in `appboard/`, `appliance/`, `lichess/`, `trainer/`, `uci/` and `web/`.

Modified file of the original program: `AGENTS.md` (says that a local `AGENTS.md` needs such a file).

## 2027-01-02: Hinweise für KI-Assistenten aufgeteilt / notes for AI assistants split up

The rules for Lichess, the app board, the appliance and the trainer moved unchanged from `AGENTS.md` into an `AGENTS.md` of
their own in `lichess/`, `appboard/`, `appliance/` and `trainer/`. An assistant reads them when it works there or on something their rules also cover.
The program is unchanged.

Changed: `AGENTS.md`, `docs/trainer.md`.

## 2027-01-02: Zwei Hilfsdienste ohne unnötige Rechte / two helper services without needless rights

The server of the games database (`gamesdb.service`), which every device in the network can ask, no longer runs as root but as a
user of its own that can change nothing (`DynamicUser`). The installers make the database readable for it. On an appliance the boot
updater of the original program (`picochess-update.service`), which runs scripts from the PicoChess folder as root, is taken out,
because the appliance has an updater of its own; removing the appliance brings it back. Every other installation keeps it.
The guide says what to do when the PicoChess folder itself is closed to others (added after the final check).

Changed: `appliance/system.py`, `docs/appliance.md`, `AGENTS.md`, tests. Modified files of the original program:
`etc/gamesdb.service`, `install-picochess.sh`, `install-books-games.sh`, `Picochess-Build-Image.txt`.

## 2027-01-02: Texte der ersten Lektionen berichtigt / texts of the first lessons corrected

Seven titles no longer give the answer away, two first hints are clearer, the introduction to the rook explains file and rank to
children, and a pawn or piece is called the same everywhere. In the lesson on castling the two questions with the answer "yes" stand
between those with "no", and the easy task P4-18 comes before P4-17. Positions, solutions and ids are as before.

Changed: `lektionen/p1-turm.json` to `lektionen/p5-en-passant.json`, `web/words/lektionen.json` (both CC BY-SA 4.0),
`tests/test_trainer_lektion.py`.

`tests/test_gamecontrol.py` waits for every file that a test still writes before its folder goes; now and then the test run failed.

## 2027-01-02: Ton von selbst an, wo gespielt wird / sound on by itself where the game is played

Whoever plays against the engine on the screen of a phone or a computer hears the announcements there without pressing the sound
key first, and the chess computer is silent meanwhile. Who has used the key keeps what was chosen. Pages that only watch, games
on an electronic board and games on Lichess are as before. Of two pages that one browser opens in the same moment, one speaks.
The chess computer is silent only for a page of the device that plays, which is to be seen and says every few seconds that it
speaks; a phone that was put away, a hidden page or a page of somebody else does not keep it silent, also with "Only phone/PC
speaks". A browser that cannot play the recordings (Safari before 18.4) leaves them to the chess computer; its sound key stays off
and a line says why. See `docs/look.md`.

Changed: `gamecontrol.py`, `web/picoweb/static/js/{page-sound,control}.js`, `web/sound_texts.py`, the user manuals in `manual/`, `docs/look.md`,
`AGENTS.md`, `web/AGENTS.md`, tests. Modified files of the original program: `picochess.py`, `server.py`,
`web/picoweb/templates/clock.html`.

## 2027-01-01: Wer spielt, stellt die Stimme ein / who plays sets the voice

Whoever plays just now may choose the voice, its speed and the volume from their own device, without an administrator and without
signing in. Who only watches may not, and everything else still needs an administrator. The name of a speaker is now checked
before it is saved. See `docs/accounts.md`.

Changed: `gamecontrol.py`, `web/account_texts.py`, `web/picoweb/static/js/{account-strip,control}.js`, `docs/accounts.md`,
`AGENTS.md`, tests. Modified files of the original program: `server.py`, `web/picoweb/templates/clock.html`.

## 2027-01-01: Nur wer spielt, steuert / only who plays controls the game

A game against the engine is controlled by the device it is played on; all others watch. On an electronic board the board, its
clock and the display always count, and so do the device the game was begun on and every device of the same user. Others can ask,
and who plays can agree, decline or switch the questions off. Without an answer the game of a guest is handed over after one
minute (five on a board). The game of a user is saved with its times and ended instead, and only that user can go on with it
later. The server refuses everything else. Until now every page in the network could move, take back or end any game.

New files (GPL-3.0-or-later): `gamecontrol.py`, `web/control_texts.py`, `web/picoweb/static/js/control.js`,
`web/picoweb/static/css/control.css`, `tests/test_gamecontrol.py`, `tests/control_test.js`, `control_ask.ogg` of `thorsten`,
`clara`, `kristin` and in `talker/fork-voices/`.

Changed: `accounts/service.py`, `gamekeys.py`, `presence.py`, `lichess/web.py`, `trainer/web.py`, `twoplayers/host.py`,
`clockview/chessclock.html`, `dgt/fork_texts.py`, `web/menu_translate.py`, `web/picoweb/static/js/{account-strip,game-keys,screen-play}.js`,
`web/picoweb/templates/appboard.html`, the `texts.txt` of these speakers, tests, `docs/{accounts,boards,chessclock,look}.md`,
`AGENTS.md`. Modified files of the original program: `dgt/translate.py`, `picochess.py`, `picotalker.py`, `server.py`,
`upload_pgn.py`, `mcp-server/README.md`, `web/picoweb/static/js/app.js`, `web/picoweb/templates/clock.html`.

## 2027-01-01: Menü zeigt eine neue Wahl sofort richtig / the menu keeps showing what was just chosen

After a choice in the menu Tutor (seen with Comment and Coach) the tile could fall back to the value of before, for half a
second or until the menu was opened again: the page had read the settings back before PicoChess had taken the choice.
Over a slow network the preferences under Display did the same.

New file (GPL-3.0-or-later): `tests/test_menu_choices.py`. Changed: `AGENTS.md`. Modified file of the original program:
`web/picoweb/templates/clock.html`.

## 2027-01-01: Weitere kleine Fehler beseitigt / more small faults removed

- Chess clock: the tick keeps up with very fast moves. The page says why the lever does not start a game while the hands
  are being set, and the settings say when the signal of the lever does not come to rest.
- Appliance: the way back to the old version makes room first, is tried again when it did not succeed, and leaves no
  files of the version that was taken back.
- The MCP server signs in as a user of PicoChess to change settings from another computer.
- The list of third-party components covers the engines for x86_64 and the fonts of the kiosk.
- Two PDF files without a known licence are gone: `web/picoweb/static/manual/ShortManual.pdf`, which no page led to any
  more, and `docs/picochess_move_cycle.pdf`, which has the same text as the `.md` beside it.

Modified files of this fork: `clockview/`, `appliance/update.py`, `licenses/`, `THIRD-PARTY.md`,
`web/words/ui.json`, `docs/chessclock.md`, `docs/appliance.md`, `AGENTS.md` and tests.

Modified files of the original program: `mcp-server/picochess_mcp.py`, `mcp-server/test_picochess_mcp.py`,
`mcp-server/README.md`, `mcp-server/setup-mcp-windows.ps1`.

## 2027-01-01: Gegen die Engine ohne Brett spielen / playing against the engine without the board

When the electronic board that is set is not connected, the main page asks before a move and before a new game whether to
play on the screen; until now such a move got no answer. A board that fails in a game leads to a question, and so does
one that comes back. The setting of the board stays. In a game begun with White on the screen the own clock runs at once. New
setting `player-below` (Display > At the bottom). Corrected: with the board turned round the clock with hands showed the
times of the other side, and its flag stayed down when the clock was set anew.

New files (GPL-3.0-or-later): `screenplay.py`, `web/screen_texts.py`, `web/picoweb/static/js/screen-play.js`,
`tests/test_screenplay.py`, `tests/screen_play_test.js`.

Changed: `clockhands.py`, `gamekeys.py`, `appboard/host.py`, `boardview/host.py`, `lichess/{host,screen}.py`, `trainer/host.py`,
`twoplayers/host.py`, `web/menu_translate.py`, `web/settings_help/`, `web/picoweb/static/js/{game-keys,ivory}.js`,
`web/picoweb/static/css/lichess-view.css`, tests, `docs/{boards,look}.md`, `AGENTS.md`. Modified files of the original program:
`configuration.py`, `mainloop.py`, `picochess.py`, `server.py`, `dgt/display.py`, `web/picoweb/static/js/app.js`,
`web/picoweb/templates/clock.html`, the five `picochess.ini.example-*`.

## 2027-01-01: The program could stop when the board came back

Found in the review of playing without the board; the fault came with version 4.4.2 of the original. When a board was
connected while another text was still shown on its clock, the text "PicoChess" waited for the tags of Git with a lock that
held up the whole program. It did not answer any more until it was restarted.

Modified file of the original program: `dispatcher.py` (a lock of asyncio, and what has waited comes before what is new).

Modified files of this fork: `screenplay.py` (nobody can have the board connected anew while Lichess, a chess app, the trainer
or two players have it; without a board a page cannot move for the engine any more, after which the game stood still),
`boardview/host.py` (no hints for a board that is not connected; they lay over the pieces of the page), `web/picoweb/static/js/app.js` (after "back to the game" the pieces can be moved at once), `tests/test_dispatcher_texts.py`, `tests/test_screenplay.py`, `AGENTS.md`.

## 2027-01-01: Angesagte Züge wählbar, Abwechslung in der Stimme / which moves are announced, and several recordings

The menu Sound > Announcements chooses whether no moves, only those of the opponent (as delivered) or both sides are
announced (`announce-moves`). It replaces `announce-own-moves`, which still counts in older files. Check, mate, stalemate,
draw, a draw offer, the end of the time, results and illegal moves on the board are announced in any case; a page where
nobody hears them shows them in large letters. A speaker may have several recordings of the same words (`check.2.ogg`);
PicoChess takes one at random, never the same twice in a row.

New files (GPL-3.0-or-later): `takes.py`, `web/picoweb/static/js/game-notice.js`, `tests/test_takes.py`,
`tests/game_notice_test.js`.

Modified files of the original program: `picotalker.py`, `mainloop.py`, `configuration.py`, `picochess.py`, `server.py`,
`dgt/api.py`, `picochess.ini.example-*`, `web/picoweb/static/js/app.js`, `web/picoweb/templates/clock.html`,
`manual/user-manual-*.md`. Also changed: `announcements.py`, `web/sound_texts.py`, `web/settings_help/*.txt`,
`web/picoweb/static/js/page-sound.js`, `web/picoweb/static/css/game-keys.css`, `docs/{voices,lichess}.md`, `AGENTS.md`, tests.

## 2027-01-01: Kleine Fehler beseitigt / small faults removed

- The letters and numbers on the board have a rim in the colour of their square and stay readable on the pieces.
- A new game that is started just after a move takes that move away, too.
- Only games of the player whom the rating belongs to change it.
- A level that was chosen with a queen for an engine that then did not start is not saved for another engine.
- A language that is chosen on the clock reaches the open pages at once.
- "not here", "in game" and "error" for an update on the appliance come in all six languages on the clock.
- A game of two players on a Certabo Sentio goes on at the board after a restart.
- The Bluetooth service for chess apps is started again when it has died; all its packages have fixed versions.

New file with a GPL-3.0-or-later header: `appliance/texts.py`.

Modified files of this fork: `playername.py`, `appboard/session.py`, `appboard/requirements.txt`, `twoplayers/host.py`,
`dgt/fork_texts.py`, `web/picoweb/static/css/ivory.css`, `docs/accounts.md`, `docs/appboard.md`, `docs/appliance.md`,
`docs/chessclock.md`, `AGENTS.md`, `web/AGENTS.md` and tests.

Modified files of the original program: `mainloop.py`, `server.py`, `dgt/api.py`, `dgt/display.py`, `dgt/menu.py`,
`dgt/translate.py`, `eboard/certabo/board.py`, `web/picoweb/templates/clock.html`.

## 2027-01-01: Fotos und Protokoll von DGT entfernt, Quelltext zu dgtpicom / photos and protocol of DGT removed, source of dgtpicom

The two photos of the DGT 3000 and the PDF with the protocol of the DGT boards are removed: nobody has permission to pass
them on. Display > Clock Only offers the drawn clock and the chess clock for two players; an old address with a photo
shows the drawn clock. The source of `dgtpicom` and `dgtpicom.so` (clock of the DGT Pi) is in the repository now, with
the changes that these two programs have and the published source lacks; the programs stay as they were.

New files: `etc/dgtpicom-source/` (GPL-3.0-or-later, Copyright (C) 2015 DGT; `dgtpicom.c` is modified, see `SOURCE.md`
there), `tests/test_removed_files.py` (GPL-3.0-or-later).

Removed files of the original program: `web/picoweb/static/img/dgt3000-{original,limited}.webp`,
`web/picoweb/static/css/clock-photo.css`, `web/picoweb/static/js/clock-photo.js`, `manual/DGT Electronic Board DLL.pdf`.

Modified files of the original program: `server.py`, `web/picoweb/templates/{clock,retro_clock}.html`, `tests/test_server.py`.
Also changed: `licenses/components.json`, `web/words/ui.json`, `THIRD-PARTY.md`, `AGENTS.md`, `web/AGENTS.md`.

## 2027-01-01: Python-Bibliotheken aktualisiert / Python libraries updated

Five of the libraries had known security problems: Tornado (the web server of PicoChess; among others, requests that hold up
the whole program), Flask, requests, AsyncSSH (remote engines) and geopy. They and six others are at their newest version
that works with Python 3.11, which Raspberry Pi OS Bookworm has. The licences have not changed. chess stays at 1.11.2,
because version 2 changes its interface.

Changed: `licenses/components.json`, `THIRD-PARTY.md`. Modified files of the original program: `requirements.txt`,
`.github/workflows/issue-agent.yml`, `tests/test_windows_requirements.py`.

## 2027-01-01: Bausteine der Webseite aktualisiert / Libraries of the web page updated

Stockfish.js, the engine in the browser, is at version 19 (was 18): a quarter of the size. jQuery is at 3.8.0 (was 3.6.1),
DataTables at 1.13.11 (was 1.12.1), its extension Select at 1.7.1 (was 1.4.0). All files are now identical to those of the npm
packages. The combined file of DataTables is gone, because the page loaded its parts a second time anyway. These
are the newest versions of their series. The newest of all, jQuery 4.1.0 and DataTables 3.1.8, are major steps that drop or
rename functions and CSS classes that the page relies on; they are left for a change of their own. The licences have not changed.

Added: `tests/test_web_libraries.py`; `jquery-3.8.0.min.js`, `jquery.dataTables.min.js`, `stockfish-19-lite-single.js` and `.wasm` in
`web/picoweb/static/js`. Removed there: `jquery-3.6.1.min.js`, `datatables.min.js`, `stockfish.js`, `stockfish.wasm`, and
`datatables.min.css` in `static/css`. Changed: `dataTables.bootstrap5.min.js`, `dataTables.select.min.js`,
`dataTables.bootstrap5.min.css`, `select.dataTables.css`, `licenses/components.json`, `THIRD-PARTY.md`, `web/words/ui.json`.
Modified files of the original program: `app.js`, `clock.html`, `help.html`.

## 2026-12-31: Lichess auf der Brettseite und am Bildschirm / Lichess on the main page and on the screen

While Lichess is on, the main page shows Lichess only: account, opponent, search and a red key "Lichess off", in both
looks. Switching it off, or the computer, during a game asks first. Without an electronic board the player can choose to
play on the screen; every move is confirmed there. A board that fails in a game leads to a question (wait, connect anew,
go on on the screen, draw, resign), and so does one that comes back. This replaces the refusal of the entry below.
Lichess switches itself off after 30 minutes without a game, and a game that was running before a restart comes back.
Final review: two queens on the board ask as well before the computer goes off, the clock takes buttons again after such a
refusal, a move that got lost on its way does not stay on the page, and nobody but the player can resign by switching off.

New files (GPL-3.0-or-later): `lichess/screen.py`, `lichess/view_texts.py`, `web/picoweb/static/js/lichess-view.js`,
`web/picoweb/static/css/lichess-view.css`, `lichess_gameon.ogg` of `thorsten`, `clara`, `kristin` and in
`talker/fork-voices/`, `tests/test_lichess_screen.py`, `tests/test_lichess_view.py`, `tests/lichess_view_test.js`.

Changed: `lichess/{host,page_texts,session,texts,web}.py`, `dgt/fork_texts.py`, `web/game_texts.py`, `web/menu_translate.py`,
`web/picoweb/static/js/{board-hints,game-keys,ivory,lichess}.js`, `web/picoweb/templates/lichess.html`, the `texts.txt` of
these speakers, `talker/fork-voices/README.md`, tests, `docs/{lichess,look}.md`, `AGENTS.md`. Modified files of the original
program: `dgt/{api,board,display}.py`, `picochess.py`, `server.py`, `web/picoweb/static/js/app.js`,
`web/picoweb/templates/clock.html`.

## 2026-12-31: Lichess nur mit angeschlossenem Brett / Lichess only with an electronic board

Lichess can be switched on, searched for an opponent and a challenge accepted only while an electronic board is
connected; page, clock and voice say why not. An account can still be connected without a board. The page `/lichess`
explains that its search finds people only, and how to play against the computer of Lichess.

New files (GPL-3.0-or-later): `lichess_noboard.ogg` of `thorsten`, `clara`, `kristin` and in `talker/fork-voices/`.

Changed: `lichess/{host,links,page_texts,texts,web}.py`, `dgt/fork_texts.py`, `web/picoweb/static/js/lichess.js`,
`web/picoweb/templates/lichess.html`, the `texts.txt` of these speakers, `talker/fork-voices/README.md`, tests,
`docs/lichess.md`, `AGENTS.md`. Modified files of the original program: `dgt/api.py`, `picochess.py`,
`eboard/osa/board.py`.

## 2026-12-31: Der Name steht sofort in der Partie / the name is in the game at once

Whoever opens the page of the game and has signed in gets their name into the game at once, not only with a new game
started there. It never replaces another user who is playing. While `pgn-user` is only "Player", the one user who has the
page open stands in, also for games begun on the board. See `docs/accounts.md`.

New files (GPL-3.0-or-later): `presence.py`, `tests/test_presence.py`.

Modified files of the original program: `server.py`, `picochess.py`, `dgt/api.py`, `web/picoweb/static/js/app.js`,
`web/picoweb/templates/clock.html`, `web/picoweb/templates/retro_clock.html`. Also changed: `gamekeys.py`,
`docs/accounts.md`, `AGENTS.md`, tests.

## 2026-12-31: Klang der Signaltöne wählbar / the sound of the tones can be chosen

The tones that are played instead of beeps (`beep-config = sample`) come in four sounds now: wooden blocks (default),
marimba, bells and the simple tones of before. All are calculated by `build/make_tones.py`. The menu Sound > Beeps and
tones and the new setting `beep-sound` choose; switching the tones on or off on the page counts at once.

Modified files of the original program: `picotalker.py`, `configuration.py`, `server.py`, `picochess.ini.example-*`,
`web/picoweb/templates/{clock,settings}.html`, `manual/user-manual-*.md`. Also changed: `announcements.py`,
`build/make_tones.py`, `talker/voices/en/beeper/`, `web/menu_translate.py`, `web/settings_help/`, `docs/voices.md`, tests.

## 2026-12-31: Eine freie englische Stimme, und es wird nicht mehr still / a free English speaker

The English computer voices `clara` and `kristin` belong to PicoChess now, with all announcements and with moves as
whole sentences ("Queen takes the rook on F three"), made from recordings in the public domain; `clara` is the default
of a new installation. When a chosen speaker is gone, another one stands in: the free one of the language, any other of
the language, or the English one. The clock menu shows the speakers that are there, also on a computer with an older
`voices.ini`. The page marks speakers that the user has added and says that their rights are up to the user. The tones
of the speaker `beeper` are calculated; the recorded ones are gone. See `docs/voices.md`.

New files (GPL-3.0-or-later): `speakers.py`, `talker/voices/en/{clara,kristin}/`, `build/make_tones.py`, `docs/voices.md`,
`tests/test_speakers.py`, `tests/test_voices_english.py`.

Modified files of the original program: `picotalker.py`, `dgt/menu.py`, `server.py`, `voices-example.ini`,
`picochess.ini.example-*`, `web/picoweb/templates/clock.html`, `manual/user-manual-*.md`, `README.md`. Replaced:
`talker/voices/en/beeper/*.ogg`. Also changed: `build/make_voice.py`, `web/menu_translate.py`, `licenses/components.json`,
`THIRD-PARTY.md`, `tests/test_voice_thorsten.py`, `AGENTS.md`.

## 2026-12-31: Moves are announced as people say them

After the first test on a real board. The speaker "thorsten" and the voice of the browser say "Bauer, E vier", name the piece
that is taken ("Dame schlägt den Turm auf F drei", or brief "Dame schlägt Turm, F drei") and, when two pieces can go to a
square, the whole start square. The menu Sound > Announcements chooses the wording, also a start square with every move and
"kleine/große Rochade" (`announce-pawn`, `announce-captures`, `announce-origin`, `castling-name`). The letter C is clearer,
and the voice names the square on which the king resigns. The clips of a sentence are played without a pause between them.

New files (GPL-3.0-or-later): `movespeech.py`, `tests/test_movespeech.py`, 975 clips in `talker/voices/de/thorsten`; 432 clips
of captures there are gone, because captures are said in another way.

Modified files of the original program: `picotalker.py`, `configuration.py`, `picochess.py`, `server.py`, `dgt/api.py`,
`picochess.ini.example-*`, `web/picoweb/templates/clock.html`, `manual/user-manual-*.md`. Also changed: `announcements.py`,
`kingsign.py`, `build/make_voice.py`, `talker/voices/de/thorsten/README.md` and `texts.txt`, `web/sound_texts.py`,
`web/picoweb/static/js/page-sound.js`, `web/settings_help/*.txt`, `docs/lichess.md`, `docs/board-hints.md`, `AGENTS.md`,
`tests/test_announcements.py`, `tests/test_voice_thorsten.py`, `tests/test_kingsign.py`, `tests/page_sound_test.js`.

## 2026-12-31: Hochladen nur von der eigenen Seite / uploads from the own page only

A web page from elsewhere, open in a browser on the chess computer itself, could send a PGN file to PicoChess, because
nobody has to sign in there. It is refused now, as for the other commands and as from other devices before.

Modified files of this fork: `accounts/web.py`, `tests/test_accounts.py`.

## 2026-12-31: PicoChess 4.4.2 übernommen / merged version 4.4.2 of the original

Taken over with a merge commit: thirteen security fixes, corrections for boards and clocks, engine favourites, the Retro
view, an event interface for programs on the same computer (off as delivered). What the original changed is described in
its README and history. Differences that this fork keeps or adds:

- The numbered echo of a Novag Citrine is not suppressed. It tells PicoChess that the move of the engine was made.
- Who may do what from another device is decided by the users of this fork (`accounts/`), also for the new functions.
- No script installs ROMs or replaces them, as before.
- The new words of the page exist in six languages, the new questions are drawn like the others of the page.
- An appliance gets the safer Bluetooth scripts and loses the old rights of the Python of the system with an update; the
  original asks for its installer to be run again.
- While a chess app, two players or Lichess have the board, the new check for the starting position of a retro computer
  is given up.

Modified files of the original program in which both had changes: `.github/workflows/ci.yml`, `README.md`,
`configuration.py`, `dgt/{api,board,display,menu,translate,util}.py`, `dispatcher.py`, `eboard/ble_transport.py`,
`eboard/certabo/board.py`, `eboard/chesslink/{chess_link,chess_link_usb}.py`, `eboard/chessnut/protocol.py`,
`eboard/citrine/board.py`, `eboard/ichessone/protocol.py`, `install-engines.{md,sh}`, `install-picochess.sh`, `mainloop.py`,
`manual/user-manual-en-GB.md`, `move-engines-to-backup.sh`, `pgn.py`, `picochess.ini.example-*`, `picochess.py`,
`picostate.py`, `requirements.txt`, `restore-engines-from-backup.sh`, `server.py`, `tox.ini`, `uci/engine.py`,
`update-engines.py`, `upload_pgn.py`, `utilities.py`, `web/menu_translate.py`, `web/picoweb/static/css/{base,custom}.css`,
`web/picoweb/static/js/app.js`, `web/picoweb/templates/{clock,help}.html` and tests of these. Also changed: `appboard/host.py`,
`appliance/{system,update}.py`, `lichess/host.py`, `trainer/host.py`, `twoplayers/host.py`, `web/game_texts.py`,
`web/picoweb/static/css/ivory.css`, `web/picoweb/static/js/account-strip.js`, `web/settings_help/*.txt`,
`manual/user-manual-{de,es,fr,it,nl}.md`, `docs/appliance.md`, `docs/boards.md`, `licenses/components.json`, `THIRD-PARTY.md`,
`AGENTS.md`, `web/AGENTS.md`, `tools/known-type-errors.txt`.

## 2026-12-31: Uhr mit Zeigern auf der Partieseite / a clock with hands on the game page

In the look "Ivory and Black" the clocks of a game against PicoChess can have hands and a flag (Display > Clock with
hands, `web-clock`), side by side as on a real chess clock; on a phone held upright they stand above the board. A gong
tells that a time is up, a tick can be turned on (`web-clock-sounds`). As delivered the digits stay. The drawing of the
dial was in the page of the chess clock and is now a file that both pages use.

New files (GPL-3.0-or-later): `clockhands.py`, `web/picoweb/static/js/clock-dial.js`,
`web/picoweb/static/css/clock-dial.css`, `tests/test_clockhands.py`.

Modified files of the original program: `mainloop.py`, `picochess.py`, `configuration.py`, `server.py`,
`picochess.ini.example-*`, `web/picoweb/templates/clock.html`, `web/picoweb/templates/settings.html`,
`manual/user-manual-*.md`. Also changed: `clockview/analog.html`, `web/ivory_texts.py`,
`web/picoweb/static/js/ivory.js`, `web/picoweb/static/js/account-strip.js`, `web/picoweb/static/css/ivory.css`,
`web/settings_help/*.txt`, `tests/analog_page_test.js`, `tests/ivory_page_test.js`, `tests/test_clockview.py`,
`tests/test_ivory.py`, `docs/look.md`, `docs/chessclock.md`, `AGENTS.md`, `web/AGENTS.md`, `lichess/host.py`,
`tests/test_lichess.py`.

## 2026-12-31: The short manual says how one resigns with the kings

It still said that ranks 4 and 5 must be empty, and did not mention resigning with the own king alone.

Modified files of this fork: `manual/short-manual-{en,de,nl,fr,es,it}.md` (CC BY-SA 4.0). Also changed: `docs/board-hints.md`
(the draw sign on Lichess).

## 2026-12-29: The screen of a phone or a computer stays on during a game

While a game is running and the page can be seen, no screen saver starts there (Display > Screen stays on during a game, for
each device). Without HTTPS this works in Firefox, Chrome and Edge, not in Safari.

New files (GPL-3.0-or-later): `web/picoweb/static/js/stay-awake.js`, `tests/stay_awake_test.js`, `tests/test_stay_awake.py`.

Modified files of the original program: `web/picoweb/templates/clock.html`, `manual/user-manual-*.md`. Also changed:
`web/game_texts.py`, `docs/look.md`, `web/AGENTS.md`.

## 2026-12-29: The menu Sound > Announcements

After the first test on a real board. The moves that the player makes are not said any more, only check, mate and draw
after them; "Announce own moves" (`announce-own-moves`) brings them back. The pronunciation of castling (`castling-voice`)
can be chosen in the same place. Both count at once, also for a page that speaks with the voice of its browser.
Review before the merge: a choice that is sent again unchanged (the settings page does so) is not said aloud again.

New files (GPL-3.0-or-later): `announcements.py`, `tests/test_announcements.py`.

Modified files of the original program: `picotalker.py`, `configuration.py`, `picochess.py`, `server.py`,
`picochess.ini.example-*`, `web/picoweb/static/js/app.js`, `web/picoweb/templates/clock.html`, `manual/user-manual-*.md`.
Also changed: `web/sound_texts.py`, `web/picoweb/static/js/page-sound.js`, `web/picoweb/static/js/account-strip.js`,
`tests/page_sound_test.js`, `tests/test_voice_thorsten.py`, `docs/lichess.md`, `AGENTS.md`, `web/settings_help/*.txt`.

## 2026-12-29: Resigning with the king, and "set pieces" comes every time

After the first test on a real board. The own king can resign alone: when it stands wrong, the web page and the clock name
a square, and left there for three seconds it resigns. Both kings in the centre end the game also when other pieces stand
on the ranks 4 and 5. The hint about a piece that stands wrong comes after four seconds, together with the voice, and the
clock says "set pieces" every time and not only the first.

New files (GPL-3.0-or-later): `kingsign.py`, `tests/test_kingsign.py`, `tests/test_dispatcher_texts.py`.

Review before the merge: two signs of the kings for the same position declare one result only (`mainloop.py`).

Modified files of the original program: `dispatcher.py`, `dgt/translate.py`, `picochess.py`, `mainloop.py`,
`docs/usage.rst`. Also changed: `docs/boards.md`, `boardview/follow.py`, `boardview/host.py`, `boardview/texts.py`, `dgt/fork_texts.py`,
`tests/test_fork_clock_texts.py`, `docs/board-hints.md`, `AGENTS.md`.

## 2026-12-29: The name of the user in the game

Who starts a new game on a page after signing in stands in it with that name, on the page and in the saved PGN. In all other
cases it is the name of `pgn-user`, as before. A name that is changed in the menu also survives a change of the mode. The
rating (`pgn-elo`) stays with that name only; other players have a dash.

New files (GPL-3.0-or-later): `playername.py`, `tests/test_playername.py`.

Modified files of the original program: `server.py`, `picostate.py`, `pgn.py`, `dgt/api.py`,
`web/picoweb/templates/clock.html`. Also changed: `gamekeys.py`, `accounts/web.py`, `tests/test_game_keys.py`,
`docs/accounts.md`, `AGENTS.md`.

## 2026-12-29: The menu says when something was refused, and signing in and out is at hand

After the first test on a real board. "Change" in the question for a new game leads back to it, with the colour kept. A
choice that PicoChess refuses leaves the menu open, says so there and is made after signing in. The menu shows who has
signed in, with the keys to sign in and out; so does a tap on the own name in the clock. The keys of the page and the
tiles of the menu are locked by the same rule, and the menu shows what was changed on the clock or on another device.

New files (GPL-3.0-or-later): `web/account_texts.py`, `web/picoweb/static/js/account-strip.js`,
`web/picoweb/static/css/account-strip.css`, `tests/account_strip_test.js`, `tests/test_account_strip.py`.

Modified files of the original program: `server.py`, `web/menu_translate.py`, `web/picoweb/static/js/app.js`,
`web/picoweb/templates/clock.html`, `tests/test_server.py`. Also changed: `accounts/login.js`, `web/game_texts.py`,
`web/picoweb/static/js/game-keys.js`, `web/picoweb/static/js/ivory.js`, `web/picoweb/static/css/ivory.css`,
`tests/game_keys_test.js`, `tests/ivory_page_test.js`, `tests/test_ivory.py`, `docs/accounts.md`, `docs/look.md`,
`AGENTS.md`.

## 2026-12-29: Ansagen in weiteren Sprachen / the announcements of this fork in five more languages

The Lichess and chess trainer announcements are now spoken in English, Dutch, French, Spanish and Italian too
(before: silent there), with computer voices whose whole licence chain is free; see `talker/fork-voices/README.md`.
German is unchanged. No native speaker has listened to the clips.

New files (GPL-3.0-or-later): `talker/fork-voices/`, `tests/test_fork_voices.py`, `licenses/texts/CC-BY-4.0.txt`.

Modified files: `picotalker.py`, `build/make_voice.py`, `licenses/components.json`, `THIRD-PARTY.md`, `AGENTS.md`,
`docs/lichess.md`, `docs/trainer.md`.

## 2026-12-29: Kurzanleitung in sechs Sprachen / a short manual in six languages

The help page leads to a short manual of our own (`/manual/short`): what the second queen on the board does, new
game, draw and resigning, switching off. It is written from the program, not translated from `ShortManual.pdf`,
whose licence is not known; that file stays where it is, without a link. No native speaker has read it.

New files, CC BY-SA 4.0: `manual/short-manual-{en,de,nl,fr,es,it}.md`.

The French keyboard on the display now has â î ô û ë ï as well.

Modified files of this fork: `appliance/appliance.js`, `tests/test_appliance.py`, `tests/test_web_words.py`.

Modified files of the original program: `server.py` (the manual pages now show bold text as bold, too),
`web/picoweb/templates/help.html`.

## 2026-12-29: Administrators decide who may add users / wer Benutzer anlegen darf

Users can be added on the page `/users` and in the trainer, on other devices and at the display. An administrator now sets
whether every user may do it or only administrators and the users they allow, which is the default. At the display, where nobody
signs in, one of them allows it with their password; so does an administrator for everything about rights. The first administrator
can be made right at the display, without the setup code. Guide: `docs/accounts.md`.

From the final review: with an accounts file of a later version nobody adds a user, because this program cannot read who
may; and where no accounts decide, a device that is limited to one player adds nobody, as before.

Modified files of this fork (GPL-3.0-or-later): `accounts/service.py`, `accounts/store.py`, `accounts/texts.py`,
`accounts/web.py`, `trainer/host.py`, `trainer/spieler.py`, `trainer/web.py`, `web/picoweb/static/js/accounts.js`,
`web/picoweb/static/js/trainer.js`, `web/picoweb/static/css/accounts.css`, the templates `login.html`, `users.html` and
`trainer.html`, `web/words/ui.json`, `tests/test_accounts.py`, `tests/test_trainer_host.py`, `docs/accounts.md`,
`docs/trainer.md`, `AGENTS.md`.

Modified files of the original program: `server.py` (one argument).

## 2026-12-29: The DGT clock starts in time after the cable of the board was out

When the board came back, a running clock sometimes told its time before its version. PicoChess then asked for the
version twice, set the clock up twice, and the welcome texts kept it from starting: in a game on Lichess it showed up to
ten seconds too much until they were over. It is set up once now, also when a retry makes the board answer twice.

Modified file of the original program: `dgt/board.py`. New file (GPL-3.0-or-later): `tests/test_dgt_board_clock.py`.
Also changed: `AGENTS.md`.

## 2026-12-29: Uhrtexte in sechs Sprachen / the clock texts of this fork in six languages

The clock texts of Lichess, the app board, the chess trainer, the declined draw and missing ROMs are now in Dutch,
French, Spanish and Italian as well (before: English there). Translated with Claude; no native speaker has read them.

New files with a GPL-3.0-or-later header: `dgt/fork_texts.py`, `tests/test_fork_clock_texts.py`.

Modified files of this fork: `trainer/host.py`, `tests/test_appboard.py`, `tests/test_game_keys.py`,
`tests/test_lichess.py`, `tests/test_trainer_host.py`, `AGENTS.md`.

The keyboard on the display has a layout for each language (QWERTY, QWERTZ, AZERTY, with the accented letters):
`appliance/appliance.js`, `tests/test_appliance.py`.

Modified files of the original program: `dgt/translate.py`.

## 2026-12-27: Every user plays on Lichess with their own account

One token file on the computer served everybody in the home network. Now each user of PicoChess connects
their own Lichess account on the page `/lichess`: over the page of Lichess (OAuth with PKCE), or by typing in
a token. Other devices have to sign in and play with the account of who has signed in; the display asks who
plays. A game belongs to who has switched Lichess on. A token that was there before is given to one of
the users with a tap. The page speaks the six languages of PicoChess. Guide: `docs/lichess.md`.

New files (GPL-3.0-or-later): `lichess/links.py`, `lichess/page_texts.py`, `lichess/web.py`,
`web/picoweb/static/js/lichess.js`, `tests/test_lichess_links.py`.

Changed: `lichess/host.py`, `lichess/http.py`, `lichess/session.py`, `lichess/texts.py`, `accounts/service.py`,
`accounts/texts.py`, `server.py`, `picochess.py`, `dgt/api.py`, `configuration.py`,
`web/picoweb/templates/lichess.html`, `tests/lichess_fake.py`, `tests/test_lichess.py`, `tests/test_ivory.py`,
`tests/test_twoplayers.py`, `docs/lichess.md`, `docs/accounts.md`, `web/words/ui.json`, `AGENTS.md`.

2026-12-29, after the final review: a new password set by somebody else no longer gives them the running game,
and nothing is connected for a user who loses the account while Lichess answers; a token that went during a game
is revoked afterwards; switching Lichess on and off comes one after the other; the page of the users says when a
Lichess account is disconnected. Also changed for this: `web/picoweb/static/js/accounts.js`,
`web/picoweb/templates/login.html`, `web/picoweb/templates/users.html`.

## 2026-12-27: Alle Seiten in sechs Sprachen / every page in six languages

The pages beside the game (network, updates, chess clock, app board, sign in, users, chess trainer with its lessons,
licences, settings, help, upload, first setup, user manual) follow the language of PicoChess: English, German, Dutch,
French, Spanish or Italian. The translations were made with Claude; no native speaker has read them.

New files with a GPL-3.0-or-later header: `web/words/__init__.py`, `web/words/words.js`, `tests/test_web_words.py`;
the translated user manuals `manual/user-manual-{de,nl,fr,es,it}.md` (GPL-3.0-or-later, noted in each);
the words in `web/words/ui.json` and `web/words/trainer.json` (GPL-3.0-or-later) and the words of the lessons in
`web/words/lektionen.json` (CC BY-SA 4.0, like the lessons).

Found in the final review and repaired: numbers of moves and squares, and what is wrong with the name of a player, stayed
German in the other languages; the notices of the appliance and the offer to sign in kept the old language on the open
main page.

Modified files of this fork: `accounts/login.js`, `accounts/texts.py`, `accounts/web.py`, `appliance/appliance.js`,
`appliance/kiosk.py`, `appliance/network.html`, `appliance/update.html`, `appliance/waiting.html`, `appliance/web.py`,
`chessclock/presets.py`, `clockview/chessclock.html`, `clockview/controller.py`, `trainer/web.py`,
`web/picoweb/static/js/accounts.js`, `web/picoweb/static/js/trainer.js`, the templates `appboard.html`,
`licenses.html`, `login.html`, `trainer.html`, `users.html`, `tests/test_accounts.py`, `tests/test_clockview.py`,
`tests/test_trainer_host.py`, `web/AGENTS.md`.

Modified files of the original program: `server.py` (`/words.js`, the manual by language), the templates `help.html`,
`onboard.html`, `settings.html`, `upload.html`.

## 2026-12-27: Change of language, and English words on a German page

After another language was chosen, the menu at the side of a PC kept the old words and the old mark in the list of
languages. The page now takes over a new language at once, also one chosen on another device. The header of the game
and the names at the clocks no longer show the program's own English words ("Player", "vs", "PicoChess game",
"5s move", "full speed") in the other languages. The saved PGN keeps them, and names of people are not touched.

Modified files of this fork: `web/game_texts.py`, `web/picoweb/static/js/ivory.js`, `web/AGENTS.md`;
new test `tests/test_web_language.py` with a GPL-3.0-or-later header; `tests/test_web_history.py` and
`tests/web_escape_test.js` load the two new functions.

Modified files of the original program: `web/picoweb/static/js/app.js`, `web/picoweb/templates/clock.html`.

## 2026-12-27: Other devices sign in with the users of the chess trainer

Settings, network, updates and the trainer asked a phone or PC for the user and password of the
Raspberry Pi. Now the players of the chess trainer are the users: a player with a password signs in
on the new page `/login` and only reaches the trainer, as themselves. An administrator may do
everything, also give passwords to others on the new page `/users`. A setup code makes the first
one; the display shows it, the installers print it, and `python -m accounts code` gives a new one.
On the computer itself nothing is asked, as before. Guide: `docs/accounts.md`.

Some old ways around the password are closed for other devices as well: the menu of the clock on the
page, its buttons for restart and switching off, and positions that are commands need an
administrator, and so does the page `/onboard` once there is one. Users of the operating system
count only with the new setting `web-system-login`. A web site that leads its own name to 127.0.0.1
is not taken for the display.

A phone held sideways that is narrower than 700 pixels now gets the board of a lesson beside the
words, so that the keys are in sight.

New files: `accounts/`, `web/picoweb/templates/login.html`, `web/picoweb/templates/users.html`,
`web/picoweb/static/js/accounts.js`, `web/picoweb/static/css/accounts.css`, `docs/accounts.md`,
`tests/test_accounts.py`.

Modified files of the original program: `server.py`, `upload_pgn.py`, `picochess.py`,
`install-picochess.sh`, `configuration.py` and the five `picochess.ini.example-*` (the setting),
`web/menu_translate.py`, `web/picoweb/templates/clock.html`, `web/picoweb/templates/retro_clock.html`,
`README.md`.

Modified files of this fork: `appliance/common.py`, `appliance/network.py`, `appliance/web.py`,
`trainer/host.py`, `trainer/spieler.py`, `trainer/texte.py`,
`trainer/web.py`, `web/picoweb/templates/trainer.html`, `web/picoweb/static/js/trainer.js`,
`web/picoweb/static/css/trainer.css`, `clockview/chessclock.html`, `install-appliance.sh`,
`tests/test_trainer_host.py`, `tests/test_appliance.py`, `tests/test_appboard.py`, `tests/test_network.py`,
`tests/test_health.py`,
`docs/trainer.md`, `docs/appliance.md`, `docs/chessclock.md`, `AGENTS.md`.

## 2026-12-27: Without a board the chess trainer leaves the driver of the DGT board asleep

Found on the Raspberry Pi: without an electronic board (`board-type = noeboard`) PicoChess
looked for a DGT board from the first lesson on. The main page said "no DGT e-Board" in place of
the time, and the search went into Bluetooth and ended only with a restart. PicoChess keeps a
driver of the DGT board also where no board is set and never starts it; the trainer asked it
whether a board is connected, and that question starts the search. The trainer now reads the
value that the driver keeps and never asks it, and reads nothing at all where no board is set.

Modified files of this fork: `trainer/host.py`, `tests/test_trainer_host.py`, `AGENTS.md`. No
file of the original program was changed.

## 2026-12-27: A new game asked for before a lesson still begins after it

A new game with Black, asked for on the main page while the pieces were not set up yet, was
lost when a lesson of the chess trainer came in between: the player got White. When the pieces
reach the starting position at the end of a lesson and PicoChess had not seen them there before
it, it is now told so, as the board would have told it.

Modified files of this fork: `trainer/host.py`, `tests/test_trainer_host.py`, `docs/trainer.md`,
`AGENTS.md`. No file of the original program is changed.

## 2026-12-26: Chess trainer, lessons run on the board

Package 7C-2: a lesson of the chess trainer now runs inside PicoChess. A task
with at most eight pieces is set up and solved on the electronic board, with the
board view showing where the pieces go; the others are solved on the display.
Meanwhile the game of PicoChess rests untouched: no engine works, the clock
stands, and nothing the pieces show is a move, a takeback or a new game. At the
end the pieces are put back before PicoChess looks at them again. Help comes in
steps, the clock on the table shows short texts, and the speaker "thorsten" says
twelve short sentences. There is no page of its own yet; `/trainer/status`,
`/trainer/lektionen` and `/trainer/action` are what it will be built on. Guide:
[`docs/trainer.md`](docs/trainer.md).

New files with a GPL-3.0-or-later header: `trainer/brett.py`,
`trainer/ablauf.py`, `trainer/sitzung.py`, `trainer/gate.py`, `trainer/host.py`,
`trainer/web.py`, `docs/trainer.md`, `tests/trainer_tisch.py`,
`tests/test_trainer_brett.py`, `tests/test_trainer_ablauf.py`,
`tests/test_trainer_sitzung.py`, `tests/test_trainer_host.py`.

New clips of the speaker "thorsten" (`talker/voices/de/thorsten/trainer_*.ogg`,
twelve files), computer speech made with `build/make_voice.py` from new lines in
`texts.txt`, with the same program and voice file as the other clips of that
folder (see its `README.md`); GPL-3.0-or-later.

Modified files of this fork: `trainer/__init__.py`, `trainer/texte.py`,
`lichess/host.py`, `lichess/texts.py`, `appboard/host.py`, `appboard/texts.py`,
`appliance/web.py`, `boardview/host.py`, `twoplayers/host.py`,
`tests/test_trainer_regeln.py`, `tests/test_twoplayers.py`,
`talker/voices/de/thorsten/texts.txt`, `talker/voices/de/thorsten/README.md`,
`AGENTS.md`, `README.md`.

After the final check: a lesson that begins after a game of two players takes
their pieces over (`two_players_let_go()` in `twoplayers/host.py`); the buttons
and the lever of the clock do nothing in a lesson, because its menu notes a
choice before it asks; no lesson begins in the seconds in which PicoChess takes
a move and answers it, and a clock that runs in a lesson is stopped.

Modified files of the original program, each by a few marked lines:
`mainloop.py` (no analysis while a lesson runs; events pass the trainer first),
`dgt/display.py` (positions of the board and buttons of the clock go to the
lesson), `server.py` (the
three addresses of the trainer; `/channel` refuses game actions meanwhile),
`picochess.py` (the trainer is set up at the start).

## 2026-12-26: Keys to start and end a game, a new menu, a layout for the PC

New game (with the choice of the colour), draw offer and resigning are keys on the main page
in both looks, and everything that ends a game asks first. The look "Ivory and Black" has a
menu without second pages, a layout of its own for a PC with a mouse, and is now the default;
`web-look = classic` brings the original look back. Guide: [`docs/look.md`](docs/look.md).

New files (GPL-3.0-or-later):

- `gamekeys.py`: the player's colour in a new game, the answer to a draw offer
- `web/game_texts.py`: words in six languages, text of the clock
- `web/picoweb/static/js/game-keys.js`, `web/picoweb/static/css/game-keys.css`
- `tests/test_game_keys.py`, `tests/game_keys_test.js`

Changed files:

- `dgt/api.py`: `Event.OFFER_DRAW`, and the colour in `Event.NEW_GAME`; `dgt/translate.py`:
  "no draw" on the clock; `picostate.py`, `mainloop.py`: calls of `gamekeys.py`;
  `mainloop.py` also: no clock after a result, and no move of the old game in a new one
- `server.py`: `game_over` and `black_comes` for the pages, `new_game` with `side`, `offer_draw`, the default look, `/?look=classic`
- `configuration.py`, `picochess.py`, `picochess.ini.example*`, `appliance/common.py`,
  `appliance/kiosk.py`, `appliance/network.py`, `appliance/web.py`, `clockview/web.py`,
  `web/picoweb/templates/settings.html`: "Ivory and Black" is the default
- `web/picoweb/templates/clock.html`, `web/picoweb/static/js/app.js`: the keys, questions of
  the page instead of the browser, order of the menu, sound and retro computers on pages of
  their own
- `web/picoweb/static/js/ivory.js`, `web/picoweb/static/css/ivory.css`, `web/ivory_texts.py`,
  `web/menu_translate.py`: keys in two rows, menu, layout for the PC
- tests; `README.md`, `docs/look.md`, `docs/lichess.md`, `AGENTS.md`, `web/AGENTS.md`

## 2026-12-26: The page shows which pieces stand wrong

With an electronic board, the main page shows which pieces stand wrong and where they
belong, in both looks, and the squares that a chess app lights. It never suggests a
move. Setting `board-hints` = `blink`, `steady` or `off`, menu Display > Setup help.
Guide: [`docs/board-hints.md`](docs/board-hints.md).

New files (GPL-3.0-or-later):

- `boardview/follow.py`, `boardview/host.py`: what counts as wrong, and the connection
  to the game and to the app board
- `web/picoweb/static/js/board-hints.js`: puts the view into the page
- `tests/test_board_hints.py`, `tests/board_hints_test.js`, `docs/board-hints.md`

Changed files:

- `appboard/moves.py`: `known_game`, the position that an app has for certain
- `boardview/picture.py`, `boardview/texts.py`, `web/picoweb/static/js/boardview.js`,
  `web/picoweb/static/css/boardview.css`: waiting time of a hint, setting, words
- `picochess.py`: starts it; `server.py`: setting, and the picture for a new page
- `configuration.py`, `picochess.ini.example*`, `web/picoweb/templates/settings.html`,
  `web/menu_translate.py`: setting `board-hints`
- `web/picoweb/templates/clock.html`, `web/picoweb/static/js/app.js`,
  `web/picoweb/static/js/ivory.js`: scripts, menu entry, the words in the blue strip
- `mainloop.py`: no hints while a game is being read; `server.py`: a page whose line is cut
  no longer keeps the other pages from getting a message
- `twoplayers/host.py`: tells whether two players have the pieces
- `tests/appboard_table.py` and other tests; `README.md`, `docs/look.md`,
  `docs/appboard.md`, `AGENTS.md`, `web/AGENTS.md`

## 2026-12-26: A view that shows where pieces have to go

A building block for the display: it compares the pieces on the board with the
position they should have and marks what to move, take away or put down, with
arrows and signs, and it shows the lamps of a chess app. It is not yet used by any
page.

New files (GPL-3.0-or-later):

- `boardview/`: comparison of positions, data for the page, words in six languages
- `web/picoweb/static/js/boardview.js`, `web/picoweb/static/css/boardview.css`
- `tests/test_boardview.py`, `tests/boardview_test.js`

## 2026-12-26: Two small faults of the chess clock on the display

- A finger at the lower edge of a half of the clock could hit "Pause" below it.
- On an appliance the on-screen keyboard covered the fields for the names of the players.

Changed files: `clockview/chessclock.html`, `appliance/appliance.js`,
`web/picoweb/static/css/ivory-clock.css`, `tests/test_clockview.py`, `AGENTS.md`,
`web/AGENTS.md`.

## 2026-12-26: The second look for the other pages

"Ivory and Black" now also covers the chess clock (digital and with hands), the pages for
Lichess, chess apps, updates and licences and, on an appliance, the picture at the start,
the on-screen keyboard and the notice of an update. Only the look changes; the original
look stays the default and as it was.
A look that is switched off in the settings now ends at once and not after the next start.

Changed files: `server.py`, `clockview/web.py`, `clockview/chessclock.html`,
`clockview/analog.html`, `appliance/web.py`, `appliance/kiosk.py`, `appliance/update.html`,
`appliance/waiting.html`, `appliance/appliance.js`, `web/picoweb/static/css/ivory.css`,
`web/picoweb/templates/lichess.html`, `appboard.html`, `licenses_style.html` and
`clock.html` there,
`tests/test_ivory.py`, `tests/test_clockview.py`, `tests/test_appliance.py`,
`tests/test_lichess.py`, `docs/look.md`, `AGENTS.md`, `web/AGENTS.md`.
New files (GPL-3.0-or-later): `web/picoweb/static/css/ivory-base.css` (the font and the
colours, taken out of `ivory.css`), `ivory-pages.css` and `ivory-clock.css` there.

## 2026-12-26: Two older faults of the web page

- Names, comments and results that come from a PGN file or another player could run a
  script on the web page. The head of the move list, comments, the result, the list of the
  games database, the player name in the menu and the texts on the web clock are now
  written as text.
- A result that was set before the first move stayed after New Game, and every move was
  refused until PicoChess was restarted.
- The result of a finished game also stayed when a game was loaded from a file, or a retro
  or PGN engine started a new one. Moves were refused then too.

Changed files: `web/picoweb/static/js/app.js`, `web/picoweb/templates/clock.html`,
`server.py`, `mainloop.py`, `tests/test_web_history.py`,
`tests/test_picochess_analysis_routing.py` (a line number it searches from),
`tests/test_lichess.py`, `AGENTS.md`, `web/AGENTS.md`.
New files (GPL-3.0-or-later): `tests/test_web_escape.py`, `tests/web_escape_test.js`,
`tests/test_new_game_after_result.py`.

## 2026-12-26: A second look for the main web page

The main page can be shown as "Ivory and Black": two big clocks, the last move in
words, large keys with labels, a menu that looks like a chess board, for the 7-inch
display, phones and PCs, in six languages. It is chosen under Display > Look; the
original look stays the default. Guide: [`docs/look.md`](docs/look.md). The font
Atkinson Hyperlegible Next (Braille Institute, SIL Open Font License 1.1) comes from
the package `@fontsource-variable/atkinson-hyperlegible-next` 6.0.0. The drawings on
the keys were made for this project.

New files (GPL-3.0-or-later, except the font and its licence text):

- `web/picoweb/static/js/ivory.js`, `web/picoweb/static/css/ivory.css`: the look
- `web/ivory_texts.py`: its words
- `web/picoweb/static/css/chessground/theme_ivory.css`,
  `web/picoweb/static/css/chessground/images/board/ivory.svg`: a board in its colours
- `web/picoweb/static/fonts/atkinson/`: the font, `licenses/texts/OFL-Atkinson.txt`
- `tests/test_ivory.py`, `tests/ivory_page_test.js`, `docs/look.md`

Changed files:

- `web/picoweb/templates/clock.html`: loads the look when it is chosen, entry
  Display > Look, the new board
- `web/picoweb/static/js/app.js`, `web/picoweb/templates/settings.html`: the new board
  and the setting
- `web/menu_translate.py`: takes in the words; the menu entry "Licenses" is translated
- `server.py`, `picochess.py`, `configuration.py`, `picochess.ini.example*`: setting
  `web-look`; `server.py` marks each time of the web clock with its colour
- `build/make_boards.py`: draws the new board
- `licenses/components.json`, `THIRD-PARTY.md`, `README.md`, `AGENTS.md`,
  `web/AGENTS.md`

## 2026-12-25: The board for chess apps on a phone

PicoChess lends the electronic board to a chess app and shows itself over
Bluetooth as a DGT Pegasus, a Millennium ChessLink or a Chessnut Air. The moves of
the app appear on the DGT clock and are spoken, in place of the lamps that a DGT
board does not have. All engine help is locked meanwhile. Guide:
[`docs/appboard.md`](docs/appboard.md). What is known about the three protocols
comes from the sources named in `appboard/pegasus.py`, `appboard/millennium.py` and
`appboard/chessnut.py`; no code was copied. The Bluetooth stack is the package
Bumble (Apache-2.0), installed separately by `install-appboard.sh`.

New files (each carries a GPL-3.0-or-later header, except the guide and the list
of packages):

- `appboard/__init__.py`, `appboard/emulation.py`, `appboard/pegasus.py`,
  `appboard/millennium.py`, `appboard/chessnut.py`, `appboard/boards.py`: the boards
- `appboard/moves.py`: reads the move of the opponent from the lamps
- `appboard/finder.py`: finds out which pieces an app has
- `appboard/adapter.py`, `appboard/radio.py`, `appboard/helper.py`: Bluetooth, in a
  process of its own
- `appboard/link.py`, `appboard/session.py`, `appboard/host.py`, `appboard/clock.py`,
  `appboard/texts.py`: the side of PicoChess
- `appboard/tryout.py`: test program with a virtual board
- `appboard/requirements.txt`, `appboard/environment.sh`, `install-appboard.sh`,
  `etc/picochess-appboard.service`, `etc/picochess-appboard.socket`
- `appliance/units/picochess-appliance-appboard.service`: the same for an appliance,
  which sets the Bluetooth service up by itself
- `web/picoweb/templates/appboard.html`
- `tests/appboard_phone.py`, `tests/appboard_records.py`, `tests/appboard_table.py`,
  `tests/test_appboard.py`, `tests/test_appboard_ahead.py`,
  `tests/test_appboard_boards.py`, `tests/test_appboard_guided.py`,
  `tests/test_appboard_habits.py`, `tests/test_appboard_lamps_again.py`,
  `tests/test_appboard_meanwhile.py`, `tests/test_appboard_moves.py`,
  `tests/test_appboard_radio.py`, `tests/test_appboard_set_up.py`,
  `tests/test_appboard_tryout.py`, `tests/test_appboard_undone.py`,
  `tests/test_install_appboard.py`
- `docs/appboard.md`

Modified files of the original program:

- `mainloop.py`: `MainLoop` uses `AppBoardHostMixin`; while the app board is on,
  nothing is analysed and every event goes through `appboard_gate_event()` first;
  new `Event.APPBOARD` handler.
- `dgt/api.py`: new event and message `APPBOARD`.
- `dgt/display.py`: while the app board is on, the clock and its buttons belong to
  `AppBoardClockMixin`, and positions are never commands.
- `dgt/menu.py`, `dgt/util.py`: clock menu entry "App board" in the Game menu.
- `dgt/translate.py`: text ids starting with `appboard_` are taken from
  `appboard/texts.py`.
- `picotalker.py`: speaks the moves of the app, and says when it has another position.
- `configuration.py`: options `app-board`, `app-board-announce`, `app-board-name`,
  `app-board-classic`, `app-board-socket`.
- `picochess.py`: publishes the status and honours `app-board`.
- `server.py`: pages `/appboard`, `/appboard/status`, `/appboard/action`; no book
  moves and no game actions on the main page while the app board is on.
- `web/picoweb/static/js/app.js`: browser engine and games database are locked too.
- `web/picoweb/templates/clock.html`: menu entry "App Board"; a new number behind
  `app.js`, so that no browser keeps the old file.
- `web/menu_translate.py`: this entry in all languages of the menu.
- `eboard/citrine/board.py`: reports positions while an app uses the board, and shows
  the moves of the app.
- `test-requirements.txt`: Bumble, for the tests of the Bluetooth side;
  `pylama.ini`, `mypy.ini`: the environment in `appboard/venv` is not checked.
- `AGENTS.md`, `README.md`: documentation.

Modified files of this fork: `lichess/host.py`, `lichess/texts.py` (Lichess and the
app board exclude each other), `tests/test_lichess.py` (order of the Game menu);
`appliance/system.py`, `appliance/packages.txt`,
`appliance/units/picochess-appliance-autocheck.service`, `docs/appliance.md` and
`tests/test_appliance.py` (the Bluetooth service on an appliance);
`appliance/update.html` (says that the app board holds back an update);
`twoplayers/host.py`, `tests/test_twoplayers.py` (the app board and a game of two
players beside the chess clock exclude each other); `docs/boards.md`.

## 2026-12-24: Lichess direkt vom Brett spielen

Play on lichess.org from the electronic board through the Lichess Board API,
with all engine help locked while Lichess is switched on. Guide:
[`docs/lichess.md`](docs/lichess.md).

New files (each carries a GPL-3.0-or-later header):

- `lichess/__init__.py`, `lichess/http.py`, `lichess/session.py`, `lichess/host.py`,
  `lichess/texts.py`
- `web/picoweb/templates/lichess.html`
- `tests/lichess_fake.py`, `tests/test_lichess.py`
- `docs/lichess.md`, `FORK-CHANGES.md`

Modified files of the original program:

- `mainloop.py`: `MainLoop` uses `LichessHostMixin`; Lichess counts as online
  mode; the legacy online-engine branches are skipped for Lichess; `think()`
  sends the move to Lichess instead of searching; events that would bypass the
  server are refused; new `Event.LICHESS` handler.
- `picostate.py`: the clock takes its times from the game server
  (`server_clock_provider`).
- `uci/engine.py`: `FairPlayLock`, checked in `UciEngine.go()` and
  `UciEngine.start_analysis()`.
- `dgt/api.py`: new event `LICHESS`.
- `dgt/menu.py`, `dgt/util.py`: clock menu entry "Lichess" in the Game menu
  (switch on and off, seek, accept or decline a challenge, draw, takeback).
- `dgt/translate.py`: text ids starting with `lichess_` are taken from
  `lichess/texts.py`.
- `configuration.py`: options `lichess`, `lichess-token-file`, `lichess-url`.
- `picochess.py`: publishes the Lichess status and honours `lichess = true`.
- `server.py`: pages `/lichess`, `/lichess/status`, `/lichess/action`; no book
  moves while Lichess is on; Lichess player names in the PGN headers.
- `web/picoweb/static/js/app.js`: browser engine and games database are locked
  while Lichess is on.
- `web/picoweb/templates/clock.html`: menu entry "Lichess".
- `tests/test_picochess_analysis_routing.py`: one line-number bound adjusted.
- `AGENTS.md`, `README.md`, `.gitignore`: documentation and the ignored token file.

## 2026-12-24: Deutscher Sprecher "Thorsten" mit Lichess-Ansagen

A fifth German speaker made with computer speech. It has every announcement of
the other German speakers plus spoken Lichess notices. Source, tools and
licences of the clips: [`talker/voices/de/thorsten/README.md`](talker/voices/de/thorsten/README.md).
The clips are published under GPL-3.0-or-later; the recordings behind the
voice, and behind the voice it was fine-tuned from, are CC0.

New files:

- `talker/voices/de/thorsten/*.ogg` (172 announcements and 820 whole moves),
  `talker/voices/de/thorsten/texts.txt`,
  `talker/voices/de/thorsten/README.md`
- `build/make_voice.py` (GPL-3.0-or-later header): makes the clips from the
  table of texts
- `tests/test_voice_thorsten.py`

Modified files of the original program:

- `picotalker.py`: a Lichess notice is spoken when the chosen speaker has a
  clip for it (`talk_if_recorded`); a whole move is played as one clip when
  the chosen speaker has it (`join_parts`, clips such as `knight-f-3.ogg`).
  A speaker may have a second clip for a pronunciation variant
  (`with_variant`, `castlekingside_roschade.ogg`).
- `configuration.py`, `picochess.py`, `picochess.ini.example-*`: new setting
  `castling-voice` (`rochade`, the default, or `roschade`).
- `voices-example.ini`: entry for the new speaker.

## 2026-12-24: Lichess corrections after a code review

GPL-3.0-or-later like the rest. Only files of the fork are changed:

- `lichess/session.py`: the next move is sent again after a takeback or a
  refused move; a second game in one session is announced as its own game;
  moves left on the board from before a game are never sent; a move whose
  confirmation got lost is not taken back; a correspondence game does not
  displace the live game; a game started during another one follows it; an
  unexpected error no longer ends the connection for good.
- `lichess/http.py`: every failed answer is reported as a connection error.
- `lichess/host.py`: the token file is not read again while Lichess is on.
- `tests/test_lichess.py`, `tests/lichess_fake.py`: tests for these cases.
- `AGENTS.md`: the rules behind them.

## 2026-12-24: Resign from the Lichess menu of the clock

GPL-3.0-or-later like the rest.

- `lichess/texts.py`: entry "Resign" and its question; `lichess/host.py`: comment.
- `dgt/menu.py` (file of the original program): the question "Really resign?",
  which always starts with "no".
- `docs/lichess.md`, `AGENTS.md`, `tests/test_lichess.py`: guide, rule and tests.

## 2026-12-24: Lichess corrections after a second review

GPL-3.0-or-later like the rest. The assumptions about the Lichess server were
compared with its source code (`lichess-org/lila`, AGPL-3.0; read only, nothing
copied).

- `lichess/host.py`: a takeback is no longer announced and saved as an aborted
  game; moves from before a game are saved under their own names, not those of
  the new opponent; the first move with White is recognised after a game with
  Black; the colour is said at every game start, once and after the time, so
  that it stays on the clock (a game after one with Black was announced as
  "you play White" first); the tutor forgets its marks of the last engine game
  when a Lichess game starts, so that they do not land in its PGN, and stands
  on the position of the board again when Lichess is switched off; a move made
  while the names are shown still gets the game set up; the saved game has the
  opponent's last
  move also when it was not executed on the board; the player's own time
  control returns when Lichess is switched off; the old "Online" engine has to
  be deselected first.
- `lichess/session.py`: an absent opponent is reported once instead of every
  five seconds; a draw offer that Lichess does not pass on is no longer
  reported as sent; after a failed setup a move that was taken back is not sent
  again; the status names the winner.
- `lichess/http.py`: a redirect is an error; the next address is tried when
  one does not answer (dead IPv6 route).
- `lichess/texts.py`, `web/picoweb/templates/lichess.html`: the page gives
  reasons and results in German, shows an absent opponent and asks the right
  question before an abort.
- `server.py` (file of the original program): `/lichess/action` refuses
  requests sent by a page of another web site; the page gets the German
  reasons.
- `tests/test_lichess.py`, `tests/lichess_fake.py`: tests for these cases; the
  stand-in server follows the rules of the real one for draw offers, takebacks
  and absent opponents.
- `docs/lichess.md`, `AGENTS.md`: guide (first-move time limit, clock, draw,
  takeback) and rules.

## 2026-12-24: Lichess corrections after a test with an emulated DGT board

GPL-3.0-or-later like the rest. PicoChess was run with `board-type = dgt`
against a script that speaks the serial protocol of a DGT board with a
DGT 3000, and against the stand-in Lichess server.

- `lichess/host.py`: a game lost by a mate that the player did not make on the
  board is announced and saved as lost, not as aborted under the names of an
  engine game; the clock no longer runs on after the player's own mating move
  and starts again after "set pieces"; no second stop and start of the clock
  after every move of the opponent; after a restart the opponent's move made
  meanwhile is announced; "time control okay" is not said at a takeback; a
  refused command gives the clock back to the announced move.
- `lichess/host.py`, `lichess/session.py`: a move that stands on the board
  when PicoChess cannot use it is taken again without the piece being touched
  (a DGT board reports a position once): the opponent's move made before the
  clock announced it, and an own move made right after the opponent's.
- `lichess/session.py`: the clock is asked again until the board has followed;
  what the board could not take yet is tried again after half a second. A
  running game whose connection was lost is tried again after four seconds at
  the latest (it was up to 15), so that the opponent's move is not announced
  long after the network is back.
- `lichess/texts.py`: `lichess_is_on()` for the clock, and the note that keeps
  the speaker from calling a takeback a new game.
- `mainloop.py` (file of the original program): the hook asks
  `lichess_gate_event()`; an own move that came too early is handed to
  `lichess_early_move()`.
- `dgt/display.py` (file of the original program): the lever and the middle
  button of the clock do nothing while Lichess is on; they wiped the announced
  move off the clock.
- `picotalker.py` (file of the original program): a takeback on Lichess is not
  announced as "new game".
- `dgt/translate.py` (file of the original program): German clock text for
  "seeking".
- `tests/test_lichess.py`: tests for these cases.
- `docs/lichess.md`, `AGENTS.md`: guide (lift pieces instead of sliding them,
  the clock is not pressed, quick hands, restart during a game) and rules.

## 2026-12-24: Lichess corrections after a test against the real server software

GPL-3.0-or-later like the rest. PicoChess with the emulated DGT board was run
against the server software of Lichess in a local container (AGPL-3.0; only run
and read, nothing copied), with a slow processor, through networks that lose,
delay and cut connections, and with its pages in a real browser.

Changed files of the original program:

- `mainloop.py`: PicoChess leaves it to the server to declare the time over. From
  the second Lichess game on it announced that itself as soon as the clock on the
  table had reached zero.
- `server.py`: the Lichess page may abort a game; the main page is told of the
  fair-play lock when it is delivered.
- `web/picoweb/static/js/app.js`, `web/picoweb/templates/clock.html`: the lock
  applies from the first moment of the page, and book and games tables that were
  filled before Lichess was switched on are emptied.
- `dgt/display.py`: while Lichess is on, a stopped clock, an announced move, a
  result and a new game close an open clock menu, so that no button acts on an
  entry that is no longer shown (a mere correction of the times leaves it open);
  seconds per move as the player's own time control no longer put the first times
  back on the clock after every move of the opponent; the last move of an engine
  game that Lichess has ended does not come back to the clock; the clock keeps
  "login..." and "seeking" as long as Lichess is connecting or searching, instead
  of going back to the times.
- `dgt/menu.py`: a mode that was only looked at no longer counts when something
  else is chosen afterwards (before, the clock showed evaluations instead of the
  times, in engine games as well); a mode that the engine cannot play closes the
  menu; reading a position, which Lichess refuses, no longer turns the board
  round; the middle button reads the position in the position menu again, instead
  of failing with an error (engine games as well); while Lichess is on, the menu
  button leads to its entries again whenever the menu was left.

Changed files of this fork:

- `lichess/http.py`: requests name exactly one format in the `Accept` header, so
  that Lichess gives the reason for a refusal (play ban, too many requests);
  all attempts without a network wait for one name lookup and the last address
  is used again, because hanging lookups slowed down the clock on the table;
  a connection attempt ends after 8 instead of 15 seconds.
- `lichess/session.py`: Lichess counts as connected as soon as it accepts the
  event stream, not only at its first line seven seconds later; the next own
  move is no longer refused after a move whose answer was lost; a refused move
  is judged by the present state of the game; a stream that died without a word
  is replaced sooner; the reason of a refused search is kept; an absent opponent
  is not shown as absent for ever; aborting a game never resigns it; an event
  or a game that cannot be read no longer blocks everything after it; when the
  answer to a move gets lost, the opponent's next move no longer waits up to 20
  seconds for it, and a move that never arrived is sent again after 5 seconds; a
  challenge accepted in the Lichess app is not offered again after the game; a
  withdrawn challenge is named as such, not as "Not found"; a game that a search
  has found is no longer reported as "no opponent" when the event stream had died;
  a game without a clock, which Lichess proposes against its computer and against
  friends, is no longer ignored without a word: the clock and the page say why the
  board does not take it over, and the page now does so for too fast games and for
  variants as well.
- `lichess/host.py`: the opponent's next move is taken when it was set up in one
  go with a position after a takeback; when the pieces already stand in the
  starting position at the end of a game, a new game begins after the result
  (before, the engine did not react to the first move); an own move that reached
  Lichess after the end of the game is left out of the saved game; a challenge
  that was withdrawn or declined on the page leaves the clock; pieces set up for
  a running game are confirmed with "Position ok"; new times and notices no
  longer hide an open clock menu; an engine, mode, time control or tutor setting
  that Lichess refuses leaves no trace in the clock menu (before, the clock
  showed no times any more or ignored all its buttons); a change to the normal
  mode is refused like the others, because it gave the player the colour of the
  side to move; saving the game in the middle of it no longer stops the clock;
  harmless settings are no longer answered as if they were refused; the clock of
  an interrupted engine game no longer goes on when a hint had paused it; the clock
  is set again when a text on it delayed its start (before, it then showed two to
  four seconds more than the server); a new game after the result leaves the clock
  menu alone when it is open for the next search; "login..." leaves the clock when
  the connection stands, and "seeking" when the search is stopped; no clock runs
  without a Lichess game; switching Lichess on or searching on the page no longer
  hides an open clock menu; the page no longer shows why a command was refused
  when that is no longer so ("not connected" after the connection is back).
- `lichess/session.py`, `lichess/host.py`, `lichess/texts.py`,
  `web/picoweb/templates/lichess.html`: a token file in another encoding no longer
  keeps PicoChess from starting; the page says whether the file is missing, cannot
  be read or holds no valid token.
- `lichess/texts.py`, `web/picoweb/templates/lichess.html`: German wording of
  these reasons; the page aborts when it asked about aborting; the opponent's
  request for a takeback is no longer cut off on the main page.
- `tests/test_lichess.py`, `tests/lichess_fake.py`, `tests/test_voice_thorsten.py`:
  tests for these cases, and for the hooks in the files of the original, so that
  none of them gets lost in a later merge.
- `docs/lichess.md`, `AGENTS.md`: guide and rules.

## 2026-12-25: Schachcomputer mit eigenem Display, Updates und Ausschalten per Tippen

`install-appliance.sh` turns a Raspberry Pi OS Lite into an appliance: PicoChess fills
the connected display after power-on, nobody gets to the operating system from there,
and updates of PicoChess and of the operating system are announced, never during a
game, and installed with a tap. Guide: [`docs/appliance.md`](docs/appliance.md).

New files (each carries a GPL-3.0-or-later header or note):

- `install-appliance.sh`
- `appliance/` (`common.py`, `system.py`, `boot.py`, `kiosk.py`, `update.py`, `web.py`,
  `appliance.js`, `update.html`, `waiting.html`, `packages.txt`, `units/`)
- `tests/test_appliance.py`, `docs/appliance.md`

Modified files of the original program. Without the appliance they behave as before:

- `server.py`: pages `/update`, `/update/status`, `/update/action`, `/update/appliance.js`;
  `ApplianceTransform` adds the script to the pages; the old update command starts the new
  update; the command that replaces the engines does nothing.
- `web/picoweb/templates/clock.html`: the entry "Update" opens the update page, "Exit" is
  called "Restart PicoChess".
- `web/menu_translate.py`: the text of that entry in six languages.
- `mainloop.py`: the update command of the clock starts the new update; the command that
  replaces the engines shows "not here".
- `dgt/menu.py`: the update commands of the clock do not restart the computer.
- `utilities.py`: the update at the start of PicoChess is left to the appliance; the
  engines are not moved away and replaced by the large package.
- `picochess.py`: tells the web server whether a game is running.
- `AGENTS.md`, `README.md`, `.gitignore`: documentation, and the folders of an unfinished update.

## 2026-12-25: Schachuhr, Rechenkern / chess clock, core

A chess clock that can replace the DGT 3000 later, on the display and without
a board. This step is the core that calculates the times (TIME, FISCHER, DELAY,
US-DELAY, periods, flag, freeze, pause, corrections, saved state); PicoChess
does not use it yet. Guide: [`docs/chessclock.md`](docs/chessclock.md).

New files (each carries a GPL-3.0-or-later header): `chessclock/__init__.py`,
`chessclock/settings.py`, `chessclock/core.py`, `chessclock/presets.py`,
`chessclock/store.py`, `chessclock/service.py`, `tests/test_chessclock.py`,
`tests/chessclock_reference.py`, `docs/chessclock.md`.

Modified files of the original program: `AGENTS.md` (rules for the new package).

## 2026-12-25: Lizenzen und Quellen / licences and sources

A list of the third-party components with licence and source
([`THIRD-PARTY.md`](THIRD-PARTY.md), licence texts in `licenses/texts/`), a page "Licences and
sources" in German and English in the web client, a source note and licence text beside the
chess engines, a note on the rights to content that the user adds, and `python-pam` 2.1.3
instead of `pam` (an empty package without a licence that only pulled in `python-pam`).
Nothing was removed.

New files (the code files carry a GPL-3.0-or-later header): `licenses/__init__.py`,
`licenses/__main__.py`, `licenses/engine_notes.py`, `licenses/components.json`,
`licenses/notice.de.txt`, `licenses/notice.en.txt`, `licenses/texts/` (the licence texts of
their owners), `THIRD-PARTY.md`, `web/picoweb/templates/licenses.html`,
`licenses_text.html`, `licenses_style.html`, `tests/test_licenses.py`.

Modified files of the original program: `server.py` (pages `/licenses` and
`/licenses/text/...`), `web/picoweb/templates/clock.html`, `help.html`, `settings.html`
(links and the note), `install-engines.sh`, `install-picochess.sh` (source notes and the note),
`appliance/system.py` (an update writes the source notes too), `tests/test_appliance.py`,
`requirements.txt`, `README.md`, `install-engines.md`, `AGENTS.md`.

## 2026-12-25: Schachuhr am Display / chess clock on the display

The page `/chessclock`: a clock for two players with taps, keyboard and tones,
without a board. Three small faults of the core found by the last check are
fixed. Guide: [`docs/chessclock.md`](docs/chessclock.md).

New files (each carries a GPL-3.0-or-later header): `clockview/__init__.py`,
`clockview/controller.py`, `clockview/view.py`, `clockview/sounds.py`,
`clockview/rocker.py`, `clockview/web.py`, `clockview/chessclock.html`,
`clockview/make_sounds.py`, `tests/test_clockview.py`. The sounds
`clockview/sounds/*.wav` are made by `make_sounds.py`; own work under the same
licence, nothing taken from elsewhere.

Modified files of the original program:

- `picochess.py`: starts the clock with the web server and saves it at the end.
- `server.py`: the pages of the clock.
- `web/picoweb/templates/clock.html`: two menu entries that open the clock.
- `AGENTS.md`, `.gitignore`: rules, and the two files the clock writes.
- `web/menu_translate.py`: the two menu entries in all languages of the menu.
- `appliance/web.py`, `appliance/update.html` (fork files): no update while a game
  runs on the clock.

## 2026-12-25: Klassische Analoguhr mit Gong / classic clock with hands

A second look of the page `/chessclock`: two dials with hands and flags, the
hands can be set by finger, a gong when a time is up, a quiet tick from the
side of the running clock. Guide:
[`docs/chessclock.md`](docs/chessclock.md).

New files (GPL-3.0-or-later): `clockview/analog.html` (drawing made here) and
`clockview/sounds/gong1.wav` to `gong3.wav`, `tick-left-1-1.wav` to `tick-right-4-3.wav`
and `tests/analog_page_test.js`; the sounds are made by `clockview/make_sounds.py`;
own work, nothing taken from elsewhere.

Modified files are those of the clock itself and `AGENTS.md`; no file of the
original program besides.

## 2026-12-25: ROMs werden nicht mehr installiert / ROMs are no longer installed

The package `large` contains ten ROMs of historic chess computers that are not free
software. The install scripts and `update-engines.py` now leave them out; ROMs that are
already on a computer stay, also after a reinstall or an engine update. If the saved computer
has no ROMs at start, PicoChess plays with another engine. Selecting an emulated computer
without ROMs shows that on the clock and keeps the previous engine (before, PicoChess would
have waited for MAME without end). How to add ROMs: [`install-engines.md`](install-engines.md).

New files (with a GPL-3.0-or-later header): `retro_roms.py`, `keep_roms.py`,
`tests/test_retro_roms.py`.

Modified files of the original program: `install-engines.sh`, `install-picochess.sh`,
`move-engines-to-backup.sh`, `restore-engines-from-backup.sh` (new action `roms`),
`mainloop.py`, `uci/engine.py`, `tests/uci/test_cooperative_protocol.py`,
`tests/test_update_engines.py`, `tests/test_retro_speed.py`, `tests/uci/test_engine.py`, `dgt/api.py`, `dgt/display.py`, `dgt/translate.py`, `install-engines.md`,
`AGENTS.md`; fork files: `licenses/components.json`, `THIRD-PARTY.md`, `docs/appliance.md`.

## 2026-12-25: Uhrwippe am Raspberry Pi / the lever of the clock

The chess clock reads the lever of the case: two Hall sensors at GPIO 5 and 6.
Switched off until it is switched on in the page of the clock. Guide:
[`docs/chessclock.md`](docs/chessclock.md).

New files (each carries a GPL-3.0-or-later header): `clockview/lever.py`,
`clockview/lever_check.py`, `tests/test_lever.py`,
`tests/clock_page_test.js`.

Modified files of the original program:

- `requirements.txt`: the library `gpiod` 2.6.0 (LGPL-2.1-or-later, Bartosz
  Golaszewski and others), on 64-bit Linux only; listed in
  `licenses/components.json` and `THIRD-PARTY.md`.
- `AGENTS.md`: rules.

Modified files of this fork: `clockview/controller.py`, `clockview/rocker.py`,
`clockview/chessclock.html`, `docs/chessclock.md`, `chessclock/service.py` (a
press made before a flag is read first), `appliance/system.py` (the user may
read the pins), `clockview/web.py` (the page says that its hands are being set),
`tests/test_appliance.py`, `tests/test_clockview.py`.

## 2026-12-25: Freie Figurensätze und eigene Bretter / free piece sets and own boards

The piece sets without a free or a known licence (`alpha`, `berlin`, `leipzig`, `neo`,
`uscf`) are replaced by `cburnett` (Colin M. L. Burnett, GPL-2.0-or-later), `chessnut`
(Alexis Luengas, Apache-2.0) and `fantasy` (Maurizio Monge, MIT).
`merida` stays the default; a saved choice of a removed set shows `merida`. The board
pictures and the icon of the browser tab are own drawings. Sources: "Licences and sources".

New files: the three folders under `web/picoweb/static/css/chessground/images/pieces/`,
`licenses/texts/MIT-chess-art.txt`, and with a GPL-3.0-or-later header
`build/make_boards.py` and `tests/test_web_pieces.py`.

Replaced: the pictures in `.../images/board/` and `web/picoweb/static/img/favicon.ico`.

Removed: the five old piece folders, `images/board/chess_com.svg` and
`theme_darkwood.css` (offered nowhere), `docs/piecesets.pdf` (pictures of the removed sets).
An unknown board in `picochess.ini` shows `natural_wood`.

Also corrected: after a selected engine failed to start, `engine-level` in `picochess.ini`
keeps the level that belongs to the engine that stays (`mainloop.py`,
`tests/test_retro_roms.py`, `tests/test_retro_speed.py`).

`tests/test_server.py` expects the new version numbers of `app.js` and `base.css`.

Modified files of the original program: `server.py`, `configuration.py`, the five
`picochess.ini.example-*`, `base.css`, `custom.css`, `chessground/theme.css`, `app.js`,
`clock.html`, `settings.html`, `mainloop.py`, `manual/user-manual-en-GB.md`, `AGENTS.md`; fork files: `licenses/components.json`,
`THIRD-PARTY.md`.

## 2026-12-25: Typprüfung meldet nur noch Neues / the type check reports new messages only

mypy reported 27 old messages at every run, 26 of them of the original program, and a new one
went unnoticed among them. The known ones are now in a list, and only others make the
check fail.

New files (with a GPL-3.0-or-later header, except for the plain list):
`tools/check_types.py`, `tools/known-type-errors.txt`, `tests/test_check_types.py`,
`tests/test_citrine_board.py`.

Modified files of the original program:

- `eboard/citrine/board.py`: when the Novag Citrine reported the end of a game, the
  driver stopped reading from the board until PicoChess was restarted.
- `tox.ini`: runs the new check with fixed versions of mypy and its type packages.
- `AGENTS.md`: rules.

Modified file of this fork: `appliance/common.py` (type of a parameter).

## 2026-12-25: Gespeicherte Spielstärke / the saved engine level

A level chosen with a queen on the board was written to `picochess.ini` before
PicoChess had looked at it. The saved engine could get the level of another one:
while a second engine played for a saved one that was missing, after a failed
change of the engine, and an engine without levels kept the level of the one
before. Now only the main loop saves the level. One case is still open: a level
chosen with a queen while another engine is still loading is taken for that
engine and written, also if it then fails to start. A failed change without any
level before it no longer sends an empty value that breaks the web page.

Modified files of the original program: `mainloop.py`, `dgt/display.py`,
`dgt/api.py` (`Event.LEVEL` has `save`). Also `lichess/host.py`, the tests and
the new `tests/test_engine_level.py`.

## 2026-12-25: Andere Bretter / the other boards

Lichess, the appliance and the other additions of this fork were built with a DGT board in mind.
They were now checked with emulations of the boards of Chessnut, Millennium, Certabo (also Sentio),
iChessOne and with the Novag Citrine, and what did not work was corrected. The real devices are
still to be tried. Guide: [`docs/boards.md`](docs/boards.md).

New files: `docs/boards.md` and, with a GPL-3.0-or-later header, `tests/test_other_eboards.py`.

Modified files of the original program:

- `eboard/ble_transport.py`, `eboard/chessnut/protocol.py`: the Chessnut is told its type through the
  second characteristic; without the type its lamps stayed dark.
- `eboard/ichessone/protocol.py`: a board that was switched on after PicoChess is found.
- `eboard/chesslink/chess_link.py`, `eboard/chesslink/chess_link_usb.py`: a Millennium board with
  a USB cable is found when there is none with Bluetooth, and connects again after a restart.
- `eboard/certabo/protocol.py`, `eboard/certabo/parser.py`: the pieces that were learned are kept
  for a start in the middle of a game; a board that was turned while it learned is recognized;
  the lamps stay on until the pieces are known; other pieces than those of the last time are
  learned whenever they come to stand in the starting position.
- `eboard/certabo/sentio.py`, `eboard/certabo/certabo_agent.py`, `eboard/certabo/board.py`: the
  Sentio works turned round, follows a restart in the middle of a game and several moves taken back
  at once, and recognizes quick castling and announced captures in one grip; promotion by
  capture is asked once, and a move of the player is never guessed.
- `eboard/citrine/board.py`: the colour of a move is read from its line, positions are reported while
  Lichess is on, and the Citrine is found when it is switched on later or its cable was out.
- Chessnut, iChessOne and Certabo remember which way round they stand.
- `dgt/display.py`: on Lichess the middle button keeps the announced move in sight. Without a DGT
  clock it was gone after a second; with one it stays as well.
- `picochess.py`: passes the positions to the Sentio and keeps the Citrine connected.
- `tools/known-type-errors.txt`: one message less.
- the five `picochess.ini.example-*`: name all boards. `README.md`, `AGENTS.md`: documentation.

Modified files of this fork: `install-appliance.sh` (`board=citrine`, `port=`), `appliance/system.py`
(Bluetooth is switched on for boards that need it, access to serial ports), `appliance/packages.txt`
(`rfkill`), `docs/appliance.md`, `docs/lichess.md`, `tests/test_appliance.py`, `tests/test_lichess.py`.

## 2026-12-25: Das Brett schaltet die Schachuhr / the board works the chess clock

The electronic board writes down the game of two players beside the chess clock on
the display and, if chosen, switches the clock as soon as it shows a move, with
every board that PicoChess reads (DGT, Chessnut, Millennium, Certabo, iChessOne,
Citrine). No engine works meanwhile. Guide: [`docs/chessclock.md`](docs/chessclock.md), "The electronic board".

New files (each with a GPL-3.0-or-later header): `twoplayers/__init__.py`,
`twoplayers/feed.py`, `twoplayers/follow.py`, `twoplayers/record.py`,
`twoplayers/table.py`, `twoplayers/host.py`, `tests/test_twoplayers.py`.

Modified files of the original program:

- `mainloop.py`: events pass a gate, and no analysis starts, while two players
  have the board.
- `dgt/display.py`: positions of the board go to their game instead.
- `dgt/board.py`, `eboard/move_debouncer.py`, `eboard/chesslink/chess_link.py`:
  tell when a position first stood on the board.
- `picochess.py`: brings clock and board together.
- `AGENTS.md`, `.gitignore`.

Modified files of this fork: `chessclock/core.py` (a press can be taken back),
`chessclock/service.py` (a flag can wait a moment, a pause can date back), `clockview/controller.py`,
`clockview/chessclock.html`, `lichess/host.py` and `lichess/texts.py` (Lichess waits
for the end of such a game), `docs/chessclock.md` and the tests.

Later correction (`twoplayers/record.py`, `twoplayers/table.py`): when players go on
without a press that was forgotten, the reminder does not come for it again and
again, and the times in the PGN stay with their moves.

## 2026-12-25: Schachtrainer, Lektionen und Zugprüfung / chess trainer, lessons and move check

First part of the chess trainer (package 7C-1): the rules for positions that no
game can reach (a single rook, no kings), with the reason why a move is not
allowed; the format of the lesson files; the program that reads and
recalculates them; and the first five lessons with 56 tasks. Nothing of it is
connected to PicoChess yet: no page, no board, no hook in a file of the
original program.

New files with a GPL-3.0-or-later header: `trainer/__init__.py`,
`trainer/regeln.py`, `trainer/schema.py`, `trainer/lektion.py`,
`trainer/umwandeln.py`, `trainer/texte.py`, `tests/trainer_referenz.py`,
`tests/test_trainer_regeln.py`, `tests/test_trainer_lektion.py`,
`tests/test_trainer_umwandeln.py`. `trainer/lektion-v1.schema.json` belongs to
the program and is GPL-3.0-or-later too (JSON has no place for a header).

New files under another licence: the folder `lektionen/` is teaching content
under CC BY-SA 4.0 (`lektionen/LICENSE`, `lektionen/README.md`), by Andreas
Rieger and Claude (AI by Anthropic). Some positions follow Jean Dufresne,
*Kleines Lehrbuch des Schachspiels*, 5th edition 1887 (public domain); no text
and no picture of the book was taken. `licenses/texts/CC-BY-SA-4.0.txt` is the
same licence text for the page "Licences and sources".

Modified files of this fork: `licenses/components.json` and `THIRD-PARTY.md`
(the lessons are listed), `test-requirements.txt` (`jsonschema`, MIT, for one
test only; PicoChess itself does not use it), `AGENTS.md`.

Later correction after the review of this package, in the same files: reading
a folder of lessons has limits now (tasks per file, moves to try per file and
per folder, messages per file, depth of nesting), so that a wrong or hostile
file cannot hold the program up or fill the log; one entry of the folder that
cannot be read leaves out that entry only; a king that goes two squares without
a rook in the corner is told "not how this piece moves"; `letzter_zug` has to be
a move that can have led to the position; title and text of task P3-05.

No file of the original program was changed.

## 2026-12-26: Schachtrainer, Spieler und Lernstand / chess trainer, players and progress

Package 7D-1: the players of the trainer with what each one has learned, one
file per player outside the program folder, up to 256 as delivered and 1024 at
most, with a bin from which a deleted player can be brought back for seven days.
Nothing of it is connected to PicoChess yet.

Reading the lessons now has a bound as well: entries of the folder, lesson
files, their bytes together, moves of a solution and the time, per file and in
all. The lessons that come with the program are read first and outside the
limits of the folder.

New files with a GPL-3.0-or-later header: `trainer/lernstand.py`,
`trainer/spieler.py`, `tests/test_trainer_spieler.py`.

Modified files of this fork: `trainer/__init__.py`, `trainer/lektion.py`,
`tests/test_trainer_lektion.py`, `AGENTS.md`.

No file of the original program was changed.

## 2026-12-26: Schachtrainer, Lehrtexte / chess trainer, teaching texts

Package 7E: an introduction for each of the five lessons, a first hint for every
task, second wordings for children for the introductions and some harder texts,
and three small castling tasks for the board (P4-16 to P4-18). The texts are new,
written for this fork, and under CC BY-SA 4.0 like all of `lektionen/`.

Modified files of this fork: `lektionen/*.json`, `lektionen/README.md`,
`tests/test_trainer_lektion.py`, `tests/test_trainer_spieler.py`.

No file of the original program was changed.

## 2026-12-26: Netzwerk-Seite mit WLAN / network page with Wi-Fi

On an appliance the page `/network` shows the network and the Wi-Fi networks in reach, joins one, and goes back to the
network from before when that fails. The changes are made by a small program that runs as root and checks what it is asked
for; the user of PicoChess gets no free `nmcli`. User guide: `docs/appliance.md`, section "WLAN".

New files with a GPL-3.0-or-later header: `appliance/wifi.py`, `appliance/network.py`, `appliance/network.html`,
`tests/test_network.py`.

Modified files of this fork: `appliance/common.py`, `appliance/web.py`, `install-appliance.sh`,
`web/picoweb/static/css/ivory-pages.css`, `tests/test_appliance.py`, `docs/appliance.md`, `AGENTS.md`, `web/AGENTS.md`.

Modified files of the original program: `server.py` (on an appliance the old commands for the Wi-Fi refuse, `/onboard` leads to the new page and is not open to
everybody in the network), `web/picoweb/templates/clock.html` and `web/menu_translate.py` (menu entry "Network" on an
appliance), `web/picoweb/templates/settings.html` (a link instead of the old form) and `README.md` (a link).

## 2026-12-26: Netzwerk- und Systemdaten, Warnungen / network and system data, warnings

The page `/network` shows address, router, name servers and whether the internet can be reached, and temperature, fan, load,
clock rate, memory, card, uptime and versions. It warns of undervoltage, throttling and a full card; on an appliance the
other pages do so as well, but never during a game. The menu entry is there on every computer now.

New files with a GPL-3.0-or-later header: `appliance/health.py`, `tests/test_health.py`.

Modified files of this fork: `appliance/network.py`, `appliance/network.html`, `appliance/web.py`, `appliance/appliance.js`,
`appliance/system.py` (the user joins the group `video`, which may ask the firmware), `appliance/common.py` and `appliance/wifi.py`
(no module of Unix at the top, so that PicoChess starts on Windows again), `web/picoweb/static/css/ivory-pages.css`,
`tests/test_network.py`, `tests/test_appliance.py`, `docs/appliance.md`, `AGENTS.md`.

Modified files of the original program: `web/picoweb/templates/clock.html`, `web/menu_translate.py` (the menu entry),
`README.md`.

## 2026-12-26: Proxy für Updates und Lichess / proxy for updates and Lichess

On an appliance the page `/network` sets an HTTP proxy. Updates, Lichess and whatever PicoChess fetches itself use it.

New files with a GPL-3.0-or-later header: `appliance/proxy.py`, `tests/test_proxy.py`.

Modified files of this fork: `appliance/network.py`, `appliance/network.html`, `appliance/update.py`,
`lichess/http.py`, `appboard/environment.sh`, `web/picoweb/static/css/ivory-pages.css`, `tests/test_network.py`,
`docs/appliance.md`, `AGENTS.md`.

Modified files of the original program: `picochess.py` (one call at the start), `.gitignore`.

## 2026-12-27: Trainerseite / the page of the chess trainer

The page `/trainer` picks or creates players and runs the lessons of the chess trainer, in the look "Ivory and Black".
The menu has a tile for it; the manual became a key in the header of the menu. The bin of the players is emptied by
itself once the clock of the computer is set. New setting `trainer-max-players`.

New files with a GPL-3.0-or-later header: `web/picoweb/templates/trainer.html`, `web/picoweb/static/js/trainer.js`,
`web/picoweb/static/css/trainer.css`. The 32 drawings for the pictures of the players are our own.

Modified files of this fork: `trainer/host.py`, `trainer/web.py`, `trainer/texte.py`, `web/ivory_texts.py`,
`web/game_texts.py`, `web/picoweb/static/js/ivory.js`, `web/picoweb/static/css/ivory.css`,
`web/picoweb/static/js/game-keys.js`, `web/picoweb/static/css/game-keys.css`, `tests/test_trainer_host.py`,
`tests/test_ivory.py`, `tests/game_keys_test.js`, `docs/trainer.md`, `docs/look.md`, `AGENTS.md`, `web/AGENTS.md`.

Modified files of the original program: `picochess.py` (the player limit and the care for the players),
`configuration.py` (the setting), `web/picoweb/templates/clock.html` (menu entry), the five `picochess.ini.example-*`.

## 2026-12-29: Ton der Webseite / the sound of the web page

The sound key of the main page is all it takes: a phone or a computer in the network then speaks with the chosen speaker of
PicoChess. The browser remembers the choice, nothing goes silent by itself any more, and a page never speaks with two voices. Without a
speaker the browser speaks in the language of the page. The switch "Phone Speaker" is now called "Only phone/PC speaks",
also on the settings page. Of several pages that one browser has open, only one speaks.

New files with a GPL-3.0-or-later header: `web/picoweb/static/js/page-sound.js`, `web/sound_texts.py`,
`tests/page_sound_test.js`, `tests/test_page_sound.py`.

Modified files of this fork: the user manuals in `manual/`, `AGENTS.md`, `web/AGENTS.md`, `web/words/ui.json`.

Modified files of the original program: `web/picoweb/static/js/app.js` (its sound moved to the new file),
`web/picoweb/templates/clock.html`, `web/picoweb/templates/settings.html`, `web/menu_translate.py`,
`server.py`, `picotalker.py`, `picochess.py`, `configuration.py` (help), the five `picochess.ini.example-*` (comments).

## 2026-12-29: Letzte Reste der Übersetzung / the last words that were English

The explanations on the settings page come in all six languages, the word for "Freeze" on the chess clock too, and the
trainer writes a date the way the language does (English keeps year-month-day).

New files with a GPL-3.0-or-later header: `web/settings_help/` (`__init__.py` and `de`, `nl`, `fr`, `es`, `it`.txt, after
the comments of `picochess.ini`), `tests/test_settings_help.py`.

Modified files of this fork: `clockview/chessclock.html`, `web/words/ui.json`, `web/picoweb/static/js/trainer.js`,
`web/AGENTS.md`.

Modified file of the original program: `server.py` (the settings page gets the explanation in its language,
and shows it also where a setting stands twice in the ini file).

## 2026-12-30: Lüfter mit vier Adern / a fan with four wires

`fan=pwm` of `install-appliance.sh` controls a fan such as the Noctua NF-A4x10 5V PWM by hardware PWM (25 kHz) at GPIO 12 of a
Raspberry Pi 4. It stands still while the computer is cool. The settings for the fan at GPIO 14 stay as they were.

New file with a GPL-3.0-or-later header: `appliance/picochess-fan.dts`.

Modified files of this fork: `appliance/boot.py`, `appliance/system.py`, `appliance/packages.txt`, `install-appliance.sh`,
`docs/appliance.md`, `docs/chessclock.md`, `tests/test_appliance.py`, `AGENTS.md`.

Modified file of the original program: `.github/workflows/ci.yml` (installs the device tree compiler for a test).
