# Third-party components / Fremde Bestandteile

<!-- Made from licenses/components.json with: python3 -m licenses. Do not edit by hand. -->

PicoChess is free software under the GNU General Public License, version 3 or later, without any warranty. The source of this fork is at https://github.com/riegertbb-cmd/picochess. Some components that PicoChess still brings or downloads today have unclear or restricted rights. They are marked below. This list is not legal advice. As of 25 December 2026.

PicoChess ist freie Software unter der GNU General Public License, Version 3 oder später, ohne jede Gewährleistung. Der Quelltext dieses Forks liegt unter https://github.com/riegertbb-cmd/picochess. Einige Bestandteile, die PicoChess heute noch mitbringt oder herunterlädt, haben ungeklärte oder eingeschränkte Rechte. Sie sind unten so gekennzeichnet. Diese Liste ist keine Rechtsberatung. Stand: 25.12.2026.

A note on licences: not everything that may be on this device is free software. The package "large" is downloaded by the installer from the original project; for part of it the rights are unclear or restricted. What you add yourself (for example voices, chess pieces, opening books, nets, chess engines or ROMs) is not part of this project. In both cases it is your own responsibility that you may use it.

Hinweis zu den Lizenzen: Nicht alles, was auf diesem Gerät liegen kann, ist freie Software. Das Paket "large" lädt das Installationsskript vom Originalprojekt; bei einem Teil davon sind die Rechte ungeklärt oder eingeschränkt. Was du selbst hinzufügst (zum Beispiel Stimmen, Figuren, Eröffnungsbücher, Netze, Schachprogramme oder ROMs), gehört nicht zu diesem Projekt. In beiden Fällen bist du selbst dafür verantwortlich, dass du es nutzen darfst.

Licence texts / Lizenztexte: [`licenses/texts/`](licenses/texts).

Status: on record = belegt, likely = wahrscheinlich, unclear = ungeklärt, restricted or conflicting = eingeschränkt oder widersprüchlich.

## Program / Programm

| Component / Bestandteil | Version / Version | Author / Urheber | Licence / Lizenz | Source / Quelle | Status / Stand |
|---|---|---|---|---|---|
| PicoChess (with the changes of this fork) | 4.4.2 | J.-F. Romang, Johan Sjöblom and contributors; fork: Andreas Rieger and Claude (AI by Anthropic) | GPL-3.0-or-later | https://github.com/riegertbb-cmd/picochess | on record |
| Certabo and ChessLink drivers (parts) | 2018 | Dominik Schlösser | MIT; usb_transport.py: MIT and GPL-3.0-or-later | eboard/certabo, eboard/chesslink | on record |
| Citrine and OSA drivers | – | contributed by "Etienne" (Git history) | unknown | eboard/citrine, eboard/osa | unclear |
| PGN engine | – | PicoChess ("molli") | GPL-3.0-or-later (project licence) | engines/pgn_engine | likely |
| dgtpicom, dgtpicom.so | – | DGT; Lucas van der Ploeg; 64-bit files: Ghislain Bourgeois | GPL-3.0-or-later | etc/dgtpicom-source, https://github.com/lucasvdp/dgtpi | on record |

- **PicoChess (with the changes of this fork):** The changes of the fork are listed in FORK-CHANGES.md. / Die Änderungen des Forks stehen in FORK-CHANGES.md.
- **Citrine and OSA drivers:** No licence stated. / Keine Lizenz genannt.
- **dgtpicom, dgtpicom.so:** Two binaries for the DGT Pi; their source is in etc/dgtpicom-source. Four small changes that the published source lacks came with the files of Ghislain Bourgeois in January 2024 and were written back from the files. Compiled, it gives the same instructions in every function; see SOURCE.md there. / Zwei Programmdateien für die DGT Pi, der Quelltext liegt in etc/dgtpicom-source. Vier kleine Änderungen, die im veröffentlichten Quelltext fehlen, kamen im Januar 2024 mit den Dateien von Ghislain Bourgeois dazu und wurden aus den Dateien zurückgeschrieben. Übersetzt ergibt er in jeder Funktion dieselben Befehle; Näheres in SOURCE.md dort.

## Web client: scripts, fonts, images / Weboberfläche: Skripte, Schriften, Bilder

