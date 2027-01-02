# Das DGT-Brett in Schach-Apps benutzen

*English summary: this fork can lend the electronic board to chess apps on a
phone. PicoChess then shows itself over Bluetooth as a DGT Pegasus, a
Millennium ChessLink or a Chessnut Air. The moves of the app appear on the DGT
clock and are spoken, because a DGT board has no lamps. Run
`sudo ./install-appboard.sh` once, then switch it on at
`http://<your-pi>/appboard` or in the menu of the clock (Game, App board).
While it is on, every engine in PicoChess is locked. Its test program has been
tried with two real apps, WhitePawn and the one of Chessnut; with a real DGT board
it is still untested.*

Ein DGT-Brett mit USB-Anschluss kennt kaum eine Schach-App auf dem Handy. Drei
andere Bretter kennen viele: das DGT Pegasus, die Bretter von Millennium mit
ChessLink und das Chessnut Air. Mit dieser Erweiterung meldet sich PicoChess
über Bluetooth als eines dieser drei. Die App glaubt, sie spräche mit diesem
Brett, und bekommt die Figuren deines DGT-Bretts.

Diese Bretter zeigen den Zug des Gegners mit Lampen in den Feldern. Dein Brett
hat keine. Dafür zeigt die Uhr den Zug an, und die Stimme sagt ihn an. Beides
lässt sich einzeln abschalten.

> **Stand (25.12.2026):** Mit einem echten Raspberry Pi und einem echten
> Android-Handy sind zwei Apps mehrmals ausprobiert, WhitePawn und die App von
> Chessnut, beide mit dem Chessnut Air und mit dem virtuellen Brett des
> Testprogramms (siehe unten). Sie haben sich verbunden, und Züge gingen in beide
> Richtungen. Was dabei auffiel, ist behoben und an den Protokollen dieser Versuche
> geprüft; mit der neuesten Fassung steht ein Versuch noch aus. Mit einem
> echten DGT-Brett samt Uhr, mit den beiden anderen Brettern und mit weiteren Apps
> ist es bisher nur nachgestellt. Ob eine bestimmte App mitspielt, zeigt erst der
> Versuch.

## Was du brauchst

- Den Raspberry Pi mit PicoChess. Der eingebaute Bluetooth-Adapter des Pi 3, 4
  und 5 reicht.
- Das DGT-Brett **per USB-Kabel** am Pi. Über Bluetooth angeschlossene Bretter
  gehen nicht, weil der Adapter für das Handy gebraucht wird. PicoChess sagt das
  beim Einschalten.
- Ein Handy oder Tablet mit einer Schach-App, die eines der drei Bretter über
  Bluetooth unterstützt.

Für Lichess brauchst du das App-Brett nicht. Dort spielt PicoChess direkt,
siehe [lichess.md](lichess.md).

### Mit einem Brett eines anderen Herstellers

PicoChess kann auch andere Bretter, die es per Kabel liest, an eine App verleihen. Das
ist nur mit nachgebauten Brettern geprüft. Alle zeigen den Zug der App auch mit ihren
eigenen Lampen. Was sonst an ihnen anders ist, steht in [boards.md](boards.md).

- **Millennium am USB-Kabel und Certabo** benutzt du wie ein DGT-Brett.
- **Tabutronic Sentio:** Es weiß nicht, welche Figur auf einem Feld steht. Erreicht dein
  Bauer die letzte Reihe, fragt dich die Hauptseite von PicoChess, was aus ihm wird. Eine
  fertige Stellung aus der App kann es nicht übernehmen.
- **Novag Citrine:** Er führt die Partie selbst mit und übernimmt den Zug der App, sobald
  er ihn zeigt; du machst ihn danach auf dem Brett. Zieh am Handy deshalb nicht mehrere
  Züge voraus, er zeigt nur den letzten. Eine fertige Stellung kann er nur durch Züge
  erreichen. Nach dem Ausschalten beginnst du eine neue Partie, denn die ruhende kann er
  nicht fortsetzen.
