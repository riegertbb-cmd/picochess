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
from typing import Any, Optional

SAMPLE_RATE = 44100  # as the other PicoChess speakers
TARGET_RMS_DB = -16.0
PEAK_LIMIT_DB = -1.0
SOFT_DB = -17.3  # a joined clip whose speech is softer than this is made as loud as EVEN_DB
EVEN_DB = -16.0
EDGE_SECONDS = 0.03  # silence kept before and after the speech
SILENCE_DB = -45.0
TONE_CLIP = "set_pieces_sound"  # a signal, not speech
LETTER_LENGTH = 2.4  # the letter of the square in a joined clip is spoken this much longer
BOS, EOS, PAD = "^", "$", "_"  # the marks Piper puts around and between the sounds of a sentence
# Sounds that are not held: a long "d" is heard as "g", so "D" becomes "Deeh". The hiss of "C" stays short, too.
NOT_HELD = "bdgɡkpts"
BREATH_LENGTH = {"h": 5.0}  # the breath of "Hah" is held longer still, to tell "H" from "A"
# Letters that are spoken differently inside a whole move: (text or None for the word of the table, length).
# "G" and "D" sound alike, so "G" is set on harder, with a breath after it, and held long, and "D" is short.
# "C" has an open vowel, or "C fünf" is heard as "zieh fünf".
LETTER_IN_A_MOVE = {
    "c": ("[[ tsˈɛː ]]", 1.6),
    "d": (None, 1.5),
    "g": ("[[ ɡʰˈeː ]]", 3.2),
}
# After a word without a pause between them ("von G eins") that breath makes "G" sound like "W": a plain, long "G" there.
LETTER_AFTER_A_WORD = {**LETTER_IN_A_MOVE, "g": (None, 2.8)}
LETTER_OF_A_PAWN = {**LETTER_AFTER_A_WORD, "d": (None, 2.6), "e": (None, 2.0)}  # a short "D" is heard as "die" there
# What differs from language to language in the joined clips. Another language needs its row before a speaker of it can
# have such clips. "letters": letters that need care in a move, after a word, and of a pawn that takes; "length": how much
# longer a letter is spoken; "taken": the piece that is taken, in a full sentence and in a brief one; "promotion": more
# than the single word "promote"; "pause_after_pawn": files that run into the next word without a pause ("A schlägt" is
# heard as a word of its own); "resign": the square follows; "even":
# whether clips that came out too soft are made as loud as the others.
WORDING: dict[str, dict[str, Any]] = {
    "de": {
        "letters": (LETTER_IN_A_MOVE, LETTER_AFTER_A_WORD, LETTER_OF_A_PAWN),
        "length": LETTER_LENGTH,
        "from": "von",
        "to": "nach",
        "on": "auf",
        "taken": {
            "pawn": ("den Bauern", "Bauer"),
            "knight": ("den Springer", "Springer"),
            "bishop": ("den Läufer", "Läufer"),
            "rook": ("den Turm", "Turm"),
            "queen": ("die Dame", "Dame"),
        },
        "file_pawn": "Bauer {letter}",  # the letter comes last: an "E" that begins a sentence is hard to understand
        "pause_after_pawn": "abdgh",
        "promotion": "Umwandlung in",
        "resign": "Zum Aufgeben: König",
        "even": False,  # no clip of "thorsten" is too soft
    },
    "en": {
        "letters": ({}, {}, {}),
        "length": 1.4,
        "from": "from",
        "to": "to",
        "on": "on",
        "taken": {piece: (f"the {piece}", piece) for piece in ("pawn", "knight", "bishop", "rook", "queen")},
        "file_pawn": "{letter} pawn",
        "pause_after_pawn": "",
        "promotion": "Becomes a",
        "resign": "To resign, put the king",
        "even": True,
    },
}
SEAM_SECONDS = 0.015  # silence where a clip was cut out of a sentence, and another one goes on
COMMA_SECONDS = 0.1  # the same after a comma
# ReplayGain in dB of all joined clips, about the median of what is measured. The clips are levelled already, and one
# measured for each clip would make the square of a sentence softer than the words before it.
JOINED_GAIN = -2.5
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
    """Return the clips that speak a whole move or a part of it in one go, such as ``knight-f-3``.

    PicoChess builds a move announcement from parts: "knight", "f", "3". A
    speaker may also have joined clips, named after the parts they replace;
    PicoChess then plays ``knight-f-3.ogg`` instead of three clips, which
    sounds like one sentence. The words come from the table, so a changed
    word changes its joined clips too.

    Captures and moves with their start square would be thousands of
    sentences. They are made of two or three clips: "Dame schlägt den Turm" and
    "auf F drei". Such a clip is cut out of a whole sentence; the part of it
    that is kept stands in angle brackets. movespeech.py knows the names.
    """
    if "knight" not in texts:  # a table with the notices of this fork only has no moves
        return {}
    word = {name: plain_words(text) for name, text in texts.items()}
    say = WORDING[language]
    in_a_move, after_a_word, of_a_pawn = say["letters"]
    taken_words = say["taken"]
    files, ranks = "abcdefgh", "12345678"

    def letter(file: str, special: dict) -> str:
        # the letter in curly brackets is spoken longer: it is the shortest
        # word of the move and the one that must not be misheard
        text, length = special.get(file, (None, None))
        return "{" + (text or word[file]) + (f"*{length}" if length else "") + "}"

    def example(square: str) -> str:  # any other square
        return f"{letter('e', {})} {word['4']}" if square != "e-4" else f"{letter('f', {})} {word['3']}"

    pieces = ("king", "queen", "rook", "bishop", "knight")
    joined = {}
    for file in files:
        for rank in ranks:
            name = f"{file}-{rank}"
            square = f"{letter(file, in_a_move)} {word[rank]}"
            joined[name] = square + "."
            for piece in (*pieces, "pawn"):
                # a short pause after the piece, the same for all pieces: without it
                # the end of "König" swallows the letter ("König Hah" sounds like "König G")
                joined[f"{piece}-{name}"] = f"{word[piece]}, {square}."
            square, other = f"{letter(file, after_a_word)} {word[rank]}", example(name)
            joined[f"to-{name}"] = f"{word['knight']} {say['from']} {other} <{say['to']} {square}.>"
            joined[f"on-{name}"] = f"{word['knight']} {word['takes']} {taken_words['pawn'][0]} <{say['on']} {square}.>"
            for piece in (*pieces, "pawn"):
                if piece == "pawn" and rank in "18":  # no pawn comes from there
                    continue
                joined[f"{piece}-from-{name}"] = f"<{word[piece]} {say['from']} {square}> {say['to']} {other}."
                if piece not in ("king", "pawn"):  # of these there may be two that can go to a square
                    joined[f"{piece}-at-{name}"] = f"<{word[piece]} {square}> {say['to']} {other}."
    somewhere = example("")
    takers = {piece: word[piece] for piece in (*pieces, "pawn")}
    for file in files:
        pause = "," if file in say["pause_after_pawn"] else ""
        takers[f"{file}-pawn"] = say["file_pawn"].format(letter=letter(file, of_a_pawn)) + pause
    for taken, (full, brief) in taken_words.items():
        joined[f"takes-the-{taken}"] = f"{word['knight']}, <{word['takes']} {full}> {say['on']} {somewhere}."
        joined[f"takes-{taken}"] = f"{word['knight']}, <{word['takes']} {brief},> {somewhere}."
        for taker, words in takers.items():
            joined[f"{taker}-takes-the-{taken}"] = f"<{words} {word['takes']} {full}> {say['on']} {somewhere}."
            joined[f"{taker}-takes-{taken}"] = f"<{words} {word['takes']} {brief},> {somewhere}."
    joined["resign-king"] = f"<{say['resign']}> {say['on']} {somewhere}."
    for piece in ("queen", "rook", "bishop", "knight"):
        joined[f"promote-{piece}"] = f"{say['promotion']} {word[piece]}."
    return joined


