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

"""What two chess apps have said to an emulated Chessnut Air, and how the pieces stood meanwhile.

``appboard.tryout`` has written this down on 2026-12-25, with a real phone. Each line has
the seconds, then the squares that are lit from now on ("-" for none), or what has changed
on the board: "e4=P" is a white pawn that stands on e4 now, "e2=." an empty square.

Both apps light every square on which their game and the board differ. The board followed
the reader of that day, which did not know that yet.
"""

from collections.abc import Iterator

import chess

# WhitePawn. All moves were made on the phone, in the end five more than on the board:
# 1. e4 e5 2. Bc4 Nf6 3. d3 Bc5 4. Nf3 O-O 5. Nxe5 Re8 6. Bxf7+ Kf8
WHITE_PAWN = """
  1.00 lamps e4 e2
  4.30 lamps -
 12.00 lamps e4 e2
 23.99 board e2=.
 24.14 board e4=P
 24.20 lamps -
 41.40 lamps e7 e5
 41.80 lamps e7 e5 c4 f1
 49.89 board e7=.
 50.04 board e5=p
 50.20 lamps e5 c4 f1
 50.40 lamps c4 f1
 55.79 board f1=.
 55.94 board c4=B
 56.10 lamps c4
 56.40 lamps -
 67.20 lamps g8 f6
 67.80 lamps g8 f6 d3 d2
 68.69 board g8=.
 68.84 board f6=n
 69.00 lamps f6 d3 d2
 69.30 lamps d3 d2
 72.29 board d2=.
 72.44 board d3=P
 72.50 lamps d3
 72.90 lamps -
 84.50 lamps f8 c5
 85.10 lamps f8 c5 f3 g1
 86.19 board f8=.
 86.34 board c5=b
 86.40 lamps c5 f3 g1
 86.60 lamps f3 g1
 90.50 lamps e8 f8 g8 h8 f3 g1
 91.10 lamps e8 f8 g8 h8 e5 g1
 91.69 board g1=.
 91.84 board f3=N
 91.90 lamps e8 f8 g8 h8 e5
 92.20 lamps e8 f8 g8 h8 e5 f3
104.60 lamps e8 g8 h8 e5 f3
105.30 lamps e8 g8 h8 f7 e5 c4 f3
120.00 lamps e8 f8 h8 f7 e5 c4 f3
"""

# WhitePawn again. Black was moved on the board at first and later on the phone, in the end six moves ahead:
# ... 16. Rab1 Rxa2 17. Rb8+ Kd7 18. Nc5+ Kd6 19. Bf4+
WHITE_PAWN_WITH_BLACK = """
  1.00 lamps -
  1.70 lamps d4 d2
  7.19 board d2=.
  7.34 board d4=P
  7.50 lamps d4
  7.80 lamps -
 17.59 board d7=.
 17.74 board d5=p
 19.20 lamps c3 b1
 39.39 board b1=.
 39.54 board c3=N
 39.60 lamps c3
 40.00 lamps -
 70.69 board b8=.
 70.84 board c6=n
 72.00 lamps e3 e2
 88.19 board e2=.
 88.34 board e3=P
 88.40 lamps e3
 88.70 lamps -
 94.39 board g8=.
 94.54 board f6=n
 95.80 lamps f3 g1
111.29 board g1=.
111.40 lamps f3
111.44 board f3=N
111.60 lamps -
123.99 board c8=.
124.14 board g4=b
125.50 lamps h3 h2
140.59 board h2=.
140.74 board h3=P
140.80 lamps h3
141.00 lamps -
144.14 board f3=.
144.29 board g4=.
144.44 board f3=b
145.90 lamps f3 d1
169.14 board f3=.
169.29 board d1=.
169.44 board f3=Q
169.60 lamps f3
170.00 lamps -
171.69 board e7=.
171.84 board e5=p
173.50 lamps b5 f1
186.09 board f1=.
186.24 board b5=B
186.30 lamps b5
186.50 lamps -
236.70 lamps e5 d4
238.60 lamps c6 b5 e5 d4
239.84 board d4=.
239.99 board e5=.
240.14 board d4=p
240.20 lamps c6 b5 d4
240.60 lamps c6 b5
246.14 board c6=.
246.29 board b5=.
246.44 board c6=B
246.50 lamps c6
246.80 lamps -
258.40 lamps b7 c6
259.24 board c6=.
259.39 board b7=.
259.54 board c6=p
259.70 lamps c6
259.80 lamps c6 d4 e3
259.90 lamps d4 e3
260.64 board d4=.
260.79 board e3=.
260.94 board d4=P
261.00 lamps d4
261.30 lamps -
271.70 lamps d8 e7
272.20 lamps d8 e7 e3 c1
272.69 board d8=.
272.84 board e7=q
273.00 lamps e3 c1
275.79 board c1=.
275.94 board e3=B
276.00 lamps e3
276.20 lamps -
300.60 lamps a8 b8
301.70 lamps a8 b8 e1 f1 g1 h1
301.79 board a8=.
301.94 board b8=r
302.10 lamps b8 e1 f1 g1 h1
302.40 lamps e1 f1 g1 h1
306.79 board e1=.
306.94 board g1=K
307.00 lamps f1 g1 h1
307.09 board h1=.
307.20 lamps f1 h1
307.24 board f1=R
307.30 lamps f1
307.60 lamps -
313.50 lamps b8 b2
314.34 board b2=.
314.49 board b8=.
314.64 board b2=r
314.70 lamps b2
314.80 lamps a4 c3 b2
315.10 lamps a4 c3
315.59 board c3=.
315.74 board a4=N
315.80 lamps -
331.70 lamps b2 c2
333.04 board c2=.
333.10 lamps b2 c2 a1 b1
333.19 board b2=.
333.34 board c2=r
333.40 lamps c2 a1 b1
333.80 lamps a1 b1
343.40 lamps a2 c2 a1 b1
344.29 board a1=.
344.40 lamps a2 c2 b1
344.44 board b1=R
344.60 lamps a2 c2
345.00 lamps b8 a2 c2 b1
348.40 lamps b8 e8 d7 a2 c2 b1
349.60 lamps b8 e8 d7 c5 a4 a2 c2 b1
359.10 lamps b8 e8 d6 c5 a4 a2 c2 b1
360.70 lamps b8 e8 d6 c5 a4 f4 e3 a2 c2 b1
"""

