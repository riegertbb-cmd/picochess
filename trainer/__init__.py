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

"""The chess trainer: lessons with tasks that are solved on the board or the display.

``regeln`` judges moves, ``lektion`` reads and checks the lesson files of the
folder ``lektionen/``, ``umwandeln`` makes such files from a list of positions.
``spieler`` keeps the players and ``lernstand`` what each one has learned.
``brett`` reads a move from what the pieces show, ``ablauf`` leads through one
task and ``sitzung`` through a lesson. All of these know nothing of PicoChess.
``host`` and ``web`` connect them to it, and ``gate`` is what PicoChess asks.
The names are German because the lesson files are.
"""