def without_brackets(text: str) -> str:
    """Return a text without the brackets around its longer parts and around what is kept of it."""
    return re.sub(LONGER_PART, r"\1", text.replace("<", "").replace(">", ""))


def after_sounds_of(voice, sounds, text: str) -> int:
    """Return the place in the sounds of a sentence that follows this beginning of it.

    Inside a sentence the speech program may stress a word otherwise, so only the sounds themselves are compared.
    """
    def spoken(some):
        return [(index, sound) for index, sound in enumerate(some) if sound not in "ˈˌ ,.:"]

    begun = voice.phonemize(without_brackets(text).rstrip())[0] if text.strip(" <") else []
    begin = spoken(begun)
    whole = spoken(sounds)
    if [sound for _, sound in whole[:len(begin)]] != [sound for _, sound in begin]:
        # the last word may be weaker when another one follows, as "to" in English: then its end counts
        words, there = ("".join(some).translate(dict.fromkeys(map(ord, "ˈˌ,.:"))).split(" ") for some in (begun, sounds))
        last = len(words) - 1
        if words[:last] == there[:last] and len(there) > len(words) and there[last][:1] == words[last][:1]:
            return [index for index, sound in enumerate(sounds) if sound == " "][last]
        raise ValueError(f"the speech program pronounces '{text}' differently inside the sentence")
    return whole[len(begin) - 1][0] + 1 if begin else 0


