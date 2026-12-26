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

"""What the rest of PicoChess asks the trainer: whether it has the board, and what is for it.

The main loop, the display, Lichess, the app board and the board view import
this module, and it imports nothing. So none of them has to load the trainer,
and ``trainer.host`` can ask all of them without going round in a circle. As
long as no trainer was installed (``set_host``), every answer is "no".
"""

from __future__ import annotations

from typing import Any, Dict, Optional

_host: Any = None


def set_host(host: Any) -> None:
    """Name the trainer of this program (``trainer.host.install``)."""
    global _host
    _host = host


def trainer_on(main: Any) -> bool:
    """Whether the trainer has the board of this main loop, so that the game rests and no engine works."""
    return _host is not None and _host.main is main and _host.on


def trainer_picture(main: Any) -> Optional[Dict[str, Any]]:
    """The picture for the board view while the trainer has the board, None if there is nothing to show."""
    if _host is None or _host.main is not main or not _host.on:
        return None
    return _host.ansicht()


async def trainer_take_event(main: Any, event: Any) -> bool:
    """The gate of the main loop. True: the event is not for PicoChess."""
    return _host is not None and _host.main is main and await _host.takes_event(event)


def trainer_take_message(message: Any, display: Any) -> bool:
    """The gate of the display. True: this position is not for PicoChess."""
    return _host is not None and _host.takes_message(message, display)
