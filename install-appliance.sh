#!/bin/bash
#
# Turn a Raspberry Pi into a chess computer: PicoChess on its own display, with updates
# and switching off from there. Guide: docs/appliance.md
#
# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

set -uo pipefail

REPO_DIR="${PICOCHESS_REPO_DIR:-/opt/picochess}"
REPO_URL="https://github.com/riegertbb-cmd/picochess"
RAW_URL="https://raw.githubusercontent.com/riegertbb-cmd/picochess/master"
LOG="${PICOCHESS_INSTALL_LOG:-/var/log/picochess-appliance-install.log}"
MODEL_FILE="${PICOCHESS_MODEL_FILE:-/proc/device-tree/model}"
OS_RELEASE="${PICOCHESS_OS_RELEASE:-/etc/os-release}"

usage() {
    cat <<'TEXT'
Usage: sudo ./install-appliance.sh [option=value ...]
       sudo ./install-appliance.sh check [option=value ...]   only look whether everything fits
       sudo ./install-appliance.sh remove                     take the kiosk out, keep PicoChess

Installs PicoChess if it is missing, and makes the computer an appliance. Running it again
is safe: it goes on where it stopped, and changes only the options that are named.

  board=noeboard    board: noeboard (none yet), dgt, certabo, chesslink, chessnut, ichessone, citrine
  port=             serial port of the board, e.g. port=/dev/ttyUSB0; only a Novag Citrine needs it,
                    the others are found. Empty: look for the board
  clock=none        clock: none, dgt3000 (connected to the board), dgtpi (built into a DGT Pi)
  engines=small     chess engines: small (Stockfish and Lc0), none; engines that are already
                    there always stay as they are
  language=en       language: en, de, nl, fr, es, it
  voice=de:thorsten voice that speaks: language:speaker, a folder of talker/voices
  display=on        on: PicoChess fills the connected display; off: use it from phone or PC only
  rotate=auto       turn the picture: auto, 0, 90, 180, 270
  zoom=1            size of the picture, 0.5 to 3
  sound=keep        wm8960: set up a WM8960 audio HAT; keep: leave the sound as it is
  fan=off           pwm: fan with four wires, PWM wire at GPIO 12 (Raspberry Pi 4 only);
                    fan with its control wire at GPIO 14: steps (four speeds), switch (on or off)
  quiet=off         on: no text on the display while the computer starts

Shown are the values of a new installation. An option that is not named keeps what is set up.
Exit code: 0 done, 1 stopped with a reason, 2 wrong option. Log: /var/log/picochess-appliance-install.log
TEXT
}

