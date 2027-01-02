# PicoChess Kurzanleitung

Für diese Version von PicoChess geschrieben von Andreas Rieger und Claude (KI von Anthropic), 2026. Lizenz: CC BY-SA 4.0.

Die meisten Einstellungen gehen allein mit den Figuren: Grundstellung aufbauen und eine **zweite Dame** auf eines der Felder unten stellen. Danach wieder wegnehmen. Die Webseite und das Menü der Uhr können dasselbe.

## Neue Partie

Alle Figuren in die Grundstellung stellen, Einstellungen wählen und ziehen. Um mit Schwarz zu spielen, vor dem ersten Zug den Hebel der Uhr drücken oder auf der Webseite bei Neue Partie die Farbe wählen.

## Spielstärke (schwarze Dame)

a5 ist die leichteste Stufe, h5 die stärkste. Nicht jede Engine hat Stufen; manche haben stattdessen Elo-Werte oder Persönlichkeiten.

## Engine (schwarze Dame)

a6 bis h6 wählen eine der ersten acht Engines deiner Engine-Liste.

## Eröffnungsbuch (schwarze Dame)

a3 bis h3 wählen die Bücher 1 bis 8 deiner Buchliste, a4 bis h4 die Bücher 9 bis 16.

## Bedenkzeit (weiße Dame)

- **Feste Zeit je Zug, a6 bis h6**: a6 = 1 s, b6 = 3 s, c6 = 5 s, d6 = 10 s, e6 = 15 s, f6 = 30 s, g6 = 60 s, h6 = 90 s
- **Zeit für die ganze Partie, a4 bis h4**: a4 = 1 min, b4 = 3 min, c4 = 5 min, d4 = 10 min, e4 = 15 min, f4 = 30 min, g4 = 60 min, h4 = 90 min
- **Fischer: Zeit für die Partie plus Zuschlag in Sekunden, a3 bis h3**: a3 = 1 min + 1 s, b3 = 3 min + 2 s, c3 = 5 min + 3 s, d3 = 10 min + 5 s, e3 = 15 min + 10 s, f3 = 30 min + 15 s, g3 = 60 min + 20 s, h3 = 90 min + 30 s

## Modus (weiße Dame)

- a5 **Normal**: du spielst gegen den Computer (üblicher Modus)
- b5 **PGN Replay**: spielt eine gespeicherte Partie nach
- c5 **Zugvorschlag**: schlägt Züge vor, während du für beide Seiten ziehst
- d5 **Bewertung**: zeigt die Bewertung der Stellung
- e5 **Beobachten**: schaut zu und zeigt die Restzeit
- f5 **Analyse**: analysiert die Stellung mit Zügen und Bewertung
- g5 **Training**: spielen mit Tipps und Rückmeldung
- h5 **Remote**: gegen jemanden über das Netzwerk spielen

## Aufgeben oder Remis (Könige in der Mitte)

Andere Figuren dürfen stehen bleiben; räume nur die beiden Zielfelder frei. Stehen auf der 4. und 5. Reihe noch andere Figuren, lass die Könige kurz stehen und die übrigen Figuren wie in der Partie. Stand ein König schon in der Mitte und muss der andere nur einen Schritt neben ihn, müssen diese beiden Reihen sonst leer sein.

- Weiß gewinnt: Könige auf d5 und e4
- Schwarz gewinnt: Könige auf d4 und e5
- Remis: die Könige nebeneinander auf d4 und e4 oder auf d5 und e5

**Nur mit dem eigenen König aufgeben** (gegen den Computer): Stell ihn auf ein Feld, auf das er nicht ziehen darf. Nach etwa vier Sekunden nennen Display und Uhr ein anderes Feld. Stell den König dorthin und lass ihn drei Sekunden stehen, dann hast du aufgegeben. Stellst du ihn zurück, geht die Partie weiter.

Bei offenem Uhrmenü geht beides nicht. Auf Lichess gibt so niemand auf; nur das Remiszeichen bei sonst leerer 4. und 5. Reihe wirkt dort: Es bietet Remis an oder nimmt ein Angebot des Gegners an.

## Ausschalten und Neustart

- **Ausschalten:** den weißen König auf e1 durch eine zweite weiße Dame ersetzen.
- **Neu starten:** den schwarzen König auf e8 durch eine zweite schwarze Dame ersetzen.

Erst den Stecker ziehen, wenn der Computer angehalten hat.

Solange Lichess eingeschaltet ist, ändert die Dame weder Engine noch Spielstärke oder Modus. Solange eine Schach-App, der Schachtrainer oder zwei Spieler an der Schachuhr das Brett benutzen, bewirkt eine Dame gar nichts, auch kein Ausschalten; dafür gibt es die Webseite.
