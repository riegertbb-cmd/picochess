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

# WhitePawn in the evening. A few moves were made on the board, all others on the phone, in the end 54 to 56 more than
# on the board. It is not certain which ones the last of them were.
WHITE_PAWN_FAR_AHEAD = """
  1.06 lamps e4 e2
  1.36 lamps b7 b6 e4 e2
  2.25 board e2=.
  2.40 board e4=P
  2.46 lamps b7 b6 e4
  2.66 lamps b7 b6
  3.95 board b7=.
  4.10 board b6=p
  4.26 lamps -
 13.46 lamps d4 d2
 13.86 lamps c8 b7 d4 d2
 16.96 lamps c8 b7 d4 c3 d2 b1
 17.46 lamps c8 b7 e7 e6 d4 c3 d2 b1
 20.06 lamps c8 b7 e7 e6 d4 c3 f3 d2 b1 g1
 20.66 lamps c8 b7 d7 e7 e6 d5 d4 c3 f3 d2 b1 g1
 22.95 board d2=.
 23.10 board d4=P
 23.26 lamps c8 b7 d7 e7 e6 d5 d4 c3 f3 b1 g1
 23.56 lamps c8 b7 d7 e7 e6 d5 c3 f3 b1 g1
 23.65 board c8=.
 23.80 board b7=b
 23.96 lamps d7 e7 e6 d5 c3 f3 b1 g1
 24.25 board b1=.
 24.40 board c3=N
 24.56 lamps d7 e7 e6 d5 c3 f3 g1
 24.76 lamps d7 e7 e6 d5 f3 g1
 25.05 board e7=.
 25.20 board e6=p
 25.36 lamps d7 e6 d5 f3 g1
 25.56 lamps d7 d5 f3 g1
 25.85 board g1=.
 26.00 board f3=N
 26.16 lamps d7 d5 f3
 26.36 lamps d7 d5
 26.55 board d7=.
 26.70 board d5=p
 26.76 lamps d5
 27.16 lamps -
 35.26 lamps d3 f1
 35.66 lamps c7 c5 d3 f1
 40.26 lamps c7 c5 d3 e1 f1 g1 h1
 40.86 lamps c7 c4 d3 e1 f1 g1 h1
 44.36 lamps c7 c4 e2 e1 f1 g1 h1
 45.66 lamps f8 c7 b4 c4 e2 e1 f1 g1 h1
 49.26 lamps f8 c7 b4 c4 a3 a2 e2 e1 f1 g1 h1
 50.56 lamps f8 c7 c4 a3 c3 a2 e2 e1 f1 g1 h1
 51.76 lamps f8 c7 c4 a3 c3 a2 b2 e2 e1 f1 g1 h1
 52.96 lamps f8 c7 d5 c4 e4 a3 c3 a2 b2 e2 e1 f1 g1 h1
 56.36 lamps f8 c7 d5 e5 c4 e4 a3 c3 f3 a2 b2 e2 e1 f1 g1 h1
 57.66 lamps b8 f8 c7 d7 d5 e5 c4 e4 a3 c3 f3 a2 b2 e2 e1 f1 g1 h1
 61.16 lamps b8 f8 c7 d7 d5 c4 e4 a3 c3 f3 a2 b2 e2 e1 f1 g1 h1
 62.36 lamps b8 f8 g8 c7 d7 f6 d5 c4 e4 a3 c3 f3 a2 b2 e2 e1 f1 g1 h1
 68.66 lamps b8 f8 g8 c7 d7 f6 d5 g5 c4 e4 a3 c3 f3 a2 b2 e2 c1 e1 f1 g1 h1
 69.66 lamps b8 e8 f8 g8 h8 c7 d7 f6 d5 g5 c4 e4 a3 c3 f3 a2 b2 e2 c1 e1 f1 g1 h1
 75.76 lamps b8 e8 f8 g8 h8 c7 d7 f6 d5 c4 e4 a3 c3 f3 a2 b2 e2 c1 e1 f1 g1 h1
 77.16 lamps b8 d8 e8 f8 g8 h8 c7 d7 f6 d5 c4 e4 a3 c3 f3 a2 b2 e2 c1 e1 f1 g1 h1
 90.46 lamps b8 d8 e8 f8 g8 h8 c7 d7 f6 d5 c4 d4 e4 a3 c3 f3 a2 b2 e2 c1 e1 f1 g1 h1
 92.06 lamps b8 d8 e8 f8 g8 h8 b7 c7 d7 f6 d5 c4 d4 e4 a3 c3 f3 a2 b2 e2 c1 e1 f1 g1 h1
101.06 lamps b8 d8 e8 f8 g8 h8 b7 c7 d7 f6 d5 c4 d4 e4 a3 c3 f3 a2 b2 e2 c1 d1 e1 f1 g1 h1
102.56 lamps b8 d8 e8 f8 g8 h8 b7 c7 d7 d5 c4 d4 e4 a3 c3 f3 a2 b2 e2 c1 d1 e1 f1 g1 h1
103.66 lamps b8 d8 e8 f8 g8 h8 b7 c7 d7 d5 c4 e4 a3 c3 f3 a2 b2 e2 c1 d1 e1 f1 g1 h1
104.56 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 c7 d7 d5 c4 e4 a3 c3 f3 a2 b2 e2 c1 d1 e1 f1 g1 h1
109.96 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 c7 d7 d5 e4 a3 c3 e3 f3 a2 b2 e2 c1 d1 e1 f1 g1 h1
111.06 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 c7 f6 d5 e4 a3 c3 e3 f3 a2 b2 e2 c1 d1 e1 f1 g1 h1
116.15 board f1=.
116.30 board d3=B
116.66 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 c7 f6 d5 e4 a3 c3 d3 e3 f3 a2 b2 e2 c1 d1 e1 f1 g1 h1
116.75 board c7=.
116.90 board c5=p
117.06 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 c5 d5 e4 a3 c3 d3 e3 f3 a2 b2 e2 c1 d1 e1 f1 g1 h1
117.15 board e1=.
117.30 board g1=K
117.45 board h1=.
117.46 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 c5 d5 e4 a3 c3 d3 e3 f3 a2 b2 e2 c1 d1 f1 h1
117.60 board f1=R
117.66 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 c5 d5 e4 a3 c3 d3 e3 f3 a2 b2 e2 c1 d1 f1
117.85 board c5=.
117.86 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 c5 d5 e4 a3 c3 d3 e3 f3 a2 b2 e2 c1 d1
118.00 board c4=p
118.06 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 e4 a3 c3 d3 e3 f3 a2 b2 e2 c1 d1
118.15 board d3=.
118.26 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 c4 e4 a3 c3 d3 e3 f3 a2 b2 e2 c1 d1
118.30 board e2=B
118.46 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 c4 e4 a3 c3 e3 f3 a2 b2 e2 c1 d1
118.55 board f8=.
118.66 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 c4 e4 a3 c3 e3 f3 a2 b2 c1 d1
118.70 board b4=b
118.85 board a2=.
118.96 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 b4 c4 e4 a3 c3 e3 f3 a2 b2 c1 d1
119.00 board a3=P
119.16 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 b4 c4 e4 a3 c3 e3 f3 b2 c1 d1
119.20 board c3=.
119.26 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 b4 c4 e4 e3 f3 b2 c1 d1
119.35 board b4=.
119.50 board c3=b
119.56 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 c4 e4 e3 f3 b2 c1 d1
119.60 board c3=.
119.66 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 c4 e4 c3 e3 f3 b2 c1 d1
119.75 board b2=.
119.86 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 c4 e4 e3 f3 b2 c1 d1
119.90 board c3=P
120.06 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 c4 e4 e3 f3 c1 d1
120.10 board e4=.
120.16 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 c4 e4 c3 e3 f3 c1 d1
120.25 board d5=.
120.40 board e4=p
120.55 board f3=.
120.56 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 c4 c3 e3 f3 c1 d1
120.70 board e5=N
120.76 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 c4 c3 e3 c1 d1
120.85 board b8=.
120.96 lamps a8 b8 c8 d8 e8 f8 g8 h8 b7 f6 d5 e5 c4 c3 e3 c1 d1
121.00 board d7=n
121.06 lamps a8 c8 d8 e8 f8 g8 h8 b7 f6 d5 e5 c4 c3 e3 c1 d1
121.20 board c4=.
121.26 lamps a8 c8 d8 e8 f8 g8 h8 b7 d7 f6 d5 e5 c4 c3 e3 c1 d1
121.35 board e5=.
121.36 lamps a8 c8 d8 e8 f8 g8 h8 b7 d7 f6 d5 e5 c3 e3 c1 d1
121.50 board c4=N
121.56 lamps a8 c8 d8 e8 f8 g8 h8 b7 d7 f6 d5 c3 e3 c1 d1
121.65 board g8=.
121.76 lamps a8 c8 d8 e8 f8 g8 h8 b7 d7 f6 d5 c4 c3 e3 c1 d1
121.80 board f6=n
121.95 board c1=.
121.96 lamps a8 c8 d8 e8 f8 g8 h8 b7 d7 d5 c4 c3 e3 c1 d1
122.10 board g5=B
122.16 lamps a8 c8 d8 e8 f8 g8 h8 b7 d7 d5 c4 c3 e3 d1
122.25 board e8=.
122.36 lamps a8 c8 d8 e8 f8 g8 h8 b7 d7 d5 g5 c4 c3 e3 d1
122.40 board g8=k
122.46 lamps a8 c8 d8 f8 g8 h8 b7 d7 d5 g5 c4 c3 e3 d1
122.55 board h8=.
122.66 lamps a8 c8 d8 f8 h8 b7 d7 d5 g5 c4 c3 e3 d1
122.70 board f8=r
122.86 lamps a8 c8 d8 f8 b7 d7 d5 g5 c4 c3 e3 d1
122.90 board f6=.
122.96 lamps a8 c8 d8 b7 d7 f6 d5 g5 c4 c3 e3 d1
123.05 board g5=.
123.16 lamps a8 c8 d8 b7 d7 f6 d5 c4 c3 e3 d1
123.20 board f6=B
123.30 board f6=.
123.45 board d8=.
123.60 board f6=q
123.75 board d4=.
123.76 lamps a8 c8 b7 d7 f6 d5 c4 c3 e3 d1
123.90 board d5=P
124.06 lamps a8 c8 b7 d7 f6 d5 c4 d4 c3 e3 d1
124.10 board d5=.
124.25 board b7=.
124.36 lamps a8 c8 d7 f6 d5 c4 d4 c3 e3 d1
124.40 board d5=b
124.55 board d1=.
124.56 lamps a8 c8 d7 f6 c4 d4 c3 e3 d1
124.70 board d4=Q
124.76 lamps a8 c8 d7 f6 c4 d4 c3 e3
124.90 board d4=.
125.05 board f6=.
125.20 board d4=q
125.30 board d4=.
125.45 board c3=.
125.56 lamps a8 c8 d7 f6 c4 d4 e3
125.60 board d4=P
125.75 board a8=.
125.76 lamps a8 c8 d7 f6 c4 e3
125.90 board c8=r
125.96 lamps c8 d7 f6 c4 e3
126.05 board c4=.
126.16 lamps d7 f6 c4 e3
126.20 board e3=N
126.35 board d7=.
126.36 lamps d7 f6 e3
126.46 lamps d7 f6
126.50 board f6=n
126.66 lamps f6
126.96 lamps -
152.95 board a1=.
153.10 board d1=R
154.96 lamps a7 a5
169.26 lamps a7 a5 f4 f2
170.26 lamps a7 a5 e4 f3 f2
171.76 lamps a7 a5 e4 f3 e2 f2
173.36 lamps a7 a5 d5 e4 f3 e2 f2
174.56 lamps a7 a5 d5 e4 f3 e2 f2 f1
175.46 lamps c8 a7 a5 d5 e4 c3 f3 e2 f2 f1
189.76 lamps c8 a7 a5 d5 a4 e4 a3 c3 f3 e2 f2 f1
190.66 lamps c8 a7 f6 a5 d5 a4 e4 a3 c3 f3 e2 f2 f1
191.75 board a7=.
191.90 board a5=p
191.96 lamps c8 f6 a5 d5 a4 e4 a3 c3 f3 e2 f2 f1
192.16 lamps c8 f6 d5 a4 e4 a3 c3 f3 e2 f2 f1
204.15 board f2=.
204.30 board f4=P
204.36 lamps c8 f6 d5 a4 e4 a3 c3 f3 e2 f1
204.66 lamps c8 f6 d5 a4 e4 f4 a3 c3 f3 e2 f1
204.95 board e4=.
205.10 board f3=p
205.25 board f4=.
205.26 lamps c8 f6 d5 a4 e4 a3 c3 f3 e2 f1
205.40 board f3=.
205.55 board e2=.
205.70 board f3=B
205.86 lamps c8 f6 d5 a4 e4 a3 c3 f3 f1
206.00 board f3=.
206.15 board d5=.
206.26 lamps c8 f6 a4 e4 a3 c3 f3 f1
206.30 board f3=b
206.60 board f3=.
206.75 board f1=.
206.90 board f3=R
207.06 lamps c8 f6 a4 e4 a3 c3
207.15 board c8=.
207.26 lamps f6 a4 e4 a3 c3
207.30 board c3=r
207.46 lamps f6 a4 e4 a3
207.65 board a3=.
207.80 board a4=P
207.86 lamps f6 a4 e4
208.15 board f6=.
208.26 lamps f6 e4
208.30 board e4=n
208.36 lamps e4
208.66 lamps -
226.25 board d4=.
226.40 board d5=P
228.76 lamps e6 d5
235.26 lamps e6 d5 d1
236.56 lamps e6 f6 d5 e4 d1
244.56 lamps d6 e6 f6 d5 e4 d1
245.66 lamps d6 e6 d5 d1
247.96 lamps b6 e6 d5 d1
249.26 lamps b6 e6 d5 e4 d2 d1
250.80 board d5=.
250.95 board e6=.
251.06 lamps b6 e6 e4 d2 d1
251.10 board d5=p
251.26 lamps b6 e4 d2 d1
251.30 board d5=.
251.45 board d1=.
251.46 lamps b6 d5 e4 d2 d1
251.56 lamps b6 e4 d2 d1
251.60 board d5=R
251.76 lamps b6 e4 d2
252.15 board e4=.
252.16 lamps b6 d5 e4 d2
252.30 board f6=n
252.36 lamps b6 d5 d2
252.46 lamps b6 f6 d5 d2
257.96 lamps b6 f6 d5 f3 g3 d2
258.76 lamps b6 f6 d5 e4 f3 g3
261.16 lamps b6 f6 d5 e4
262.16 lamps b6 f6 d5 d2
266.96 lamps b6 f6 d5 f3 d2 f2
268.26 lamps b6 f6 d5 c3 e3 f3 d2 f2
269.26 lamps b6 f6 d5 c3 e3 f3 d2
270.16 lamps h7 b6 f6 h6 d5 c3 e3 f3 d2
272.76 lamps h7 b6 f6 h6 d5 c3 e3 f3 d2 f2 g1
273.66 lamps h7 b6 f6 h6 d5 a3 c3 e3 f3 d2 f2 g1
278.36 lamps h7 b6 f6 h6 d5 d4 a3 c3 e3 f3 f2 g1
279.26 lamps h7 b6 f6 h6 d5 d4 e3 f3 f2 g1
284.66 lamps h7 b6 f6 h6 d5 e3 f3 d2 f2 g1
285.56 lamps h7 b6 f6 h6 d5 a3 c3 e3 f3 d2 f2 g1
287.16 lamps h7 b6 f6 h6 d5 d4 a3 c3 e3 f3 f2 g1
287.96 lamps h7 b6 f6 h6 d5 d4 c3 e3 f3 a2 f2 g1
290.66 lamps h7 b6 f6 h6 d5 c4 c3 e3 f3 a2 f2 g1
291.16 lamps d8 f8 h7 b6 f6 h6 d5 c4 c3 e3 f3 a2 f2 g1
293.36 lamps d8 f8 h7 b6 f6 h6 d5 c4 c3 e3 f3 a2 g1
294.56 lamps e8 f8 h7 b6 f6 h6 d5 c4 c3 e3 f3 a2 g1
296.56 lamps e8 f8 h7 b6 f6 h6 d5 c4 f4 c3 e3 f3 a2 g1
297.56 lamps e8 f8 g7 h7 b6 f6 h6 d5 g5 c4 f4 c3 e3 f3 a2 g1
299.06 lamps e8 f8 g7 h7 b6 f6 h6 d5 f5 g5 c4 c3 e3 f3 a2 g1
299.96 lamps f8 g7 h7 b6 f6 h6 d5 f5 g5 c4 c3 e3 f3 a2 e2 g1
303.66 lamps f8 g7 h7 b6 f6 h6 d5 g5 c4 c3 e3 f3 a2 e2 g1
304.56 lamps f8 g7 h7 b6 f6 h6 d5 g5 c4 c3 e3 f3 c2 e2 g1
305.86 lamps f8 g7 h7 b6 f6 h6 d5 g5 c3 e3 f3 c2 e2 g1
306.56 lamps f8 g7 h7 b6 f6 h6 d5 g5 c3 e3 f3 c2 g1
310.26 lamps b8 f8 g7 h7 b6 f6 h6 d5 g5 c3 e3 f3 c2 g1
310.86 lamps b8 f8 g8 g7 h7 b6 f6 h6 d5 g5 c3 e3 f3 c2 g1
315.06 lamps f8 g8 b7 g7 h7 b6 f6 h6 d5 g5 c3 e3 f3 c2 g1
315.76 lamps f8 g8 b7 g7 h7 b6 f6 h6 d5 g5 c3 e3 f3 c2 f2 g1
318.16 lamps f8 g8 b7 g7 h7 b6 f6 h6 d5 e5 g5 c3 e3 f3 c2 f2 g1
318.96 lamps f8 g8 b7 g7 h7 b6 f6 g6 h6 d5 e5 g5 c3 e3 f3 c2 f2 g1
321.26 lamps f8 g8 g7 h7 b6 f6 g6 h6 d5 e5 g5 c3 e3 f3 c2 f2 g1
322.06 lamps f8 g8 f7 g7 h7 b6 f6 g6 h6 d5 e5 g5 c3 e3 f3 c2 f2 g1
324.46 lamps f8 g8 f7 g7 h7 b6 f6 g6 h6 d5 g5 e4 c3 e3 f3 c2 f2 g1
325.26 lamps f8 g8 f7 g7 h7 b6 f6 g6 h6 d5 g5 e4 c3 e3 f3 c2 g2 g1
329.76 lamps f8 g8 f7 g7 h7 a6 b6 f6 g6 h6 d5 g5 e4 c3 e3 f3 c2 g2 g1
330.46 lamps f8 g8 f7 g7 h7 a6 b6 f6 g6 h6 d5 g5 e4 c3 e3 f3 c2 g2 h2 g1
331.66 lamps f8 g8 f7 g7 h7 b6 f6 g6 h6 a5 d5 g5 e4 c3 e3 f3 c2 g2 h2 g1
332.66 lamps f8 g8 f7 g7 h7 b6 f6 g6 h6 a5 d5 g5 e4 h4 c3 e3 f3 c2 g2 h2 g1
334.66 lamps f8 g8 f7 g7 h7 b6 f6 g6 h6 a5 d5 g5 h4 c3 e3 f3 c2 g2 h2 g1
335.56 lamps f8 g8 f7 g7 h7 b6 f6 g6 h6 a5 d5 g4 h4 c3 e3 f3 c2 g2 h2 g1
340.36 lamps f8 g8 f7 g7 h7 b6 f6 g6 h6 a5 d5 e4 g4 h4 c3 e3 f3 c2 g2 h2 g1
341.16 lamps f8 g8 f7 g7 h7 b6 f6 g6 h6 a5 d5 e4 h4 c3 e3 f3 g3 c2 g2 h2 g1
342.16 lamps f8 g8 f7 g7 h7 b6 f6 g6 h6 a5 d5 h4 c3 e3 f3 g3 c2 g2 h2 g1
342.86 lamps f8 g8 f7 g7 h7 b6 f6 g6 h6 a5 d5 c3 e3 f3 g3 h3 c2 g2 h2 g1
352.26 lamps f8 g8 f7 g7 h7 a6 b6 f6 g6 h6 a5 d5 c3 e3 f3 g3 h3 c2 g2 h2 g1
352.96 lamps f8 g8 f7 g7 h7 a6 b6 f6 h6 a5 d5 g5 c3 e3 f3 g3 h3 c2 g2 h2 g1
357.26 lamps f8 g8 f7 g7 h7 b6 e6 f6 h6 a5 d5 g5 c3 e3 f3 g3 h3 c2 g2 h2 g1
358.06 lamps f8 g8 f7 g7 h7 b6 e6 f6 h6 a5 d5 h4 c3 e3 f3 g3 h3 c2 g2 h2 g1
364.66 lamps f8 g8 f7 g7 h7 b6 f6 h6 a5 d5 h4 c3 e3 f3 g3 h3 c2 g2 h2 g1
365.36 lamps f8 g8 f7 g7 h7 b6 f6 h6 a5 d5 h4 c3 e3 f3 g3 c2 g2 h2 g1
368.36 lamps f8 g8 f7 g7 h7 b6 f6 h6 a5 d5 g5 c3 e3 f3 g3 c2 g2 h2 g1
375.76 lamps f8 g8 f7 g7 h7 b6 f6 a5 d5 g5 c3 e3 f3 g3 h3 c2 g2 h2 g1
381.06 lamps f8 g8 f7 g7 h7 b6 f6 a5 d5 g4 c3 e3 f3 g3 h3 c2 g2 h2 g1
"""

