# English speaker "clara"

The free English speaker of the fork
[riegertbb-cmd/picochess](https://github.com/riegertbb-cmd/picochess). It has
every announcement of PicoChess, the notices of this fork (`lichess_*.ogg`,
`trainer_*.ogg`, `control_ask.ogg`) and 1355 joined clips that say a move as a sentence
(`knight-f-3.ogg`, `queen-takes-the-rook.ogg` + `on-f-3.ogg`,
`knight-from-g-1.ogg` + `to-f-3.ogg`), like the German speaker
[`thorsten`](../../de/thorsten/README.md), where the technique is described.
The English words of these sentences stand in `WORDING` of `build/make_voice.py`.
With `castling-name = small` it says "castles short" and "castles long".

It is the default of a new installation, and it stands in when a chosen
English speaker is no longer there ([`docs/voices.md`](../../../../docs/voices.md)).

The clips are computer speech. Nobody was recorded for this folder.

## Source and licence

| Part | Source | Licence |
| --- | --- | --- |
| Texts (`texts.txt`) | written for this fork | GPL-3.0-or-later |
| Speech program | [Piper](https://github.com/OHF-Voice/piper1-gpl) 1.9.3 (`piper-tts` from PyPI) | GPL-3.0-or-later |
| Voice file | `en_US-ljspeech-medium` from [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices), revision `8d2c956`, fetched 2026-12-31 | public domain, see below |
| Recordings behind the voice | [LJ Speech](https://keithito.com/LJ-Speech-Dataset/), read by Linda Johnson for LibriVox | public domain |
| Base voice | none | – |
| `set_pieces_sound.ogg` | two notes calculated by `build/make_voice.py` | GPL-3.0-or-later |

The voice file is not part of this repository. Its SHA-256 checksum is
`6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22`. The
`MODEL_CARD` beside it says:

> Dataset: URL: https://keithito.com/LJ-Speech-Dataset/, License: public domain
>
> Training: See: https://brycebeattie.com/files/tts/ US English female voice.
> Single speaker. Trained from scratch for 1000 epochs on medium quality
> settings using the LJ Speech dataset.

So the chain ends with this voice. Read on 2026-12-31:

- The page of LJ Speech says of the recordings that they were made "by the
  LibriVox project" and are "also in the public domain", of the texts that
  they "are in the public domain", and of the dataset: "There are no
  restrictions on its use."
- [Bryce Beattie](https://brycebeattie.com/files/tts/), who trained the voice,
  repeats this and asks only for "any legal and ethical purpose".
- Piper lists `en_US-ljspeech-medium` among the voices trained from scratch
  whose whole chain allows any use
  ([COMMERCIAL_USE.md](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md)).
  It grants no licence of its own for voice files.

The page of LJ Speech calls the dataset public domain "in the US (and most
likely other countries as well)". This is a record of what the sources say, not
legal advice.

The clips are published under the GNU General Public License, version 3 or
later, like PicoChess itself. Linda Johnson and Bryce Beattie are named out of
thanks, not because a licence requires it.

## Making the clips again

    pip install piper-tts onnx
    python3 build/make_voice.py --model <folder>/en_US-ljspeech-medium.onnx \
        --voice talker/voices/en/clara

`ffmpeg` has to be installed. What is spoken stands in `texts.txt`.

The last check was on 2026-12-31 with the speech recogniser Whisper (`base.en`
and `small.en` of
[faster-whisper](https://github.com/SYSTRAN/faster-whisper)). Clips that it
did not understand were made again. In the end it understood the single words
and announcements except for the single letters "A" and "E", which it repeats,
"Black wins", heard as "Black winds", and twice "en passant", which it needs
to expect. Of the joined clips it heard 1295 test sentences that contain every
clip at least once ("Knight from G one to C four"), and it understood all of
them. A recogniser hears no odd accent or intonation; only listening does
that.

A second check found 13 clips that were hard to understand in other sentences; they were made again until both
models understood them. `rook-at-e-8` is still misheard in one of eight tries. `rook-f-1` was made with `--letter-length 2.2`, `rook-f-3` with `1.6`.
Clips whose speech came out too soft were made as loud as the others (`even_level()` in `build/make_voice.py`), so that
no sentence made of two clips jumps by more than 4 dB.
