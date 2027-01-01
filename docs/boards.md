# Andere Bretter als das DGT-Brett

*English summary: what this fork adds to PicoChess (Lichess, the app board, the appliance with its display, piece
sets, voices, the saved engine level) also works with the other boards that PicoChess reads: Chessnut, Millennium
(ChessLink), Certabo, iChessOne and Novag Citrine. All of this was checked with emulated boards only, not with
the real devices.*

PicoChess liest neben dem DGT-Brett auch Bretter anderer Hersteller. Lichess, das Gerät mit eigenem Display,
Figurensätze, Stimmen und die gespeicherte Spielstärke gehen mit ihnen genauso. Diese Seite sagt, was du dafür
einstellst und was bei welchem Brett anders ist.

> **Stand der Prüfung:** Alle Bretter dieser Seite wurden mit Nachbildungen geprüft, also mit Programmen, die
> dieselben Daten schicken wie das Brett. Mit den echten Geräten ist diese Fassung nicht erprobt.

## Einstellen

Auf dem Gerät mit Display:

```sh
cd /opt/picochess
sudo ./install-appliance.sh board=chessnut
sudo reboot
```

Sonst steht das Brett in `picochess.ini` in der Zeile `board-type`, oder du wählst es auf der Seite mit den
Einstellungen und startest PicoChess neu.

| Brett | `board-type` | Verbindung | Lampen |
| --- | --- | --- | --- |
| Chessnut Air, Pro, Go, Move | `chessnut` | Bluetooth | in den Feldern |
| Millennium mit ChessLink | `chesslink` | Bluetooth oder USB-Kabel | an den Ecken der Felder |
| Certabo (auch mit bunten Lampen) | `certabo` | USB-Kabel | in den Feldern |
| Tabutronic Sentio | `certabo` | USB-Kabel | in den Feldern |
| iChessOne | `ichessone` | Bluetooth | in den Feldern |
| Novag Citrine | `citrine` | serielles Kabel | die des Citrine |

PicoChess sucht das Brett selbst, auch wenn du es erst später einschaltest. Nur der Citrine braucht die Angabe,
an welchem Anschluss sein Kabel steckt: `dgt-port = /dev/ttyUSB0` in `picochess.ini` oder
`board=citrine port=/dev/ttyUSB0` beim Installationsskript.

**Uhr:** Eine DGT 3000 am Kabel gibt es nur mit einem DGT-Brett. Mit den anderen Brettern zeigt die
Weboberfläche oder das Display die Zeiten, Züge und Texte der Uhr, und die Stimme sagt sie an.

**Gedrehtes Brett:** Sitzt du mit Schwarz vorne, erkennt PicoChess das an der Grundstellung und merkt es sich für
den nächsten Start. Wie es bei Certabo, Sentio und Citrine ist, steht unten.

**Bluetooth und App-Brett:** Das [App-Brett](appboard.md) benutzt das Bluetooth des Computers für die Verbindung
zum Handy. Zusammen mit einem Brett, das PicoChess über Bluetooth liest, geht es deshalb nicht; PicoChess sagt das
beim Einschalten. Bretter mit Kabel gehen.