def sound_lengths(voice, text: str, factor: float):
    """Return (ids, lengths, kept) for a one-sentence text with ``{longer}`` parts.

    ``ids`` is what the voice model reads: the sounds of the sentence with a
    pad between them. ``lengths`` has one number per id: ``factor`` for the
    sounds of a part in curly brackets, except those in ``NOT_HELD``, and 1.0 for the
    others. A part written as ``{text*2}`` has its own number instead of
    ``factor``, and so has a sound in ``BREATH_LENGTH``. ``kept`` is the range of ids of the
    part in angle brackets, everything if there is none.
    """
    sentences = voice.phonemize(without_brackets(text))
    if len(sentences) != 1:
        raise ValueError(f"a text with a longer part must be one sentence: {text}")
    sounds = sentences[0]
    longer = [1.0] * len(sounds)
    pause = [1.0] * len(sounds)  # the pad after a sound
    for match in re.finditer(LONGER_PART, text):
        begin = after_sounds_of(voice, sounds, text[:match.start()])
        for index in range(begin, after_sounds_of(voice, sounds, text[:match.end()])):
            after_a_plain_g = sounds[max(0, index - 1): index + 1] == ["ɡ", "ˈ"]  # longer, it would be a breath
            if sounds[index] != " " and sounds[index] not in NOT_HELD and not after_a_plain_g:
                longer[index] = pause[index] = BREATH_LENGTH.get(sounds[index], float(match.group(2) or factor))
    begin, end = text.find("<"), text.rstrip(">").find(">")  # what ends the sentence keeps the pause there, too
    cuts = [after_sounds_of(voice, sounds, text[:begin]) if begin > 0 else 0,
            after_sounds_of(voice, sounds, text[:end]) if end > 0 else len(sounds)]
    id_map = voice.config.phoneme_id_map
    ids = [*id_map[BOS], *id_map[PAD]]
    lengths = [1.0] * len(ids)
    kept = [0, 0]
    for index, sound in enumerate(sounds):
        for side in (0, 1):
            if index == cuts[side]:
                kept[side] = len(ids) if index else 0
        if sound in id_map:
            ids += [*id_map[sound], *id_map[PAD]]
            lengths += [longer[index]] * len(id_map[sound]) + [pause[index]] * len(id_map[PAD])
    ids += id_map[EOS]
    lengths += [1.0] * len(id_map[EOS])
    return ids, lengths, (kept[0], kept[1] if cuts[1] < len(sounds) else len(ids))


