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

The wooden blocks, the marimba and the bells are simple models of struck bodies, not recordings.

    python3 build/make_tones.py            (needs numpy and ffmpeg)

PicoChess plays them when picochess.ini says ``beep-config = sample``.
"""

import math
import sys
from pathlib import Path

from make_voice import SAMPLE_RATE, write_ogg  # type: ignore[import-not-found]

FOLDER = Path(__file__).resolve().parents[1] / "talker" / "voices" / "en" / "beeper"
PEAK = 0.5
PARTIALS = ((1, 1.0), (2, 0.3), (3, 0.12))  # of the simple sound; the higher ones carry on a small speaker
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


# The sounds to choose from (picochess.ini, beep-sound). The first one has the plain file name, the others are its
# variants, such as "confirm_bell.ogg". announcements.py offers the same ones.
SOUNDS = ("wood", "marimba", "bell", "simple")
ROOM = {"wood": 0.22, "marimba": 0.18, "bell": 0.12}  # how much of the echoes of a small room is heard


def simple(notes):
    """Return the samples of the notes as plain electronic tones; each one is struck and dies away."""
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


def ringing(chance, frequency: float, partials, seconds: float):
    """Return a struck body: each of its partials (ratio, level, decay in seconds) dies away at its own pace."""
    import numpy

    time = numpy.arange(int(SAMPLE_RATE * seconds)) / SAMPLE_RATE
    sound = numpy.zeros_like(time)
    for ratio, level, decay in partials:
        if frequency * ratio < 16000:
            detuned = frequency * ratio * (1 + chance.uniform(-0.0015, 0.0015))
            sound += level * numpy.sin(2 * math.pi * detuned * time + chance.uniform(0, 0.4)) * numpy.exp(-time / decay)
    return sound


def stroke(chance, seconds: float, low: float, high: float, decay: float, level: float):
    """Return the short noise of the mallet itself, between two frequencies."""
    import numpy

    count = int(SAMPLE_RATE * seconds)
    spectrum = numpy.fft.rfft(chance.normal(size=count))
    frequencies = numpy.fft.rfftfreq(count, 1 / SAMPLE_RATE)
    spectrum *= 1 / (1 + (low / numpy.maximum(frequencies, 1)) ** 4) / (1 + (frequencies / high) ** 4)
    noise = numpy.fft.irfft(spectrum, count)
    return level * noise / numpy.max(numpy.abs(noise)) * numpy.exp(-numpy.arange(count) / SAMPLE_RATE / decay)


def struck(chance, sound: str, frequency: float):
    """Return one note, played on wooden blocks, a marimba or small bells."""
    if sound == "wood":  # inharmonic and very short
        partials = [(1, 1, 0.055), (1.52, 0.55, 0.035), (2.61, 0.35, 0.02), (4.1, 0.18, 0.010)]
        body = ringing(chance, frequency * 0.95, partials, 0.5)
        noise = stroke(chance, 0.05, 400, 5000, 0.006, 0.5)
    elif sound == "marimba":  # its bars are tuned 1 : 4 : 10; low ones sound longer
        longer = (440 / frequency) ** 0.6
        partials = [(1, 1, 0.22 * longer), (4, 0.28, 0.07 * longer), (9.9, 0.10, 0.022), (2.0, 0.03, 0.15)]
        body = ringing(chance, frequency, partials, 1.3)
        noise = stroke(chance, 0.03, 300, 2500, 0.004, 0.22)
    else:  # a free bar has 1 : 2.76 : 5.40 : 8.93; the second partial makes it beat slowly
        partials = [(1, 1, 0.32), (1.0025, 0.45, 0.28), (2.756, 0.30, 0.14), (5.404, 0.12, 0.09), (8.93, 0.04, 0.03)]
        body = ringing(chance, frequency * 2, partials, 2.2)
        noise = stroke(chance, 0.02, 2000, 9000, 0.002, 0.08)
    body[:len(noise)] += noise
    return body


def in_a_room(chance, audio, amount: float):
    """Return the sound with some early echoes and a soft end."""
    import numpy

    count = int(SAMPLE_RATE * 0.35)
    echoes = chance.normal(size=count) * numpy.exp(-numpy.arange(count) / SAMPLE_RATE / 0.07)
    echoes[:int(0.008 * SAMPLE_RATE)] = 0
    echoes = numpy.convolve(echoes, numpy.ones(12) / 12, "same")
    echoes /= math.sqrt(float(numpy.sum(echoes**2)))
    size = len(audio) + count
    wet = numpy.fft.irfft(numpy.fft.rfft(audio, size) * numpy.fft.rfft(echoes, size), size)
    return numpy.concatenate([audio, numpy.zeros(count)]) + amount * wet


def melody(sound: str, notes):
    """Return the samples of the notes in one of the SOUNDS."""
    import numpy

    if sound == "simple":
        return simple(notes)
    chance = numpy.random.default_rng(7)  # no two strokes are the same, but every run gives the same file
    played = [(int(SAMPLE_RATE * start * 1.05), struck(chance, sound, frequency) * chance.uniform(0.9, 1.05))
              for frequency, start, _ in notes]
    audio = numpy.zeros(max(first + len(note) for first, note in played))
    for first, note in played:
        audio[first: first + len(note)] += note
    audio = in_a_room(chance, audio, ROOM[sound])
    end = int(numpy.nonzero(numpy.abs(audio) > numpy.max(numpy.abs(audio)) * 0.004)[0][-1])
    # an announcement waits until the tone is over: what rings on after the last stroke is damped, a click soonest
    _, last, length = notes[-1]
    damped = int(SAMPLE_RATE * (last * 1.05 + 0.25 + 2.5 * length))
    fade = int((0.03 if end <= damped else 0.2) * SAMPLE_RATE)
    audio = audio[:min(end, damped)]
    audio[-fade:] *= numpy.linspace(1, 0, fade)
    return audio * PEAK / numpy.max(numpy.abs(audio))


def file_name(name: str, sound: str) -> str:
    """Return the name of a tone in one of the SOUNDS."""
    return f"{name}.ogg" if sound == SOUNDS[0] else f"{name}_{sound}.ogg"


def main() -> int:
    for sound in SOUNDS:
        for name, notes in TONES.items():
            # one loudness for all: a measured one would make the short click as loud as a melody
            write_ogg(melody(sound, notes), SAMPLE_RATE, FOLDER / file_name(name, sound), gain=0.0)
    print(f"{len(TONES)} tones in {len(SOUNDS)} sounds written to {FOLDER}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
