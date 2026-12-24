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

"""Make the clips of a PicoChess speaker from a table of texts.

The speech comes from Piper (GPL-3.0-or-later, ``pip install piper-tts``) and
a Piper voice file; ``ffmpeg`` writes the Ogg Vorbis files. Neither is needed
to run PicoChess, only to make the clips again.

    python3 build/make_voice.py --model de_DE-thorsten-medium.onnx \
        --voice talker/voices/de/thorsten

A voice file brings the licence of the recordings it was trained on, and of
every voice it was fine-tuned from. Read the MODEL_CARD beside the voice file
before you publish clips made with it; this script prints it and refuses to
run without it.
"""

import argparse
import math
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

SAMPLE_RATE = 44100  # as the other PicoChess speakers
TARGET_RMS_DB = -16.0
PEAK_LIMIT_DB = -1.0
EDGE_SECONDS = 0.03  # silence kept before and after the speech
SILENCE_DB = -45.0
TONE_CLIP = "set_pieces_sound"  # a signal, not speech


def read_texts(path: Path) -> dict:
    """Return clip name -> spoken text from a ``name = text`` table."""
    texts = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, separator, text = line.partition("=")
        name, text = name.strip(), text.strip()
        if not separator or not name or not text:
            raise ValueError(f"{path}:{number}: expected 'name = text'")
        if name in texts:
            raise ValueError(f"{path}:{number}: clip {name} is listed twice")
        texts[name] = text
    return texts


def split_lead_in(text: str):
    """Return (lead-in, text) of a table text such as ``[und,] D!``.

    A single letter is too short for a voice to speak clearly. With a lead-in
    the voice speaks ``und, D!`` and the lead-in is cut away at the pause.
    """
    match = re.fullmatch(r"\[(.+?)\]\s*(.+)", text)
    if not match:
        return "", text
    if re.search(r"[,;:.!?]\s+\S", match.group(2)):
        # the cut is made at the last pause, which must be the one after the lead-in
        raise ValueError(f"a text with a lead-in must not pause again: {text}")
    return match.group(1), match.group(2)


def split_speed(text: str):
    """Return (text, speed factor) of a table text such as ``Eh *1.6`` (slower)."""
    match = re.fullmatch(r"(.+?)\s*\*([0-9.]+)", text)
    return (match.group(1), float(match.group(2))) if match else (text, 1.0)


def after_last_pause(samples, rate: int):
    """Return the speech that follows the last pause, which ends the lead-in."""
    import numpy

    audio = numpy.asarray(samples, dtype=numpy.float64)
    step = int(rate * 0.01)
    loud = [float(numpy.max(numpy.abs(audio[start: start + step]))) > 0.01
            for start in range(0, len(audio) - step, step)]
    cut, quiet = 0, 0
    for index, is_loud in enumerate(loud):
        if not is_loud:
            quiet += 1
            continue
        if quiet >= 6 and index * step > 0.15 * rate:
            cut = index
        quiet = 0
    if not cut:
        raise ValueError("no pause found after the lead-in")
    return audio[max(0, cut * step - step):]


def trim_and_level(samples):
    """Cut the silence at both ends and bring the speech to the common loudness."""
    import numpy

    audio = numpy.asarray(samples, dtype=numpy.float64)
    if not audio.size:
        raise ValueError("the speech program returned no audio")
    loud = numpy.flatnonzero(numpy.abs(audio) > 10 ** (SILENCE_DB / 20))
    if not loud.size:
        raise ValueError("the speech program returned silence")
    audio = audio[loud[0]: loud[-1] + 1]
    rms = math.sqrt(float(numpy.mean(audio**2)))
    gain = 10 ** (TARGET_RMS_DB / 20) / rms
    gain = min(gain, 10 ** (PEAK_LIMIT_DB / 20) / float(numpy.max(numpy.abs(audio))))
    return audio * gain


