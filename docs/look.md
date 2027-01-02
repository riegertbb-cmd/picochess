# Die Webseite: Aussehen, Tasten und Menü

*English summary: the web pages have two looks. "Ivory and Black" is the default: two big clocks, the last move in
words, large keys with labels, a menu like a chess board, and on a PC a layout of its own with the menu at the side.
The original look is still there: menu Display > Look, or `web-look = classic` in `picochess.ini`. Both have keys for
a new game (with the choice of the colour), a draw offer and resigning, and ask before a game ends. Without the
electronic board that is set, the page asks whether to play on the screen instead. "Ivory and Black"
needs a browser from 2024 or later; an older one gets the classic page.*

Die Hauptseite von PicoChess gibt es in zwei Aussehen. „Elfenbein und Schwarz“ ist voreingestellt: zwei große Uhren,
der letzte Zug in Worten, große beschriftete Tasten, mit eigenen Anordnungen für das 7-Zoll-Display, das Handy und den
PC. Die Schachuhr und die Seiten für Lichess, App-Brett, Netzwerk, Updates und Lizenzen erscheinen im selben Aussehen.
„Klassisch“ ist das Aussehen des ursprünglichen PicoChess.

> **Stand der Prüfung:** Erprobt im Browser Chromium auf dem PC in acht Bildschirmgrößen, mit einem nachgebauten
> DGT-Brett samt Uhr und einem nachgebauten Lichess-Server. Auf dem Touch Display 2, mit einem echten Brett und auf dem
> iPad ist es noch nicht gelaufen.

## Umschalten

Im Menü unter **Anzeige > Aussehen**. Die Seite lädt danach einmal neu. Zurück geht es an derselben Stelle. Die Wahl
gilt für alle Geräte, die diese PicoChess-Seite öffnen, und steht als `web-look = ivory` oder `web-look = classic`
in der `picochess.ini`. Mit dem Aussehen wechselt auch die Brettfarbe, beim Zurückschalten auf Naturholz; eine
andere Brettfarbe kannst du danach trotzdem wählen.

Bis Dezember 2026 war „Klassisch“ voreingestellt. Wer nie etwas gewählt hat, sieht nach dem Update „Elfenbein und
Schwarz“, auch auf einem Brett in Naturholz; eine andere Brettfarbe bleibt.

## Partie beginnen und beenden

Drei Tasten stehen in beiden Aussehen auf der Partieseite, dieselben Befehle auch im Menü unter **Partie**:

- **Neue Partie:** Du wählst Weiß, Schwarz oder Zufall und siehst Gegner und Bedenkzeit; „Ändern“ führt zur
  jeweiligen Menüseite und nach der Auswahl oder mit „Zurück“ wieder in diese Frage; die Farbe bleibt gewählt. Lädt die
  neue Engine noch, wartet „Partie starten“, bis sie bereit ist. Mit Schwarz eröffnet die Engine, sobald die Figuren auf dem elektronischen Brett in der
  Grundstellung stehen, und das Brett auf der Seite dreht sich um. Stellst du die Figuren später ohne diese Taste
  neu auf, hast du wie gewohnt Weiß. „Gegen Menschen (Lichess)“ führt zur Lichess-Seite.
- **Remis:** Gegen eine Engine entscheidet sie nach der Bewertung bei ihrem letzten Zug. Sie nimmt an, wenn sie um
  mindestens anderthalb Bauern schlechter steht, ab dem 30. Zug auch, wenn die Stellung ausgeglichen ist oder sie
  schlechter steht. Sonst erscheint „Remis abgelehnt“, und die Partie geht weiter. Alte Schachcomputer und Engines,
  die keine Bewertung mitteilen, lehnen immer ab. Werden beide Seiten am Brett gezogen (Analyse, Partie zu zweit und
  Ähnliches), fragt die Seite, ob beide einverstanden sind.
- **Aufgeben:** beendet die Partie als verloren. Werden beide Seiten am Brett gezogen, fragt die Seite, wer aufgibt.

