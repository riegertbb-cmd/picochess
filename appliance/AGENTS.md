<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Picochess Appliance Agent Notes

These rules belong to the root [`AGENTS.md`](../AGENTS.md) and apply wherever its code is
touched, also outside this folder.

## Appliance: Kiosk, Updates And Switching Off (Fork Feature)

`install-appliance.sh` turns a Raspberry Pi OS Lite into a chess computer: PicoChess
fills the connected display, and is updated and switched off from there. The user guide
is [`docs/appliance.md`](../docs/appliance.md). The code is the `appliance/` package plus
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
