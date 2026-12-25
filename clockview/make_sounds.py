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

from clockview.sounds import FOLDER, VOLUMES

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


#: Name: lowest frequency in Hz of a gong. A gong is a sum of partials that are
#: no whole multiples of it, each dying away at its own pace; the higher ones
#: carry the stroke on a small speaker that can hardly give the deep ones.
GONG_TONES = {"gong1": 98.0, "gong2": 147.0, "gong3": 262.0}
GONG_SECONDS = 3.8
#: (frequency as a multiple, strength, time constant of the decay in seconds)
PARTIALS = (
    (1.0, 1.0, 1.5),
    (1.48, 0.55, 1.2),
    (2.01, 0.8, 1.1),
    (2.74, 0.6, 0.8),
    (3.76, 0.45, 0.55),
    (5.11, 0.3, 0.35),
    (6.93, 0.18, 0.2),
)


def gong(base: float) -> bytes:
    count = int(RATE * GONG_SECONDS)
    attack = int(RATE * 0.004)
    release = int(RATE * 0.25)  # down to silence at the very end
    values = [0.0] * count
    for ratio, strength, decay in PARTIALS:
        # Two partials a little apart beat against each other, as a struck plate does.
        for detune, part in ((1.0, 0.7), (1.004, 0.3)):
            step = 2 * math.pi * base * ratio * detune / RATE
            fall = math.exp(-1.0 / (decay * RATE))
            level = strength * part
            for index in range(count):
                values[index] += level * math.sin(step * index)
                level *= fall
    peak = max(abs(value) for value in values)
    data = bytearray()
    for index, value in enumerate(values):
        edge = min(1.0, index / attack, (count - 1 - index) / release)
        data += struct.pack("<h", round(0.9 * 32767 * edge * value / peak))
    return bytes(data)


#: The tick of the clock with hands, one file for each speaker and volume.
TICK_NAMES = {"tick-left": 0, "tick-right": 1}  # the stereo channel that sounds


def clock_tick(channel: int, factor: float) -> bytes:
    """A short, quiet click on one channel. Silence follows it, as some sound
    systems swallow the end of a very short file."""
    data = bytearray()
    for index in range(int(RATE * 0.15)):
        seconds = index / RATE
        level = factor * 0.16 * min(1.0, index / 20) * math.exp(-seconds / 0.006) if seconds < 0.05 else 0.0
        pair = [0, 0]
        pair[channel] = round(32767 * level * math.sin(2 * math.pi * 1900 * seconds))
        data += struct.pack("<hh", *pair)
    return bytes(data)


def write(name: str, data: bytes, channels: int = 1) -> None:
    with wave.open(str(FOLDER / f"{name}.wav"), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(data)


def main() -> None:
    FOLDER.mkdir(exist_ok=True)
    for name, (frequency, seconds) in TONES.items():
        write(name, samples(frequency, seconds))
    for name, base in GONG_TONES.items():
        write(name, gong(base))
    for name, channel in TICK_NAMES.items():
        for level, factor in enumerate(VOLUMES, start=1):
            write(f"{name}-{level}", clock_tick(channel, factor), channels=2)


if __name__ == "__main__":
    main()