| Component / Bestandteil | Version / Version | Author / Urheber | Licence / Lizenz | Source / Quelle | Status / Stand |
|---|---|---|---|---|---|
| Stockfish.js (WASM, lite single) | 18 | Chess.com LLC, Antonio MP and the Stockfish developers; nets: Linmiao Xu | GPL-3.0 | https://github.com/nmrugg/stockfish.js | on record |
| jQuery | 3.6.1 | OpenJS Foundation and contributors | MIT | https://github.com/jquery/jquery | on record |
| Bootstrap | 5.2.2 | The Bootstrap Authors | MIT | https://github.com/twbs/bootstrap | on record |
| DataTables with Bootstrap 5 and Select | 1.12.1 | SpryMedia Ltd. | MIT | https://datatables.net | likely |
| MDB UI Kit (free) | 6.0.0 | MDBootstrap | MIT | https://github.com/mdbootstrap/mdb-ui-kit | likely |
| chessground | 7.1.3 | lichess.org (Thibault Duplessis and contributors) | GPL-3.0-or-later | https://github.com/lichess-org/chessground | likely |
| chess960.min.js | – | unknown | unknown | – | unclear |
| Web client (app.js, style sheets) | – | PicoChess and this fork | GPL-3.0-or-later (project licence) | web/picoweb/static | likely |
| Font Awesome | 4.1.0 | Dave Gandy | OFL-1.1 (fonts), MIT (CSS) | https://fontawesome.com | on record |
| FreeSerif | – | GNU FreeFont | GPL-3.0-or-later | https://www.gnu.org/software/freefont/ | on record |
| Roboto | – | Google | Apache-2.0 | https://github.com/googlefonts/roboto | on record |
| Atkinson Hyperlegible Next | 6.0.0 (Fontsource) | The Atkinson Hyperlegible Next Project Authors | OFL-1.1 | https://github.com/googlefonts/atkinson-hyperlegible-next | on record |
| Chess pieces "merida" | – | Armando Hernandez Marroquin | GPL-2.0-or-later | https://github.com/lichess-org/lila | on record |
| Chess pieces "cburnett" | – | Colin M. L. Burnett | GPL-2.0-or-later | https://github.com/lichess-org/lila (public/piece, faafd1a522d9) | on record |
| Chess pieces "chessnut" | – | Alexis Luengas | Apache-2.0 | https://github.com/LexLuengas/chessnut-pieces (2b8eaf14a31e) | on record |
| Chess pieces "fantasy" | – | Maurizio Monge | MIT | https://github.com/lichess-org/lila (public/piece, faafd1a522d9) | on record |
| Board images (blue, green, ivory, metal, newspaper, soft, wood) | – | Andreas Rieger and Claude (AI by Anthropic) | GPL-3.0-or-later | build/make_boards.py | on record |
| favicon.ico | – | Andreas Rieger and Claude (AI by Anthropic) | GPL-3.0-or-later | build/make_boards.py | on record |

- **Stockfish.js (WASM, lite single):** stockfish.wasm is identical to the one in the npm package stockfish 18.0.x. stockfish.js differs from it. No licence is stated for the net nn-9067e33176e. / stockfish.wasm ist bytegleich mit dem npm-Paket stockfish 18.0.x. stockfish.js weicht davon ab. Die Lizenz des Netzes nn-9067e33176e ist nicht genannt.
- **Bootstrap:** The file name says 5.5.2, the content is 5.2.2. / Der Dateiname nennt 5.5.2, der Inhalt ist 5.2.2.
- **MDB UI Kit (free):** mdb.min.js is identical to the one in the npm package mdb-ui-kit 6.0.0. / mdb.min.js ist bytegleich mit dem npm-Paket mdb-ui-kit 6.0.0.
- **chess960.min.js:** Probably derived from chess.js (BSD licence), without a notice. Not proven. / Vermutlich aus chess.js abgeleitet (BSD-Lizenz), ohne Vermerk. Nicht belegt.
- **FreeSerif:** The file states the font exception: a document that embeds the font does not fall under the GPL by that. / Die Datei nennt die Schriftausnahme: Ein Dokument, das die Schrift enthält, fällt dadurch nicht unter die GPL.
- **Atkinson Hyperlegible Next:** Font of the look "Ivory and Black", unchanged from the npm package @fontsource-variable/atkinson-hyperlegible-next. / Schrift des Aussehens „Elfenbein und Schwarz“, unverändert aus dem npm-Paket @fontsource-variable/atkinson-hyperlegible-next.
- **Chess pieces "chessnut":** Copyright 2015 Alexis Luengas. Files unchanged except for line endings. / Copyright 2015 Alexis Luengas. Dateien bis auf die Zeilenenden unverändert.
- **Chess pieces "fantasy":** From https://github.com/maurimo/chess-art, in the version of lila. / Aus https://github.com/maurimo/chess-art, in der Fassung von lila.

## Books, games, documents / Bücher, Partien, Dokumente

