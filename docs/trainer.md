# Schachtrainer: Lektionen am Brett

*English summary: the chess trainer runs lessons with small tasks. A task with at most eight pieces is set up and solved
on the electronic board, the others on the display. While a lesson runs, the game of PicoChess rests untouched: no
engine works, the clock stands, and nothing the pieces show is a move, a takeback or a new game. At the end the board
view shows how to put the pieces back. The page `/trainer` (menu > Trainer) picks or creates a player, lists the
lessons and runs them, on the display of the device and in any browser.*

Der Schachtrainer lässt Lektionen mit kleinen Aufgaben ablaufen: „Zieh den Turm in zwei Zügen nach h8", „Welche Felder
erreicht der Springer?", „Setze matt". Die Lektionen liegen im Ordner `lektionen/`.

> **Stand:** Erprobt ist alles mit nachgebauten Brettern, also mit Programmen, die dieselben Daten schicken wie ein
> Brett. Mit einem echten Brett, einer echten Uhr und dem echten Display ist es noch nicht gelaufen.

## Die Seite

Du findest sie im Menü unter **Trainer** oder unter der Adresse `/trainer`. Auf einem Handy oder PC meldest du dich dafür mit
deinem Namen und Passwort an, siehe [accounts.md](accounts.md).

- **Wer übt?** Tippe auf **Gast** oder auf deinen Namen. **Neu** legt einen Spieler an: Name, Bild und Stufe (Kinder,
  Jugendliche oder Erwachsene). Wer das darf, stellt ein Verwalter ein, siehe [accounts.md](accounts.md). Die Stufe wählt die Texte der Lektionen. **Ändern** und **Löschen** stehen unter dem
  gewählten Spieler.
- **Welche Lektion?** **Anfangen** beginnt bei der ersten Aufgabe, **Weitermachen** bei der ersten ungelösten.
  **Aufgaben** zeigt alle Aufgaben einzeln, die gelösten mit grünem Rand.
- **Eine Aufgabe** zeigt das Brett, den Auftrag und die Tasten **Tipp**, **Lösung** und, nach einem Versuch,
  **Nochmal**. Jeder Tipp verrät etwas mehr. Vor dem Zeigen der Lösung wird nachgefragt. Braucht sie
  mehrere Züge, steht der Weg der Reihe nach unter dem Auftrag.
- **× Beenden** führt aus dem Trainer. Sind Figuren zurückzustellen, fragt die Seite, ob zur Partie, zu einer neuen
  Partie oder sofort. **Lektionen** zeigt die Liste, ohne die Lektion zu beenden.
- Auf der Hauptseite steht während einer Lektion **Zum Trainer**. Neue Partie, Remis und Aufgeben sagen dann, warum nichts geschieht,
  und führen ebenfalls zum Trainer.

## Spieler löschen

**In den Papierkorb** hebt den Spieler sieben Tage lang auf, dann wird er endgültig entfernt. Der Papierkorb wird nur
geleert, wenn der Computer seine Uhr mit dem Netz abgeglichen hat: Ein Raspberry Pi hat keine eigene Uhr und könnte
sonst zu früh löschen. **Sofort und für immer** fragt noch einmal nach und lässt dann nichts
zurück. Wer gerade übt, lässt sich nicht löschen.

Wie viele Spieler es geben kann, steht in `picochess.ini` unter `trainer-max-players` (ab Werk 256, höchstens 1024).

## Was mit der laufenden Partie geschieht

Beginnt eine Lektion, **ruht die Partie von PicoChess**. Sie bleibt genau so, wie sie war.

- Keine Engine rechnet, kein Tutor hilft, die Uhr steht.
- Was du auf dem Brett aufstellst, ist für PicoChess kein Zug, keine Rücknahme und keine neue Partie. Auch die
  Grundstellung löst nichts aus, und zwei Damen in der Mitte schalten nichts ab.
- Die Hauptseite nimmt in dieser Zeit keine Züge und keine neue Partie an. Die Uhr zeigt „Trainer", wenn du es an ihr
  versuchst.
- Lichess, eine Schach-App am Brett und die Partie zu zweit an der Schachuhr lassen sich nicht einschalten, solange der
  Trainer das Brett hat. Umgekehrt beginnt keine Lektion, solange eines davon läuft.

Eine Lektion beginnt auch nicht, solange PicoChess gerade rechnet, solange sein letzter Zug noch nicht auf dem Brett
ausgeführt ist oder solange es auf eine Stellung wartet. Führe erst den Zug aus, dann geht es. Das gilt auch für die
ersten Sekunden nach deinem eigenen Zug: PicoChess übernimmt ihn gerade und antwortet gleich.

Ist eine Partie zu zweit an der Schachuhr zu Ende und ihre Figuren stehen noch, übernimmt der Trainer die Figuren von
dort. Während die beiden noch spielen, beginnt keine Lektion.

## Am Brett oder am Display

Eine Aufgabe mit höchstens acht Figuren wird **auf dem Brett** aufgebaut und gelöst. Alle anderen, und alle Fragen
(„Welche Felder …?", „Ist das Matt?"), löst du **am Display**. Mit „Am Display weiter" kannst du auch eine Brettaufgabe
dort lösen.