# The app of Chessnut. White was moved on the board. The app lights such a move for a second before it
# answers. Near the end two wrong moves were made instead of its last one, f7f6. It repeats its lamps
# five times a second, which is left out here.
CHESSNUT = """
  1.00 lamps -
  9.69 board e2=.
  9.84 board e4=P
  9.90 lamps e2
 10.20 lamps e4 e2
 11.10 lamps -
 11.30 lamps e7 e5
 15.79 board e7=.
 15.94 board e5=p
 16.10 lamps -
 26.09 board c2=.
 26.24 board c3=P
 26.30 lamps c2
 26.50 lamps c3 c2
 27.50 lamps -
 27.70 lamps g8 f6
 30.19 board g8=.
 30.30 lamps f6
 30.34 board f6=n
 30.50 lamps -
 63.39 board g1=.
 63.50 lamps g1
 63.54 board f3=N
 63.70 lamps f3 g1
 64.70 lamps -
 64.90 lamps f6 e4
 78.24 board e4=.
 78.39 board f6=.
 78.54 board e4=n
 78.70 lamps -
 81.29 board d1=.
 81.44 board e2=Q
 81.50 lamps d1
 81.70 lamps e2 d1
 82.70 lamps -
 82.90 lamps d7 d5
 93.39 board d7=.
 93.54 board d5=p
 93.70 lamps -
104.04 board e5=.
104.19 board f3=.
104.30 lamps e5 f3
104.34 board e5=N
105.50 lamps -
105.70 lamps f7 f6
126.34 board c3=.
126.49 board e4=.
126.50 lamps f7 f6 c3
126.64 board c3=n
126.70 lamps f7 f6 e4 c3
160.34 board c3=.
160.49 board b1=.
160.64 board c3=N
160.70 lamps f7 f6 e4 c3 b1
"""


def events(record: str) -> Iterator[tuple[float, str, str]]:
    """Return the seconds, "lamps" or "board", and the names of the squares or the placement."""
    pieces = chess.BaseBoard()
    for line in record.strip().splitlines():
        seconds, kind, rest = line.split(maxsplit=2)
        if kind == "lamps":
            yield float(seconds), kind, rest.replace("-", "")
            continue
        for change in rest.split():
            square, letter = change.split("=")
            piece = None if letter == "." else chess.Piece.from_symbol(letter)
            pieces.set_piece_at(chess.parse_square(square), piece)
        yield float(seconds), kind, pieces.board_fen()