| Component / Bestandteil | Version / Version | Author / Urheber | Licence / Lizenz | Source / Quelle | Status / Stand |
|---|---|---|---|---|---|
| Lessons of the chess trainer | – | Andreas Rieger and Claude (AI by Anthropic); some positions after Jean Dufresne, Kleines Lehrbuch des Schachspiels, 5th edition, Leipzig 1887 | CC-BY-SA-4.0 | lektionen/ | on record |
| ShortManual.pdf | – | unknown | unknown | web/picoweb/static/manual | unclear |
| 24 PGN files of the PGN engine | – | various | unknown | engines/pgn_engine/pgn_games | unclear |
| chess-eco_pos.txt | – | Mario Lang; Free Software Foundation (2008) | GPL-2.0-or-later | repository | on record |
| opening_name_fen.txt, online_game.txt | – | unknown | unknown | repository | unclear |
| Opening books h-varied, j-performance, w-elo2400, x-gm2600 | – | Marc Lacrosse, Pascal Georges | ask the authors before reuse (Scid) | Release v4.2.0, https://github.com/JohanSjoblom/picochess/releases | restricted or conflicting |
| All other opening books | – | Leperlier, Deville, Dekker, "Shivaji", unknown | unknown | Release v4.2.0, https://github.com/JohanSjoblom/picochess/releases | unclear |
| Games database | – | unknown | unknown | Release v4.2.0, https://github.com/JohanSjoblom/picochess/releases | unclear |
| tcscid | – | Scid | GPL-2.0 | https://github.com/benini/scid | likely |
| Tcl json package and wapp.tcl | – | Andreas Kupries (Tcllib); D. Richard Hipp | Tcllib licence; BSD-2-Clause | https://github.com/tcltk/tcllib | likely |
| Opening statistics (opening.data) | – | unknown | unknown | Release v4.2.0, https://github.com/JohanSjoblom/picochess/releases | unclear |
| books.ini (list of the books) | – | PicoChess contributors | unknown | Release v4.2.0, https://github.com/JohanSjoblom/picochess/releases | unclear |
| Scripts of the games database (get_games.tcl, start.sh, README.md) | – | PicoChess contributors | unknown | Release v4.2.0, https://github.com/JohanSjoblom/picochess/releases | unclear |
| Syzygy tablebases (optional download by hand) | – | Ronald de Man; Ballicora | unknown | https://archive.org/compress/Syzygy345 | unclear |
| docs: picochess_move_cycle.pdf, picotutor_constants.xlsx | – | unknown | unknown | docs/ | unclear |
| Python packages of mcp-server (mcp, websockets), installed by hand | – | unknown | unknown | mcp-server/requirements.txt | unclear |

- **Lessons of the chess trainer:** Teaching content of this fork. From the public domain book by Dufresne (died 1893) only positions and rules were taken, no texts and no pictures; every task names its source. The program for them (trainer/) is under the GPL. / Lehrinhalte dieses Forks. Aus dem gemeinfreien Buch von Dufresne (gestorben 1893) sind nur Stellungen und Regeln übernommen, keine Texte und keine Bilder; bei jeder Aufgabe steht ihre Quelle. Das Programm dazu (trainer/) steht unter der GPL.
- **24 PGN files of the PGN engine:** Comments by third parties were not checked. / Kommentare Dritter wurden nicht geprüft.
- **Opening books h-varied, j-performance, w-elo2400, x-gm2600:** Identical to the books of Scid. h-varied is the default. / Bytegleich mit den Büchern von Scid. h-varied ist voreingestellt.
- **Games database:** Source of the games unknown. / Quelle der Partien unbekannt.
- **tcscid:** The source revision of the binary is not known. The tablebase code in it is marked "all rights reserved". / Der Quellstand der Datei ist nicht bekannt. Der Code für Endspieltabellen darin trägt den Vermerk "all rights reserved".
- **books.ini (list of the books):** No licence of its own is stated. / Keine eigene Lizenz genannt.
- **Scripts of the games database (get_games.tcl, start.sh, README.md):** Author and licence are not stated. / Urheber und Lizenz sind nicht genannt.
- **Syzygy tablebases (optional download by hand):** Not part of the installation. tablebases/download-syzygy345.sh downloads them. / Nicht Teil der Installation. tablebases/download-syzygy345.sh lädt sie.
- **docs: picochess_move_cycle.pdf, picotutor_constants.xlsx:** No author stated. / Verfasser nicht genannt.
- **Python packages of mcp-server (mcp, websockets), installed by hand:** Only for the MCP server used for testing. Licences not surveyed. / Nur für den MCP-Server zum Testen. Lizenzen nicht erhoben.

## Voices / Stimmen

