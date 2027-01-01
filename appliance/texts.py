# Copyright (C) 2026 Andreas Rieger und Claude (KI von Anthropic)
# This file is part of the PicoChess fork riegertbb-cmd/picochess.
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

"""What the clock says when a command of its menu is not for a chess computer with the kiosk.

Each text has the forms for the web clock and for 11, 8 and 6 characters, in English and German. The other
languages are in ``dgt/fork_texts.py``. Standard library only.
"""

from typing import Dict, Tuple

Forms = Tuple[str, str, str, str]

CLOCK_TEXTS: Dict[str, Tuple[Forms, Forms]] = {
    # the engine update of the original program, which would fetch ROMs
    "not_here": (
        ("Not on this device", "not here", "not here", "nohere"),
        ("Auf diesem Gerät nicht", "hier nicht", "hier n.", "nicht"),
    ),
    # an update was asked for while a game is going on
    "update_in_game": (
        ("Finish the game first", "in game", "in game", "game"),
        ("Erst die Partie beenden", "in Partie", "Partie", "partie"),
    ),
    "update_error": (
        ("Update not possible", "error", "error", "error"),
        ("Update nicht möglich", "Fehler", "Fehler", "fehler"),
    ),
}