# The app of Chessnut in the evening, with White. First it still had the position of another game. In the end it
# castles, and after 18 seconds it switched its lamps off by itself, although the move was not on the board yet.
CHESSNUT_CASTLES = """
  1.06 lamps b8 e7 c6 e5 c4 e4 f3 e2 f1 g1
 14.36 lamps -
 17.86 lamps e4 e2
 20.65 board e2=.
 20.80 board e4=P
 20.86 lamps e4
 21.06 lamps -
 38.75 board e7=.
 38.86 lamps e7
 38.90 board e5=p
 39.06 lamps e7 e5
 40.06 lamps -
 40.26 lamps f3 g1
 51.55 board g1=.
 51.66 lamps f3
 51.70 board f3=N
 51.86 lamps -
 73.45 board b8=.
 73.60 board c6=n
 73.66 lamps b8
 73.86 lamps b8 c6
 74.86 lamps c3 b1
 81.35 board b1=.
 81.46 lamps c3
 81.50 board c3=N
 81.66 lamps -
 96.55 board f8=.
 96.70 board c5=b
 96.86 lamps f8
 97.06 lamps f8 c5
 98.06 lamps -
 98.26 lamps c4 f1
104.65 board f1=.
104.80 board c4=B
104.86 lamps c4
105.06 lamps -
144.55 board d8=.
144.70 board f6=q
144.86 lamps d8 f6
145.86 lamps -
146.06 lamps e1 f1 g1 h1
164.46 lamps -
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
