# Lichess direkt in PicoChess spielen

*English summary: this fork can play games on lichess.org straight from the
electronic board through the Lichess Board API. Put a personal API token with
the single scope `board:play` into `/opt/picochess/lichess.token`, open
`http://<your-pi>/lichess` and switch Lichess on. While it is on, every engine
in PicoChess is locked.*

Mit dieser Erweiterung spielst du auf [lichess.org](https://lichess.org) gegen
Menschen, direkt vom Brett aus. Es braucht dafür weder DGT LiveChess noch einen
zweiten Rechner. Die Züge des Gegners erscheinen wie sonst die Züge der Engine
auf der Uhr und werden angesagt, die Bedenkzeit auf der Uhr kommt vom
Lichess-Server.

## Was du brauchst

- Den Pi mit Internetverbindung.
- Ein normales Lichess-Konto. PicoChess benutzt die Board-Schnittstelle für
  elektronische Bretter. Die Bot-Schnittstelle wird nie angesprochen; ein
  Bot-Konto lehnt PicoChess ab.
- Ein persönliches Zugangs-Token von Lichess (einmalig, siehe unten).

## Einmalig: Token anlegen und auf dem Pi ablegen

1. Am Rechner oder Handy bei Lichess anmelden und diese Seite öffnen:
   <https://lichess.org/account/oauth/token/create?scopes[]=board:play&description=PicoChess>
2. Es darf nur **ein** Recht angehakt sein: „Partien mit der Brett-API spielen"
   (`board:play`). Token erzeugen. Lichess zeigt es nur dieses eine Mal an.
3. Auf dem Pi anmelden (per SSH, als der Benutzer, mit dem PicoChess
   installiert wurde) und das Token in eine eigene Datei schreiben:

   ```sh
   cd /opt/picochess
   nano lichess.token      # Token einfügen, mit Strg+O speichern, mit Strg+X beenden
   chmod 600 lichess.token
   ```

Das Token ist ein Passwort für dein Konto. Es gehört nur in diese Datei, nicht
in `picochess.ini`, nicht in ein Git-Repository und nicht in einen Chat.
PicoChess schreibt es in kein Protokoll und zeigt es auf keiner Seite an. Die
Datei steht in `.gitignore` und bleibt bei Updates erhalten. Wenn das Token in
falsche Hände geraten sein könnte, lösche es bei Lichess unter
<https://lichess.org/account/oauth/token> und lege ein neues an.

Ein anderer Ablageort geht mit `lichess-token-file = /pfad/zur/datei` in
`picochess.ini`.

## Einschalten

- Im Handy-Browser `http://<Name-oder-Adresse-des-Pi>/lichess` öffnen und
  „Einschalten" tippen. Die Seite ist auch über das Menü der Weboberfläche
  erreichbar (System, dann „Lichess").
- Oder dauerhaft: `lichess = true` in `picochess.ini`. Dann ist Lichess nach
  jedem Start eingeschaltet, und eine laufende Partie wird nach einem Neustart
  wieder aufgenommen.

Einschalten geht nur im normalen Spielmodus mit einer gewöhnlichen
Schach-Engine (nicht mit einer Retro-Emulation und nicht im PGN-Modus). Die Uhr
zeigt „Lichess".

## Spielen

- **Gegner suchen:** auf der Seite eine Bedenkzeit antippen (10+0, 10+5, 15+10,
  30+0, 30+20), wahlweise gewertet.
- **Oder in der Lichess-App:** dort eine Partie starten oder eine
  Herausforderung annehmen. PicoChess übernimmt jede laufende Partie des Kontos
  von selbst.
- Lichess erlaubt elektronischen Brettern nur Rapid, klassische Partien und
  Fernschach. Blitz geht nur bei direkten Herausforderungen und gegen den
  Lichess-Computer. Schnellere Partien übernimmt PicoChess nicht
  ([Regel bei Lichess](https://lichess.org/page/eboards)).
- Zu Partiebeginn sagt PicoChess die Namen an und stellt die Farbe ein. Hast du
  Schwarz, kommt der erste Zug des Gegners von selbst.
- Du ziehst auf dem Brett. Den Zug des Gegners zeigt die Uhr; führe ihn auf dem
  Brett aus, danach läuft deine Zeit.
- **Uhr:** Maßgeblich ist die Zeit des Lichess-Servers. PicoChess stellt die
  Uhr bei jedem Zug auf die Serverzeit. Wie bei Lichess beginnt die Zeit erst
  zu laufen, wenn beide ihren ersten Zug gemacht haben.
- **Remis, Aufgabe, Zugrücknahme:** über die Knöpfe auf der Seite. Ein
  Remisangebot des Gegners erscheint dort und auf der Uhr, eine Rücknahmebitte
  auf der Seite. Vor dem zweiten Zug heißt der Knopf „Partie abbrechen".
- Das Partieende meldet PicoChess wie gewohnt. Die Partie wird als PGN mit den
  Namen beider Spieler und dem Link zur Lichess-Partie gespeichert.

Zum normalen Spiel gegen die Engine zurück: auf der Seite „Ausschalten". Das
geht erst, wenn die Lichess-Partie beendet ist.

## Keine Engine-Hilfe

Hilfe durch ein Schachprogramm ist bei Lichess gegen Menschen verboten und
kann das Konto kosten. Solange Lichess eingeschaltet ist, sperrt PicoChess
deshalb alles, was helfen könnte:

- keine Engine-Suche und keine Analyse, weder von der gewählten Engine noch
  von den Tutor-Engines (die Sperre sitzt an der Stelle, an der PicoChess
  Engines überhaupt rechnen lässt),
- kein Tutor, kein Coach, keine Bewertung, keine Tipps, keine Eröffnungsnamen,
- keine Buchzüge, weder auf der Uhr noch in der Weboberfläche,
- keine Stockfish-Analyse und keine Datenbankabfrage im Browser,
- kein Wechsel der Engine, des Spielmodus oder der Stellung, keine Zugrücknahme
  am Server vorbei.

Die Sperre gilt ab dem Einschalten, auch wenn gerade keine Partie läuft.

## Grenzen dieser Fassung

- Nur Standardschach. Varianten und Partien, die nicht aus der Grundstellung
  beginnen, werden nicht übernommen.
- Herausforderungen nimmst du in der Lichess-App an, nicht in PicoChess.
- Im Menü der DGT-Uhr gibt es keinen Lichess-Eintrag. Geschaltet wird über die
  Seite oder über `lichess = true`.
- Geprüft wurde gegen einen nachgebauten Lichess-Server mit PicoChess ohne
  angeschlossenes Brett (Züge über die Weboberfläche). Am echten DGT-Brett mit
  DGT 3000 und gegen den echten Lichess-Server ist diese Fassung noch nicht
  erprobt. Für den ersten Versuch empfiehlt sich eine ungewertete Partie.

## Wenn etwas nicht geht

| Anzeige | Bedeutung |
| --- | --- |
| „no Lichess token found" | Die Datei `lichess.token` fehlt, ist leer oder für PicoChess nicht lesbar. |
| „login error" / „token rejected" | Lichess lehnt das Token ab. Neues Token mit dem Recht `board:play` anlegen. |
| „too fast" | Die Partie ist für die Brett-Schnittstelle zu schnell (Blitz oder Bullet). |
| „variant" | Keine Standardpartie aus der Grundstellung. |
| „move error" | Lichess hat einen Zug abgelehnt; PicoChess stellt die Stellung des Servers wieder her. |
| „finish the Lichess game first" | Ausschalten geht erst nach Partieende. |

Bei Verbindungsabbrüchen versucht PicoChess es von selbst erneut und gleicht
danach Stellung und Uhr mit dem Server ab. Einzelheiten stehen im Protokoll
von PicoChess (`/opt/picochess/logs/`), Suchwort `lichess`.

## Lizenz

PicoChess steht unter der GNU General Public License, Version 3 oder später.
Die Lichess-Erweiterung ist eine Änderung dieses Forks und steht unter
derselben Lizenz. Welche Dateien geändert wurden, steht in
[`FORK-CHANGES.md`](../FORK-CHANGES.md).
