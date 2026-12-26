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

"""The board view: show on the display where pieces have to go (fork feature).

``compare`` finds the fewest hand moves from the pieces on the board to the
position they should have, ``picture`` turns that, and the lamps of an app, into
what ``web/picoweb/static/js/boardview.js`` draws. Both know only positions that
they are given; no engine is asked and no move is ever suggested.

Only the standard library and ``chess`` are used, so that the main program, the
app board and the trainer can all call it. ``follow`` says what counts as wrong
during a game. ``host`` connects all this to PicoChess and is not imported here.
"""

from boardview.compare import Change, hand_moves, plan
from boardview.picture import picture

__all__ = ["Change", "hand_moves", "picture", "plan"]
