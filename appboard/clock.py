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

"""The clock while an app uses the board.

``AppBoardClockMixin`` is mixed into ``DgtDisplay``. The clock then shows no times,
which only the app knows, but the last move, and a short word on how things stand.
Its buttons open a small menu of their own: most of PicoChess' menu would act on a
game that rests, and the rest of it can wait.

Left button: the last move once more. Two middle ones and the lever: nothing. Right
button: the menu. In the menu, the inner buttons turn the pages, the right one
chooses, the left one leaves.
"""

from typing import Any

import chess

from appboard.boards import BOARDS
from dgt.api import Dgt, Event
from dgt.util import BeepLevel
from utilities import DispatchDgt, Observable

BACK, LEFT, MIDDLE, RIGHT, FORWARD = range(5)

# the entries of the menu: (action, value, text id)
MENU_ITEMS = (
    [("off", "", "appboard_off")]
    + [("announce", how, "appboard_" + how) for how in ("both", "clock", "voice", "none")]
    + [("on", key, "appboard_" + key) for key in BOARDS]
)
SHOWN_AGAIN = 3  # seconds that the last move is shown when the left button asks for it
NOTICES = ("appboard_refused", "appboard_not_now")  # these are shown for a moment and change nothing


class AppBoardClockMixin:
    """The app board for DgtDisplay. See the module text."""

    _appboard_text: Any = None  # what the clock shows; None while the app board is off
    _appboard_last_move: Any = None
    _appboard_entry: int | None = None  # the open entry of the menu

    # DgtDisplay provides these
    dgttranslate: Any
    dgtmenu: Any
    leds_are_on: bool

    def appboard_is_on(self) -> bool:
        """Return whether an app may be using the board."""
        return self._appboard_text is not None

    async def process_appboard(self, message: Any) -> None:
        """Show what ``Message.APPBOARD`` says."""
        text_id = getattr(message, "text_id", "")
        move = getattr(message, "move", None)
        to_light = move if move is not None and message.by_app else None
        if move is None and not text_id:
            await self._appboard_switched_off()
            return
        if text_id in NOTICES:
            if self.appboard_is_on():
                await DispatchDgt.fire(self.dgttranslate.text("K20_" + text_id))
                await self.appboard_show_again()
            return
        if not self.appboard_is_on():
            self.dgtmenu.exit_menu()  # it was switched on from there, or the page did it meanwhile
            self._appboard_last_move = None
        elif not message.clock:
            await self._appboard_light(to_light)
            return
        if move is not None:
            text = self._appboard_move(move, message.game, BeepLevel.CONFIG if message.by_app else BeepLevel.NO)
            if not getattr(message, "instead", False):  # after a wrong move the left button brings back the right one
                self._appboard_last_move = text
            self._appboard_entry = None  # a new move covers the menu, and no button may act on what nobody sees
        else:
            text = self.dgttranslate.text("N00_" + text_id, getattr(message, "argument", ""))
        self._appboard_text = text
        if self._appboard_entry is None:
            await DispatchDgt.fire(text)
        await self._appboard_light(to_light)

    async def _appboard_switched_off(self) -> None:
        self._appboard_text = self._appboard_last_move = self._appboard_entry = None
        await self._appboard_light(None)
        await DispatchDgt.fire(self.dgttranslate.text("K20_appboard_switched_off"))
        await self._exit_display()  # type: ignore[attr-defined]

    async def _appboard_light(self, move: chess.Move | None) -> None:
        """Boards with lamps of their own light the move of the app as well."""
        if move is not None:
            await DispatchDgt.fire(Dgt.LIGHT_SQUARES(uci_move=move.uci(), devs={"ser"}))
            self.leds_are_on = True
        elif self.leds_are_on:
            await self.force_leds_off()  # type: ignore[attr-defined]

    def _appboard_move(self, move: chess.Move, board: chess.Board, beep: BeepLevel) -> Any:
        return Dgt.DISPLAY_MOVE(
            move=move,
            fen=board.fen(),
            side=self._get_clock_side(board.turn),  # type: ignore[attr-defined]
            wait=False,
            maxtime=0,
            beep=self.dgttranslate.bl(beep),
            devs={"ser", "i2c", "web"},
            uci960=False,
            lang=self.dgttranslate.language,
            capital=self.dgttranslate.capital,
            long=self.dgttranslate.notation,
        )

    async def appboard_show_again(self, wait: bool = True) -> None:
        """Show what belongs on the clock, after a text that covered it."""
        text = self._appboard_text
        if self._appboard_entry is not None:
            text = self.dgttranslate.text("N00_" + MENU_ITEMS[self._appboard_entry][2])
        text.wait = wait
        text.beep = False
        await DispatchDgt.fire(text)

    async def process_appboard_button(self, button: int) -> bool:
        """Act on a button. Returns False for those that mean the same as always."""
        if button not in (BACK, LEFT, MIDDLE, RIGHT, FORWARD, 0x40, -0x40):
            return False
        entry = self._appboard_entry
        if entry is None:
            if button == FORWARD:
                self._appboard_entry = 0
                await self._appboard_show_entry()
            elif button == BACK and self._appboard_last_move is not None:
                text = self._appboard_last_move
                text.maxtime, text.wait, text.beep = SHOWN_AGAIN, False, self.dgttranslate.bl(BeepLevel.BUTTON)
                await DispatchDgt.fire(text)
                text.maxtime = 0
                await self.appboard_show_again()
        elif button in (LEFT, RIGHT):
            self._appboard_entry = (entry + (1 if button == RIGHT else -1)) % len(MENU_ITEMS)
            await self._appboard_show_entry()
        elif button == BACK:
            self._appboard_entry = None
            await self.appboard_show_again(wait=False)
        elif button == FORWARD:
            self._appboard_entry = None
            action, value, _text_id = MENU_ITEMS[entry]
            await DispatchDgt.fire(self.dgttranslate.text("B10_appboard_ok"))
            await self.appboard_show_again()
            await Observable.fire(Event.APPBOARD(action=action, value=value, from_clock=True))
        return True

    async def _appboard_show_entry(self) -> None:
        assert self._appboard_entry is not None
        await DispatchDgt.fire(self.dgttranslate.text("B00_" + MENU_ITEMS[self._appboard_entry][2]))