| Component / Bestandteil | Version / Version | Author / Urheber | Licence / Lizenz | Source / Quelle | Status / Stand |
|---|---|---|---|---|---|
| de: thorsten (computer voice) | – | made for this fork with Piper; voice after Thorsten-Voice by Thorsten Müller | GPL-3.0-or-later (recordings CC0) | talker/voices/de/thorsten | on record |
| en: clara (computer voice) | – | made for this fork with Piper, voice en_US-ljspeech-medium; recordings: LJ Speech, read by Linda Johnson (LibriVox) | GPL-3.0-or-later (recordings: public domain (LJ Speech); trained from scratch) | talker/voices/en/clara | on record |
| en: kristin (computer voice) | – | made for this fork with Piper, voice en_US-kristin-medium; recordings: LibriVox, chosen by Bryce Beattie | GPL-3.0-or-later (recordings: public domain (LibriVox); trained from scratch) | talker/voices/en/kristin | on record |
| en: fork announcements (computer voice en_US-ljspeech) | – | made for this fork with Piper, voice en_US-ljspeech-medium | GPL-3.0-or-later (recordings: public domain (LJ Speech); trained from scratch) | talker/fork-voices/en | on record |
| nl: fork announcements (computer voice nl_NL-ronnie) | – | made for this fork with Piper, voice nl_NL-ronnie-medium | GPL-3.0-or-later (recordings: CC0; base voice nl_BE-rdh CC0) | talker/fork-voices/nl | on record |
| fr: fork announcements (computer voice fr_FR-gilles) | – | made for this fork with Piper, voice fr_FR-gilles-medium | GPL-3.0-or-later (recordings: CC0 (CSS10 French); base voice nl_BE-rdh CC0) | talker/fork-voices/fr | on record |
| es: fork announcements (computer voice es_ES-davefx) | – | made for this fork with Piper, voice es_ES-davefx-medium | GPL-3.0-or-later (recordings: CC0; base voice nl_BE-rdh CC0) | talker/fork-voices/es | on record |
| it: fork announcements (computer voice it_IT-paola) | – | made for this fork with Piper, voice it_IT-paola-medium; base voice after Cori Samuel, Hi-Fi TTS (NVIDIA), CC BY 4.0 | GPL-3.0-or-later (recordings: CC0; base voice en_US-hifi_tts_92 CC BY 4.0) | talker/fork-voices/it | on record |
| de: christina | – | Christina ten Thij-Mucciaccio | unknown | talker/voices | unclear |
| de: gust | – | unknown | unknown | talker/voices | unclear |
| de: janniclas | – | Jan-Niclas Hartl | unknown | talker/voices | unclear |
| de: young_man | – | unknown | unknown | talker/voices | unclear |
| en: al | – | unknown | unknown | talker/voices | unclear |
| en: beeper (calculated tones) | – | made for this fork by build/make_tones.py | GPL-3.0-or-later | talker/voices/en/beeper | on record |
| en: boris | – | unknown | unknown | talker/voices | unclear |
| en: christina | – | Christina ten Thij-Mucciaccio | unknown | talker/voices | unclear |
| en: daniel | – | unknown | unknown | talker/voices | unclear |
| en: dmitri | – | unknown | unknown | talker/voices | unclear |
| en: dmitri_pico | – | unknown | unknown | talker/voices | unclear |
| en: glados | – | unknown | unknown | talker/voices | unclear |
| en: hal9000 | – | unknown | unknown | talker/voices | unclear |
| en: james | – | unknown | unknown | talker/voices | unclear |
| en: maurice | – | unknown | unknown | talker/voices | unclear |
| en: maurice_pico | – | unknown | unknown | talker/voices | unclear |
| en: oldman | – | unknown | unknown | talker/voices | unclear |
| es: christina | – | Christina ten Thij-Mucciaccio | unknown | talker/voices | unclear |
| es: santiago | – | Santiago Torres | unknown | talker/voices | unclear |
| fr: christina | – | Christina ten Thij-Mucciaccio | unknown | talker/voices | unclear |
| it: christina | – | Christina ten Thij-Mucciaccio | unknown | talker/voices | unclear |
| it: luigi | – | Luigi Vogliobene | unknown | talker/voices | unclear |
| nl: christina | – | Christina ten Thij-Mucciaccio | unknown | talker/voices | unclear |
| nl: dirkjan | – | DirkJan Dekker | unknown | talker/voices | unclear |
| nl: henri | – | unknown | unknown | talker/voices | unclear |

- **en: boris:** Name of a character or a device; rights to the name are possible. / Name einer Figur oder eines Geräts; Namensrechte sind möglich.
- **en: glados:** Name of a character or a device; rights to the name are possible. / Name einer Figur oder eines Geräts; Namensrechte sind möglich.
- **en: hal9000:** Name of a character or a device; rights to the name are possible. / Name einer Figur oder eines Geräts; Namensrechte sind möglich.

## Chess engines (package small) / Schachprogramme (Paket small)

