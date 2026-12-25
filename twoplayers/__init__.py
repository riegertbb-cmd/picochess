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

"""Two players on the electronic board: what it shows works the chess clock and is written down.

``feed`` remembers what the board showed and when, ``follow`` finds the moves,
``record`` keeps the game, ``table`` brings board, clock and game together and
``host`` keeps PicoChess and its engines out of it. See ``docs/chessclock.md``.
"""
