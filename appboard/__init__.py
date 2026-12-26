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

"""Let chess apps on a phone use the board of PicoChess over Bluetooth.

PicoChess shows itself to the app as one of three common Bluetooth boards: a DGT
Pegasus, a Millennium ChessLink or a Chessnut Air. The pieces are those of the
board that is connected to PicoChess. Such boards show the opponent's move with
lamps; a DGT board has none, so the clock and the voice announce it instead.

``emulation``   what the three boards have in common, without any Bluetooth
``pegasus``, ``millennium``, ``chessnut``   the protocols of the three boards
``moves``       reads the lamps an app has switched on as a move
``adapter``, ``radio``, ``helper``   Bluetooth, in a process of its own
``link``, ``host``, ``texts``   the PicoChess side
``tryout``      a virtual board on the command line, to test an app without a board

This module must stay free of imports: the helper process runs with its own
packages and does not have those of PicoChess.
"""