| Component / Bestandteil | Version / Version | Author / Urheber | Licence / Lizenz | Source / Quelle | Status / Stand |
|---|---|---|---|---|---|
| Stockfish (a-stockf) | 16 | The Stockfish developers | GPL-3.0-or-later | https://github.com/official-stockfish/Stockfish | on record |
| Stockfish (NNUE/StockfishNN; x86_64 small: a-stockf) | 19 | The Stockfish developers | GPL-3.0-or-later | https://github.com/official-stockfish/Stockfish | on record |
| Stockfish net nn-5af11540bbfe.nnue | – | Stockfish | CC0-1.0 | https://github.com/official-stockfish/networks | on record |
| Leela Chess Zero (lc0) | 0.32.1 | The LCZero authors | GPL-3.0-or-later | https://github.com/LeelaChessZero/lc0 | likely |

- **Stockfish (a-stockf):** From release v4.4.1 of JohanSjoblom/picochess. Whether the binary was built unmodified is not checked. Source: tag sf_16. On x86_64 in the package large only; the package small has Stockfish 19 under this name there. / Aus dem Release v4.4.1 von JohanSjoblom/picochess. Ob die Datei unverändert gebaut wurde, ist nicht geprüft. Quelltext: Marke sf_16. Auf x86_64 nur im Paket large; das Paket small hat dort unter diesem Namen Stockfish 19.
- **Stockfish (NNUE/StockfishNN; x86_64 small: a-stockf):** From release v4.4.1 of JohanSjoblom/picochess. Whether the binary was built unmodified is not checked. Source: tag sf_19. / Aus dem Release v4.4.1 von JohanSjoblom/picochess. Ob die Datei unverändert gebaut wurde, ist nicht geprüft. Quelltext: Marke sf_19.
- **Leela Chess Zero (lc0):** Source: tag v0.32.1. The build settings are not known. / Quelltext: Marke v0.32.1. Die Einstellungen beim Bauen sind nicht bekannt.

## Nets for Lc0 / Netze für Lc0

| Component / Bestandteil | Version / Version | Author / Urheber | Licence / Lizenz | Source / Quelle | Status / Stand |
|---|---|---|---|---|---|
| Maia 1100–1900 | – | CSSLab (University of Toronto) | GPL-3.0 | https://github.com/CSSLab/maia-chess | likely |
| BadGyal 8 | – | dkappe | GPL-3.0 | https://github.com/dkappe/badgyal | likely |
| Maia3 | – | CSSLab | AGPL-3.0 | https://github.com/CSSLab/maia3 | likely |
| Other Lc0 nets (Maia 2200/2500, GoodGyal, EvilGyal, TinyGyal, MeanGirl, LD2, classic, elite_v2, 792013-192x15) | – | unknown | unknown | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | unclear |

- **Other Lc0 nets (Maia 2200/2500, GoodGyal, EvilGyal, TinyGyal, MeanGirl, LD2, classic, elite_v2, 792013-192x15):** 792013-192x15 is the default. / 792013-192x15 ist voreingestellt.

## Script engines / Skript-Engines

| Component / Bestandteil | Version / Version | Author / Urheber | Licence / Lizenz | Source / Quelle | Status / Stand |
|---|---|---|---|---|---|
| PyTuroChamp (adapt, bernstein, turing and others) | – | Martin Doege and contributors | public domain | https://github.com/mdoege/PyTuroChamp | likely |
| Sunfish | – | Thomas Ahle and contributors | GPL-3.0 | https://github.com/thomasahle/sunfish | on record |
| Feeks | – | Folkert van Heusden | Apache-2.0 | https://github.com/folkertvanheusden/Feeks | on record |
| Lua4chess (Sargon, GarboChess and others) | – | chessforeva and others | unknown | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | unclear |
| MacHack VI (Python), chess05 | – | unknown | unknown | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | unclear |

- **PyTuroChamp (adapt, bernstein, turing and others):** Font, pictures and games in the folder have no licence. The book Elo2400.bin in it is by Pascal Georges (Scid: ask the author). There are two statements on the book Elo2400.bin: Scid says to ask the authors, PyTuroChamp calls it GPL. / Schrift, Bilder und Partien im Ordner sind ohne Lizenz. Das beigelegte Buch Elo2400.bin stammt von Pascal Georges (Scid: Autor fragen). Zum Buch Elo2400.bin gibt es zwei Angaben: Scid verlangt, die Autoren zu fragen, PyTuroChamp nennt es GPL.

## Package large only / Nur im Paket large

