# Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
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

"""Shows a setup code, for whoever installs PicoChess or has forgotten the password.

Usage: ``python -m accounts code`` as the user of PicoChess. With ``--first`` a code is
shown only while nobody is an administrator, as at the end of an installation.

It reads and writes the setup code only and never touches the players or passwords,
because PicoChess may be running.
"""

from __future__ import annotations

import os
import sys
import time

from accounts.store import CODE_SECONDS, Store, read_code, write_code
from trainer.spieler import standard_ordner


def main(arguments: list) -> int:
    if not arguments or arguments[0] != "code" or set(arguments[1:]) - {"--first"}:
        print("python -m accounts code [--first]")
        return 2
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        print("Bitte ohne sudo, als Benutzer von PicoChess. / Please without sudo, as the user of PicoChess.")
        return 2
    folder = standard_ordner()
    store = Store(folder)
    store.load()
    has_admin = bool(store.admins()) or store.newer
    if has_admin and "--first" in arguments:
        return 0
    try:
        code = (not has_admin and read_code(folder)[0]) or write_code(folder, time.time())
    except OSError as exc:
        print(f"Der Code ließ sich nicht speichern. / The code could not be saved. ({exc.strerror})")
        return 1
    print(f"Einrichtungscode / Setup code:  {code}")
    print("Im Browser eines anderen Geräts öffnen / Open in the browser of another device:")
    print("  http://<Adresse des Schachcomputers / address of the chess computer>:<Port>/login")
    if has_admin:
        print(f"Er gilt {CODE_SECONDS // 60} Minuten und einmal. / It counts for {CODE_SECONDS // 60} minutes and once.")
    else:
        print("Er gilt einmal, für den ersten Verwalter. / It counts once, for the first administrator.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