GERMAN=false
say() { # say "deutsch" "english"
    if [ "$GERMAN" = true ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi
}

STEP=""
step() {
    if [ "$GERMAN" = true ]; then STEP="$1"; else STEP="$2"; fi
    printf '\n== %s\n' "$STEP"
}

fail() {
    printf '\n' >&2
    say "ABGEBROCHEN${STEP:+ bei: $STEP}" "STOPPED${STEP:+ at: $STEP}" >&2
    say "$1" "$2" >&2
    if [ -n "${LOGGING:-}" ]; then
        say "Das ganze Protokoll steht in $LOG. Nach dem Beheben denselben Befehl noch einmal ausführen." \
            "The whole log is in $LOG. When the problem is solved, run the same command again." >&2
    fi
    exit 1
}

# Try a command that needs the network a few times.
retry() {
    local attempt
    for attempt in 1 2 3; do
        "$@" && return 0
        [ "$attempt" = 3 ] || { say "Das hat nicht geklappt, neuer Versuch ..." "That did not work, trying again ..."; sleep "${RETRY_PAUSE:-10}"; }
    done
    return 1
}

ACTION=install
BOARD="" PORT="" PORT_NAMED="" CLOCK="" ENGINES="" LANGUAGE="" VOICE=""
APPLIANCE_OPTIONS=()
one_of() { # one_of name value allowed...
    local name="$1" value="$2" allowed
    shift 2
    for allowed in "$@"; do [ "$value" = "$allowed" ] && return 0; done
    echo "$name: $*" >&2
    exit 2
}
for word in "$@"; do
    case "$word" in
        -h|--help|help) usage; exit 0 ;;
        check|remove) ACTION="$word" ;;
        board=*) BOARD="${word#*=}"; one_of board "$BOARD" dgt certabo chesslink chessnut ichessone citrine noeboard ;;
        port=*) PORT="${word#*=}" PORT_NAMED=yes
            [[ "$PORT" =~ ^(/dev/[A-Za-z0-9_./:+-]+)?$ ]] || { echo "port: /dev/..." >&2; exit 2; } ;;
        clock=*) CLOCK="${word#*=}"; one_of clock "$CLOCK" dgt3000 dgtpi none ;;
        engines=large) # contains ROMs that are not free software, the guide says how to get them
            echo "engines: small none (the large package contains ROMs, see docs/appliance.md)" >&2; exit 2 ;;
        engines=*) ENGINES="${word#*=}"; one_of engines "$ENGINES" small none ;;
        language=*) LANGUAGE="${word#*=}"; one_of language "$LANGUAGE" en de nl fr es it ;;
        voice=*) VOICE="${word#*=}"
            [[ "$VOICE" =~ ^[a-z]{2}:[A-Za-z0-9_]+$ ]] || { echo "voice: language:speaker, e.g. de:thorsten" >&2; exit 2; } ;;
        display=*) one_of display "${word#*=}" on off; APPLIANCE_OPTIONS+=("$word") ;;
        rotate=*) one_of rotate "${word#*=}" auto 0 90 180 270; APPLIANCE_OPTIONS+=("$word") ;;
        sound=*) one_of sound "${word#*=}" keep wm8960; APPLIANCE_OPTIONS+=("$word") ;;
        fan=*) one_of fan "${word#*=}" off steps switch pwm; APPLIANCE_OPTIONS+=("$word") ;;
        quiet=*) one_of quiet "${word#*=}" off on; APPLIANCE_OPTIONS+=("$word") ;;
        cursor=*) one_of cursor "${word#*=}" auto show hide; APPLIANCE_OPTIONS+=("$word") ;;
        zoom=*)
            [[ "${word#*=}" =~ ^([12](\.[0-9]+)?|0\.[5-9][0-9]*|3)$ ]] || { echo "zoom: 0.5 ... 3" >&2; exit 2; }
            APPLIANCE_OPTIONS+=("$word") ;;
        *) echo "Unknown option / Unbekannte Option: $word" >&2; usage >&2; exit 2 ;;
    esac
done

present_language=$(sed -n 's/^[[:space:]]*language[[:space:]]*=[[:space:]]*\([a-z]*\).*/\1/p' "$REPO_DIR/picochess.ini" 2>/dev/null | tail -n 1)
case "${LANGUAGE:-${present_language:-${LANG:-}}}" in de*) GERMAN=true ;; esac

if [ "$(id -u)" -ne 0 ]; then
    fail "Bitte mit sudo starten: sudo ./install-appliance.sh $*" "Please start it with sudo: sudo ./install-appliance.sh $*"
fi
INSTALL_USER="${SUDO_USER:-}"
if [ -z "$INSTALL_USER" ] || [ "$INSTALL_USER" = root ]; then
    INSTALL_USER=$(stat -c %U "$REPO_DIR" 2>/dev/null || true)
fi
if [ -z "$INSTALL_USER" ] || [ "$INSTALL_USER" = root ] || ! getent passwd "$INSTALL_USER" >/dev/null; then
    fail "Bitte als normaler Benutzer anmelden und mit sudo starten; PicoChess läuft unter diesem Benutzer." \
        "Please log in as a normal user and start this with sudo; PicoChess runs as that user."
fi
export SUDO_USER="$INSTALL_USER" DEBIAN_FRONTEND=noninteractive
as_user() { (cd "$REPO_DIR" 2>/dev/null || cd /; sudo -H -u "$INSTALL_USER" "$@"); }

