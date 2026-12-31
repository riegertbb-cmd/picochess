# Stimmen / Voices

## Deutsch

**Ab Werk** gibt es drei Sprecher unter freier Lizenz: `thorsten` (Deutsch), `clara` und `kristin` (Englisch). Alle sind
Computerstimmen und haben alle Ansagen. Voreingestellt ist `en:clara`. Einen Sprecher wählst du im Menü
unter Ton > Computerstimme und Spielerstimme, im Uhrmenü oder in `picochess.ini`:

    computer-voice = de:thorsten

**Es wird nicht still.** Gibt es den gewählten Sprecher nicht mehr, spricht der freie Sprecher derselben Sprache, sonst
ein anderer dieser Sprache, sonst der englische. Fehlt einem deutschen oder englischen Sprecher eine ganze Ansage,
springt dafür ebenfalls der freie ein. Die Einstellung bleibt dabei, wie sie ist. Still ist es nur, wenn du
„Stumm“ wählst.

**Eigene Sprecher nachrüsten:** Lege einen Ordner `talker/voices/<Sprache>/<Name>` mit den Aufnahmen an, zum Beispiel
`talker/voices/en/uncle/check.ogg`. Welche Aufnahmen es gibt, zeigt `texts.txt` im Ordner von `clara`. Die
Weboberfläche zeigt den Sprecher sofort, das Uhrmenü nach einem Neustart. Wie er auf der Uhr heißt, kannst du in
`talker/voices/voices.ini` festlegen (Muster: `voices-example.ini`). Auf der Weboberfläche trägt er einen Stern: Er
gehört nicht zu PicoChess, und du bist selbst dafür verantwortlich, dass du ihn benutzen darfst.

**Töne statt Sprache:** Mit `beep-config = sample` spielt PicoChess kurze Töne zu Zügen, Bestätigungen und falscher
Stellung. Im Menü Ton unter „Signaltöne“ wählst du den Klang: Holz (Voreinstellung), Marimba, Glocken oder einfache Töne
(`beep-sound = wood`, `marimba`, `bell`, `simple`). Er gilt sofort. Das Menü der Uhr schaltet die Töne nur ein und aus.
Alle sind berechnet (`build/make_tones.py`), nichts davon stammt aus fremden Aufnahmen.

## English

**As delivered** there are three speakers under a free licence: `thorsten` (German), `clara` and `kristin` (English). All are
computer voices and have every announcement. The default is `en:clara`. Choose a speaker under Sound > Comp Voice and
User Voice, in the clock menu or in `picochess.ini` (`computer-voice = en:clara`).

**PicoChess does not fall silent.** If the chosen speaker is gone, the free speaker of the same language speaks, else
another one of this language, else the English one. If a German or English speaker lacks a whole announcement, the free
one says it. The setting stays as it is. Only "Mute" is silent.

**Adding speakers:** Make a folder `talker/voices/<language>/<name>` with the clips, for example
`talker/voices/en/uncle/check.ogg`; `texts.txt` in the folder of `clara` lists them all. The web page shows the
speaker at once, the clock menu after a restart. `talker/voices/voices.ini` can give it a name for the clock (see
`voices-example.ini`). The web page marks it with a star: it is not part of PicoChess, and you are responsible for your
right to use it.

**Tones instead of speech:** With `beep-config = sample` PicoChess plays short tones for moves, confirmations and a wrong
position. Choose their sound in the menu Sound under "Beeps and tones": wooden blocks (default), marimba, bells or simple
tones (`beep-sound = wood`, `marimba`, `bell`, `simple`). It counts at once. The menu of the clock only switches the
tones on and off. All are calculated (`build/make_tones.py`); nothing is taken from other recordings.

## Origin / Herkunft

[`talker/voices/en/clara/README.md`](../talker/voices/en/clara/README.md),
[`talker/voices/en/kristin/README.md`](../talker/voices/en/kristin/README.md),
[`talker/voices/de/thorsten/README.md`](../talker/voices/de/thorsten/README.md),
[`THIRD-PARTY.md`](../THIRD-PARTY.md)
