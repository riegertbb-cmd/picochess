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

"""Make the tones of the clock. They are generated here, nothing is taken from elsewhere.

``python3 -m clockview.make_sounds`` writes them into ``clockview/sounds``.
"""

from __future__ import annotations

import math
import struct
import wave

from clockview.sounds import FOLDER

RATE = 22050
#: Name: frequency in Hz, length in seconds.
TONES = {"warn": (1568.0, 0.25), "tick": (1568.0, 0.08), "end": (1046.5, 1.2)}


def samples(frequency: float, seconds: float) -> bytes:
    count = int(RATE * seconds)
    fade = int(RATE * 0.008)  # soft ends, so that nothing clicks
    data = bytearray()
    for index in range(count):
        level = min(1.0, index / fade, (count - 1 - index) / fade)
        phase = 2 * math.pi * frequency * index / RATE
        # A little of the third harmonic carries better on a small speaker.
        value = (math.sin(phase) + 0.25 * math.sin(3 * phase)) / 1.25
        data += struct.pack("<h", round(0.8 * 32767 * level * value))
    return bytes(data)


def main() -> None:
    FOLDER.mkdir(exist_ok=True)
    for name, (frequency, seconds) in TONES.items():
        with wave.open(str(FOLDER / f"{name}.wav"), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(RATE)
            handle.writeframes(samples(frequency, seconds))


if __name__ == "__main__":
    main()
