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

"""The clock with hands on the main page: whether it is shown, and its gong and tick.

The menu Display and picochess.ini hold two choices (``web-clock`` and ``web-clock-sounds``). The pages get them as
"clock_hands" in the system info; ivory.js draws the hands from the times that the page shows anyway, so no time is
counted here. The sounds are those of the chess clock (``clockview/sounds``), played on the computer itself, with the
volume and the gong that are chosen there.
"""

import asyncio
import logging
import time
from typing import Any, Callable, Optional

from appliance.common import web_look
from clockview.sounds import Player, Ticker
from dgt.api import Dgt
from utilities import DispatchDgt

logger = logging.getLogger(__name__)

FACES = ("digits", "hands", "hands-only")
SOUNDS = ("gong", "tick", "both", "off")
#: The voice waits so long for the stroke of the gong, in seconds.
GONG_FIRST = 1.5
#: More than so many seconds on a clock whose flag has fallen: it was set anew.
SET_ANEW = 5


class ClockHands:
    """Shared by the web server, which changes it, and the main loop."""

    def __init__(self, shared: dict, face: str = FACES[0], sounds: str = SOUNDS[0]):
        self.shared = shared
        self.face = self._known(face, FACES)
        self.sounds = self._known(sounds, SOUNDS)
        self.tell: Optional[Callable[[dict], None]] = None  # brings news to the pages
        self.player = Player()
        self.ticker = Ticker()
        self.fallen: list[str] = []  # the sides whose time is up, for the pages
        self.fell: tuple[float, int] = (0.0, -1)  # when the last flag fell, and in which game
        self._ticks = 0
        self._ticked: tuple[float, Any] = (0.0, None)  # when, and whom the player had then
        self.publish()

    @staticmethod
    def _known(value: str, values: tuple[str, ...]) -> str:
        value = str(value).strip().lower()
        if value in values:
            return value
        logger.warning("%r is none of %s, using %s", value, ", ".join(values), values[0])
        return values[0]

    def set(self, name: str, value: str) -> Optional[tuple[str, str]]:
        """Change one choice; the answer is what belongs into picochess.ini, None for something unknown."""
        value = str(value).strip().lower()
        if name == "face" and value in FACES:
            self.face = value
            line = ("web-clock", value)
        elif name == "sounds" and value in SOUNDS:
            self.sounds = value
            line = ("web-clock-sounds", value)
        else:
            return None
        self.publish()
        return line

    def publish(self) -> None:
        ticks = self.sounds in ("tick", "both")
        news = {
            "face": self.face,
            "sounds": self.sounds,
            # The star of the page waits so many milliseconds for the sound of its tick.
            "tick_delay": getattr(self._preferences(), "tick_delay", 100) if ticks else 0,
            # Whose flag is down. The clock of the pages is up to a second ahead, its 0:00 is not the end yet.
            "fallen": list(self.fallen),
        }
        if self.shared["system_info"].get("clock_hands") == news:
            return
        self.shared["system_info"]["clock_hands"] = news
        if self.tell:
            self.tell({"clock_hands": news})

    def _preferences(self) -> Any:
        """The choices of the chess clock for two, or None when it could not be started."""
        return getattr(self.shared.get("chess_clock"), "preferences", None)

    def shown(self) -> bool:
        """Do the pages show hands? Only a fixed time for the whole game suits them, as ivory.js decides as well."""
        return (
            self.face != "digits"
            and web_look(self.shared.get("web-look")) == "ivory"
            and self.shared["system_info"].get("time_control", {}).get("mode") == "blitz"
        )

    def ring(self) -> bool:
        """A time is up: strike the gong, if it is wanted."""
        if self.sounds not in ("gong", "both") or not self.shown():
            return False
        chosen = getattr(self._preferences(), "gong", "off")
        self.player.play("gong3" if chosen == "off" else chosen, getattr(self._preferences(), "volume", 2))
        return True

    def flag_falls(self, white: bool) -> None:
        side = "white" if white else "black"
        if side not in self.fallen:
            self.fallen.append(side)
        self.publish()

    def set_anew(self, white: int, black: int) -> None:
        """The times were set, by a new game or by hand: a flag goes up again if its side has time once more."""
        down = [side for side in self.fallen if {"white": white, "black": black}[side] <= SET_ANEW]
        if down != self.fallen:
            self.fallen = down
            self.publish()

    def tick(self, white: bool, left: int) -> None:
        """A second of a running clock is over: tick, out of the speaker on the side where the page shows it."""
        side = "white" if white else "black"
        if side in self.fallen and left > SET_ANEW:
            self.fallen.remove(side)
            self.publish()
        if self.sounds not in ("tick", "both") or not self.shown():
            return
        self.publish()  # the page of the chess clock may have changed the delay
        player, now = self.shared["system_info"].get("play_mode"), time.monotonic()
        before, self._ticked = self._ticked, (now, player)
        if now - before[0] < 1.5 and player != before[1]:
            return  # a new game with the other side has begun, and this is still the clock of the last one
        self._ticks += 1
        own = white == (player != "user_black")
        seat = "right" if own else "left"
        self.ticker.play(f"tick-{seat}-{self._ticks % 4 + 1}", getattr(self._preferences(), "volume", 2))

    async def close(self) -> None:
        await self.player.close()
        await self.ticker.close()


def _hands_of(main: Any) -> Optional[ClockHands]:
    return (getattr(main, "shared", None) or {}).get("clock_hands")


def flag_falls(main: Any, white: bool, gong: bool = True) -> None:
    """The time of a side is really up: its flag falls on the pages, and the gong strikes in the same moment.

    This comes before the clocks are stopped, which takes most of a second.
    """
    hands = _hands_of(main)
    if hands is None:
        return
    hands.flag_falls(white)
    if gong and hands.ring():
        hands.fell = (time.monotonic(), main.state.game_generation)


async def gong_first(main: Any) -> bool:
    """Let the gong of flag_falls() sound before the voice says that a time is up.

    The clock of the pages counts whole seconds and may have been stopped before its last one, so it gets the times as
    they are. The answer is False when another game has begun meanwhile.
    """
    hands = _hands_of(main)
    if hands is None or not hands.shown():
        return True
    left, right = main.state.time_control.get_internal_time(flip_board=main.state.dgtmenu.get_flip_board())
    await DispatchDgt.fire(Dgt.CLOCK_SET(time_left=left, time_right=right, devs={"web"}))
    moment, generation = hands.fell
    rest = moment + GONG_FIRST - time.monotonic()
    if rest <= 0:
        return True
    await asyncio.sleep(rest)
    return generation == main.state.game_generation
