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

"""Make the tones of the speaker "beeper". They are calculated here, nothing is taken from elsewhere.

    python3 build/make_tones.py            (needs numpy and ffmpeg)

PicoChess plays them when picochess.ini says ``beep-config = sample``.
"""

import math
import sys
from pathlib import Path

from make_voice import SAMPLE_RATE, write_ogg  # type: ignore[import-not-found]

FOLDER = Path(__file__).resolve().parents[1] / "talker" / "voices" / "en" / "beeper"
PEAK = 0.5
PARTIALS = ((1, 1.0), (2, 0.3), (3, 0.12))  # like a small bell; the higher ones carry on a small speaker
G4, C5, D5, E5, G5, C6 = 392.0, 523.25, 587.33, 659.26, 783.99, 1046.5

# Name: notes as (frequency in Hz, start in seconds, length in seconds). What belongs to one kind of event sounds alike:
# up = begins or done, down = ends or wrong, the computer is higher than the player.
TONES = {
    "button_click": [(C6, 0.0, 0.05)],
    "player_move": [(E5, 0.0, 0.14)],
    "computer_move": [(G5, 0.0, 0.14), (C6, 0.13, 0.3)],
    "confirm": [(E5, 0.0, 0.12), (G5, 0.11, 0.25)],
    "new_game": [(C5, 0.0, 0.14), (E5, 0.13, 0.14), (G5, 0.26, 0.35)],
    "game_ends": [(G5, 0.0, 0.2), (E5, 0.2, 0.2), (C5, 0.4, 0.7)],
    "picoChess": [(G4, 0.0, 0.18), (C5, 0.17, 0.18), (E5, 0.34, 0.18), (G5, 0.51, 0.8)],
    "picotutor": [(D5, 0.0, 0.16), (D5, 0.2, 0.16), (G5, 0.4, 0.35)],
    "set_pieces_sound": [(E5, 0.0, 0.2), (G4, 0.24, 0.4)],
}


def melody(notes):
    """Return the samples of the notes; each one is struck and dies away."""
    import numpy

    audio = numpy.zeros(round(SAMPLE_RATE * max(start + length for _, start, length in notes)))
    for frequency, start, length in notes:
        time = numpy.arange(int(SAMPLE_RATE * length)) / SAMPLE_RATE
        wave = sum(level * numpy.sin(2 * math.pi * frequency * partial * time) for partial, level in PARTIALS)
        # soft edges, so that nothing clicks
        shape = numpy.exp(-3.0 * time / length) * numpy.clip(numpy.minimum(time, time[-1] - time) / 0.006, 0, 1)
        first = int(SAMPLE_RATE * start)
        audio[first: first + len(time)] += wave * shape
    return audio * PEAK / numpy.max(numpy.abs(audio))


def main() -> int:
    for name, notes in TONES.items():
        # one loudness for all: a measured one would make the short click as loud as a melody
        write_ogg(melody(notes), SAMPLE_RATE, FOLDER / f"{name}.ogg", gain=0.0)
    print(f"{len(TONES)} tones written to {FOLDER}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
