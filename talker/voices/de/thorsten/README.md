# German speaker "thorsten"

A fifth German speaker for PicoChess, added in the fork
[riegertbb-cmd/picochess](https://github.com/riegertbb-cmd/picochess). It has
every announcement of the other German speakers, the Lichess notices of this
fork (`lichess_*.ogg`), the one that somebody else would like to play
(`control_ask.ogg`), the short answers of its chess trainer
(`trainer_*.ogg`) and whole moves in one clip.

The clips are computer speech. Nobody was recorded for this folder.

## Whole moves

PicoChess builds a move announcement from parts: "Springer", "F", "drei".
Played one after the other, that sounds chopped. This speaker therefore has
1355 joined clips, named with hyphens, that speak a move as a sentence:

- whole in one clip: `knight-f-3.ogg` ("Springer, F drei"), `pawn-e-4.ogg`
  ("Bauer, E vier"), `e-4.ogg` ("E vier"), `promote-queen.ogg` ("Umwandlung in
  Dame");
- made of two or three clips, because there would be thousands of whole
  sentences: `queen-takes-the-rook.ogg` + `on-f-3.ogg` ("Dame schlägt den Turm"
  "auf F drei"), `queen-takes-rook.ogg` + `f-3.ogg`, `knight-from-g-1.ogg` +
  `to-f-3.ogg` ("Springer von G eins" "nach F drei"), `knight-at-g-1.ogg`
  ("Springer G eins") when two knights can go there, `takes-the-bishop.ogg` in
  the middle of a sentence, `resign-king.ogg` ("Zum Aufgeben: König").

`movespeech.py` chooses them, following the menu Sound > Announcements. "Schach"
stays a clip of its own after the move, and every other speaker says the parts.

The clips that are put together are cut out of whole sentences. The voice
model tells how long each of its sounds lasts, so `build/make_voice.py` cuts
exactly between two sounds, at the quietest place there. In its texts angle
brackets mark what is kept: `<Dame schlägt den Turm> auf {E} vier.`
All joined clips carry the same ReplayGain (`JOINED_GAIN`). Measured for each
clip, it would make the square softer than the words before it.

A move without a capture has a short pause after the piece ("Springer, F
drei"), the same for all pieces: without it the ending of "König" swallows
the letter that follows. "C" has an open vowel; with the vowel that the voice
would take, "C fünf" was heard as "zieh fünf".

The letter of the square is spoken 2.4 times as long as the voice would
speak it by itself, which is only about a tenth of a second. For that,
`build/make_voice.py` puts one more input into the voice model in memory, a
length per sound, so that the voice lengthens the letter inside the fluent
sentence. The voice file itself is not changed. In a text, the longer part
stands in curly brackets ("Springer, {F} drei."). Its plosives keep their
length ("D" becomes "Deeh"): a held "d" is heard as "g". The breath of "H"
is held five times as long, because "Hah" and "A" sound alike otherwise.
"G" and "D" sound alike too: inside a move "G" is set on harder, with a
breath after it, and held longer, while "D" is short (`LETTER_IN_A_MOVE`; a
part written as `{D*1.5}` has a length of its own). Right after a word ("von G
eins") that breath makes a "W" of it, so there "G" is a plain, long one
(`LETTER_AFTER_A_WORD`).

When two pawns can take, the file is named: `e-pawn-takes-the-knight.ogg` ("Bauer
E schlägt den Springer"). After "A", "B", "D", "G" and "H" there is a short pause
(`pause_after_pawn` in `WORDING`), because these letters run into "schlägt" otherwise.

The joined clips are not listed in `texts.txt`. `build/make_voice.py` builds
their texts from the words of the table, so a changed word changes them too.

## Two pronunciations of "Rochade"

German says both "Rochade" (with "ch" as in "Dach") and "Roschade". The clips
`castlekingside.ogg`, `castlequeenside.ogg` and their `t_` forms say the
first; the clips with the ending `_roschade` say the second. PicoChess plays
the second when `picochess.ini` has `castling-voice = roschade`. The clips with
`_small` say "kleine" and "große" instead of "kurze" and "lange Rochade"
(`castling-name = small`).

## How the clips were made

| Part | Source | Licence |
| --- | --- | --- |
| Texts (`texts.txt`) | written for this fork | GPL-3.0-or-later |
| Speech program | [Piper](https://github.com/OHF-Voice/piper1-gpl) 1.9.2 (`piper-tts` from PyPI) | GPL-3.0-or-later |
| Tool that reads and extends the voice model for the longer letters | [ONNX](https://github.com/onnx/onnx) (`onnx` from PyPI), not part of the clips | Apache-2.0 |
| Voice file | `de_DE-thorsten-medium` from [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices), revision `97f2183`, fetched 2026-12-24 | no licence of its own; see below |
| Recordings behind the voice | [Thorsten-Voice](https://github.com/thorstenMueller/Thorsten-Voice) by Thorsten Müller | CC0 |
| Base voice it was fine-tuned from | `nl_BE-rdh-medium`, trained from scratch on [dutch-vl-tts](https://github.com/r-dh/dutch-vl-tts) | CC0 1.0 |
| `set_pieces_sound.ogg` | two notes computed by `build/make_voice.py` | GPL-3.0-or-later |

The voice file itself is not part of this repository. Only the clips made with
it are.

The voice file has the SHA-256 checksum
`fd270eb3d1ebf91d763f8a0f949b1b1bebdfefaea18c3aaf8577dd34536e064f`, the same
that its source lists. The `MODEL_CARD` beside it says:

> Dataset: URL: https://github.com/thorstenMueller/Thorsten-Voice, License: CC0
>
> Training: Finetuned from the rdh base model (medium quality; nl_BE, one
> Flemish speaker, CC0)

and the `MODEL_CARD` of that base voice says:

> Dataset: URL: https://github.com/r-dh/dutch-vl-tts, License: CC0 1.0 Universal
>
> Training: Trained from scratch

Piper's notes on licences
([LICENSING.md](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md))
say that the licence line of a model card covers only the recordings of that
voice, and that the chain of voices it was fine-tuned from has to be followed
to the end. Here the chain ends after one step, and both steps are CC0. Piper
lists `de_DE-thorsten-medium` among the voices whose whole chain allows any
use ([COMMERCIAL_USE.md](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md)),
and names the other qualities of the same voice (`low`, `high`) as not
qualifying, because they descend from recordings that are limited to
non-commercial or research use. That is why this speaker was made with
`medium` and with no other quality. An older `low` voice file was looked at
first and discarded for that reason; no clip here comes from it.

The Piper project grants no licence of its own for voice files and says that
it is not settled in law whether a voice is a derived work of its recordings.
With CC0 recordings throughout, the answer does not matter here.

## Licence of the clips

The clips in this folder are published under the GNU General Public License,
version 3 or later, like PicoChess itself. CC0 recordings ask for nothing, so
there is no further condition. Thorsten Müller is named here out of thanks,
not because a licence requires it.

## Making the clips again

    pip install piper-tts onnx
    python3 build/make_voice.py --model <folder>/de_DE-thorsten-medium.onnx \
        --voice talker/voices/de/thorsten

`ffmpeg` has to be installed. The script refuses a voice file without a
`MODEL_CARD` beside it and prints the card. If you use another voice file,
check its chain first; a voice that was downloaded before it was retrained
keeps its old chain although its name did not change.

To change what is spoken, edit `texts.txt` and run the script again, for
single clips with `--only <name> ...`. The spelling there is chosen for the
pronunciation of the speech program. Two marks help with short clips: a
lead-in in square brackets is spoken and cut away again, and `*1.3` at the end
slows a clip down. A word in double square brackets is written in the phonetic
spelling of Piper, for a word that the speech program stresses wrongly.

The speech program does not speak a text the same way twice. The clips here
were checked by letting a speech recogniser (Whisper "small") write down what
it hears, and clips it misheard were made again, up to nine times. Clips that
are put together were heard as about 900 whole moves; most squares were written
down as intended, and no "G" as "W". In the 80 captures that name the file of a
pawn it understands every letter, each before two squares.
It is no good judge of single words between chess terms, though: it often
writes "Schlägtame" for "schlägt Dame", or "i5" for "E5".
The twelve clips of the chess trainer were checked the same way, and all were
written down as intended. "Richtig!" alone was heard as "Wichtig!" two times
out of three, so that clip says "Ja, richtig!".
Nobody has listened to all clips before they were published, so
a clip may still sound odd. The recogniser is not part of PicoChess.
