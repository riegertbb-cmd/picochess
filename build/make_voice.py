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
a Piper voice file; ``ffmpeg`` writes the Ogg Vorbis files. A text with a part
in curly brackets also needs ``pip install onnx`` (Apache-2.0). None of these
is needed to run PicoChess, only to make the clips again.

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
from typing import Any

SAMPLE_RATE = 44100  # as the other PicoChess speakers
TARGET_RMS_DB = -16.0
PEAK_LIMIT_DB = -1.0
EDGE_SECONDS = 0.03  # silence kept before and after the speech
SILENCE_DB = -45.0
TONE_CLIP = "set_pieces_sound"  # a signal, not speech
PROMOTION = "Umwandlung in"  # a joined clip says more than the single word "promote"
LETTER_LENGTH = 2.4  # the letter of the square in a joined clip is spoken this much longer
BOS, EOS, PAD = "^", "$", "_"  # the marks Piper puts around and between the sounds of a sentence
PLOSIVES = "bdgɡkpt"  # sounds that cannot be held: a long "d" is heard as "g", so "D" becomes "Deeh"
BREATH_LENGTH = {"h": 5.0}  # the breath of "Hah" is held longer still, to tell "H" from "A"
# Letters that are spoken differently inside a whole move: (text or None for the word of the table, length).
# "G" and "D" sound alike, so "G" is set on harder, with a breath after it, and held long, and "D" is short.
LETTER_IN_A_MOVE = {
    "g": ("[[ ɡʰˈeː ]]", 3.2),
    "d": (None, 1.5),
}
# What differs from language to language in a joined clip: the words before a promoted piece, the letters that
# need care, what follows the letter of a pawn that takes ("E-Bauer schlägt"; English says "E takes"), and how
# much longer a letter is spoken. Another language needs its row before a speaker of it can have joined clips.
WORDING: dict[str, dict[str, Any]] = {
    "de": {"promotion": PROMOTION, "letters": LETTER_IN_A_MOVE, "file_pawn": "-{pawn}", "length": LETTER_LENGTH},
    "en": {"promotion": "Becomes a", "letters": {}, "file_pawn": "", "length": 1.4},
}
LONGER_PART = r"\{(.+?)(?:\*([\d.]+))?\}"  # {text} or {text*length}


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
    the voice speaks ``und, D!`` and the lead-in is cut away at the first pause.
    """
    match = re.fullmatch(r"\[(?!\[)(.+?)\]\s*(.+)", text)  # not a phonetic spelling, [[ ... ]]
    if not match:
        return "", text
    if re.search(r"[,;:.!?]\s+\S", match.group(2)):
        # keep it simple: one pause, the one after the lead-in
        raise ValueError(f"a text with a lead-in must not pause again: {text}")
    return match.group(1), match.group(2)


def split_speed(text: str):
    """Return (text, speed factor) of a table text such as ``Eh *1.6`` (slower)."""
    match = re.fullmatch(r"(.+?)\s*\*([0-9.]+)", text)
    return (match.group(1), float(match.group(2))) if match else (text, 1.0)


def after_lead_in(samples, rate: int):
    """Return the speech that follows the pause which ends the lead-in.

    That pause is the longest one that begins within 0.6 seconds of speech.
    Later pauses belong to the text itself, for example before a "t" or "d".
    """
    import numpy

    audio = numpy.asarray(samples, dtype=numpy.float64)
    step = int(rate * 0.01)
    loud = [float(numpy.max(numpy.abs(audio[start: start + step]))) > 0.01
            for start in range(0, len(audio) - step, step)]
    if True not in loud:
        raise ValueError("the speech program returned silence")
    onset = loud.index(True)
    best_end, best_length, run_start = 0, 0, None
    for index in range(onset, len(loud)):
        if not loud[index]:
            run_start = index if run_start is None else run_start
            continue
        if run_start is not None and run_start - onset <= 60 and index - run_start > best_length:
            best_end, best_length = index, index - run_start
        run_start = None
    if best_length < 3:
        raise ValueError("no pause found after the lead-in")
    return audio[max(0, best_end * step - step):]


def plain_words(text: str) -> str:
    """Return the words of a table text without lead-in, speed and end mark."""
    return split_lead_in(split_speed(text)[0])[1].rstrip(".!:?")


def joined_texts(texts: dict, language: str = "de") -> dict:
    """Return the clips that speak a whole move in one go, such as ``knight-f-3``.

    PicoChess builds a move announcement from parts: "knight", "f", "3". A
    speaker may also have joined clips, named after the parts they replace;
    PicoChess then plays ``knight-f-3.ogg`` instead of three clips, which
    sounds like one sentence. The words come from the table, so a changed
    word changes its joined clips too.
    """
    if "knight" not in texts:  # a table with the notices of this fork only has no moves
        return {}
    wording = WORDING[language]
    word = {name: plain_words(text) for name, text in texts.items()}
    files, ranks = "abcdefgh", "12345678"
    joined = {}
    letter = {}
    for file in files:
        # the letter in curly brackets is spoken longer: it is the shortest
        # word of the move and the one that must not be misheard
        text, length = wording["letters"].get(file, (None, None))
        letter[file] = "{" + (text or word[file]) + (f"*{length}" if length else "") + "}"
    for file in files:
        for rank in ranks:
            square = f"{letter[file]} {word[rank]}"
            joined[f"{file}-{rank}"] = square + "."
            for piece in ("king", "queen", "rook", "bishop", "knight"):
                # a short pause after the piece, the same for all pieces: without it
                # the end of "König" swallows the letter ("König Hah" sounds like "König G")
                joined[f"{piece}-{file}-{rank}"] = f"{word[piece]}, {square}."
                joined[f"{piece}-takes-{file}-{rank}"] = f"{word[piece]} {word['takes']} {square}."
            for index in (files.index(file) - 1, files.index(file) + 1):
                if 0 <= index < len(files):  # a pawn takes on a neighbouring file
                    pawn = files[index]
                    # "E schlägt D fünf" runs together into one word; "E-Bauer" does not
                    joined[f"{pawn}-takes-{file}-{rank}"] = (
                        f"{letter[pawn]}{wording['file_pawn'].format(pawn=word['pawn'])} {word['takes']} {square}.")
    for piece in ("queen", "rook", "bishop", "knight"):
        joined[f"promote-{piece}"] = f"{wording['promotion']} {word[piece]}."
    return joined


def without_brackets(text: str) -> str:
    """Return a text without the curly brackets around its longer parts."""
    return re.sub(LONGER_PART, r"\1", text)


def sound_lengths(voice, text: str, factor: float):
    """Return (ids, lengths) for a one-sentence text with ``{longer}`` parts.

    ``ids`` is what the voice model reads: the sounds of the sentence with a
    pad between them. ``lengths`` has one number per id: ``factor`` for the
    sounds of a part in curly brackets, except its plosives, and 1.0 for the
    others. A part written as ``{text*2}`` has its own number instead of
    ``factor``, and so has a sound in ``BREATH_LENGTH``.
    """
    sentences = voice.phonemize(without_brackets(text))
    if len(sentences) != 1:
        raise ValueError(f"a text with a longer part must be one sentence: {text}")
    sounds = sentences[0]
    longer = [0.0] * len(sounds)  # the length of every sound of a longer part, 0.0 for the others
    for match in re.finditer(LONGER_PART, text):
        before = without_brackets(text[:match.start()])
        head = voice.phonemize(before)[0] if before.strip() else []
        upto = voice.phonemize(without_brackets(text[:match.end()]))[0]
        while head and head[-1] == " ":
            head = head[:-1]
        if sounds[:len(upto)] != upto or upto[:len(head)] != head:
            # the speech program pronounces the part differently inside the sentence
            raise ValueError(f"cannot find the sounds of '{match.group(1)}' in '{text}'")
        for index in range(len(head), len(upto)):
            if sounds[index] != " " and sounds[index] not in PLOSIVES:
                longer[index] = BREATH_LENGTH.get(sounds[index], float(match.group(2) or factor))
    id_map = voice.config.phoneme_id_map
    ids = [*id_map[BOS], *id_map[PAD]]
    lengths = [1.0] * len(ids)
    for sound, length in zip(sounds, longer):
        if sound not in id_map:
            continue
        new = [*id_map[sound], *id_map[PAD]]
        ids += new
        lengths += [length or 1.0] * len(new)
    ids += id_map[EOS]
    lengths += [1.0] * len(id_map[EOS])
    return ids, lengths


def session_with_sound_lengths(model: Path):
    """Return the voice model with one more input, a length factor per sound.

    A Piper voice decides itself how long every sound lasts and can only be
    slowed down as a whole. Its model multiplies the lengths by that speed and
    rounds them up; a second multiplication is put in front of the rounding.
    The voice then speaks single sounds longer inside a fluent sentence. The
    model on disk is not changed.
    """
    import onnx  # type: ignore[import-not-found]
    import onnxruntime  # type: ignore[import-not-found]

    voice_model = onnx.load(str(model))
    graph = voice_model.graph
    rounding = [node for node in graph.node if node.op_type == "Ceil"]
    if len(rounding) != 1:
        raise ValueError(f"{model} is not built like a Piper voice: {len(rounding)} places round the lengths")
    stretched = rounding[0].input[0] + "_per_sound"
    multiply = onnx.helper.make_node("Mul", [rounding[0].input[0], "sound_lengths"], [stretched])
    rounding[0].input[0] = stretched
    graph.node.insert(list(graph.node).index(rounding[0]), multiply)
    graph.input.append(
        onnx.helper.make_tensor_value_info("sound_lengths", onnx.TensorProto.FLOAT, ["batch_size", 1, "phonemes"]))
    return onnxruntime.InferenceSession(voice_model.SerializeToString(), providers=["CPUExecutionProvider"])


def speak_with_sound_lengths(voice, session, text: str, factor: float, length_scale: float):
    """Return the samples of a text whose parts in curly brackets are spoken longer."""
    import numpy

    ids, lengths = sound_lengths(voice, text, factor)
    config = voice.config
    return session.run(None, {
        "input": numpy.array([ids], dtype=numpy.int64),
        "input_lengths": numpy.array([len(ids)], dtype=numpy.int64),
        "scales": numpy.array(
            [config.noise_scale, config.length_scale * length_scale, config.noise_w_scale], dtype=numpy.float32),
        "sound_lengths": numpy.array([[lengths]], dtype=numpy.float32),
    })[0].squeeze()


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


def write_ogg(audio, rate: int, target: Path, gain: "float | None" = None) -> None:
    """Write mono float audio as Ogg Vorbis with a little silence at the edges.

    ``gain`` is the loudness tag in dB; without it the loudness is measured.
    """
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
        if gain is None:  # PicoChess applies the ReplayGain tag of a clip, as the other speakers have it
            measured = subprocess.run(
                ["ffmpeg", "-hide_banner", "-nostats", "-i", str(wav_path), "-af", "replaygain", "-f", "null", "-"],
                check=True, capture_output=True, text=True,
            ).stderr
            found = re.search(r"track_gain = ([+-]?[0-9.]+) dB", measured)
            if not found:
                raise ValueError(f"no loudness measured for {target.name}")
            gain = float(found.group(1))
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-y", "-i", str(wav_path), "-ac", "1", "-ar", str(SAMPLE_RATE),
             "-c:a", "libvorbis", "-q:a", "4", "-map_metadata", "-1", "-fflags", "+bitexact",
             "-flags:a", "+bitexact", "-metadata", f"REPLAYGAIN_TRACK_GAIN={gain:+.2f} dB",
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
    parser.add_argument("--letter-length", type=float,
                        help="how much longer a part in curly brackets is spoken (by default as the language needs it)")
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
    language = args.voice.resolve().parent.name  # talker/voices/<language>/<speaker>
    if "knight" in texts and language not in WORDING:
        print(f"No wording of whole moves for the language '{language}', see WORDING.", file=sys.stderr)
        return 2
    letter_length = args.letter_length or WORDING.get(language, WORDING["de"])["length"]
    joined = joined_texts(texts, language)
    texts.update(joined)
    # the signal belongs to a whole speaker only
    names = args.only or ([*texts, TONE_CLIP] if joined else [*texts])
    voice = PiperVoice.load(str(args.model))
    unknown = unknown_sounds(voice, {name: without_brackets(" ".join(split_lead_in(split_speed(texts[name])[0])))
                                     for name in names if name != TONE_CLIP})
    if unknown:
        for name, sounds in unknown.items():
            print(f"{name}: the voice cannot speak {sounds} in '{texts[name]}'", file=sys.stderr)
        return 3
    session = None  # the voice model with a length per sound, loaded when a text needs it
    for name in names:
        target = args.voice / (name + ".ogg")
        if name == TONE_CLIP:
            write_ogg(tone(), SAMPLE_RATE, target)
            continue
        text, slower = split_speed(texts[name])
        lead_in, text = split_lead_in(text)
        if "{" in text:
            if lead_in:
                raise ValueError(f"{name}: a text has either a lead-in or a longer part: {texts[name]}")
            session = session or session_with_sound_lengths(args.model)
            samples = speak_with_sound_lengths(voice, session, text, letter_length, args.length_scale * slower)
            write_ogg(trim_and_level(samples), voice.config.sample_rate, target)
            continue
        config = SynthesisConfig(length_scale=args.length_scale * slower)
        chunks = list(voice.synthesize(f"{lead_in} {text}".strip(), syn_config=config))
        import numpy

        samples = numpy.concatenate([chunk.audio_float_array for chunk in chunks])
        if lead_in:
            samples = after_lead_in(samples, chunks[0].sample_rate)
        write_ogg(trim_and_level(samples), chunks[0].sample_rate, target)
    print(f"{len(names)} clips written to {args.voice}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