def session_with_sound_lengths(model: Path):
    """Return the voice model with one more input, a length factor per sound, and the lengths it has used.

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
    graph.output.append(onnx.helper.make_tensor_value_info(rounding[0].output[0], onnx.TensorProto.FLOAT, None))
    return onnxruntime.InferenceSession(voice_model.SerializeToString(), providers=["CPUExecutionProvider"])


def speak_with_sound_lengths(voice, session, text: str, factor: float, length_scale: float):
    """Return the samples of a text whose parts in curly brackets are spoken longer.

    Of a text with angle brackets only what stands in them is returned, cut exactly between two sounds.
    """
    import numpy

    ids, lengths, kept = sound_lengths(voice, text, factor)
    config = voice.config
    samples, used = session.run(None, {
        "input": numpy.array([ids], dtype=numpy.int64),
        "input_lengths": numpy.array([len(ids)], dtype=numpy.int64),
        "scales": numpy.array(
            [config.noise_scale, config.length_scale * length_scale, config.noise_w_scale], dtype=numpy.float32),
        "sound_lengths": numpy.array([[lengths]], dtype=numpy.float32),
    })
    samples, used = samples.squeeze(), used.squeeze()
    per_unit = len(samples) / used.sum()
    begin, end = (quiet_place(samples, int(used[:cut].sum() * per_unit), config.sample_rate)
                  if 0 < cut < len(ids) else None for cut in kept)
    samples = numpy.array(samples[begin:end], dtype=numpy.float64)
    fade = numpy.linspace(0, 1, int(config.sample_rate * 0.008))
    if begin is not None:
        samples[:len(fade)] *= fade
    if end is not None:
        samples[-len(fade):] *= fade[::-1]
    return samples


def quiet_place(samples, near: int, rate: int) -> int:
    """Return the quietest place around the border between two sounds, so that a cut is not heard."""
    import numpy

    step = max(1, rate // 400)
    places = range(max(0, near - rate * 3 // 100), min(len(samples) - 2 * step, near + rate * 6 // 100), step)
    return min(places, key=lambda place: float(numpy.mean(samples[place: place + 2 * step] ** 2))) + step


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


def spoken_level(audio, rate: int) -> float:
    """Return the loudness of what is spoken in dB, without the pauses."""
    import numpy

    step = int(rate * 0.02)
    frames = numpy.array([math.sqrt(float(numpy.mean(audio[start: start + step] ** 2)))
                          for start in range(0, len(audio) - step, step)])
    frames = frames[frames > frames.max() * 0.1]
    return 10 * math.log10(float(numpy.mean(frames**2)))


def held_peaks(audio, rate: int):
    """Return the speech with its highest peaks turned down smoothly, never above the limit."""
    import numpy

    reach = int(rate * 0.005)
    limit = 10 ** (PEAK_LIMIT_DB / 20)
    wanted = numpy.minimum(1.0, limit / numpy.maximum(numpy.abs(audio), 1e-9))
    padded = numpy.pad(wanted, 2 * reach, constant_values=1.0)
    lowest = numpy.lib.stride_tricks.sliding_window_view(padded, 2 * reach + 1).min(axis=1)
    window = numpy.hanning(2 * reach + 3)[1:-1]
    return audio * numpy.convolve(lowest, window / window.sum(), mode="valid")


def even_level(audio, rate: int):
    """Return the clip of a sentence made of two clips as loud as the others.

    A few high peaks keep some words soft ("knight" of clara). Beside the other half of the sentence that would be heard
    as a jump. Only such clips are changed, the others come back as they are.
    """
    if spoken_level(audio, rate) >= SOFT_DB:
        return audio
    louder, gain = audio, 1.0
    for _ in range(8):
        gain *= 10 ** ((EVEN_DB - spoken_level(louder, rate)) / 20)
        louder = held_peaks(audio * gain, rate)
    return louder


def edges_of(text: str) -> tuple[float, float]:
    """Return the seconds of silence before and after the clip of this text."""
    end = EDGE_SECONDS
    if re.search(">.", text):
        end = COMMA_SECONDS if ",>" in text else SEAM_SECONDS
    return SEAM_SECONDS if re.search(".<", text) else EDGE_SECONDS, end


def measured_gain(wav_path: Path) -> float:
    """Return the ReplayGain of a clip in dB."""
    measured = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(wav_path), "-af", "replaygain", "-f", "null", "-"],
        check=True, capture_output=True, text=True,
    ).stderr
    gain = re.search(r"track_gain = ([+-]?[0-9.]+) dB", measured)
    if not gain:
        raise ValueError(f"no loudness measured for {wav_path}")
    return float(gain.group(1))


def write_ogg(audio, rate: int, target: Path, edges: tuple[float, float] = (EDGE_SECONDS, EDGE_SECONDS),
              gain: Optional[float] = None) -> None:
    """Write mono float audio as Ogg Vorbis with a little silence at the edges. Its ReplayGain is measured if not given."""
    import numpy

    before, after = (numpy.zeros(int(rate * seconds)) for seconds in edges)
    pcm = (numpy.concatenate([before, audio, after]) * 32767).astype("<i2")
    with tempfile.TemporaryDirectory() as folder:
        wav_path = Path(folder) / "clip.wav"
        with wave.open(str(wav_path), "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(rate)
            wav_file.writeframes(pcm.tobytes())
        # PicoChess applies the ReplayGain tag of a clip, as the other speakers have it
        gain = measured_gain(wav_path) if gain is None else gain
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
    parser.add_argument("--letter-length", type=float, default=None,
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
        gain = JOINED_GAIN if name in joined else None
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
            audio = trim_and_level(samples)
            if name in joined and WORDING[language]["even"]:
                audio = even_level(audio, voice.config.sample_rate)
            write_ogg(audio, voice.config.sample_rate, target, edges_of(text), gain)
            continue
        config = SynthesisConfig(length_scale=args.length_scale * slower)
        chunks = list(voice.synthesize(f"{lead_in} {text}".strip(), syn_config=config))
        import numpy

        samples = numpy.concatenate([chunk.audio_float_array for chunk in chunks])
        if lead_in:
            samples = after_lead_in(samples, chunks[0].sample_rate)
        write_ogg(trim_and_level(samples), chunks[0].sample_rate, target, gain=gain)
    print(f"{len(names)} clips written to {args.voice}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
