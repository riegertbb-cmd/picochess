# Aufstellhilfe: das Display zeigt, welche Figur falsch steht

*English summary: with an electronic board, the web page shows which pieces stand wrong and where they belong: red for
a piece that has to go, dashed green for the square where it belongs, an arrow in between. While a chess app uses the
board, it also shows the squares that the app lights. No move is ever suggested. Choose blinking, steady or off in the
menu under Display > Setup help, or with `board-hints = blink`, `steady` or `off` in `picochess.ini`.*

Stehen die Figuren auf dem elektronischen Brett anders als in der Partie, legt sich auf der Hauptseite von PicoChess
ein zweites Brett über das gewohnte. Es zeigt die Figuren so, wie sie wirklich stehen, und was zu tun ist. Stimmt
alles wieder, verschwindet es von selbst. Das geht in beiden Aussehen der Seite, auf dem Display, am Handy und am PC.

> **Stand der Prüfung:** Erprobt im Browser und mit nachgebauten Brettern, also mit Programmen, die dieselben Daten
> schicken wie das Brett. Mit einem echten Brett und auf dem Touch Display 2 ist es noch nicht gelaufen.

## Was die Zeichen heißen

| Zeichen | Bedeutung |
| --- | --- |
| roter Rahmen, Punkt in der Ecke, Pfeil | Diese Figur gehört auf ein anderes Feld. |
| grüner gestrichelter Rahmen, Pfeil in der Ecke | Dorthin gehört sie. Sie ist dort blass gezeichnet. |
| roter Rahmen mit Kreuz | Diese Figur ist zu viel: wegnehmen. |
| grüner gestrichelter Rahmen mit Plus | Hier fehlt eine Figur: hinstellen. |
| gelber Ring | Dieses Feld lässt die Schach-App leuchten. |

Der erste Handgriff steht dazu in Worten da, zum Beispiel „Springer (weiß): von b5 nach b1". PicoChess sucht immer den
Weg mit den wenigsten Handgriffen.

## Wann es etwas sagt

- **Nicht, solange du ziehst.** Der Hinweis kommt erst, wenn die Figuren eineinhalb Sekunden lang falsch stehen. Hast du
  nur eine Figur in der Hand oder erst einen Teil des Zuges gemacht, wartet er fünf Sekunden. Fehlt bei der
  Rochade nur noch der Turm, sagt er das. Auch wenn du Züge zurücknimmst, wartet er fünf Sekunden.
  Hast du einen Zug fertig gemacht, geht ein Hinweis, der schon zu sehen war, sofort weg. Darfst du statt des
  angesagten Zuges einen anderen ausführen (Alternativzug, Training), wartet er neun Sekunden.
- Während PicoChess eine Partie lädt oder die letzte fortsetzt, bleibt er still.
- **Nach „Zug zurück" auf der Seite, nach „Stellung setzen" und nach dem Laden einer Partie:** Dann zeigt es, welche
  Figuren umzustellen sind.
- **Nicht beim Wegräumen und beim Aufbau einer neuen Partie,** und nicht nach dem Ende der Partie.
- **Nicht im Modus „Ponder" (freie Analyse),** denn dort dürfen die Figuren stehen, wie du willst.
- **Nie einen Zug.** Die Hilfe kennt nur die Stellung der Partie und den Zug, der schon angesagt ist. Sie ist darum auch
  auf Lichess erlaubt.

Willst du das gewohnte Brett sehen, tippe auf die Ansicht. Sie kommt erst wieder, nachdem die Figuren einmal richtig
standen.

## Wenn eine Schach-App das Brett benutzt

Solange eine App mit dem [App-Brett](appboard.md) verbunden ist, zeigt die Hauptseite die Figuren auf dem Brett und die
Felder, die die App leuchten lässt. Blinken sie in der App, blinken sie auch hier.

Was umzustellen ist, zeigt PicoChess dann nur, wenn es die Stellung der App sicher kennt. Eine App sagt dem Brett nur,
welche Felder leuchten, und nicht, was darauf steht. Ist sie mehrere Züge voraus, wurden dort Züge zurückgenommen oder
ist ein Bauer umgewandelt, siehst du deshalb nur die Lampen.

## Einstellen

Im Menü unter **Anzeige > Aufstellhilfe**: blinkend, ruhig oder aus. In der `picochess.ini` heißt es `board-hints = blink`,
`steady` oder `off`. „Aus" schaltet auch die gelben Ringe ab. Hast du im Betriebssystem Bewegungen abgeschaltet, blinkt
nichts.

## Mit welchem Brett

Mit DGT, Chessnut, Millennium, Certabo, iChessOne und Sentio. Der Novag Citrine und die Bretter von Saitek melden Züge und
keine Stellung; mit ihnen gibt es die Hinweise zum Aufstellen nicht. Der Sentio erkennt nur, ob ein Feld besetzt ist,
und meldet eine Stellung erst, wenn sie zur Partie passt. Vieles, was falsch steht, sieht PicoChess dort darum nicht.