**Andere Geräte:** Wer auf der Webseite die Tasten für eine Partie am Brett benutzen darf, steht unter
[Wer die Partie steuert](accounts.md#wer-die-partie-steuert). Möchte jemand anderes spielen, sagen es Uhr und Stimme; die nächste
bewegte Figur lehnt ab.

## Was bei den einzelnen Brettern anders ist

**Certabo.** PicoChess lernt bei jedem Start in der Grundstellung, welche Figur welchen Chip hat. Zusätzliche
Damen für Umwandlungen stellst du dabei auf d3 (weiß) und d6 (schwarz) dazu; sobald die Lampen ausgehen, nimmst du
sie weg.

Mit einem anderen Figurensatz startest du PicoChess neu. Es lernt ihn, sobald er einige Sekunden in der Grundstellung
steht, auch wenn du ihn erst nach dem Start aufbaust. Hat es seit dem Start schon einen Satz gelernt, sucht es nach
keinem weiteren.

Startest du PicoChess mitten in einer Partie neu, gilt, was es beim letzten Mal gelernt hat; bis die Figuren erkannt
sind, vergehen einige Sekunden. Kommt in dieser Zeit ein Zug des Gegners dazu, zeigt PicoChess „Figuren aufstellen"
und das Feld statt des Zugs.

PicoChess kennt nur Figuren, die beim Lernen auf dem Brett standen. Wird ein Bauer in einen Turm, Läufer oder Springer
umgewandelt, nimm eine geschlagene Figur dieser Art; eine dritte aus einem anderen Satz erkennt es nicht.

Die Chips verraten ihre Farbe nicht. Stehen beim allerersten Lernen keine zusätzlichen Damen auf dem Brett, nimmt
PicoChess an, dass Weiß vorne steht. War das falsch, merkt es das am ersten Zug der Partie, korrigiert sich und weiß
es von da an.

**Sentio.** Dieses Brett weiß nur, welche Felder besetzt sind, nicht womit. Es folgt der Partie Zug um Zug.

- Beim Umwandeln fragt PicoChess auf dem Display oder im Browser nach der Figur.
- Schlägst du, müssen beide Felder einen Moment lang leer sein. Tauschst du die Figuren in einem Griff, sieht das Brett
  den Zug nicht. Du merkst es nur an der Lampe: Das Ausgangsfeld deiner Figur leuchtet weiter, und deine Zeit läuft. Heb
  die Figur auf dem Zielfeld dann kurz an und stell sie wieder hin. Schlägt der Gegner und du tauschst seine Figuren in
  einem Griff, dauert es nur zwei Sekunden länger.
- Hältst du die schlagende Figur des Gegners länger als zwei Sekunden in der Hand, gilt der Zug als gemacht. Das schadet
  nicht: Stellst du sie zurück, leuchten seine Felder wieder, und du machst den Zug, wann du willst.
- Eine Stellung, die PicoChess nicht kennt, kann es nicht einlesen. Auch Zeichen mit den Königen in der Brettmitte
  (Remis, Ende der Partie) erkennt es nicht, und es nennt kein Feld, auf dem der eigene König aufgibt.
- Nach einem Neustart mitten in einer Lichess-Partie leuchten die Felder, die noch nicht stimmen, zum Beispiel weil
  der Gegner inzwischen gezogen hat.
- Auf welcher Seite du sitzt, sieht PicoChess am ersten Zug. Hast du das Brett zum ersten Mal gedreht und der
  Gegner beginnt, leuchten für diesen einen Zug die Lampen der gegenüberliegenden Felder. Danach stimmen sie.

**Millennium.** Die Lampen sitzen an den Ecken der Felder. Zwischen zwei angezeigten Feldern, die nur eines
auseinander liegen, sieht deshalb auch das mittlere beleuchtet aus. Uhr und Stimme nennen den Zug genau.

Seit PicoChess 4.4.2 wird zuerst am USB-Kabel gesucht, danach über Bluetooth. Steckt das Kabel, wird also das Kabel benutzt.

**Citrine.** Er führt die Partie selbst mit und meldet Züge als Text, keine Stellungen.

- Den Zug des Gegners übernimmt PicoChess, sobald der Citrine ihn anzeigt; du machst ihn danach auf dem Brett. Einen anderen Zug
  kannst du von der Engine deshalb nicht mit der mittleren Taste verlangen.
- Züge nimmst du auf dem Citrine selbst zurück, einzeln, den letzten zuerst. Einen Zug, den du auf der Seite
  zurücknimmst, behält der Citrine.
- Beginnst du auf der Seite eine neue Partie, beginnt auch der Citrine neu.
- Spielst du Schwarz, sagt PicoChess ihm das beim Beginn der Partie. Dreh das Brett dann um.
- Zeichen mit den Königen in der Brettmitte (Remis, Ende der Partie) meldet er nicht, und PicoChess nennt kein Feld,
  auf dem der eigene König aufgibt. Remis bietest du auf der Lichess-Seite oder im Menü an.
- Nach einem Neustart von PicoChess mitten in einer Partie beginnt der Citrine von vorn und kann sie nicht
  weiterführen. War nur das Kabel draußen, geht es weiter. Einen Zug, den du ohne Kabel gemacht hast, kennt PicoChess
  nicht: Nimm ihn zurück und mach ihn noch einmal.
- Hast du nur den Citrine aus- und wieder eingeschaltet, starte auch PicoChess neu.

**Saitek OSA** steht auch in der Auswahl. Für dieses Brett gibt es hier keine Nachbildung; die Ergänzungen dieses
Forks sind damit nicht geprüft.

## Wenn PicoChess ein Brett nicht findet

Spielen kannst du trotzdem: Die Webseite fragt dann, ob du [am Bildschirm](look.md#ohne-brett-am-bildschirm-spielen)
spielen willst.

- Ist es eingeschaltet, geladen und nicht noch mit dem Handy verbunden? Ein Brett mit Bluetooth spricht immer nur
  mit einem Gerät.
- Bluetooth kann im Betriebssystem gesperrt sein. Auf dem Gerät mit Display hebt PicoChess das für die Bretter mit
  Bluetooth beim Start auf. Sonst hilft `sudo rfkill unblock bluetooth`.
- Bei Brettern mit Kabel zeigt `ls /dev/serial/by-id/`, ob der Computer das Kabel sieht. Gibt es den Anschluss,
  aber keinen Zugriff, fehlt der Benutzer in der Gruppe `dialout`: `sudo usermod -aG dialout $USER`, danach neu
  starten.
- PicoChess merkt sich das gefundene Brett in einer Datei im Ordner `/opt/picochess`: `chessnut_config.json`,
  `ichessone_config.json`, `chess_link_config.json` oder `certabo_config.json`. Hast du ein anderes Brett desselben
  Herstellers, lösche sie und starte PicoChess neu.