| Component / Bestandteil | Version / Version | Author / Urheber | Licence / Lizenz | Source / Quelle | Status / Stand |
|---|---|---|---|---|---|
| Texel | 1.12 | Peter Österlund | GPL-3.0 | https://github.com/peterosterlund2/texel | likely |
| Patricia | 5.1 | Adam Kulju | MIT | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | likely |
| CT800 | 1.46 | Rasmus Althoff | GPL-3.0-or-later | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | on record |
| Dragontooth | 0.3 | Dylan Hunn | GPL-3.0 | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | likely |
| Rodent IV | 0.33 | Koziol, Maerz; Pablo Vazquez (Sungorus) | GPL-3.0 | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | likely |
| Fairy-Stockfish | 14 (aarch64), 220226 (x86_64) | Fabian Fichter | GPL-3.0 | https://github.com/fairy-stockfish/Fairy-Stockfish | likely |
| WyldChess | 20171120 | Manik Charan | GPL-3.0 | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | likely |
| Sayuri | 2018.05.23 | Hironori Ishibashi | MIT | https://github.com/MetalPhaeton/sayuri | on record |
| Floyd | 0.9 | Marcel van Kervinck | BSD-2-Clause | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | likely |
| Igel | 3.8.0 | Shcherbyna, Medvedev | GPL-3.0 | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | likely |
| Laser | 1.8 beta | Jeffrey and Michael An | GPL-3.0 | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | likely |
| McBrain | 9.9 | M. Byrne and others | GPL-3.0 | https://github.com/MichaelB7/Stockfish | likely |
| robocide | 0.4 | Daniel White | GPL-3.0 | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | likely |
| ShashChess | 42.1 | Andrea Manzo and others | GPL-3.0 | https://github.com/amchess/ShashChess | on record |
| Stash | 37.22 | Morgan Houppin | GPL-3.0 | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | likely |
| Vajolet2 | 3.2.0 | Marco Belli | GPL-3.0 | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | likely |
| Crystal | dev-20260226 | Stockfish derivative | GPL-3.0 | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | on record |
| Arasan | 26.1 | Jon Dart | MIT | https://github.com/jdart1/arasan-chess | likely |
| Wasp | 7.16 | John Stanback | MIT-style permission text; Fathom: MIT | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | on record |
| BlackDiamondNN, BluefishNN, HarmonNN, Honey, Oki-MaguroNN | – | Stockfish derivatives | unknown | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | unclear |
| zurichess "nidwalden" | – | Alexandru Moșoi | unknown | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | unclear |
| Galjoen 0.41.2 | – | Werner Taelemans | unknown | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | unclear |
| Rodent III 0.289 | – | Koziol | unknown | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | unclear |
| Saruman | – | Terry Bolt, Darragh and Conor Griffin | unknown | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | unclear |
| RubiChess 20240817 | – | Andreas Matthies | unknown | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | unclear |
| Stockfish DD (centaur) | – | Romstad, Costalba, Kiiski | unknown | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | unclear |
| fics | – | unknown | unknown | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | unclear |
| MAME for PicoChess (mess), plugins, artwork | 0.289 | MAMEdev; build: RandyR99; artwork: various | GPL (program); artwork mostly unstated | https://github.com/RandyR99/mame_for_picochess | unclear |
| ROMs of historic chess computers (10 in the package, not installed) | – | Richard Lang, Ed Schröder | not free software | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | restricted or conflicting |
| Rodent personalities, books and manuals | – | various; partly names of real players | unknown | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | unclear |
| Comments, PGN audio, sounds, fonts and other files of the large package | – | unknown | unknown | Release v4.4.1, https://github.com/JohanSjoblom/picochess/releases | unclear |

- **BlackDiamondNN, BluefishNN, HarmonNN, Honey, Oki-MaguroNN:** Derivatives of Stockfish (GPL) without a licence statement and without source. / Ableger von Stockfish (GPL) ohne Lizenzangabe und ohne Quelltext.
- **MAME for PicoChess (mess), plugins, artwork:** Only 83 of 304 layout files are marked CC0. / Nur 83 von 304 Layoutdateien tragen CC0.
- **ROMs of historic chess computers (10 in the package, not installed):** The permission on record of the authors was given for a different offer. The install scripts of this fork do not install the ROMs; who wants to use them fetches them on their own. / Die dokumentierte Erlaubnis der Autoren galt einem anderen Angebot. Die Installationsskripte des Forks installieren die ROMs nicht; wer sie nutzen will, holt sie selbst.

## Python packages / Python-Pakete