LOGGING=yes
exec > >(tee -a "$LOG") 2>&1
printf '\n===== %s  %s %s\n' "$(date '+%F %T')" "$0" "$*"

appliance_system() { # run a part of appliance/system.py from the PicoChess folder
    PYTHONPATH="$REPO_DIR" PYTHONDONTWRITEBYTECODE=1 python3 -m appliance.system "$@"
}

if [ "$ACTION" = remove ]; then
    step "Kiosk entfernen" "Removing the kiosk"
    [ -f "$REPO_DIR/appliance/system.py" ] || fail "In $REPO_DIR fehlt appliance/system.py." "appliance/system.py is missing in $REPO_DIR."
    result=$(cd / && appliance_system remove) || fail "Das Entfernen hat nicht geklappt." "Removing did not work."
    printf '%s\n' "$result" | grep -v '^packages:'
    packages=$(printf '%s\n' "$result" | sed -n 's/^packages: *//p')
    say "Der Kiosk ist entfernt, PicoChess ist geblieben. Bitte neu starten: sudo reboot" \
        "The kiosk is gone, PicoChess is still there. Please restart: sudo reboot"
    if [ -n "$packages" ]; then
        say "Diese Pakete kamen mit dem Kiosk und können weg: sudo apt remove $packages && sudo apt autoremove" \
            "These packages came with the kiosk and can go: sudo apt remove $packages && sudo apt autoremove"
    fi
    exit 0
fi

# -- does everything fit? ------------------------------------------------------------------------

step "Voraussetzungen prüfen" "Checking the requirements"
PRESENT=false
[ -f "$REPO_DIR/picochess.ini" ] && [ -x "$REPO_DIR/venv/bin/python" ] && [ -f /etc/systemd/system/picochess.service ] && PRESENT=true

model=$(tr -d '\0' < "$MODEL_FILE" 2>/dev/null || true)
architecture=$(dpkg --print-architecture 2>/dev/null || uname -m)
os_id=$(sed -n 's/^ID=//p' "$OS_RELEASE" 2>/dev/null | tr -d '"')
os_version=$(sed -n 's/^VERSION_ID=//p' "$OS_RELEASE" 2>/dev/null | tr -d '"')
os_version=${os_version%%.*}
memory=$(awk '/^MemTotal/ {print int($2 / 1024)}' /proc/meminfo)
free=$(df --output=avail -m "$([ -d "$REPO_DIR" ] && echo "$REPO_DIR" || echo /opt)" | tail -n 1 | tr -d ' ')
say "Computer: ${model:-$(uname -m)}, $architecture, $memory MB Speicher, $free MB frei" \
    "Computer: ${model:-$(uname -m)}, $architecture, $memory MB of memory, $free MB free"
say "Benutzer: $INSTALL_USER" "User: $INSTALL_USER"

case "$architecture" in
    arm64|amd64) ;;
    *) fail "Es braucht ein 64-Bit-System. Bitte Raspberry Pi OS Lite (64-bit) auf die Karte schreiben." \
            "A 64-bit system is needed. Please write Raspberry Pi OS Lite (64-bit) to the card." ;;
esac
if [ "$os_id" != debian ] || [ "${os_version:-0}" -lt 13 ]; then
    fail "Es braucht Raspberry Pi OS oder Debian ab Version 13 (Trixie), hier läuft ${os_id:-?} $os_version." \
        "Raspberry Pi OS or Debian 13 (Trixie) or later is needed, this is ${os_id:-?} $os_version."
fi
case "$model" in
    *"Raspberry Pi 4"*|*"Raspberry Pi 5"*|*"Compute Module 4"*|*"Compute Module 5"*|"") ;;
    *) say "Achtung: $model ist für das Display knapp. Empfohlen ist ein Raspberry Pi 4 oder 5." \
            "Note: $model is slow for the display. A Raspberry Pi 4 or 5 is recommended." ;;
