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
# Makes the Python environment of the Bluetooth service for the app board, or a
# new one when requirements.txt has changed or the present one does not work.
# Without a reason it changes nothing and needs no network.
#
# Runs as the user of PicoChess. install-appboard.sh calls it, and on an
# appliance picochess-appliance-appboard.service.
#

set -e
cd -- "$(dirname -- "$0")"

if cmp -s requirements.txt venv/installed.txt && venv/bin/python -c 'import bumble.device' 2>/dev/null; then
    exit 0
fi

# The proxy that was set on the page /network, see appliance/proxy.py
# Only read, never run.
if [ -r ../proxy.env ]; then
    while IFS='=' read -r name value; do
        case $name in http_proxy | https_proxy | no_proxy) export "$name=$value" ;; esac
    done < ../proxy.env
fi

# Beside the present one: what is called venv is complete, also after a power cut.
rm -rf venv.new
python3 -m venv venv.new
venv.new/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
cp requirements.txt venv.new/installed.txt
sync
rm -rf venv.old
if [ -d venv ]; then
    mv venv venv.old
fi
mv venv.new venv
rm -rf venv.old