| Component / Bestandteil | Version / Version | Author / Urheber | Licence / Lizenz | Source / Quelle | Status / Stand |
|---|---|---|---|---|---|
| astral | 3.2 | Simon Kennedy | Apache-2.0 | https://pypi.org/project/astral/ | on record |
| asyncssh | 2.26.0 | Ron Frederick | EPL-2.0 OR GPL-2.0-or-later | https://pypi.org/project/asyncssh/ | on record |
| audiotsm | 0.1.2 | Muges | MIT | https://pypi.org/project/audiotsm/ | on record |
| blinker | 1.9.0 | Jason Kirtland | MIT | https://pypi.org/project/blinker/ | on record |
| bluepy | 1.3.0 | Ian Harvey | public domain; bluepy-helper (BlueZ) GPL-2.0-or-later | https://pypi.org/project/bluepy/ | on record |
| bumble | 0.0.236 | Google | Apache-2.0 | https://pypi.org/project/bumble/ | on record |
| certifi | 2026.11.20 | Kenneth Reitz | MPL-2.0 | https://pypi.org/project/certifi/ | on record |
| cffi | 2.1.1 | Armin Rigo, Maciej Fijalkowski | MIT-0 | https://pypi.org/project/cffi/ | on record |
| charset-normalizer | 3.5.3 | Ahmed R. Tahri | MIT | https://pypi.org/project/charset-normalizer/ | on record |
| chess | 1.11.2 | Niklas Fiekas | GPL-3.0-or-later | https://pypi.org/project/chess/ | on record |
| click | 8.5.1 | Pallets | BSD-3-Clause | https://pypi.org/project/click/ | on record |
| ConfigArgParse | 1.10.2 | bw2 | MIT | https://pypi.org/project/ConfigArgParse/ | on record |
| configobj | 5.0.9 | Rob Dennis, Eli Courtwright, Michael Foord, Nicola Larosa | BSD-3-Clause | https://pypi.org/project/configobj/ | on record |
| cryptography | 51.0.1 | The Python Cryptographic Authority and individual contributors | Apache-2.0 OR BSD-3-Clause | https://pypi.org/project/cryptography/ | on record |
| Flask | 3.1.3 | Pallets | BSD-3-Clause | https://pypi.org/project/Flask/ | on record |
| geographiclib | 2.2.1 | Charles Karney | MIT | https://pypi.org/project/geographiclib/ | on record |
| geopy | 2.5.0 | geopy authors | MIT | https://pypi.org/project/geopy/ | on record |
| gpiod | 2.6.0 | Bartosz Golaszewski | LGPL-2.1-or-later | https://pypi.org/project/gpiod/ | on record |
| idna | 3.22 | Kim Davies and contributors | BSD-3-Clause | https://pypi.org/project/idna/ | on record |
| importlib_resources | 7.1.0 | Barry Warsaw | Apache-2.0 | https://pypi.org/project/importlib-resources/ | on record |
| itsdangerous | 2.2.0 | Pallets | BSD | https://pypi.org/project/itsdangerous/ | on record |
| Jinja2 | 3.1.6 | Pallets | BSD | https://pypi.org/project/Jinja2/ | on record |
| libusb-package | 1.0.26.4 | Chris Reed; libusb: its authors | Apache-2.0; libusb LGPL-2.1-or-later | https://pypi.org/project/libusb-package/ | on record |
| libusb1 | 3.4.0 | Vincent Pelletier | LGPL-2.1-or-later | https://pypi.org/project/libusb1/ | on record |
| MarkupSafe | 3.0.4 | Pallets | BSD-3-Clause | https://pypi.org/project/MarkupSafe/ | on record |
| numpy | 2.4.6, 2.5.5 | NumPy Developers | BSD | https://pypi.org/project/numpy/ | on record |
| pip | 26.3.1 | The pip developers | MIT | https://pypi.org/project/pip/ | on record |
| platformdirs | 4.16.0 | The platformdirs developers | MIT | https://pypi.org/project/platformdirs/ | on record |
| prompt_toolkit | 3.0.53 | Jonathan Slenders | BSD-3-Clause | https://pypi.org/project/prompt-toolkit/ | on record |
| pycparser | 3.13 | Eli Bendersky | BSD-3-Clause | https://pypi.org/project/pycparser/ | on record |
| pyee | 16.1.2, 13.0.1 | Josh Holbrook | MIT | https://pypi.org/project/pyee/ | on record |
| pygame | 2.6.1 | pygame community | LGPL | https://pypi.org/project/pygame/ | on record |
| pygame-ce | 2.5.9 | pygame-ce community | LGPL | https://pypi.org/project/pygame-ce/ | on record |
| pyserial | 3.5 | Chris Liechti | BSD | https://pypi.org/project/pyserial/ | on record |
| pyserial-asyncio | 0.6 | pySerial-team | BSD | https://pypi.org/project/pyserial-asyncio/ | on record |
| python-pam | 2.1.3 | David Ford | MIT | https://pypi.org/project/python-pam/ | on record |
| pyusb | 1.3.1 | Wander Lairson Costa and PyUSB contributors | BSD-3-Clause | https://pypi.org/project/pyusb/ | on record |
| requests | 2.34.2 | Kenneth Reitz | Apache-2.0 | https://pypi.org/project/requests/ | on record |
| sounddevice | 0.5.6 | Matthias Geier | MIT | https://pypi.org/project/sounddevice/ | on record |
| soundfile | 0.14.0 | Bastian Bechtold | BSD-3-Clause | https://pypi.org/project/soundfile/ | on record |
| tornado | 6.6.2 | Facebook and the Tornado authors | Apache-2.0 | https://pypi.org/project/tornado/ | on record |
| typing_extensions | 4.16.0 | Guido van Rossum, Jukka Lehtosalo, Łukasz Langa, Michael Lee | PSF-2.0 | https://pypi.org/project/typing_extensions/ | on record |
| urllib3 | 2.8.1 | Andrey Petrov and contributors | MIT | https://pypi.org/project/urllib3/ | on record |
| wcwidth | 0.9.7 | Jeff Quast | MIT | https://pypi.org/project/wcwidth/ | on record |
| websockets | 17.4 | Aymeric Augustin and contributors | BSD-3-Clause | https://pypi.org/project/websockets/ | on record |
| Werkzeug | 3.1.9 | Pallets | BSD-3-Clause | https://pypi.org/project/Werkzeug/ | on record |