def write_ogg(audio, rate: int, target: Path) -> None:
    """Write mono float audio as Ogg Vorbis with a little silence at the edges."""
    import numpy

    edge = numpy.zeros(int(rate * EDGE_SECONDS))
    pcm = (numpy.concatenate([edge, audio, edge]) * 32767).astype("<i2")
    with tempfile.TemporaryDirectory() as folder:
        wav_path = Path(folder) / "clip.wav"
        with wave.open(str(wav_path), "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(rate)
            wav_file.writeframes(pcm.tobytes())
        # PicoChess applies the ReplayGain tag of a clip, as the other speakers have it
        measured = subprocess.run(
            ["ffmpeg", "-hide_banner", "-nostats", "-i", str(wav_path), "-af", "replaygain", "-f", "null", "-"],
            check=True, capture_output=True, text=True,
        ).stderr
        gain = re.search(r"track_gain = ([+-]?[0-9.]+) dB", measured)
        if not gain:
            raise ValueError(f"no loudness measured for {target.name}")
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-y", "-i", str(wav_path), "-ac", "1", "-ar", str(SAMPLE_RATE),
             "-c:a", "libvorbis", "-q:a", "4", "-map_metadata", "-1", "-fflags", "+bitexact",
             "-flags:a", "+bitexact", "-metadata", f"REPLAYGAIN_TRACK_GAIN={float(gain.group(1)):+.2f} dB",
             str(target)],
            check=True,
        )


def tone():
    """Return the two falling notes that ask the player to correct the pieces."""
    import numpy

    parts = []
    for frequency in (660.0, 440.0):
        time = numpy.arange(int(SAMPLE_RATE * 0.22)) / SAMPLE_RATE
        fade = numpy.minimum(1.0, numpy.minimum(time, time[-1] - time) / 0.02)
        parts.append(0.35 * numpy.sin(2 * math.pi * frequency * time) * fade)
        parts.append(numpy.zeros(int(SAMPLE_RATE * 0.06)))
    return numpy.concatenate(parts[:-1])


def unknown_sounds(voice, texts: dict) -> dict:
    """Return clip name -> sounds of its text that the voice was not trained on.

    A voice silently skips such a sound, which nobody notices who does not
    listen to every clip.
    """
    known = set(voice.config.phoneme_id_map)
    unknown = {}
    for name, text in texts.items():
        missing = sorted({sound for sentence in voice.phonemize(text) for sound in sentence} - known)
        if missing:
            unknown[name] = missing
    return unknown


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", required=True, type=Path, help="Piper voice file (.onnx), MODEL_CARD beside it")
    parser.add_argument("--voice", required=True, type=Path, help="speaker folder with texts.txt; clips go there")
    parser.add_argument("--only", nargs="*", default=[], help="make only these clips")
    parser.add_argument("--length-scale", type=float, default=1.0, help="above 1 speaks more slowly")
    args = parser.parse_args()

    card = args.model.parent / "MODEL_CARD"
    if not card.is_file():
        print(f"No MODEL_CARD beside {args.model}: the licence of this voice is unknown.", file=sys.stderr)
        return 2
    print(card.read_text(encoding="utf-8").strip())
    print()

    # imported late: Piper is only needed to make clips, not to run PicoChess
    from piper import PiperVoice, SynthesisConfig  # type: ignore[import-not-found]

    texts = read_texts(args.voice / "texts.txt")
    names = args.only or [*texts, TONE_CLIP]
    voice = PiperVoice.load(str(args.model))
    unknown = unknown_sounds(voice, {name: " ".join(split_lead_in(split_speed(texts[name])[0]))
                                     for name in names if name != TONE_CLIP})
    if unknown:
        for name, sounds in unknown.items():
            print(f"{name}: the voice cannot speak {sounds} in '{texts[name]}'", file=sys.stderr)
        return 3
    for name in names:
        target = args.voice / (name + ".ogg")
        if name == TONE_CLIP:
            write_ogg(tone(), SAMPLE_RATE, target)
            continue
        text, slower = split_speed(texts[name])
        lead_in, text = split_lead_in(text)
        config = SynthesisConfig(length_scale=args.length_scale * slower)
        chunks = list(voice.synthesize(f"{lead_in} {text}".strip(), syn_config=config))
        import numpy

        samples = numpy.concatenate([chunk.audio_float_array for chunk in chunks])
        if lead_in:
            samples = after_last_pause(samples, chunks[0].sample_rate)
        write_ogg(trim_and_level(samples), chunks[0].sample_rate, target)
    print(f"{len(names)} clips written to {args.voice}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
