# English speaker "kristin"

The second free English speaker of the fork
[riegertbb-cmd/picochess](https://github.com/riegertbb-cmd/picochess), with
the same announcements and moves as [`clara`](../clara/README.md), only
in another voice. The default stays `clara`; choose this one under
Sound > Comp Voice or with `computer-voice = en:kristin`.

The clips are computer speech. Nobody was recorded for this folder.

## Source and licence

| Part | Source | Licence |
| --- | --- | --- |
| Texts (`texts.txt`) | written for this fork, nearly the same as those of `clara` | GPL-3.0-or-later |
| Speech program | [Piper](https://github.com/OHF-Voice/piper1-gpl) 1.9.3 (`piper-tts` from PyPI) | GPL-3.0-or-later |
| Voice file | `en_US-kristin-medium` from [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices), revision `8d2c956`, fetched 2026-12-31 | public domain, see below |
| Recordings behind the voice | [LibriVox](https://librivox.org), chosen by Bryce Beattie | public domain |
| Base voice | none | – |
| `set_pieces_sound.ogg` | two notes calculated by `build/make_voice.py` | GPL-3.0-or-later |

The voice file is not part of this repository. Its SHA-256 checksum is
`5849957f929cbf720c258f8458692d6103fff2f0e3d3b19c8259474bb06a18d4`. The
`MODEL_CARD` beside it says:

> Dataset: URL: https://librivox.org, License: public domain
>
> Training: See: https://brycebeattie.com/files/tts/ US English female voice.
> Single Speaker. Trained from scratch on medium quality settings for 2000
> epochs. I put together the dataset, which ended up with about 11.5 hours of
> recordings. All recordings came from LibriVox.org.

So the chain ends with this voice. Read on 2026-12-31:

- [Bryce Beattie](https://brycebeattie.com/files/tts/), who trained the voice,
  says the same, calls it "public domain" and asks only for "any legal and
  ethical purpose". The reader is not named there.
- Piper lists `en_US-kristin-medium` as public domain among the voices trained
  from scratch whose whole chain allows any use
  ([COMMERCIAL_USE.md](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md)).

LibriVox recordings are given to the public domain by their readers. This is a
record of what the sources say, not legal advice.

The clips are published under the GNU General Public License, version 3 or
later, like PicoChess itself. The LibriVox reader and Bryce Beattie are named
out of thanks, not because a licence requires it.

## Making the clips again

    pip install piper-tts onnx
    python3 build/make_voice.py --model <folder>/en_US-kristin-medium.onnx \
        --voice talker/voices/en/kristin

`ffmpeg` has to be installed. What is spoken stands in `texts.txt`.

The last check was on 2026-12-31 with the speech recogniser Whisper (`base.en`
and `small.en` of
[faster-whisper](https://github.com/SYSTRAN/faster-whisper)). Clips that it
did not understand were made again. The single words and announcements were
understood except for the letter "A", which it repeats, "White wins" and
"Black wins", heard as "winds", twice "en passant" and "Draw offer", which it
needs to expect. Of the joined clips it heard 1295 test sentences that contain
every clip at least once ("Knight from G one to C four"), and it understood
1294; in the last one the "to" after "eight" gets lost. A recogniser hears no
odd accent or intonation; only listening does that.

A second check found 10 clips that were hard to understand in other sentences; they were made again until both
models understood them. Three of them are still misheard in one of eight tries: `rook-from-h-8`, `queen-at-d-8` and `bishop-at-a-8`.
`rook-from-h-8` was made with `--letter-length 1.6`.
Clips whose speech came out too soft were made as loud as the others (`even_level()` in `build/make_voice.py`), so that
no sentence made of two clips jumps by more than 4 dB.