- **bumble:** Bluetooth part of the app board. It is in an environment of its own (appboard/venv), made by install-appboard.sh or by the appliance, with the packages that Bumble needs: importlib_resources, libusb-package, libusb1, platformdirs, prompt_toolkit, pyee, pyusb, wcwidth and websockets. / Bluetooth-Teil des App-Bretts. Liegt in einer eigenen Umgebung (appboard/venv), die install-appboard.sh oder die Appliance einrichtet, zusammen mit den Paketen, die Bumble braucht: importlib_resources, libusb-package, libusb1, platformdirs, prompt_toolkit, pyee, pyusb, wcwidth und websockets.
- **gpiod:** Contains libgpiod 2.3.2 (LGPL-2.1-or-later) and a header of the Linux kernel (GPL-2.0 with the exception for programs that call the kernel). / Enthält libgpiod 2.3.2 (LGPL-2.1-or-later) und eine Kopfdatei des Linux-Kernels (GPL-2.0 mit Ausnahme für Programme, die den Kernel aufrufen).
- **libusb-package:** Brings the library libusb (https://libusb.info). / Bringt die Bibliothek libusb mit (https://libusb.info).

## Operating system and other platforms / Betriebssystem und andere Plattformen

| Component / Bestandteil | Version / Version | Author / Urheber | Licence / Lizenz | Source / Quelle | Status / Stand |
|---|---|---|---|---|---|
| Debian and Raspberry Pi OS packages installed by the scripts | – | the respective authors | various free licences; on the device: /usr/share/doc/<package>/copyright | https://www.debian.org, https://archive.raspberrypi.com | likely |
| DejaVu Sans (fonts-dejavu-core, kiosk only) | 2.37 | Stepan Roh and others; Bitstream, Inc. | Bitstream Vera licence, changes public domain; on the device: /usr/share/doc/fonts-dejavu-core/copyright | https://dejavu-fonts.github.io | on record |
| Noto Color Emoji (fonts-noto-color-emoji, kiosk only) | – | Google Inc. | OFL-1.1 (font), Apache-2.0 (tools) | https://github.com/googlefonts/noto-emoji | on record |
| Libraries for x86_64, engine packs for Windows and macOS | – | various | unknown | see the install scripts | unclear |

- **Debian and Raspberry Pi OS packages installed by the scripts:** git, sox, unzip, wget, tcl/tk, telnet, i2c-tools, avahi, vorbis-tools, Python, PortAudio, libsndfile, SDL, PipeWire, labwc, Chromium and others. Not every package's licence was looked up, nor that of the Raspberry Pi firmware. / git, sox, unzip, wget, tcl/tk, telnet, i2c-tools, avahi, vorbis-tools, Python, PortAudio, libsndfile, SDL, PipeWire, labwc, Chromium und weitere. Nicht für jedes Paket wurde die Lizenz erhoben; auch die Firmware des Raspberry Pi nicht.
- **Libraries for x86_64, engine packs for Windows and macOS:** Not surveyed. The engines for x86_64 are listed with the engines; MAME has the same version there, the script engines are the same file; some personalities and books of Rodent III differ. macOS fetches Stockfish 19 from its makers with licence and source note. / Nicht erhoben. Die Engines für x86_64 stehen bei den Engines; MAME hat dort die gleiche Version, die Script-Engines sind dieselbe Datei; die Persönlichkeiten und Bücher von Rodent III weichen teilweise ab. macOS lädt Stockfish 19 vom Hersteller mit Lizenz und Quellhinweis.
