#!/usr/bin/env python3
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

"""Draw the board pictures of the web page and the icon of the browser tab.

Own drawings, nothing is taken from elsewhere. The same call gives the same files.

    python3 build/make_boards.py          # the boards
    python3 build/make_boards.py --icon   # the icon as well (needs Pillow)
"""

import random
import sys
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "web/picoweb/static"
BOARDS = STATIC / "css/chessground/images/board"
SQUARE = 100


def squares(dark: bool) -> list[tuple[int, int]]:
    """Top left corners; a1, at the bottom left, is a dark square."""
    return [(x * SQUARE, y * SQUARE) for y in range(8) for x in range(8) if (x + y) % 2 == int(dark)]


def svg(body: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<!-- Own drawing of this fork, GPL-3.0-or-later; made by build/make_boards.py -->\n"
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800">\n' + body + "</svg>\n"
    )


def dark_squares(fill: str) -> str:
    path = "".join(f"M{x} {y}h{SQUARE}v{SQUARE}h-{SQUARE}z" for x, y in squares(True))
    return f'<path fill="{fill}" d="{path}"/>\n'


def plain(light: str, dark: str) -> str:
    return svg(f'<rect width="800" height="800" fill="{light}"/>\n' + dark_squares(dark))


def newspaper() -> str:
    """Print on paper: the dark squares are hatched."""
    hatching = (
        '<defs><pattern id="h" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        '<rect width="10" height="10" fill="#f3f1e7"/><rect width="4" height="10" fill="#8d8b83"/></pattern></defs>\n'
    )
    return svg(hatching + '<rect width="800" height="800" fill="#f3f1e7"/>\n' + dark_squares("url(#h)"))


def metal() -> str:
    """Brushed metal: a slanting shine on each square."""
    gradients = "".join(
        f'<linearGradient id="{name}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{edge}"/><stop offset="0.5" stop-color="{middle}"/>'
        f'<stop offset="1" stop-color="{edge}"/></linearGradient>'
        for name, edge, middle in (("l", "#c3c7cc", "#eef0f2"), ("d", "#676e75", "#969da4"))
    )
    body = f"<defs>{gradients}</defs>\n"
    for dark, name in ((False, "l"), (True, "d")):
        body += "".join(
            f'<rect x="{x}" y="{y}" width="{SQUARE}" height="{SQUARE}" fill="url(#{name})"/>\n'
            for x, y in squares(dark)
        )
    return svg(body)


def wood() -> str:
    """Each square its own piece of wood: a ground colour and a few wavy lines of grain."""
    rng = random.Random(64)
    body = ""
    for dark, ground, grain in ((False, "#f0cfa2", "#c99a62"), (True, "#a86a3a", "#733f1d")):
        for number, (x, y) in enumerate(squares(dark)):
            upright = number % 2 == 0
            lines = ""
            position = rng.uniform(2, 9)
            while position < SQUARE - 2:
                bend = [rng.uniform(-3, 3) for _ in range(3)]
                width = rng.uniform(0.6, 2.6)
                opacity = rng.uniform(0.25, 0.7)
                curve = (
                    f"M0 {position:.1f}C33 {position + bend[0]:.1f} 66 {position + bend[1]:.1f} "
                    f"100 {position + bend[2]:.1f}"
                )
                lines += f'<path d="{curve}" stroke-width="{width:.1f}" stroke-opacity="{opacity:.2f}"/>'
                position += rng.uniform(5, 13)
            turn = ' transform="rotate(90 50 50)"' if upright else ""
            body += (
                f'<svg x="{x}" y="{y}" width="100" height="100" viewBox="0 0 100 100">'
                f'<rect width="100" height="100" fill="{ground}"/>'
                f'<g fill="none" stroke="{grain}"{turn}>{lines}</g></svg>\n'
            )
    return svg(body)


def boards() -> dict[str, str]:
    return {
        "blue": plain("#dee3e6", "#8ca2ad"),
        "green": plain("#eeeed2", "#769656"),
        "soft": plain("#f0d9b5", "#b58863"),
        "newspaper": newspaper(),
        "metal": metal(),
        "wood": wood(),
        "ivory": plain("#efe8d7", "#a0957f"),
    }


def icon() -> None:
    """A pawn on the four squares of a board."""
    from PIL import Image, ImageDraw  # type: ignore[import-not-found]  # for --icon only, not a requirement

    size = 256
    image = Image.new("RGBA", (size, size), "#8a5a33")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 127, 127), fill="#ecd3a8")
    draw.rectangle((128, 128, 255, 255), fill="#ecd3a8")
    outline, body = "#141414", "#fdfcf8"
    draw.polygon((104, 116, 152, 116, 182, 208, 74, 208), fill=body, outline=outline, width=9)
    draw.ellipse((86, 34, 170, 118), fill=body, outline=outline, width=9)
    draw.rounded_rectangle((84, 104, 172, 130), radius=12, fill=body, outline=outline, width=9)
    draw.rounded_rectangle((52, 196, 204, 232), radius=14, fill=body, outline=outline, width=9)
    image.save(STATIC / "img/favicon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])


def main(argv: list[str]) -> None:
    for name, text in boards().items():
        (BOARDS / f"{name}.svg").write_text(text, encoding="utf-8")
    if "--icon" in argv:
        icon()


if __name__ == "__main__":
    main(sys.argv[1:])