Alles, was eine Partie beendet, fragt vorher nach. Vorausgewählt ist „Weiterspielen“, und die erste halbe Sekunde nimmt
die Frage keine Antwort an, damit ein doppeltes Tippen nichts auslöst. Endet die Partie inzwischen von selbst,
verschwindet die Frage. Steht das Ergebnis fest, sind Remis, Aufgeben und die Uhr gesperrt, bis eine neue Partie beginnt
oder du einen Zug zurücknimmst.

**Deine Figuren stehen unten:** In Partien gegen eine Engine und auf Lichess drehen alle geöffneten Seiten das Brett,
sobald deine Farbe wechselt, und beim Öffnen gleich richtig, auch wenn du Schwarz hast. Von Hand gedreht bleibt es, bis
sie das nächste Mal wechselt. Wer lieber immer Weiß unten sieht, stellt unter **Anzeige > Unten stehen** „Immer Weiß“ ein
(`player-below = False`). Das gilt für alle Geräte und nur für die Ansicht auf der Seite, nicht für das elektronische
Brett.

**In einer Lichess-Partie** gehen Remis und Aufgeben an Lichess (vor dem zweiten Zug heißt es „Partie abbrechen“).
Bietet dein Gegner Remis an, steht das im blauen Streifen, die Taste „Remis“ ist blau und fragt, ob du annimmst. Die Brettseite zeigt dann nur Lichess,
mit „Gegner suchen“ und der roten Taste „Lichess aus“ ([Anleitung](lichess.md#die-brettseite-solange-lichess-an-ist)). Solange eine Schach-App das Brett benutzt, gehört die
Partie der [App](appboard.md).

## Ohne Brett am Bildschirm spielen

Ist ein elektronisches Brett eingestellt, zählen seine Züge; auf der Seite lässt sich dann nur etwas ausprobieren. Ist
das Brett nicht verbunden, fragt die Seite, sobald du einen Zug machst oder „Neue Partie“ wählst:

- **Am Bildschirm spielen:** Ab jetzt zählen die Züge der Seite, und der Zug, den du gerade gemacht hast, gilt gleich.
  Der eingestellte Brett-Typ bleibt, ein Neustart ist nicht nötig.
- **Verbindung neu aufbauen** (nur DGT-Brett): sucht das Brett noch einmal.
- **Nur ausprobieren:** Die Engine antwortet nicht. Beim nächsten Zug aus der laufenden Stellung fragt die Seite wieder.
- **Zurück:** Die Figur geht zurück, ebenso wenn du neben die Frage tippst.

Fällt das Brett mitten in einer Partie aus, fragt die Seite nach einigen Sekunden von selbst: warten, neu verbinden, am
Bildschirm weiterspielen oder aufgeben. Ein Zug der Engine, der noch auf dem Brett auszuführen war, ist dann schon gemacht.

Ist das Brett wieder da, wechselt nichts von selbst. Die Seite fragt, und „Aufs Brett wechseln“ zeigt dir, welche Figuren
noch anders stehen. Das Aufstellen kostet keine Bedenkzeit. Stehen alle wie in der Partie, zählt wieder das Brett.
Später geht das in der Frage zu „Neue Partie“, in der Zeile „Deine Züge“. Das Novag Citrine führt selbst Buch und kann
nicht in eine laufende Partie einsteigen. Nach einem Neustart von PicoChess zählt immer das Brett. Ist keine Seite
geöffnet und jemand zieht am Brett, zählt es auch ohne Frage.

Solange das Brett verbunden ist, kann niemand am Bildschirm ziehen. Spielst du am Bildschirm, zählen nur die Züge deines
Geräts. Andere Geräte sehen zu und können anfragen, siehe [Wer die Partie steuert](accounts.md#wer-die-partie-steuert).

**Der Ton ist dabei von selbst an.** Spielst du am Bildschirm deines Handys oder PCs gegen die Engine, spricht dieses Gerät, und
der Schachcomputer schweigt solange, damit nichts doppelt zu hören ist. Der Ton-Knopf schaltet es aus; dann spricht wieder der
Schachcomputer, und dieser Browser merkt sich das auch für die nächsten Partien. Tippst du in einer eigenen Partie wieder auf
den Knopf, gilt die Voreinstellung wie zuvor. Manche Browser erlauben den Ton erst nach dem ersten Tippen auf die Seite; bis
dahin zeigt der Knopf „aus“. Von selbst spricht die Seite nur, solange sie zu sehen ist: Sperrst du das Handy, wechselst du die
App oder den Tab, spricht nach wenigen Sekunden wieder der Schachcomputer, und die Seite wieder, sobald du sie vor dir hast.
iPhone, iPad und Safari können die Aufnahmen erst ab Version 18.4 abspielen; auf älteren spricht weiter der Schachcomputer, der
Ton-Knopf bleibt dort aus, und ein kurzer Hinweis sagt den Grund. Wer nur zuschaut, hört nichts, solange er den Ton nicht selbst
einschaltet. Am elektronischen Brett, am Display, auf Lichess und im Trainer bleibt alles wie bisher. Ist als Stimme „stumm“
gewählt, beginnt keine Seite von selbst zu sprechen.

**Mit Weiß am Bildschirm läuft deine Uhr ab „Partie starten“**, auch wenn als Brett-Typ „Keines“ eingestellt ist.
Öffnen oder Neuladen der Seite und ein Neustart von PicoChess starten sie nicht. Mit einem elektronischen Brett beginnt die
Zeit wie bisher mit dem ersten Zug.

> **Stand der Prüfung:** Mit dem echten Programm und nachgebauten Brettern erprobt (DGT, Chessnut, Certabo, Citrine), nicht
> mit echten.

## Einstellungen im Menü

Das Menü schließt sich nach einer Auswahl erst, wenn PicoChess sie angenommen hat. Lehnt es sie ab, bleibt das Menü offen,
ein roter Streifen sagt warum, und markiert ist wieder, was wirklich gilt. Auf einem Gerät ohne Anmeldung steht schon
vorher unter der Kopfzeile, dass Einstellungen erst nach dem Anmelden zu ändern sind; siehe
[accounts.md](accounts.md). Läuft gerade Lichess, eine Lektion oder eine Schach-App, steht dort, was so lange ruht.

Die Tasten der Partieseite und die Felder unter **Partie** tun dasselbe und sind gleichzeitig gesperrt. Was an der Uhr oder
auf einem anderen Gerät geändert wird, zeigt das Menü beim Öffnen und auch, während es offen ist.

## Partieseite

- **Uhren:** Oben die Seite, die auf dem Brett oben steht, unten die andere. Wer am Zug ist, trägt das blaue Schild.
  Ein Tipp auf den eigenen Namen (mit dem kleinen Kopf davor) öffnet ein Feld zum Abmelden, zum Anmelden und zur Seite
  „Benutzer“. Die Uhr läuft dabei weiter.
- **Uhr mit Zeigern:** Unter **Anzeige > Uhr mit Zeigern** werden aus den Ziffern zwei Zifferblätter mit Fähnchen, siehe
  [unten](#uhr-mit-zeigern).
- **Blauer Streifen:** der letzte Zug in Worten und groß in Kurzschrift, dazu alles, was die Uhr sonst meldet.
  Schaust du dir eine frühere Stellung oder eine Partie aus der Liste an, steht dort der Knopf zurück zur
  aktuellen. Ein angesagter Zug der Engine bleibt stehen, bis er auf dem Brett ausgeführt ist.
- **Falsche Figur:** Steht auf dem elektronischen Brett etwas falsch, zeigen Brett und Streifen, wohin es gehört, siehe
  [Aufstellhilfe](board-hints.md).
- **Obere Tasten, zum Spielen:** Zug zurück, Tipp, Bewertung, Seite wechseln, Pause (oder Start, Weiter, „Zieh jetzt“, „Anderer
  Zug“, je nachdem, was gerade geht).
- **Untere Tasten:** Neue Partie, Remis, Aufgeben, Verlauf, Menü. Ist die Partie zu Ende, wird „Neue Partie“ blau.

**Verlauf** zeigt neben dem Brett die Züge zum Blättern, die Analyse, den Beobachter, das Buch und die Partien; die
Uhren und der blaue Streifen bleiben klein darüber stehen. Dieselbe Taste heißt dann **Uhren** und führt zurück.

**Am PC** (Maus, Fenster ab 1100 x 560 Punkten) steht das Menü links am Rand, und Züge und Analyse sind immer zu sehen.
Verlauf und Menü als Tasten entfallen dort. Das eigene Display eines Schachcomputers zeigt immer die Anordnung für
Finger, auch wenn eine Maus angeschlossen ist.

## Uhr mit Zeigern

**Menü > Anzeige > Uhr mit Zeigern** kennt drei Möglichkeiten: Ziffern (so ist es ausgeliefert), Zeiger und Ziffern, nur
Zeiger. In der `picochess.ini` heißt es `web-clock = digits`, `hands` oder `hands-only`. Die Wahl gilt für alle Geräte.

- Die beiden Uhren stehen nebeneinander wie bei einer echten Schachuhr. Auf dem Display und am PC stehen sie neben dem
  Brett, am hochkant gehaltenen Handy über dem Brett. Der blaue Streifen liegt immer direkt darunter.
- Die Uhr, die läuft, hat einen blauen Ring, und ihr Stern dreht sich jede Sekunde weiter. Um 6 Uhr ist die Zeit um. In den
  letzten fünf Minuten davor hebt der große Zeiger das Fähnchen. Es fällt, wenn die Zeit um ist, und der Ring wird rot.
- Zeiger gibt es nur bei einer festen Zeit für die ganze Partie, zum Beispiel 15 Minuten. Mit Zuschlag je Zug, einer Zeit
  je Zug oder einer Zugzahl bleiben die Ziffern, weil die Zeiger sonst zurückspringen müssten.
- In der Ansicht **Verlauf** stehen auf Display und Handy die Ziffern, weil dort kein Platz ist.
- **Töne der Uhr mit Zeigern:** Gong bei Zeitablauf (so ist es ausgeliefert), Ticken, beides oder keins, in der
  `picochess.ini` `web-clock-sounds = gong`, `tick`, `both` oder `off`. Die Töne kommen aus dem Schachcomputer, nie aus dem
  Handy, auch wenn sonst nur das Handy spricht. Lautstärke, Art des Gongs und Verzögerung des Sterns sind die der
  [Schachuhr](chessclock.md); ist der Gong dort aus, erklingt hier der volle. In Partien auf Lichess gibt es keinen Gong.
  Fähnchen, roter Ring und Gong kommen zusammen, und erst, wenn die Zeit wirklich um ist.
- Wie bisher endet die Partie gegen PicoChess nicht von selbst, wenn eine Zeit um ist: Die Uhr hält an, und du kannst
  weiterspielen.
- Das Aussehen „Klassisch“ zeigt immer Ziffern.

## Menü

Alle Bereiche liegen als sechzehn Felder eines Schachbretts nebeneinander: was zur Partie gehört, die Schachuhr für
zwei, der [Schachtrainer](trainer.md), Lichess und das App-Brett, dann Ton, Anzeige, Netzwerk, System und
Ausschalten. Das Handbuch ist eine Taste oben, neben **Uhrmenü**. Unterseiten mit bis zu
sechzehn Einträgen passen ohne Blättern auf das Display. **Uhrmenü** öffnet das Menü der DGT-Uhr: Der Streifen zeigt
dann den Eintrag, und statt der gewohnten Tasten stehen dort Zurück, Voriges, Nächstes und OK.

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

## Bildschirm an lassen

Auf einem Handy oder PC geht der Bildschirm während einer laufenden Partie nicht aus, solange die Seite zu sehen ist. Das
lässt sich je Gerät unter **Anzeige > Bildschirm bleibt in der Partie an** abschalten und endet nach einer Stunde ohne Zug
und ohne Berührung. In Firefox, Chrome und Edge geht das ohne HTTPS mit einem unsichtbaren Video, in Safari und auf iPhone
und iPad erst mit HTTPS.

## Browser

Das Aussehen „Elfenbein und Schwarz“ braucht Chrome oder Edge ab Version 108, Safari ab 16 oder Firefox ab 121. Ein
älterer Browser bekommt die Hauptseite von selbst in „Klassisch“, auch unter der Adresse `/?look=classic`.
