#!/bin/sh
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
#
# Bluetooth service for the app board of PicoChess
# Run this script as root (sudo)
#

set -e

usage() {
    cat <<USAGE
Usage: sudo $0 [remove]

Lets chess apps on a phone use the board of PicoChess: PicoChess then shows itself
over Bluetooth as a DGT Pegasus, a Millennium ChessLink or a Chessnut Air.

Without an argument the script installs what this needs, or renews it: a Python
environment in appboard/venv and the systemd units picochess-appboard.socket and
picochess-appboard.service. Bluetooth of this computer works as before while the
app board is switched off.

  remove   Take the units and the environment away again.
USAGE
}

REMOVE=false
case "${1:-}" in
    "") ;;
    remove) REMOVE=true ;;
    -h|--help|help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac

if [ "$(id -u)" -ne 0 ]; then
    echo "Error: run this script as root (sudo)." >&2
    exit 1
fi

REPO_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
VENV_DIR="$REPO_DIR/appboard/venv"
SYSTEM_ROOT="${APPBOARD_SYSTEM_ROOT:-}"  # only set by the tests
UNIT_DIR="$SYSTEM_ROOT/etc/systemd/system"
SOCKET_UNIT=picochess-appboard.socket
SERVICE_UNIT=picochess-appboard.service

stop_units() {
    systemctl stop "$SOCKET_UNIT" "$SERVICE_UNIT" >/dev/null 2>&1 || true
}

if [ "$REMOVE" = true ]; then
    stop_units
    systemctl disable "$SOCKET_UNIT" >/dev/null 2>&1 || true
    rm -f "${UNIT_DIR:?}/${SOCKET_UNIT:?}" "${UNIT_DIR:?}/${SERVICE_UNIT:?}"
    systemctl daemon-reload
    rm -rf "${REPO_DIR:?}/appboard/venv"
    echo "The Bluetooth service for the app board is removed."
    echo "The keys of paired phones stay in /var/lib/picochess-appboard."
    exit 0
fi

# The service and its socket belong to the user that PicoChess runs as.
INSTALL_USER=$(sed -n 's/^User=//p' "$UNIT_DIR/picochess.service" 2>/dev/null | tail -n 1)
if [ -z "$INSTALL_USER" ]; then
    INSTALL_USER="${SUDO_USER:-}"
fi
if [ -z "$INSTALL_USER" ] || [ "$INSTALL_USER" = "root" ]; then
    INSTALL_USER=$(logname 2>/dev/null || true)
fi
if [ -z "$INSTALL_USER" ] || [ "$INSTALL_USER" = "root" ]; then
    echo "Error: could not find out which user PicoChess runs as. Install PicoChess first." >&2
    exit 1
fi

cd "$REPO_DIR"
echo "Installing the Bluetooth service for the app board (user '$INSTALL_USER', $REPO_DIR)."

echo "Python environment ..."
if ! sudo -u "$INSTALL_USER" "$VENV_DIR/bin/python" -m pip --version >/dev/null 2>&1; then
    sudo -u "$INSTALL_USER" python3 -m venv --clear "$VENV_DIR"
fi
sudo -u "$INSTALL_USER" "$VENV_DIR/bin/python" -m pip install --quiet --disable-pip-version-check \
    --upgrade -r "$REPO_DIR/appboard/requirements.txt"

echo "Service ..."
for unit in "$SOCKET_UNIT" "$SERVICE_UNIT"; do
    sed -e "s|^User=.*|User=$INSTALL_USER|" \
        -e "s|^SocketUser=.*|SocketUser=$INSTALL_USER|" \
        -e "s|/opt/picochess|$REPO_DIR|g" \
        "$REPO_DIR/etc/$unit" > "$UNIT_DIR/$unit"
    chmod 644 "$UNIT_DIR/$unit"
done
stop_units
systemctl daemon-reload
systemctl reset-failed "$SOCKET_UNIT" "$SERVICE_UNIT" >/dev/null 2>&1 || true
systemctl enable "$SOCKET_UNIT" >/dev/null 2>&1
systemctl start "$SOCKET_UNIT"

if command -v rfkill >/dev/null 2>&1 && rfkill list bluetooth 2>/dev/null | grep -q "Soft blocked: yes"; then
    echo "Bluetooth is blocked on this computer. Unblocking it ..."
    rfkill unblock bluetooth
    sleep 2
fi
if [ ! -e "$SYSTEM_ROOT/sys/class/bluetooth/hci0" ]; then
    echo "Warning: there is no Bluetooth adapter on this computer, or it is switched off" >&2
    echo "(on a Raspberry Pi: dtoverlay=disable-bt in /boot/firmware/config.txt)." >&2
fi

if sudo -u "$INSTALL_USER" "$VENV_DIR/bin/python" -m appboard.tryout --check; then
    echo "The app board is ready. Switch it on at http://<this computer>/appboard or in the menu"
    echo "of the clock (Game, App board). PicoChess has to be restarted once if it was updated just now."
else
    echo "The service is installed, but a board could not be shown. See docs/appboard.md, and" >&2
    echo "journalctl -u $SERVICE_UNIT for what the service says." >&2
    exit 1
fi
