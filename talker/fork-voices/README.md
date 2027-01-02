# Fork announcements in en, nl, fr, es and it

What this fork says about Lichess, in the chess trainer and when somebody else would like to play (27 announcements),
for the speakers who have no clip of their own for it. PicoChess takes the
folder of the language of the chosen speaker. These folders are not speakers
and are not offered in any menu. The English speaker `beeper` only beeps and gets none of it. German has no folder here: the speaker
`thorsten` has these announcements, and the other German speakers stay silent
as before.

The clips are computer speech, so they sound different from the recorded
speaker around them. Nobody was recorded for them, and no native speaker has
listened to them. They were checked with a speech recogniser (Whisper "small"),
which mostly writes down the text as intended; it often mishears the name
"Lichess".

## Source and licence

| Part | Source | Licence |
| --- | --- | --- |
| Texts (`texts.txt`) | written for this fork | GPL-3.0-or-later |
| Speech program | [Piper](https://github.com/OHF-Voice/piper1-gpl) (`piper-tts` from PyPI) | GPL-3.0-or-later |
| Voice files | [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices), revision `b35e8d7`, fetched 2026-12-29 | see below |

The licence chain of every voice was followed to a voice trained from scratch
(the `MODEL_CARD` of each, and Piper's
[COMMERCIAL_USE.md](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md)).

| Voice (`medium`) | Its recordings | Base voice | SHA-256 of the voice file |
| --- | --- | --- | --- |
| `en_US-ljspeech` | LJ Speech, public domain | none | `6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22` |
| `nl_NL-ronnie` | OHF voice datasets, CC0 | `nl_BE-rdh`, CC0 | `c6b69203247c9ff9aaadf59ec51147fffb16bb2c2892eb92d5b75d2f9d096622` |
| `fr_FR-gilles` | CSS10 French (LibriVox readings), CC0 | `nl_BE-rdh`, CC0 | `a1708d16f17f16739921c50bec68178483f5e345d2b98109e3e7043843825cd5` |
| `es_ES-davefx` | OHF voice datasets, CC0 | `nl_BE-rdh`, CC0 | `d2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07` |
| `it_IT-paola` | OHF voice datasets, CC0 | `en_US-hifi_tts_92`, CC BY 4.0 | `f9b8658aa8c01f8280aa88488f6e7643a639b6225a81514c40440a01f6364a20` |

The base voice of the Italian clips was trained on reader 92 (Cori Samuel) of
the [Hi-Fi Multi-Speaker English TTS Dataset](https://www.openslr.org/109/)
(Bakhturina, Lavrukhin, Ginsburg and Zhang; NVIDIA Corporation),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The recordings were
changed by training on them.

The clips are published under the GNU General Public License, version 3 or
later. The voice files are not part of this repository.

## Making the clips again

    python3 build/make_voice.py --model <folder>/nl_NL-ronnie-medium.onnx \
        --voice talker/fork-voices/nl

The voice file needs its `MODEL_CARD` beside it.