1. **Aufstellen.** Die Brettansicht zeigt, welche Figur weg muss (rot) und wohin eine gehört (grün gestrichelt), und
   zählt die Handgriffe. Steht alles, sagt der Trainer „Du bist dran".
2. **Ziehen.** Zieh auf dem Brett. Der Trainer wartet, bis die Figuren kurz stillstehen. Eine Figur in der Hand ist
   kein Fehler, auch nicht die geschlagene Figur, die du zuerst wegnimmst.
3. **Rückmeldung.** Ein richtiger Zug zählt. Ein verbotener Zug wird erklärt („Der Turm springt nicht über Figuren"),
   und die Brettansicht zeigt, wie die Figuren zurück gehören. Ein erlaubter Zug, der nicht gefragt war, kostet nichts.
4. **Hilfe in Stufen.** Erst die Idee, dann die Figur, dann das Feld, zuletzt die Lösung.

Der Trainer weiß nicht, auf welcher Seite des Bretts du sitzt. Baust du eine Aufgabe von der anderen Seite auf, fragt
er: „Sitzt du auf der anderen Seite des Bretts?" Mit „Ja" liest er das Brett von da an andersherum, auch in den
nächsten Aufgaben. Mit „Nein" bleibt alles, und die Brettansicht zeigt, wohin die Figuren gehören. Hast du dich
vertippt, bau die nächste Aufgabe einfach so auf, wie du wirklich sitzt. Dann fragt der Trainer noch einmal.

Bei der Umwandlung eines Bauern nimmst du am Brett die neue Figur. Am Display fragt der Trainer, welche es sein soll.

## Welche Bretter

| Brett | Aufgaben am Brett |
| --- | --- |
| DGT, Chessnut, Millennium (ChessLink), iChessOne, Certabo | ja |
| Certabo Sentio | nein, alles am Display: Das Brett kennt nur besetzte Felder. |
| Novag Citrine, Saitek OSA, ohne Brett | nein, alles am Display: Niemand weiß, wo die Figuren stehen. |

Beim Novag Citrine bleiben die Figuren während einer Lektion am besten stehen. Dieses Brett führt die Partie selbst.
Züge, die du dabei machst, nimmt PicoChess nicht an, das Brett zählt sie aber mit. Danach passen beide nicht mehr
zusammen, und du beginnst eine neue Partie.

Geht die Verbindung zum Brett mitten in einer Aufgabe verloren, sagt die Seite das. Die Aufgabe lässt sich dann am
Display fertig lösen.

## Uhr und Stimme

Die Uhr am Brett zeigt kurze Texte, die auch auf die acht Stellen der DGT 3000 passen: „Aufbauen", „Dein Zug",
„Weiter", „Richtig", „Geloest", „Umweg", „Verboten", „Anderer", „Zurueck", „Falsch", „Display", „Fertig", „Partie".

Die Knöpfe und der Hebel der Uhr tun während einer Lektion nichts, die Uhr zeigt dann kurz „Trainer". Ein offenes Menü
der Uhr schließt sich, wenn die Lektion beginnt. Was im Menü steht (Bedenkzeit, Tutor, Stellung einlesen), gehört zur
Partie, und die ruht. Ausschalten und Neustart über die Uhr gehen weiter.

Der Sprecher **Thorsten** sagt dazu einen kurzen Satz, zum Beispiel „Bau die Stellung auf", „Du bist dran", „Das geht
leider nicht", „Stell die Figuren bitte zurück", „Super, gelöst!". Andere deutsche Sprecher bleiben dabei still. In den
übrigen fünf Sprachen sagt es bei jedem Sprecher eine Computerstimme der Sprache. Ganze Lektionen liest die Stimme noch
nicht vor.

## Der Weg zurück

Am Ende gibt es drei Wege:

- **Zurück zur Partie.** Die Brettansicht zeigt, wie die Figuren der Partie wieder hingehören. Erst wenn sie stehen,
  sieht PicoChess wieder hin. Die Partie geht weiter, wo sie war. Die Uhr startest du wie gewohnt selbst.
- **Neue Partie.** Du baust die Grundstellung auf, von welcher Seite du willst. Dann beginnt PicoChess eine neue Partie.
- **Sofort.** PicoChess sieht sich die Figuren an, wie sie gerade stehen, so wie beim Ausschalten des App-Bretts.

Hat niemand eine Figur angefasst, geht die Partie ohne Umweg weiter.

Hast du vor der Lektion auf der Seite eine neue Partie verlangt und die Figuren noch nicht aufgebaut, dann gilt das
nach der Lektion weiter: Sobald die Grundstellung steht, beginnt die Partie, auch mit Schwarz, wenn du es so gewählt
hast.

## Spieler und Lernstand

Eine Lektion läuft für einen Gast oder für einen Spieler aus dem Spielerverzeichnis. Für einen Spieler wird jedes
Ergebnis sofort gespeichert: gelöst, auf einem Umweg gelöst, gezeigt, mit wie viel Hilfe und wie vielen Fehlern. Für
einen Gast wird nichts gespeichert. Kann gerade nicht gespeichert werden, steht das im Zustand, und beim nächsten
Ergebnis wird es nachgeholt. Namen und Ergebnisse stehen nie im Protokoll.

## Updates

Solange jemand übt, wartet ein Update des Geräts. Nach zehn Minuten ohne Zug und ohne Tippen gilt die Lektion als
verlassen. Sie bleibt offen, hält aber kein Update mehr auf.

## Für die Seite: die Schnittstelle

Alle Antworten sind JSON. Vom Gerät selbst geht alles ohne Anmeldung, von einem anderen Gerät im Netz nur
angemeldet. Ein Benutzer, der kein Verwalter ist, sieht und ändert nur sich selbst (`nur` in `/trainer/spieler`), und die
Lektion eines anderen erscheint nur als Grund `besetzt`. Anfragen von fremden Webseiten werden abgelehnt.
**Alle Texte sind reiner Text**, auch die aus den Lektionen und der Name des Spielers: Eine Seite muss sie maskieren.

| Adresse | Zweck |
| --- | --- |
| `GET /trainer` | Die Seite. |
| `GET /trainer/spieler` | Spieler, freie Bilder, Papierkorb. Ohne Lernstand. `anlegen`: ob dieses Gerät Spieler anlegen darf (`darf`) und wer es am Display erlauben kann (`mit`). `bereit` ist falsch, solange gelesen wird. |
| `POST /trainer/spieler` | `aktion`: `anlegen` (am Display mit `von` und `passwort`, wenn `mit` nicht leer ist), `aendern`, `loeschen` (mit `sofort`), `wiederherstellen`, `papierkorb_leeren`. |
| `GET /trainer/lernstand?spieler=…` | Gelöste Aufgaben eines Spielers und wo er zuletzt war. |
| `GET /trainer/lektionen` | Die Lektionen mit ihren Aufgaben. `?altersstufe=kinder` wählt die Fassung der Texte. |
| `GET /trainer/status` | Der Zustand. Mit `?nr=<letzte Nummer>` wartet die Anfrage bis zu 25 Sekunden auf etwas Neues. |
| `POST /trainer/action` | Ein Befehl als JSON, zum Beispiel `{"aktion": "tipp"}`. |

Ein Befehl antwortet mit `{"grund": "", "text": "", "status": {…}}`. Geht er gerade nicht, kommt Status 409 mit einem
Grund und einem Satz dazu, zum Beispiel `"grund": "am_brett", "text": "Zieh die Figur auf dem Brett."`.

| Befehl | Angaben | Wirkung |
| --- | --- | --- |
| `start` | `lektion`, wahlweise `aufgabe`, `spieler`, `altersstufe` | Lektion beginnen, auch mitten in einer anderen |
| `zug` | `zug` wie `a1a8` oder `e7e8q` | Zug am Display |
| `felder` | `felder` wie `["a1", "b2"]` | Antwort auf „Welche Felder …?" |
| `antwort` | `wert` wahr oder falsch | Antwort auf eine Frage |
| `tipp` | | nächste Stufe der Hilfe |
| `loesung` | | Lösung zeigen |
| `weiter`, `nochmal` | | nächste Aufgabe, dieselbe noch einmal |
| `aufgabe` | `id` | zu einer Aufgabe der Lektion springen |
| `am_display` | | eine Brettaufgabe am Display lösen |
| `gedreht` | `wert` wahr oder falsch | Antwort auf „Sitzt du auf der anderen Seite?" |
| `beenden` | wahlweise `ziel`: `partie`, `neu`, `sofort` | Trainer verlassen |

Jeder Befehl darf `schritt` mitschicken, die Nummer aus dem Zustand, den die Seite gerade zeigt. Passt sie nicht mehr,
wird der Befehl abgelehnt (`veraltet`). So zählt ein verspätetes Tippen nicht für die nächste Aufgabe.

Der Zustand nennt unter anderem: `an`, `stufe` (`aus`, `lektion`, `rueckbau`), `sperre` (warum keine Lektion beginnen
kann), `zustand` (`aufstellen`, `ziehen`, `zurueck`, `antworten`, `geloest`, `gezeigt`, `fertig`), `aufgabe`,
`stellung`, `anweisung` (was jetzt zu tun ist, als Satz), `meldung`, `tipp`, `frage`, `kann` (welche Befehle jetzt Sinn
haben), `brett`, `aufbau` (Zahl der Handgriffe), `ansicht` (das Bild für die Brettansicht) und `rueckweg` (Handgriffe
zur Partie und zur Grundstellung). Eine Lösung steht erst darin, wenn die Aufgabe zu Ende ist.

Die Programmteile: `trainer/brett.py` liest aus zwei Stellungen einen Zug, `trainer/ablauf.py` führt durch eine
Aufgabe, `trainer/sitzung.py` durch eine Lektion, `trainer/host.py` verbindet das mit PicoChess, `trainer/web.py` mit
der Seite (`web/picoweb/templates/trainer.html`, `static/js/trainer.js`,
`static/css/trainer.css`). Die Regeln für spätere Änderungen stehen in `AGENTS.md`, „Chess Trainer".