- **Chessnut, iChessOne und Millennium über Bluetooth:** gehen nicht zusammen mit dem
  App-Brett. Kennt die App dein Brett, verbinde sie direkt mit ihm, ohne PicoChess.

## Vorher lesen: Regeln der Anbieter

Ein nachgeahmtes Brett ist nicht das Gleiche wie ein echtes, und die Regeln der
Anbieter sagen dazu meist nichts. Bei Chess.com zum Beispiel
([Nutzungsbedingungen](https://www.chess.com/legal/user-agreement)) kommt ein
nachgeahmtes Brett nicht vor. Verboten sind dort Bots und nicht zugelassene
Programme, die den Dienst verändern, und Chess.com darf ein Konto auch ohne
Angabe von Gründen sperren. Das ist eine Grauzone: Du benutzt das App-Brett mit
deinem Konto auf eigenes Risiko. Probiere es zuerst in einer App aus, die kein
Konto braucht, oder gegen einen Computergegner.

PicoChess hilft nicht beim Spielen: Solange das App-Brett an ist, sind alle
Engines, Tipps und Bewertungen gesperrt.

DGT, Pegasus, Millennium, ChessLink und Chessnut sind Namen anderer Firmen.
Dieses Projekt hat mit ihnen nichts zu tun.

## Einmalig einrichten

Auf dem Pi, im Ordner von PicoChess:

```sh
cd /opt/picochess
sudo ./install-appboard.sh
```

Das Skript richtet einen kleinen Dienst ein, der das Bluetooth des Pi bedient,
und lädt dafür rund 15 MB Python-Pakete. Zum Schluss zeigt es jedes der drei
Bretter für einen Moment und schreibt, ob das geklappt hat. Danach PicoChess
einmal neu starten, wenn es gerade erst aktualisiert wurde.

Auf einem Gerät mit `install-appliance.sh` ([Schachcomputer mit Display](appliance.md))
ist das nicht nötig: Es richtet den Dienst bei der Installation und bei jedem Update
von selbst ein, im Hintergrund. Bis das beim ersten Mal fertig ist, dauert es mit
Internet wenige Minuten.

Raspberry Pi OS sperrt Bluetooth am Anfang (rfkill). Darum musst du dich nicht
kümmern: Der Dienst hebt die Sperre auf, sobald er gebraucht wird. Danach bleibt
Bluetooth am Pi eingeschaltet.

Der Dienst läuft nur, solange er gebraucht wird. Ein Update von PicoChess
braucht das Skript nicht noch einmal, außer die Liste in
`appboard/requirements.txt` oder die beiden Dateien `etc/picochess-appboard.*`
haben sich geändert. Noch einmal ausführen schadet nie.

## Einschalten

- **Am Handy oder Rechner:** im Browser `http://<Name-oder-Adresse-des-Pi>/appboard`
  öffnen und eines der drei Bretter antippen. Die Seite steht auch im Menü der
  Weboberfläche (System, dann „App-Brett").
- **An der Uhr:** Menü, dann „Partie", dann „AppBrett", dann das Brett.
- Oder dauerhaft: `app-board = chessnut` in `picochess.ini` (oder `pegasus`
  oder `millennium`). Dann ist das App-Brett nach jedem Start an.

Die Uhr zeigt „wart App", solange noch keine App verbunden ist, und „App da",
sobald sie es ist.

Schalte jetzt am Handy Bluetooth ein, öffne die Schach-App und wähle **dort**
das Brett. Wo das in der App steht, sagen die nächsten beiden Abschnitte. Ein
Schachbrett wird nicht wie ein Kopfhörer in den Einstellungen des Handys
gekoppelt: Die App sucht es selbst.

### Welches Brett für welche App?

Nimm das Brett, das die App in ihrer Liste nennt. Nennt sie mehrere, ist das
Chessnut Air die beste erste Wahl.

| Brett | sichtbar als | was die App erfährt |
| --- | --- | --- |
| Chessnut Air | `Chessnut Air` | jede Figur auf jedem Feld |
| Millennium ChessLink | `MILLENNIUM CHESS` | jede Figur auf jedem Feld |
| DGT Pegasus | `DGT_PEGASUS_…` | nur, welche Felder besetzt sind |

Das Millennium-Brett hat Lampen nur an den Ecken der Felder. Ist die App dem Brett
mehrere Züge voraus, lässt sich daran manchmal nicht erkennen, welcher Zug der
nächste ist. Die Uhr zeigt dann nur die Felder, die in Frage kommen, und du schaust
aufs Handy. Bei den anderen beiden Brettern kommt das so gut wie nie vor.

Bei Chess.com stehen die Bretter unter „Mehr", „Einstellungen", „Connected
Boards" (oder „Verbundene Bretter"). Ein echtes Pegasus verbindet sich laut
Berichten im Forum 2026 oft nicht mit der Chess.com-App; nimm dort eines der
beiden anderen.

### Zum Ausprobieren: Apps ohne Konto

In diesen Apps spielst du ohne Konto gegen das Handy. Sie nennen die Bretter
ausdrücklich. Die ersten beiden sind auf Android mit dem Chessnut Air ausprobiert,
die anderen noch nicht.

- **WhitePawn** (für [Android](https://play.google.com/store/apps/details?id=im.khad.white_pawn)
  und für [iPhone und iPad](https://apps.apple.com/de/app/white-pawn/id1559535513))
  kennt alle drei Bretter.
- **[Chessnut](https://play.google.com/store/apps/details?id=com.chessnut.newchessnut)**
  (Android), die App des Herstellers, kennt das Chessnut Air. Bietet sie ein
  Firmware-Update für das Brett an, lehne es ab.
- **[MoveAPiece](https://f-droid.org/en/packages/de.schliweb.moveapiece)**
  (Android, deutsch, offener Quelltext) kennt das Chessnut Air und das DGT Pegasus:
  Brett-Knopf neben „Tipp", dann das Brett aus der Liste wählen. Mit dem Pegasus
  dauert es nach dem Verbinden rund 14 Sekunden, bis die App das Brett liest.
- **[Chess for Android](https://www.aartbik.com)** (Android, englisch) kennt
  Chessnut, Millennium und DGT: lange auf das Fenster mit den Zügen drücken,
  „Connect to EBoard", das Brett wählen und die Anzeige mit LEDs einschalten,
  dann „Connect".

## Spielen

1. Figuren in die Grundstellung stellen und in der App eine Partie beginnen.
   Du spielst in der App, das Brett ist nur dein Eingabegerät.
2. **Dein Zug:** auf dem Brett ziehen. Die App übernimmt ihn, die Uhr zeigt ihn.
3. **Der Zug des Gegners:** Die Uhr piept und zeigt ihn, die Stimme sagt ihn
   an. Führe ihn auf dem Brett aus. Dann zeigt die Uhr „dein Zug".

- **Du darfst auch am Handy ziehen.** Die Uhr nennt dann deinen Zug, und du
  führst ihn auf dem Brett nach; „Zug ok" heißt, dass er steht. Fehlen auf dem Brett
  mehrere Züge, nennt sie die Uhr der Reihe nach: Sobald einer steht, kommt der
  nächste. Das gilt auch, wenn der Gegner schneller ist als du.
- **Die Bedenkzeit läuft in der App,** nicht auf der DGT-Uhr. Keines der drei
  Bretter bekommt sie von der App mitgeteilt.
- **Umwandlung:** Lampen zeigen nur Felder. Zieht ein Bauer in der App auf die
  letzte Reihe, nimmt PicoChess eine Dame an. Welche Figur es wirklich ist, siehst
  du in der App: Stell diese aufs Brett. Ist an den nächsten Zügen zu erkennen, dass
  es keine Dame sein kann, wird der Zug mit der anderen Figur noch einmal angesagt.
- **In der App Züge zurückgenommen?** Dann stehen auf dem Brett Züge zu viel. Die Uhr
  zeigt nach zwei Sekunden ihre Felder, zuerst das, von dem die Figur weg muss:
  „f3 g1 c6" heißt, dass die Figur von f3 zurück nach g1 gehört, danach die von c6.
  Stehen alle wieder richtig, zeigt die Uhr „zurueck". Hast du in der App inzwischen
  anders gezogen, sagt sie dann die neuen Züge an. Du kannst die Figuren auch gleich
  so hinstellen, wie das Handy sie zeigt.
  Am besten gehst du nach der Uhr vor, deinen Zug zuerst: Steht nur der Zug des
  Gegners wieder zurück, hält die App deinen für neu gezogen.
- **Die App nimmt deinen Zug nicht an,** weil die Partie dort zu Ende oder der Zug nicht
  erlaubt ist? Nach vier Sekunden zeigt die Uhr seine Felder, zum Beispiel „e4 e2":
  Nimm ihn zurück. Das geht nur mit Apps, die wie WhitePawn und Chessnut alle Felder
  beleuchten, auf denen sich App und Brett unterscheiden.
- **Lampen, die kein Zug sind** (ein Fehler auf dem Brett, eine Meldung der
  App): Nach zwei Sekunden zeigt die Uhr die Felder, zum Beispiel „e2 e4 g1".
- **„Stellung?" auf der Uhr:** Die App hat eine ganz andere Stellung als das Brett,
  zum Beispiel weil du dort mit einem Eröffnungsbuch oder einer fertigen Stellung
  begonnen hast. **Stelle die Figuren so auf, wie das Handy sie zeigt,** in beliebiger
  Reihenfolge. Sobald alles stimmt, zeigt die Uhr „Stellung ok", und die Partie geht
  weiter, egal welche Seite am Zug ist. Oder beginne in der App eine neue Partie und
  stelle die Grundstellung auf.
  Das geht mit Apps, die wie WhitePawn und Chessnut alle Felder beleuchten, auf denen
  sich App und Brett unterscheiden. Zeigt die Uhr danach statt eines Zuges nur zwei
  Felder, könnten sich dort zwei Figuren gegenseitig schlagen, und niemand hat
  PicoChess gesagt, wer am Zug ist: Schau dann aufs Handy.
- **Auf dem Display** siehst du währenddessen die Figuren auf dem Brett und die Felder, die die App leuchten lässt. Steht
  etwas falsch und kennt PicoChess die Stellung der App sicher, zeigt es auch, wohin es gehört, siehe
  [Aufstellhilfe](board-hints.md).
- **Zug verpasst?** Der letzte Zug bleibt auf der Uhr stehen. Zeigt sie etwas
  anderes, bringt die linke Taste ihn für drei Sekunden zurück.
- **Den Zug des Gegners falsch ausgeführt?** Stell die Figur einfach auf das
  richtige Feld, dann geht es weiter. Die linke Taste zeigt noch einmal, wohin
  sie gehört.
- **Uhrmenü:** Solange das App-Brett an ist, gibt es dort nur sein eigenes
  Menü: ein anderes Brett, wie die Züge angesagt werden, und ausschalten. Hebel
  und mittlere Taste haben keine Aufgabe.
- **Ansage wählen:** „Uhr und Stimme", „nur Uhr", „nur Stimme" oder „gar nicht",
  auf der Seite oder im Uhrmenü. Die Wahl bleibt gespeichert.
- **Ohne DGT-Brett** (`board-type = noeboard`) ziehst du die Figuren auf der
  Seite: erst die Figur antippen, dann das Feld. So lässt sich eine App auch
  ohne Brett ausprobieren. Hat die App eine andere Stellung, bringt „Stellung der App
  übernehmen" sie auf dieses Brett (nur beim Chessnut Air). PicoChess probiert dafür
  einige Sekunden lang aus, bei welchen Figuren die App ihre Lampen ausschaltet.

### Was in PicoChess solange passiert

Eine angefangene Partie gegen die Engine ruht: Engine und Uhr stehen, und die
Züge für die App gehören nicht zu ihr. Nach dem Ausschalten geht sie weiter.
Stelle dafür die alte Stellung wieder auf und drücke die mittlere Taste
(Start/Stopp). Stehen die Figuren in der Grundstellung, beginnt eine neue
Partie.

Bluetooth des Pi gehört solange dem App-Brett. **Bluetooth-Lautsprecher und
andere Bluetooth-Geräte des Pi machen Pause.** Willst du die Ansagen hören,
nimm den Kopfhöreranschluss, einen USB-Lautsprecher oder ein Handy, auf dessen
Partieseite der Ton eingeschaltet ist. Beim Ausschalten bekommt das System das
Bluetooth zurück.

Lichess und das App-Brett gehen nicht gleichzeitig, ebenso wenig das App-Brett und
eine Partie zu zweit, bei der das Brett die [Schachuhr](chessclock.md) schaltet.

## Testen ohne DGT-Brett und ohne PicoChess

Mit dem Testprogramm bekommt das Handy ein Brett, dessen Figuren du im Terminal
bewegst. So siehst du in ein paar Minuten, ob eine App mitspielt:

```sh
cd /opt/picochess
appboard/venv/bin/python -m appboard.tryout
```

Das Programm fragt, welches Brett es zeigen soll. Züge gibst du ein wie `e4`,
`Sf3` oder `e2e4`. Alles andere macht Enter:

- Es führt den Zug der App aus. Ist sie mehrere Züge voraus, bringt jedes Enter den
  nächsten. Das geht auch, wenn die App ihre Lampen inzwischen ausgeschaltet hat.
- Hast du in der App Züge zurückgenommen, nennt das Programm sie, und Enter nimmt sie
  auch auf dem Brett zurück.
- Hat die App eine ganz andere Stellung, übernimmt Enter sie. Das dauert einige
  Sekunden und geht nur mit dem Chessnut Air: Das Pegasus meldet der App nur besetzte
  Felder, und die Lampen des Millennium zeigen nicht genau genug, welche gemeint sind.

`z` nimmt einen Zug zurück, `n` stellt die Grundstellung auf. Jede andere Stellung
kannst du als FEN eingeben. `?` zeigt alle Befehle, `q` beendet das Programm.

Alles, was App und Brett gesprochen haben, steht danach in einer Datei wie
`appboard-tryout-2026-12-25-201834.log`. Jeder Start schreibt eine eigene, das
Programm nennt ihren Namen. PicoChess darf dabei laufen, nur sein App-Brett muss aus
sein.

Das geht auch ohne den Dienst. Dann spricht das Testprogramm
selbst mit dem Adapter und braucht dafür `sudo`. Eine Sperre von Bluetooth hebt es
für seine Laufzeit auf:

```sh
./appboard/environment.sh  # lädt die Python-Pakete, ohne sudo
sudo appboard/venv/bin/python -B -m appboard.tryout --direct
```

Mit dem Zusatz `--check` prüft das Programm nur, ob die drei Bretter sichtbar
werden, ohne Handy und ohne Eingaben.

## Wenn es nicht klappt

- **Die Seite nennt den Grund,** wenn PicoChess das Brett nicht zeigen kann.
  „Nicht eingerichtet": `sudo ./install-appboard.sh` ausführen. „Wird noch
  eingerichtet" (nur auf einem Gerät mit `install-appliance.sh`): etwas warten; kam
  der Download nicht zustande, versucht das Gerät es alle zehn Minuten noch einmal,
  und `journalctl -u picochess-appliance-appboard` nennt den Grund. „Gesperrt
  (rfkill)": Bluetooth wurde gesperrt, während der Dienst lief. Mit
  `sudo rfkill unblock bluetooth` ist es wieder frei. „Kein Bluetooth-Adapter":
  In `/boot/firmware/config.txt` darf kein `dtoverlay=disable-bt` stehen.
- **Die App findet das Brett nicht:** Bluetooth am Handy an? Hat die App die
  Berechtigung für „Geräte in der Nähe" (bis Android 11: Standort, und der
  Standort muss eingeschaltet sein)? Ist das richtige Brett gewählt? Ein Brett
  ist immer nur mit einem Handy verbunden; ist noch eine andere App dran?
- **Das Handy hat das Brett einmal gekoppelt und findet es nicht mehr:** In den
  Bluetooth-Einstellungen des Handys „Gerät vergessen" und in der App neu
  verbinden.
- **Verbunden, aber es passiert nichts:** In der App muss meist noch eine
  Partie begonnen und das Brett dafür ausgewählt werden. Auf der Seite zeigt
  „Was App und Brett miteinander sprechen", ob überhaupt etwas ankommt.
- **Die App zeigt andere Figuren:** Ausschalten, Grundstellung aufbauen, wieder
  einschalten. Zeigt auch die Seite eine falsche Stellung, liest PicoChess das
  Brett falsch, zum Beispiel weil es verkehrt herum liegt.
- **Millennium verbindet nicht:** Echte ChessLink-Adapter gibt es mit neuem und
  mit altem Bluetooth, deshalb bietet PicoChess beides an. Stört das alte,
  hilft `app-board-classic = false`.
- **Die App bietet ein Firmware-Update für das Brett an:** ablehnen. Hinter dem
  nachgeahmten Brett steckt kein echtes, das sie aktualisieren könnte.
- **Mitschreiben:** `journalctl -u picochess-appboard` zeigt, was der Dienst
  sagt.

## Einstellungen in picochess.ini

| Zeile | Wirkung |
| --- | --- |
| `app-board = chessnut` | App-Brett nach dem Start einschalten (`pegasus`, `millennium`, `chessnut`) |
| `app-board-announce = both` | Züge der App ansagen: `both`, `clock`, `voice`, `none` |
| `app-board-name = Mein Brett` | anderer Bluetooth-Name; manche App findet das Brett nur unter dem echten |
| `app-board-classic = false` | Millennium ohne die serielle Schnittstelle über altes Bluetooth |

## Wieder entfernen

```sh
sudo ./install-appboard.sh remove
```

## Wie es funktioniert

- `appboard/` enthält die drei nachgeahmten Bretter, das Ablesen der Züge aus
  den Lampen und die Verbindung zu PicoChess.
- Ein eigener kleiner Prozess, `appboard/helper.py`, spricht mit dem Handy. Er
  nimmt dem Bluetooth-Dienst des Systems den Adapter ab, solange das App-Brett
  an ist, und gibt ihn danach zurück. Dafür braucht er genau ein Sonderrecht
  (`CAP_NET_ADMIN`); systemd nimmt ihm alles andere. PicoChess selbst bekommt
  keine neuen Rechte. Stürzt er ab, startet PicoChess ihn nach einer, drei, zehn
  und dreißig Sekunden neu; erst dann bleibt die Fehlermeldung stehen.
- Der Umweg über den eigenen Prozess hat einen Grund: Mit BlueZ 5.82 und neueren
  Kernen, wie auf Raspberry Pi OS Trixie, lassen sich Bretter dieser Art über
  den Bluetooth-Dienst des Systems nicht zuverlässig sichtbar machen. Den
  Funkteil übernimmt deshalb [Bumble](https://github.com/google/bumble)
  (Apache-2.0).
- Woher das Wissen über die Bretter stammt, steht am Anfang von
  `appboard/pegasus.py`, `appboard/millennium.py` und `appboard/chessnut.py`:
  vor allem aus [Universal-Chess](https://github.com/adrian-dybwad/Universal-Chess),
  DGTCentaur Mods und [MoveAPiece](https://github.com/egdels/moveapiece) (alle
  GPL-3.0-or-later).

Diese Erweiterung steht wie PicoChess unter der GPL-3.0-or-later.
