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
import random
import struct
import wave
from typing import Dict, List, Tuple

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


#: The tick of the clock with hands is made as a mechanical escapement sounds:
#: three tiny impacts close together (the lever unlocks, is driven, comes to
#: rest), each a burst of noise that makes small metal parts and the wooden case
#: ring for an instant. No tone is held long enough to be heard as a pitch.
TICK_RATE = 48000
TICK_SECONDS = 0.15  # silence follows the click, as some sound systems swallow the end of a very short file
#: One file for each speaker: the stereo channel that sounds.
TICK_NAMES = {"tick-left": 0, "tick-right": 1}
TICK_PEAK = 0.2  # of full scale, at the loud volume
#: Movements to choose from. "impacts": (milliseconds, strength). "metal" and
#: "wood": (frequency in Hz, time constant in milliseconds, strength).
MOVEMENTS: Dict[int, Dict[str, Tuple[Tuple[float, ...], ...]]] = {
    1: {  # fine and bright, as of a pocket watch
        "impacts": ((0.0, 0.35), (3.6, 0.55), (8.4, 1.0)),
        "metal": ((3900, 0.7, 1.0), (5600, 0.5, 0.8), (8100, 0.35, 0.5)),
        "wood": ((950, 3.0, 0.12),),
    },
    2: {  # warm, a movement in a wooden case
        "impacts": ((0.0, 0.3), (4.5, 0.5), (10.5, 1.0)),
        "metal": ((2700, 1.0, 0.8), (4400, 0.6, 0.7), (6900, 0.3, 0.3)),
        "wood": ((430, 11.0, 0.22), (790, 8.0, 0.2), (1350, 4.0, 0.15)),
    },
    3: {  # deep and unhurried, as of a heavy bracket clock
        "impacts": ((0.0, 0.45), (7.0, 0.4), (16.0, 1.0)),
        "metal": ((1850, 1.3, 0.8), (3150, 0.8, 0.5)),
        "wood": ((245, 19.0, 0.28), (510, 13.0, 0.25), (880, 6.0, 0.18)),
    },
}
#: The one the clock uses.
MOVEMENT = 2
#: Tick, tock, tick, tock: (pitch, strength) of the four strokes that take turns.
STROKES = ((1.0, 1.0), (0.88, 0.85), (1.02, 0.93), (0.9, 0.9))


def stroke(movement: int, number: int) -> List[float]:
    """One stroke as values between -1 and 1. ``number`` counts from 1; every
    stroke differs a little, the same way each time the files are made."""
    design = MOVEMENTS[movement]
    pitch, strength = STROKES[number - 1]
    chance = random.Random(100 * movement + number)
    count = int(TICK_RATE * TICK_SECONDS)
    excite = [0.0] * count
    for when, force in design["impacts"]:
        start = int(TICK_RATE * (when + (chance.uniform(-0.5, 0.5) if when else 0.0)) / 1000)
        force *= chance.uniform(0.85, 1.15)
        for index in range(int(TICK_RATE * 0.0012)):
            excite[start + index] += force * chance.uniform(-1, 1) * math.exp(-index / (TICK_RATE * 0.00025))
    values = [0.0] * count
    for frequency, decay, level in design["metal"] + design["wood"]:
        frequency *= pitch * chance.uniform(0.98, 1.02)
        radius = math.exp(-1000 / (decay * TICK_RATE))
        first = 2 * radius * math.cos(2 * math.pi * frequency / TICK_RATE)
        second, before, older = radius * radius, 0.0, 0.0
        for index in range(count):  # a resonator, struck by the impacts
            before, older = excite[index] * (1 - radius) + first * before - second * older, before
            values[index] += level * before
    peak = max(abs(value) for value in values)
    release = count // 3  # down to silence
    return [strength * value / peak * min(1.0, (count - 1 - i) / release) for i, value in enumerate(values)]


def clock_tick(values: List[float], channel: int, factor: float) -> bytes:
    """A stroke on one channel of a stereo file, the other one silent."""
    data = bytearray()
    for value in values:
        pair = [0, 0]
        pair[channel] = round(32767 * TICK_PEAK * factor * value)
        data += struct.pack("<hh", *pair)
    return bytes(data)


def write(name: str, data: bytes, channels: int = 1, rate: int = RATE) -> None:
    with wave.open(str(FOLDER / f"{name}.wav"), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(data)


def main() -> None:
    FOLDER.mkdir(exist_ok=True)
    for name, (frequency, seconds) in TONES.items():
        write(name, samples(frequency, seconds))
    for name, base in GONG_TONES.items():
        write(name, gong(base))
    for number in range(1, len(STROKES) + 1):
        values = stroke(MOVEMENT, number)
        for name, channel in TICK_NAMES.items():
            for level, factor in enumerate(VOLUMES, start=1):
                data = clock_tick(values, channel, factor)
                write(f"{name}-{number}-{level}", data, channels=2, rate=TICK_RATE)


if __name__ == "__main__":
    main()
