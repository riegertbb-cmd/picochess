# Aussehen „Elfenbein und Schwarz“

*English summary: the main web page has a second look with two big clocks, the last move in words, large keys with
labels, and a menu that looks like a chess board. The chess clock and the pages for Lichess, chess apps, updates
and licences follow it. Choose it in the menu under Display > Look, or with
`web-look = ivory` in `picochess.ini`. The original look stays the default. Needs a browser from 2024 or later.*

Die Hauptseite von PicoChess gibt es in zwei Aussehen. „Klassisch“ ist das gewohnte und bleibt voreingestellt.
„Elfenbein und Schwarz“ ist für das 7-Zoll-Display, das Handy und den PC neu gezeichnet: zwei große Uhren, der
letzte Zug in Worten, große beschriftete Tasten. Die Schachuhr und die Seiten für Lichess, App-Brett, Updates und
Lizenzen erscheinen im selben Aussehen.

> **Stand der Prüfung:** Erprobt im Browser Chromium auf dem PC in acht Bildschirmgrößen und ohne elektronisches
> Brett. Auf dem Touch Display 2, mit einem echten Brett und auf dem iPad ist es noch nicht gelaufen.

## Umschalten

Im Menü unter **Anzeige > Aussehen**. Die Seite lädt danach einmal neu. Zurück geht es an derselben Stelle. Die Wahl
gilt für alle Geräte, die diese PicoChess-Seite öffnen, und steht als `web-look = classic` oder `web-look = ivory`
in der `picochess.ini`. Mit dem Aussehen wechselt auch die Brettfarbe, beim Zurückschalten auf Naturholz; eine
andere Brettfarbe kannst du danach trotzdem wählen.

## Partieseite

- **Uhren:** Oben die Seite, die auf dem Brett oben steht, unten die andere. Wer am Zug ist, trägt das blaue Schild.
- **Blauer Streifen:** der letzte Zug in Worten und groß in Kurzschrift, dazu alles, was die Uhr sonst meldet.
  Schaust du dir eine frühere Stellung oder eine Partie aus der Liste an, steht dort der Knopf zurück zur
  aktuellen. Ein angesagter Zug der Engine bleibt stehen, bis er auf dem Brett ausgeführt ist.
- **Falsche Figur:** Steht auf dem elektronischen Brett etwas falsch, zeigen Brett und Streifen, wohin es gehört, siehe
  [Aufstellhilfe](board-hints.md).
- **Bewertung** und **Seiten** stehen bei den Uhren.
- **Tasten:** Tipp, Pause (oder Start, Weiter, „Zieh jetzt“, „Anderer Zug“, je nachdem, was gerade geht), Zug zurück,
  Verlauf, Menü.

**Verlauf** zeigt neben dem Brett die Züge zum Blättern, die Analyse, den Beobachter, das Buch und die Partien; die
Uhren und der blaue Streifen bleiben klein darüber stehen. Dieselbe Taste heißt dann **Uhren** und führt zurück.

## Menü

Alle Bereiche liegen als Felder eines Schachbretts nebeneinander, auch die Schachuhr für zwei, Lichess und das
App-Brett. **Uhrmenü** öffnet das Menü der DGT-Uhr: Der Streifen zeigt dann den Eintrag, und statt der gewohnten
Tasten stehen dort Zurück, Voriges, Nächstes und OK.

## Schachuhr und die übrigen Seiten

- **Schachuhr:** Die Hälfte von Weiß ist elfenbein, die von Schwarz schwarz, auch wenn die Seiten getauscht sind.
  Wer am Zug ist, hat oben ein blaues Band und einen blauen Rahmen, bei der Uhr mit Zeigern einen blauen Ring und
  ein blaues Schild. Bei der digitalen Uhr wird die Seite in den letzten zehn Sekunden und nach Ablauf rot, bei der
  Uhr mit Zeigern erst nach Ablauf der Ring und das Schild (abschaltbar). „Pause“ steht in der Mitte unten; die
  Hälften selbst sind zum Drücken da. Wie die Uhr rechnet, tickt und klingt, ändert das Aussehen nicht,
  siehe [Schachuhr](chessclock.md).
- **Lichess, App-Brett, Updates, Lizenzen:** Oben im blauen Streifen führt eine Taste zurück zum Brett. Darunter
  steht auf Schwarz, was gerade ist, und auf Elfenbein, was du tun kannst.
- Auf einem Gerät mit eigenem Display ([Appliance](appliance.md)) gehören dazu auch das Bild beim Start, die
  Bildschirmtastatur und der Hinweis auf ein Update.

## Browser

Die Seite braucht Chrome oder Edge ab Version 108, Safari ab 16 oder Firefox ab 121. Mit einem älteren Browser
nimm „Klassisch“.
