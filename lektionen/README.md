# Lektionen des Schachtrainers

In diesem Ordner liegen die Lektionen, aus denen der Schachtrainer von PicoChess
seine Aufgaben nimmt. Jede Datei `*.json` ist eine Lektion.

## Lizenz

Die Lektionen sind Lehrinhalte und stehen, anders als das Programm, unter der
Lizenz **Creative Commons Namensnennung – Weitergabe unter gleichen Bedingungen
4.0 International** (CC BY-SA 4.0). Der Lizenztext steht in [`LICENSE`](LICENSE).
Das gilt für alles in diesem Ordner und seinen Unterordnern.

© 2026 Andreas Rieger und Claude (KI von Anthropic)

Das Programm, das die Lektionen liest (Ordner `trainer/`), steht wie PicoChess
unter der GPL-3.0-or-later.

## Herkunft

| Lektion | Datei |
|---|---|
| P.1 Der Turm | `p1-turm.json` |
| P.2 Der Springer | `p2-springer.json` |
| P.3 Schach abwehren | `p3-schach-abwehren.json` |
| P.4 Rochade | `p4-rochade.json` |
| P.5 En passant | `p5-en-passant.json` |

Von den 59 Aufgaben gehen 19 auf Stellungen und 3 auf abgewandelte Stellungen
aus einem gemeinfreien Buch zurück:

Jean Dufresne, *Kleines Lehrbuch des Schachspiels*, 5. vermehrte Auflage,
Leipzig, Philipp Reclam jun., 1887. Dufresne starb 1893.

Übernommen sind nur Stellungen und Regeln. Texte und Bilder des Buchs wurden
nicht übernommen; alle Aufgabentexte und Erklärungen sind neu geschrieben. Bei
jeder Aufgabe steht unter `quelle`, woher sie kommt, mit der Seite des Buchs.
Die übrigen 37 Aufgaben sind eigene.

Jede Lektion hat eine Einleitung, jede Aufgabe einen ersten Tipp (`hinweise`,
Stufe `idee`), der den Gedanken anstößt, ohne die Lösung zu verraten. Die
weiteren Stufen (Figur, Feld, Lösung) soll später das Programm selbst aus der
Lösung bilden. Die Einleitungen und einige schwierige Texte haben eine zweite
Fassung für Kinder; wo keine steht, gilt `standard` für alle. Die Texte sind
noch nicht mit Spielern erprobt.

`entwurf/stellungsliste-7a.json` ist die Liste, aus der die fünf Dateien mit
`python -m trainer.umwandeln` entstanden sind. Gearbeitet wird seither in den
Lektionsdateien, nicht mehr in der Liste. P4-16 bis P4-18 und alle Einleitungen und
Tipps stehen nur dort.

## Format

Eine Lektion ist eine JSON-Datei in UTF-8 ohne BOM. Ihr Name besteht aus `a-z`,
`0-9` und Bindestrichen. Welche Felder es gibt, legt
[`trainer/lektion-v1.schema.json`](../trainer/lektion-v1.schema.json) fest.

Eine Datei ist höchstens 1 MiB groß und hat höchstens 200 Aufgaben. Die Texte
sind reiner Text: Zeilenumbrüche sind erlaubt, andere Steuerzeichen nicht, und
HTML wird nicht ausgeführt, sondern so angezeigt, wie es dasteht.

Es gibt sechs Arten von Aufgaben:

| `art` | Aufgabe | `loesung` |
|---|---|---|
| `felder` | alle Felder nennen, auf die die Figur auf `figur` ziehen kann | die Felder |
| `weg` | die Figur mit möglichst wenigen Zügen nach `ziel` bringen; der Gegner zieht nicht | ein kürzester Weg |
| `sammeln` | mit der Figur alle gegnerischen Steine schlagen; der Gegner zieht nicht | eine kürzeste Zugfolge |
| `zug` | einen Zug finden, der die `bedingung` erfüllt, mit `alle` jeden davon | alle richtigen Züge |
| `frage` | sagen, ob der Zug `zug` erlaubt ist | `true` oder `false` |
| `folge` | die Züge beider Seiten nacheinander ausführen | die Züge |

Züge stehen als Startfeld und Zielfeld (`e1g1` ist die kurze Rochade von Weiß,
`e7e8q` eine Umwandlung in eine Dame). Stellungen brauchen keine Könige.

Die Kennung einer Aufgabe (`id`) bleibt für immer, auch wenn sich die Aufgabe
ändert: Unter ihr wird der Lernstand der Spieler gespeichert.

## Prüfen

    python -m trainer.lektion

liest alle Lektionen und nennt jeden Fehler. Das Programm rechnet beim Lesen
jede Aufgabe nach: die Felder, die Züge, die kleinste Zugzahl und den Grund
eines verbotenen Zugs. Eine Datei mit einem Fehler wird ganz ausgelassen. Was
das Programm nicht prüfen kann, ist, ob Aufgabentext und Erklärung zur Stellung
passen.

Das Nachrechnen hat eine Grenze, damit eine fehlerhafte oder böswillige Datei
das Gerät nicht aufhält. Für eine Datei probiert das Programm höchstens 250 000
Züge aus, für den ganzen Ordner etwa zehnmal so viele. Die fünf Lektionen hier
brauchen zusammen keine 2 000. Eine Datei, die mehr braucht, wird ausgelassen;
dann hilft es, eine sehr lange Aufgabe der Arten `weg` oder `sammeln` zu kürzen
oder die Lektion zu teilen.