esac
if [[ " ${APPLIANCE_OPTIONS[*]} " == *" fan=pwm "* ]]; then
    case "$model" in
        *"Raspberry Pi 4"*|*"Compute Module 4"*|"") ;;
        *) say "Achtung: fan=pwm ist für den Raspberry Pi 4 gemacht, hier läuft $model. Der Lüfter läuft dann womöglich immer voll." \
                "Note: fan=pwm is made for the Raspberry Pi 4, this is $model. The fan may then run at full speed all the time." ;;
    esac
fi
[ "$memory" -ge 1700 ] || say "Achtung: Für das Display sind 2 GB Speicher oder mehr empfohlen." \
    "Note: 2 GB of memory or more are recommended for the display."
needed=3000
[ "$PRESENT" = true ] || needed=6000
[ "$free" -ge "$needed" ] || fail "Es sind $needed MB freier Platz nötig, frei sind $free MB." \
    "$needed MB of free space are needed, $free MB are free."
if [ "$BOARD" = citrine ]; then
    [ -n "$PORT_NAMED" ] ||
        PORT=$(sed -n 's/^[[:space:]]*dgt-port[[:space:]]*=[[:space:]]*//p' "$REPO_DIR/picochess.ini" 2>/dev/null | tail -n 1)
    ports=$(ls /dev/serial/by-id/* /dev/ttyUSB* 2>/dev/null | paste -sd ' ')
    [ -n "$PORT" ] || fail "Der Novag Citrine braucht die Angabe port=..., an der sein Kabel steckt. Gefunden: ${ports:-nichts}" \
        "The Novag Citrine needs port=..., where its cable is plugged in. Found: ${ports:-nothing}"
fi
export APT_CONFIG=/run/picochess-appliance-apt.conf  # for every apt that is started from here
printf '%s\n' 'DPkg::Lock::Timeout "600";' 'Acquire::Retries "3";' > "$APT_CONFIG"
command -v curl >/dev/null || { apt-get -q update; retry apt-get -y -q install curl; } ||
    fail "curl ließ sich nicht installieren." "curl could not be installed."
retry curl -fsSL --max-time 30 -o /dev/null "$RAW_URL/LICENSE" ||
    fail "GitHub ist nicht erreichbar. Besteht eine Internetverbindung, und stimmt die Uhrzeit ($(date '+%F %H:%M'))?" \
        "GitHub cannot be reached. Is there a connection to the internet, and is the time right ($(date '+%F %H:%M'))?"
say "Alles passt." "Everything fits."
[ "$ACTION" = check ] && exit 0

# -- PicoChess -----------------------------------------------------------------------------------

ENGINES_DIR="$REPO_DIR/engines"
INCOMING="$ENGINES_DIR/.update-backups/incoming"  # Git ignores this folder
# in the order in which install-engines.sh fetches them
ENGINE_PARTS=("$(uname -m)" lc0_weights script_engines pgn_engine/pgn_audio)

have_engines() {
    find "$ENGINES_DIR/$(uname -m)" -mindepth 1 -type f -print -quit 2>/dev/null | grep -q .
}

# Has a download that broke off left an empty folder?
broken_engines() {
    local part
    for part in "${ENGINE_PARTS[@]}"; do
        [ -d "$ENGINES_DIR/$part" ] && [ -z "$(ls -A "$ENGINES_DIR/$part")" ] && return 0
    done
    return 1
}

# install-picochess.sh reports success whatever happens, so look at what it leaves behind.
missing_parts() {
    [ -d "$REPO_DIR/.git" ] || say "das Programm in $REPO_DIR" "the program in $REPO_DIR"
    [ -f "$REPO_DIR/appliance/system.py" ] || say "der Ordner appliance" "the folder appliance"
    [ -f "$REPO_DIR/picochess.ini" ] || say "die Einstellungen (picochess.ini)" "the settings (picochess.ini)"
    [ -d "$REPO_DIR/books" ] || say "die Eröffnungsbücher" "the opening books"
    as_user venv/bin/python -c 'import picochess' >/dev/null 2>&1 || say "die Python-Pakete" "the Python packages"
    systemctl is-enabled --quiet picochess.service 2>/dev/null || say "der Dienst picochess" "the service picochess"
    [ "$CLOCK" != dgtpi ] || systemctl is-enabled --quiet dgtpi.service 2>/dev/null ||
        say "der Dienst dgtpi" "the service dgtpi"
}
in_one_line() { paste -sd, - | sed 's/,/, /g'; }

missing=$(missing_parts)
if [ -n "$missing" ]; then
    step "PicoChess installieren (dauert 10 bis 30 Minuten)" "Installing PicoChess (takes 10 to 30 minutes)"
    if ! command -v make >/dev/null || ! command -v gcc >/dev/null; then  # some Python packages have to be built
        apt-get -q update
        retry apt-get -y -q install build-essential ||
            fail "build-essential ließ sich nicht installieren." "build-essential could not be installed."
    fi
    for attempt in 1 2; do
        installer=$(mktemp /tmp/install-picochess.XXXXXX.sh)
        retry curl -fsSL -o "$installer" "$RAW_URL/install-picochess.sh" ||
            fail "install-picochess.sh ließ sich nicht herunterladen." "install-picochess.sh could not be downloaded."
        arguments=(noengines)
        { [ "$PRESENT" = true ] || [ "$attempt" = 2 ]; } && arguments=(pico noengines)
        case "$CLOCK" in dgt3000|dgtpi) arguments+=("$CLOCK") ;; esac
        (cd / && sh "$installer" "${arguments[@]}")
        rm -f "$installer"
        missing=$(missing_parts)
        [ -z "$missing" ] && break
        say "Es fehlt noch: $(in_one_line <<< "$missing")" "Still missing: $(in_one_line <<< "$missing")"
    done
    [ -z "$missing" ] || fail "PicoChess ist nicht vollständig, es fehlt: $(in_one_line <<< "$missing")" \
        "PicoChess is not complete, missing: $(in_one_line <<< "$missing")"
fi

# install-engines.sh takes every folder that exists for complete, also an empty one that a broken
# download has left. So it works in a folder of its own, and only complete parts go to their place.
move_engine_parts() { # move_engine_parts complete|broken: after a break the last part is not complete
    local part last="" parts=()
    for part in "${ENGINE_PARTS[@]}"; do
        [ -d "$INCOMING/engines/$part" ] && [ ! -e "$INCOMING/engines/$part/.present" ] && parts+=("$part")
    done
    [ "$1" = complete ] || [ "${#parts[@]}" -eq 0 ] || last="${parts[-1]}"
    for part in "${parts[@]}"; do
        [ "$part" = "$last" ] && continue
        as_user mkdir -p "$(dirname "$ENGINES_DIR/$part")"
        as_user rmdir "$ENGINES_DIR/$part" 2>/dev/null
        as_user mv -T "$INCOMING/engines/$part" "$ENGINES_DIR/$part" || return 1
    done
    as_user rm -rf "$INCOMING/engines"
}

fetch_engines() {
    local part
    for part in "${ENGINE_PARTS[@]}"; do
        as_user mkdir -p "$INCOMING/engines"
        if [ -n "$(ls -A "$ENGINES_DIR/$part" 2>/dev/null)" ]; then
            as_user mkdir -p "$INCOMING/engines/$part" && as_user touch "$INCOMING/engines/$part/.present"
        fi
    done
    if as_user env REPO_DIR="$INCOMING" sh "$REPO_DIR/install-engines.sh" "$ENGINES"; then
        move_engine_parts complete
    else
        move_engine_parts broken
        return 1
    fi
}

if [ -f "$INCOMING/unfinished" ]; then  # an earlier run has not got all of them
    [ -d "$INCOMING/engines" ] && move_engine_parts broken
elif have_engines && ! broken_engines; then
    [ -z "$ENGINES" ] || say "Schachprogramme sind da und bleiben, wie sie sind (engines=$ENGINES übergangen)." \
        "There are chess engines already, they stay as they are (engines=$ENGINES ignored)."
    ENGINES=none
fi
if [ "${ENGINES:=small}" != none ]; then
    step "Schachprogramme laden (engines=$ENGINES)" "Getting the chess engines (engines=$ENGINES)"
    as_user mkdir -p "$INCOMING"
    as_user touch "$INCOMING/unfinished"
    { retry fetch_engines && have_engines; } ||
        fail "Die Schachprogramme ließen sich nicht vollständig laden." "The chess engines could not be fetched completely."
fi
as_user rm -rf "$INCOMING"

as_user mkdir -p "$REPO_DIR/logs"  # PicoChess does not start without it
ini=()
[ -n "$BOARD" ] && ini+=("board-type=$BOARD")
[ -n "$PORT_NAMED" ] && ini+=("dgt-port=$PORT")
# another board after a Citrine: with its port in the settings no other one is looked for
[ -z "$PORT_NAMED" ] && [ -n "$BOARD" ] && [ "$BOARD" != citrine ] &&
    grep -Eqs '^[[:space:]]*board-type[[:space:]]*=[[:space:]]*citrine' "$REPO_DIR/picochess.ini" && ini+=("dgt-port=")
[ -n "$LANGUAGE" ] && ini+=("language=$LANGUAGE")
case "$CLOCK" in dgtpi) ini+=("dgtpi=True") ;; dgt3000|none) ini+=("dgtpi=False") ;; esac
if [ -n "$VOICE" ]; then
    if [ -d "$REPO_DIR/talker/voices/${VOICE/://}" ]; then
        ini+=("computer-voice=$VOICE")
    else
        say "Die Stimme $VOICE gibt es nicht, die bisherige bleibt." "There is no voice $VOICE, the present one stays."
    fi
fi
if [ "${#ini[@]}" -gt 0 ]; then
    step "PicoChess einstellen" "Setting PicoChess up"
    as_user cp -p picochess.ini picochess.ini.backup
    (cd / && appliance_system ini "$REPO_DIR" "$INSTALL_USER" "${ini[@]}") || fail "picochess.ini ließ sich nicht ändern." "picochess.ini could not be changed."
    printf '%s\n' "${ini[@]}"
fi

# -- appliance -----------------------------------------------------------------------------------

step "Systempakete installieren" "Installing system packages"
wanted=$(cd / && appliance_system packages "$REPO_DIR" "${APPLIANCE_OPTIONS[@]}") || fail "Die Paketliste ist nicht lesbar." "The list of packages cannot be read."
new_packages=()
for package in $wanted; do
    [ "$(dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null)" = installed ] || new_packages+=("$package")
done
if [ "${#new_packages[@]}" -gt 0 ]; then
    dpkg --configure -a || true  # finish what an interrupted run has left
    retry apt-get -q update || fail "Die Paketlisten ließen sich nicht laden." "The package lists could not be loaded."
    retry apt-get -y -q install --no-install-recommends "${new_packages[@]}" ||
        fail "Diese Pakete ließen sich nicht installieren: ${new_packages[*]}" "These packages could not be installed: ${new_packages[*]}"
else
    say "Alle Pakete sind da." "All packages are there."
fi

step "Kiosk, Updates und Rechte einrichten" "Setting up kiosk, updates and permissions"
url=$(as_user git remote get-url origin 2>/dev/null)
case "$url" in *@*) url="$REPO_URL" ;; https://*) ;; *) url="$REPO_URL" ;; esac  # no password into the settings
(cd / && appliance_system install --source "$REPO_DIR" --user "$INSTALL_USER" --url "$url" \
    --new-packages "${new_packages[*]}" -- "${APPLIANCE_OPTIONS[@]}") ||
    fail "Das Einrichten hat nicht geklappt." "Setting up did not work."

step "Ergebnis prüfen" "Checking the result"
problems=()
result() { # result "name" command...: report how a check ends
    local name="$1"
    shift
    if "$@" >/dev/null 2>&1; then printf '  ok      %s\n' "$name"; else printf '  FEHLER  %s\n' "$name"; problems+=("$name"); fi
}
if [ "$GERMAN" = true ]; then
    names=("Programm und Python-Pakete" "Schachprogramme" "Dienst picochess" "Kiosk" "Updates" "Ausschalten ohne Passwort" "WLAN einstellen")
else
    names=("program and Python packages" "chess engines" "service picochess" "kiosk" "updates" "switching off without a password" "setting up the Wi-Fi")
fi
result "${names[0]}" test -z "$(missing_parts)"
if [ "$ENGINES" != none ] || have_engines; then result "${names[1]}" have_engines; fi
result "${names[2]}" systemctl is-enabled picochess.service
grep -q '^display = off' /etc/picochess-appliance.conf || result "${names[3]}" systemctl is-enabled picochess-kiosk.service
result "${names[4]}" systemctl is-enabled picochess-appliance-autocheck.timer
result "${names[5]}" as_user sudo -n -l /usr/sbin/shutdown -h now
if [ -x /usr/bin/nmcli ]; then
    result "${names[6]}" as_user sudo -n -l /usr/bin/python3 -I /usr/local/lib/picochess-appliance/appliance/wifi.py
else
    say "Achtung: Der NetworkManager fehlt. Das WLAN lässt sich deshalb nicht am Display einstellen." \
        "Note: NetworkManager is missing, so the Wi-Fi cannot be set up on the display."
fi
[ "${#problems[@]}" -eq 0 ] || fail "Das stimmt noch nicht: $(printf '%s\n' "${problems[@]}" | in_one_line)" \
    "Not right yet: $(printf '%s\n' "${problems[@]}" | in_one_line)"

if grep -Eq '^[[:space:]]*board-type[[:space:]]*=[[:space:]]*noeboard' "$REPO_DIR/picochess.ini"; then
    say "Es ist noch kein Schachbrett eingestellt. Später zum Beispiel: sudo ./install-appliance.sh board=dgt" \
        "No electronic board is set yet. Later for example: sudo ./install-appliance.sh board=dgt"
fi
systemctl is-enabled --quiet ssh 2>/dev/null || systemctl is-enabled --quiet ssh.socket 2>/dev/null ||
    say "Achtung: SSH ist aus. Vom Display aus kommt man nicht mehr in das System (einschalten: sudo raspi-config)." \
        "Note: SSH is off. The display offers no way into the system any more (switch it on: sudo raspi-config)."
if [ -f /etc/sudoers.d/picochess-nmcli ]; then
    say "Hinweis: Die Freigabe aus enable-wifi-setup.sh wird hier nicht mehr gebraucht und erlaubt mehr als nötig. Entfernen: sudo rm /etc/sudoers.d/picochess-nmcli" \
        "Note: The permission from enable-wifi-setup.sh is not needed here any more and allows more than necessary. Remove it: sudo rm /etc/sudoers.d/picochess-nmcli"
fi
# The narrow rights of the kiosk are a limit only when this user may not do everything anyway, as the
# first user of a Raspberry Pi OS before version 6.2 may. -k: do not count the password just typed.
if as_user sudo -k -n true 2>/dev/null; then
    say "Achtung: $INSTALL_USER darf mit sudo alles ohne Passwort. Die engen Rechte des Kiosks sind dann keine Grenze (docs/appliance.md, Abschnitt Rechte)." \
        "Note: $INSTALL_USER may do everything with sudo without a password. The narrow rights of the kiosk are no limit then (docs/appliance.md, section on rights)."
fi
# The code with which another device makes the first administrator, docs/accounts.md. It goes to the terminal
# only: the log is no place for it. The display shows it as well.
(cd / && as_user "$REPO_DIR/venv/bin/python3" -m accounts code --first > /dev/tty) 2>/dev/null ||
    say "Für die Anmeldung auf anderen Geräten zeigt dieser Befehl einen Code: cd $REPO_DIR && venv/bin/python3 -m accounts code" \
        "To sign in on other devices this command shows a code: cd $REPO_DIR && venv/bin/python3 -m accounts code"
say "FERTIG. Nach einem Neustart erscheint PicoChess auf dem Display: sudo reboot" \
    "DONE. After a restart PicoChess appears on the display: sudo reboot"
