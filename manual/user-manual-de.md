# PicoChess-Webclient – Benutzerhandbuch

Erster Entwurf, Deutsch

Übersetzung mit Claude (KI von Anthropic), GPL-3.0-or-later; noch von keinem Muttersprachler gelesen.

Dieses Handbuch beschreibt den modernen PicoChess-Webclient und seine
Menüpunkte. Dies ist die Übersetzung des englischen Handbuchs; der englische Text
ist als Ausgangstext für spätere Übersetzungen gedacht.

## 1. Was PicoChess macht

Mit PicoChess kannst du gegen eine Schach-Engine spielen, Stellungen
analysieren, Partien wiedergeben, ein physisches elektronisches Schachbrett
verwenden und die Partie über einen Webbrowser steuern.

Ein prägendes Merkmal von PicoChess ist die große Auswahl an Engines. Das Menü
Modern enthält aktuelle Engines, während das Menü Retro Engines klassischer
Schachcomputer enthält, darunter Emulationen auf Basis von MAME. So kannst du
mit vielen verschiedenen Engine-Persönlichkeiten und historischen Spielstilen
spielen und analysieren.

Du kannst die Engine-Liste auch um eigene moderne oder Retro-Engines erweitern,
indem du eine ausführbare Engine-Datei und ihre Konfiguration hinzufügst. Die
Details zur Installation findest du im README-Abschnitt
**How to add more engines?**.

Der Webclient ist nützlich auf einem Raspberry-Pi-Touchscreen, einem Tablet,
einem Handy oder einem Computer im selben Netzwerk. Manche Funktionen sind vor
allem für physische E-Bretter gedacht und manche vor allem für die reine Nutzung
im Web. Die Menübeschreibungen unten erwähnen diese Unterschiede dort, wo sie
wichtig sind.

## 2. Die wichtigsten Teile des Webclients

### Schachbrett

Das Schachbrett zeigt die aktuelle Stellung der Partie. Im reinen Webbetrieb
kannst du die Figuren auf dem Webbrett ziehen. Wenn ein physisches E-Brett
angeschlossen ist, stammen die echten Züge normalerweise vom E-Brett, und das
Webbrett spiegelt die Partie.

### Uhrbereich

Der Uhrbereich zeigt die Zeit, Meldungen der Engine, Analysemeldungen und kurze
Statusmeldungen. Während einer Partie zeigt er normalerweise die Restzeit beider
Spieler. In einigen Analysemodi kann er stattdessen den besten Zug, die Wertung
oder die Suchtiefe der Engine anzeigen.

### Schnellsteuerung

Die Schnellsteuerung neben der Uhr bietet schnellen Zugriff auf häufige Aktionen
wie Pausieren oder Fortsetzen, Tipp, Bewertung und Seiten wechseln. Die Funktion
der Pause/Start-Taste hängt von der Situation ab:

- während deiner Bedenkzeit hält sie die Uhr an;
- in der Pause setzt sie das Spiel fort;
- während die Engine denkt, fordert sie die Engine auf, jetzt zu ziehen;
- wenn ein Engine-Zug darauf wartet, auf dem Brett ausgeführt zu werden, kann
  sie einen Alternativzug anfordern;
- während der PGN-Wiedergabe hält sie die Wiedergabe an oder setzt sie fort.

### PGN-Zugliste

Die PGN-Zugliste zeigt den Verlauf der Züge. Ein Klick auf einen Zug in der
Liste wählt diese Stellung auf dem Webbrett aus. Das ist nützlich zum
Nachspielen, zum Analysieren und für die Funktion Stellung > Stellung setzen.

### Analysebereich

Der Analysebereich kann die Analyse des PicoChess-Backends und, falls
aktiviert, die Stockfish-Analyse im Browser anzeigen. Die Backend-Analyse stammt
von PicoChess oder PicoTutor. Die Browser-Analyse läuft im Webbrowser und kann
zusätzliche CPU-Leistung auf dem Gerät beanspruchen, das die Webseite anzeigt.

### Tabs für Eröffnungsbuch und Partien

Der ältere Tab-Bereich enthält weiterhin nützliche Informationen wie Züge aus
dem Eröffnungsbuch, Analysezeilen, Informationen des Beobachters sowie Werkzeuge
für die Partiesuche oder für PGN.

### Hauptmenü

Öffne das Hauptmenü mit der Menütaste im Webclient. Das moderne Menü ist in
Kacheln gegliedert:

- Modus
- Engine
- Bedenkzeit
- Engine-Buch
- Tutor
- Stellung
- Partie
- System
- Anzeige

Jede Kachel öffnet eine Gruppe zusammengehöriger Einstellungen oder Aktionen.

## 3. Eine normale Partie beginnen

### Mit einem physischen E-Brett

1. Schließe das E-Brett an und schalte es ein.
2. Stelle die Figuren in der normalen Grundstellung auf.
3. Wähle Engine, Zeitkontrolle und Spielmodus, falls du sie ändern möchtest.
4. Beginne mit einem Zug auf dem physischen Brett oder nutze die Uhr bzw. die
   Websteuerung, um PicoChess zuerst ziehen zu lassen.

Wenn das Brett physisch wieder in die normale Grundstellung gebracht wird,
behandelt PicoChess das als neue Partie.

### Ohne physisches E-Brett

1. Stelle bei Bedarf den E-Brett-Typ auf Keines.
2. Führe die Züge auf dem Webbrett aus.
3. Wähle Modus, Engine und Zeiteinstellungen im Webmenü.

### Festlegen, wer zuerst zieht

Wenn du im Modus Spielen am Zug bist, mache einen Zug. Wenn die Engine zuerst
ziehen soll, verwende je nach aktuellem Stand der Partie Seiten wechseln oder
die Pause/Start-Taste.

## 4. Grundlegende Tipps zum Spielen

- Warte, bis PicoChess seine Meldungen beendet hat, bevor du den nächsten Zug
  auf dem physischen Brett machst.
- Wenn ein Engine-Zug angezeigt wird, führe diesen Zug auf dem E-Brett aus, es
  sei denn, du forderst einen Alternativzug an.
- Wenn Webbrett und physisches Brett nicht mehr übereinstimmen, synchronisiere
  sie über das Menü Stellung neu.
- Bei einem physischen E-Brett zählt die tatsächliche Aufstellung der Figuren.
  Das Webbrett ist eine Anzeige- und Bedienoberfläche, nicht die Quelle dessen,
  was physisch gilt.

## 5. Menü Modus

Das Menü Modus legt fest, was PicoChess mit der aktuellen Stellung macht.

### Modi auf einem physischen E-Brett wählen

Auf einem physischen E-Brett kannst du diese Modi aus der normalen Grundstellung
heraus wählen, indem du eine zusätzliche weiße Dame auf die fünfte Reihe
stellst. PicoChess bestätigt den gewählten Modus; stelle danach auf dem Brett
wieder die normale Grundstellung her.

Stelle die zusätzliche weiße Dame auf:

- **a5** für Spielen
- **b5** für PGN-Wiedergabe
- **c5** für Züge eingeben · Tipps
- **d5** für Züge eingeben · Wertung
- **e5** für Zwei-Spieler-Partie
- **f5** für Analyse
- **g5** für Training
- **h5** für Zwei Spieler online

Hand & Gehirn wird im Web-Menü Modus ausgewählt und hat keine Abkürzung über
eine zusätzliche Dame.

### Spielen

Spielen ist der übliche Modus für Partien gegen die Engine. Du spielst eine
Seite und die Engine die andere. Uhr und Zugablauf verhalten sich wie in einer
normalen Partie.

Verwende ihn, wenn du eine gewöhnliche Partie gegen die ausgewählte Engine
möchtest.

### Training

Training ist ein Spielmodus für angeleitetes Üben. Es ist weiterhin ein Modus
Benutzer gegen Engine, aber PicoChess kann sich je nach ausgewählter Engine und
Tutor-Einstellungen wie beim Training verhalten.

Verwende ihn, wenn du üben möchtest, statt nur eine gewertete Partie zu
spielen.

### Züge eingeben · Tipps

Bei Züge eingeben · Tipps gibst du die Züge für beide Seiten ein, während
PicoChess Zugvorschläge anzeigt. Die Engine spielt nicht automatisch als dein
Gegner, und die Züge werden in der Partienotation aufgezeichnet.

Verwende diesen Modus, wenn du Hilfe beim Finden von Zügen möchtest und
gleichzeitig beide Seiten selbst führst.

### Züge eingeben · Wertung

Bei Züge eingeben · Wertung gibst du die Züge für beide Seiten ein, während
PicoChess die Bewertung und die Suchtiefe der Engine anzeigt. Die Wertung wird
normalerweise aus der Sicht von Weiß angezeigt: Eine positive Wertung spricht
für Weiß und eine negative für Schwarz. Die Züge werden in der Partienotation
aufgezeichnet.

Verwende diesen Modus, wenn du vor allem wissen möchtest, wer besser steht und
wie deutlich.

### Analyse

Analyse ist die freie Analyse mit der ausgewählten Haupt-Engine. PicoChess
analysiert die aktuelle Stellung, ohne für eine der Seiten Züge zu spielen.

Verwende diesen Modus, um eine Stellung zu studieren, eine PGN-Stellung zu
prüfen oder beide Seiten zu analysieren, ohne eine normale Partie zu beginnen.

#### Vorübergehendes Erkunden während einer Partie

Es gibt zwei Möglichkeiten, eine Stellung zu untersuchen, ohne die
ausprobierten Züge in die laufende Partie zu übernehmen.

**Erkunden** ist die Möglichkeit, die es nur im Webclient gibt. Stelle im
Analysebereich **Erkunden** auf **Ein** und führe dann legale Probezüge auf dem
Webbrett aus. Der Brettstatus beginnt mit `Explore:`, solange diese
vorübergehende Variante aktiv ist. Das physische Brett, die Partie im Backend
und die gespeicherte PGN bleiben unverändert. Stelle **Erkunden** wieder auf
**Aus**, damit das Webbrett zur aktuellen Stellung der Partie zurückkehrt.

Verwende **Modus > Analyse**, wenn PicoChess selbst eine vorübergehende Stellung
analysieren soll, besonders wenn du ein physisches E-Brett nutzt. Beim Wechsel
in die Analyse wird ein Zwischenstand der laufenden Partie gespeichert. Du
kannst Figuren bewegen, Züge eingeben, die Seite am Zug ändern oder eine
Stellung zur Analyse aufbauen, ohne diese gespeicherte Partie zu ersetzen.

Um zurückzukehren, öffne das Menü Modus und verwende den dort passend
angezeigten Befehl **Zurück zu**. PicoChess stellt zuerst die gespeicherte
Partie wieder her. Stelle bei einem physischen E-Brett die Figuren wieder in die
wiederhergestellte Stellung und warte auf die Bestätigung der Stellung, bevor
das Spiel im vorherigen Modus weitergeht. Ohne physisches E-Brett erfolgt die
Rückkehr sofort.

Wenn du statt des Befehls zum Zurückkehren einen anderen Modus wählst, wird die
aktuelle Analysestellung als neue Partiestellung übernommen.

### PGN-Wiedergabe

PGN-Wiedergabe dient dazu, eine geladene PGN-Partie schrittweise durchzugehen
oder abzuspielen. Sie ist etwas anderes als eine neue Partie gegen eine Engine.

Verwende sie, wenn du eine vorhandene Partie Zug für Zug nachspielen möchtest.

### Hand & Gehirn

Hand & Gehirn öffnet eine Auswahl zwischen den Trainer-Modi Gehirn und Hand.

- Gehirn: PicoChess hilft dir automatisch dabei, nach welcher Art von Zug oder
  Idee du suchen solltest.
- Hand: PicoChess lässt dich eine Figur anheben, um zu fragen, ob diese Figur zu
  einem guten Zug gehört.

Diese Modi sind mit dem Trainer-Verhalten von PicoTutor verbunden und vor allem
zum Trainieren nützlich.

### Zwei-Spieler-Partie

Bei der Zwei-Spieler-Partie spielen zwei Personen auf dem physischen Brett,
während PicoChess zusieht, ohne eine der Seiten zu spielen. Die Uhr kann
weiterhin verwendet werden, und die Engine kann still im Hintergrund rechnen.

Verwende diesen Modus für Partien Mensch gegen Mensch, bei denen PicoChess nur
beobachten soll.

### Zwei Spieler online

Zwei Spieler online ist für eine Partie, bei der ein Spieler den Webclient und
der andere das physische Brett verwendet.

Verwende diesen Modus nur, wenn du mit einem entfernten Spieler über das Web
spielen möchtest.

## 6. Menü Engine

Im Menü Engine wählst du die Schach-Engine und, falls verfügbar, ihre Stufe.

### Modern

Moderne Engines sind aktuelle Engines für das normale Spielen und Analysieren.

### Retro

Retro-Engines emulieren ältere Schachcomputer oder ältere Spielstile. Für manche
Retro-Engines gibt es im Menü System besondere Einstellungen für
Geschwindigkeit, Ton, Anzeige und Grafik.

### Spezial

Spezial enthält die Engines, die in der Engine-Konfiguration von PicoChess als
bevorzugt markiert sind.

### Engine-Stufen

Nachdem du eine Engine ausgewählt hast, zeigt PicoChess möglicherweise eine
Liste von Stufen an. Das können Elo-Stufen, Spielstärken, Persönlichkeiten oder
andere Optionen der jeweiligen Engine sein.

Ein Wechsel der Engine oder der Stufe wirkt sich auf künftige Engine-Züge und
Analysen aus. Bereits gespielte Züge ändern sich dadurch nicht.

## 7. Menü Bedenkzeit

Das Menü Bedenkzeit legt fest, wie viel Zeit die Engine und die Spieler
verwenden.

### Blitz: Minuten pro Partie

Jede Seite erhält eine feste Anzahl von Minuten für die gesamte Partie.

Verwende dies für normale Partien mit Uhr, zum Beispiel mit 5 oder 15 Minuten.

### Fischer: Partiezeit plus Zeitzuschlag

Jede Seite erhält eine anfängliche Zeit sowie einen Zeitzuschlag, der nach jedem
Zug hinzugefügt wird.

Zum Beispiel bedeutet 5+3, dass es 5 Minuten für die Partie gibt und nach jedem
Zug 3 Sekunden hinzukommen.

### Turnier

Turnier-Zeitkontrollen sind stärker gegliedert und bestehen aus einer Anzahl von
Zügen, einer Hauptzeit und Zeitzuschlägen oder weiteren Zeitabschnitten.

Verwende dies für längere Partien, die Zeitkontrollen wie im Turnier haben
sollen.

### Feste Zeit: Sekunden pro Zug

Die Engine erhält für jeden Zug eine feste Anzahl von Sekunden.

Verwende dies, wenn du vorhersehbare Antwortzeiten der Engine statt einer Uhr
für die ganze Partie möchtest.

### Suchtiefe

Die Engine sucht bis zu einer festen Tiefe, gezählt in Ply. Ein Ply ist ein
Halbzug.

Verwende dies zum Testen oder für Analysen, bei denen die Engine bei einer
bekannten Suchtiefe anhalten soll.

### Knoten

Die Engine durchsucht eine feste Anzahl von Knoten. Ein Knoten ist eine
durchsuchte Stellung im Suchbaum der Engine.

Verwende dies vor allem zum Testen, zum Vergleichen oder für spezielle
Engine-Konfigurationen.

## 8. Menü Engine-Buch

Im Menü Engine-Buch wählst du das Eröffnungsbuch, das die spielende Engine
verwendet.

Mit einem Eröffnungsbuch kann die Engine bekannte Eröffnungszüge sofort spielen,
statt vom ersten Zug an zu rechnen. Wenn du Aus oder Kein Buch wählst, rechnet
die Engine von Anfang an.

Diese Einstellung gilt für das Buch der spielenden Engine. Sie ist unabhängig
von Tabs im Web, die dem Benutzer nur Informationen zur Eröffnung anzeigen.

Der Tab **Bücher** ändert nur die Züge und Statistiken aus dem Eröffnungsbuch,
die im Webclient angezeigt werden. Wenn du dort ein Buch auswählst, ändert das
**nicht** das Eröffnungsbuch, das die Engine verwendet. Um das Buch der Engine
zu ändern, verwende **Menü > Engine-Buch**.

## 9. Menü Tutor

Das Menü Tutor steuert die Funktionen von PicoTutor. PicoTutor kann Partien
beobachten, Züge bewerten, Tipps geben und Kommentare erzeugen.

### Beobachter

Beobachter schaltet das Beobachten durch PicoTutor ein oder aus. Wenn es
aktiviert ist, verfolgt PicoTutor die Partie und kann Fehler oder nützliche
Informationen melden.

Verwende dies, wenn du beim Spielen oder Nachspielen eine Rückmeldung möchtest.

### Trainer

Trainer legt fest, wie aktiv PicoTutor hilft.

- Aus: keine Hilfe durch den Trainer.
- Ein: normale Rückmeldungen des Trainers.
- Anheben: Hilfe anfordern, indem du eine Figur anhebst.
- Gehirn: automatische Tipps im Stil von „Gehirn“.
- Hand: fragen, ob eine angehobene Figur ein guter Kandidat ist.

Die Trainer-Einstellungen können den Spielablauf beeinflussen, weil sie ändern,
wann und wie Tipps oder Trainingsrückmeldungen erscheinen.

### Explorer

Explorer aktiviert Informationen zur Erkundung von Eröffnungen oder Stellungen,
soweit verfügbar.

Verwende dies, um zusätzliche Hinweise zu bekannten Stellungen oder zur
Eröffnungswahl zu erhalten.

### Kommentar

Kommentar legt fest, ob PicoTutor Kommentare für die PGN speichert.

- Aus: keine Kommentare des Tutors.
- Engine: Bewertungen kommentieren, die für die Engine relevant sind.
- Alle: auch allgemeinere Kommentare des Tutors einschließen.

Diese Kommentare können später in gespeicherten PGN-Dateien erscheinen.

### Wahrscheinlichkeit

Wahrscheinlichkeit legt fest, wie oft manche Kommentare oder Rückmeldungen des
Tutors gegeben werden. Bei einem höheren Wert kommentiert PicoTutor eher.

### Tipp

Tipp fragt PicoChess nach einem Tipp in der aktuellen Stellung.

## 10. Menü Stellung

Das Menü Stellung dient dazu, PicoChess, das Webbrett und ein physisches E-Brett
synchron zu halten.

### Am Zug

Legt fest, ob beim Scannen einer physischen Stellung Weiß oder Schwarz am Zug
ist.

Das ist wichtig, weil dieselbe Aufstellung der Figuren je nachdem, wer am Zug
ist, eine andere legale Stellung sein kann.

### Brettseite

Legt fest, ob das physische Brett so verwendet wird, dass Weiß wie üblich unten
ist, oder so, dass Schwarz unten ist.

Verwende dies, wenn du das physische Brett umgedreht hast.

### Chess960

Aktiviert beim Stellungsaufbau die Auslegung der Rochade nach Chess960.

Verwende dies nur für Stellungen aus Chess960/Fischer-Random und vergewissere
dich, dass die ausgewählte Engine Chess960 unterstützt.

### Rochade

Legt die Rochaderechte für die gescannte Stellung fest:

- Weiß O-O
- Weiß O-O-O
- Schwarz O-O
- Schwarz O-O-O

Die Rochaderechte lassen sich nicht allein an der Aufstellung der Figuren
erkennen, deshalb braucht PicoChess diese Angabe beim Aufbau einer eigenen
Stellung.

### Scannen: E-Brett lesen

Scannen liest die aktuelle Stellung des physischen E-Bretts ein und lässt
PicoChess diese Stellung verwenden. Das ist nützlich, wenn die Figuren auf dem
E-Brett die Stellung bilden, von der aus du beginnen möchtest.

Typische Verwendung:

1. Stelle die Figuren auf das E-Brett.
2. Lege die Seite am Zug, die Brettseite, Chess960 und die Rochaderechte fest.
3. Wähle Scannen.
4. PicoChess beginnt mit der gescannten Stellung des E-Bretts.

### Stellung setzen: E-Brett-Stellung setzen

Stellung setzen sendet die aktuell ausgewählte Web- bzw. PGN-Stellung an
PicoChess. Wenn ein physisches E-Brett angeschlossen ist, stellst du dann die
Figuren auf dem E-Brett passend zu dieser Stellung auf.

Typische Verwendung:

1. Klicke in der PGN-Zugliste auf einen Zug, um die Stellung nach diesem Zug
   auszuwählen.
2. Öffne Stellung.
3. Wähle Stellung setzen.
4. PicoChess vergisst die späteren PGN-Züge und behält den Partieverlauf bis zum
   ausgewählten Punkt.
5. Ordne die Figuren auf dem E-Brett passend zur ausgewählten Stellung an.
6. Spiele weiter oder wähle einen Analysemodus.

Ziel ist, dass der Webclient, der Partiestand im Backend und das physische
E-Brett alle dieselbe Stellung und denselben Zugverlauf haben.

## 11. Menü Partie

Das Menü Partie enthält direkte Aktionen zur Partie.

### Neue Partie

Beginnt eine neue Partie. Dabei wird der aktuelle Partiestand gelöscht, und du
kehrst zu einer frischen Partie zurück.

### Tipp

Fragt PicoChess nach einem Tipp in der aktuellen Stellung.

### Zug zurück

Nimmt den letzten Zug zurück. Durch Wiederholen kannst du in der Partie
schrittweise zurückgehen.

Sorge bei einem physischen E-Brett dafür, dass die Figuren mit der Stellung nach
der Zugrücknahme übereinstimmen.

### Sichern

Speichert die aktuelle Partie auf einem Speicherplatz.

### Laden

Lädt eine gespeicherte Partie von einem Speicherplatz oder lädt die letzte
Partie.

### Partie beenden

Setzt das Ergebnis der Partie von Hand:

- Weiß gewinnt
- Schwarz gewinnt
- Remis

Verwende dies, wenn das Ergebnis feststeht, aber nicht automatisch erkannt
wurde.

### Alternativzug

Fordert einen alternativen Engine-Zug an, wenn ein Engine-Zug vorliegt oder auf
die Ausführung wartet.

Verwende dies, wenn du den ersten Vorschlag der Engine nicht spielen möchtest.

### Fortsetzen

Setzt die letzte Partie oder die zuletzt gespeicherte Stellung fort, soweit dies
unterstützt wird.

### Seiten wechseln

Wechselt die Seite, die der Benutzer spielt. Die Brettausrichtung im Webclient
kann sich dabei ebenfalls drehen.

### Aufgeben

Gibt die aktuelle Partie auf. Dies ist nur verfügbar, wenn eine Partie läuft.

### Jetzt ziehen

Bricht die Suche der Engine ab und fordert die Engine auf, sofort zu ziehen.
Dies ist nur verfügbar, während die Engine denkt.

### Spieler

Legt den Namen und die Elo des Spielers fest. Diese Angaben können in den
PGN-Kopfdaten verwendet werden.

### PGN herunterladen

Lädt die aktuelle Partie als PGN-Datei über den Browser herunter.

### PGN hochladen

Öffnet die Seite zum Hochladen von PGN, damit eine PGN in PicoChess geladen
werden kann.

## 12. Menü System

Das Menü System enthält Einstellungen zu Gerät, Ton, Sprache, Stimmen, Retro und
Wartung.

### Ein/Aus

Enthält Systemaktionen:

- Herunterfahren
- Neustart
- PicoChess beenden
- PicoChess aktualisieren

Verwende diese mit Bedacht. Herunterfahren und Neustart betreffen den Raspberry
Pi bzw. das Host-System.

### Info

Zeigt Systeminformationen wie die PicoChess-Version, den Git-Status,
IP-Adressen, den Standort und, soweit verfügbar, Angaben zum Akku.

### Picochess.ini

Öffnet die Einstellungsseite zum Bearbeiten der PicoChess-Konfiguration.

### Ton auf diesem Gerät

Diese Taste gibt es nur auf Handys und Computern im Netzwerk. Sie tut dasselbe
wie die Taste „Ton“ auf der Partieseite: Ist sie eingeschaltet, spricht dieses
Gerät mit der Stimme, die unter Computerstimme und Spielerstimme gewählt ist.
Ist dort keine gewählt, spricht der Browser mit einer eigenen Stimme in der
eingestellten Sprache. Der Browser merkt sich die Einstellung; nach dem
erneuten Öffnen der Seite spricht er oft erst nach dem ersten Tipp. Solange du
die Taste nicht benutzt hast, ist der Ton von selbst an, wenn du am Bildschirm
dieses Geräts gegen die Engine spielst.

### Nur Handy/PC spricht

Aus: Der Schachcomputer spricht selbst, Geräte mit eingeschaltetem Ton
sprechen zusätzlich. Er schweigt nur, solange der Ton des Geräts, auf dem du
spielst, von selbst angegangen ist und die Seite dort zu sehen ist. Ein: Solange mindestens ein Gerät mit eingeschaltetem Ton
verbunden ist, bleibt der Lautsprecher des Schachcomputers still.

### Audio-Backend

Wählt das lokale Audio-Backend:

- Native: für Systeme mit Wayland/PipeWire gedacht.
- SoX: älterer Wiedergabeweg für X11 bzw. Altsysteme.

Dies ist eine technische Einstellung und kann einen Neustart von PicoChess
erfordern.

### Signaltöne

PicoChess kann zu Zügen, Bestätigungen und falscher Stellung piepen oder Töne spielen. Aus, Manche und Alle
Pieptöne betreffen die DGT-Uhr. Die vier Klänge kommen aus dem Lautsprecher, ersetzen das Piepen und gelten sofort:

- Aus
- Manche Pieptöne
- Alle Pieptöne
- Holz
- Marimba
- Glocken
- Einfache Töne

### Sprache

Legt die Sprache von PicoChess fest. Zur Auswahl stehen derzeit im Menü
Englisch, Deutsch, Niederländisch, Französisch, Spanisch und Italienisch.

### Computerstimme

Wählt den Sprecher der Computer- bzw. Engine-Stimme für gesprochene Zugansagen
und die Ausgabe von PicoTalker. Stumm deaktiviert diese Stimme.
Die Sprecher `clara` und `kristin` (Englisch) und `thorsten` (Deutsch) gehören zu PicoChess
und haben alle Ansagen. Gibt es den gewählten Sprecher nicht mehr, springt
einer von ihnen oder ein anderer Sprecher der Sprache ein. Ein Stern
kennzeichnet Sprecher, die du selbst nachgerüstet hast; für die Rechte daran
bist du selbst verantwortlich. Siehe `docs/voices.md`.

### Spielerstimme

Wählt den Sprecher für die Stimme des Benutzers. Stumm deaktiviert diese Stimme.

### Ansagen

Hier stehen die Vorlieben für gesprochene Züge. Jede Wahl gilt sofort und bleibt
gespeichert.

- **Angesagte Züge**: keine Züge, nur die des Gegners (ab Werk) oder beide
  Seiten. Schach, Matt, Patt, Remis und Remisangebot, das Ende der Partie,
  abgelaufene Zeit und ungültige Züge werden in jedem Fall angesagt. Bei „Keine
  Züge“ macht PicoChess auch keine Bemerkungen. Hinweise sind davon nicht
  betroffen. Werden beide Seiten an einem Brett gezogen, ist kein Zug der eines
  Gegners: Alle Züge hörst du dann nur mit „Beide Seiten“. Beim Nachspielen wird
  jeder Zug angesagt, außer bei „Keine Züge“. Zwei Spieler an der Schachuhr des
  Displays werden nicht durch Ansagen gestört.
- **„Bauer“ mitsagen**: ab Werk „Bauer, E vier“, sonst nur „E vier“.
- **Schlagen ansagen**: ausführlich („Dame schlägt den Turm auf F drei“) oder
  knapp („Dame schlägt Turm, F drei“). Können zwei Bauern schlagen, wird die
  Linie mitgesagt.
- **Ursprungsfeld mitsagen**: ab Werk aus. Eingeschaltet nennt jede Ansage das
  Feld, von dem die Figur kommt („Springer von G eins nach F drei“). Können zwei
  gleiche Figuren auf ein Feld ziehen, wird es immer genannt.
- **Name der Rochaden**: kurz und lang oder klein und groß.
- **Aussprache der Rochade**: „Rochade“ mit ch wie in „Dach“ oder „Roschade“.

Die letzten fünf Kacheln erscheinen nur, wenn der gewählte Sprecher die
Aufnahmen hat: alle bei „thorsten“ (Deutsch), alle bis auf die letzte bei
„clara“ und „kristin“ (Englisch). Nach dem Antippen hörst du ein Beispiel. Ist kein Sprecher gewählt und spricht der Browser, erscheinen
alle bis auf die letzte.

Ist die Spielerstimme stumm, wird nach eigenen Zügen nichts gesagt. Spricht
niemand eine nötige Ansage, etwa weil die Stimme stumm ist oder die Lautstärke auf
null steht, erscheint sie kurz in großer Schrift auf der Seite. Ein Handy oder PC
zeigt sie, wenn dort der Ton aus ist.

### Sprechtempo

Ändert das Tempo der Sprachwiedergabe. Niedrigere Werte sind langsamer und
höhere Werte schneller.

### Lautstärke

Ändert die Lautstärke der Stimmen.

### Retro-Geschwindigkeit

Steuert das Wiedergabetempo der Retro-Engine. Dies betrifft Engines im
Retro- bzw. MAME-Stil und kann von langsamen Prozentwerten bis zur maximalen
Geschwindigkeit reichen.

### Retro-Ton

Schaltet den Ton der Retro-Engine ein oder aus, soweit dies unterstützt wird.

### Retro-Anzeige

Schaltet die Unterstützung für die Anzeige oder Grafik der Retro-Engine ein oder
aus, soweit dies unterstützt wird.

### Retro-Fenster

Legt fest, ob die Retro-Grafik im Fenster oder im Vollbild startet, soweit dies
unterstützt wird.

### Retro-Ansicht

Zeigt die nächste Artwork-Ansicht der Retro-Engine. Tippe noch einmal für die folgende.
Hebe auf einem elektronischen Brett beide Könige an und stelle sie zurück, das bewirkt
dasselbe. Die Ansicht bleibt für den nächsten Start dieser Engine erhalten.

### Retro-Info

Zeigt die aktuellen Funktionsschalter der Retro-Engine an.

### Einstellungen

Enthält Einstellungen zu Anzeige und Notation:

- Uhrseite: wähle, ob die Uhr links oder rechts angezeigt wird.
- Notation: wähle die kurze oder die lange Zugnotation.
- Bestätigen: schalte Bestätigungsmeldungen ein oder aus.
- Großbuchstaben: zeige den Uhrentext in Großbuchstaben oder in normaler
  Schreibweise.
- Engine-Name: zeige den Namen der Engine an oder blende ihn aus.

### E-Brett

Wählt den Typ des physischen Bretts:

- DGT
- Certabo
- ChessLink
- ChessNut
- iChessOne
- Keines

Wähle Keines für die reine Nutzung im Web.

### WiFi/BT

Enthält Hilfsaktionen für Netzwerk und Bluetooth:

- Hotspot umschalten
- Bluetooth umschalten
- Bluetooth reparieren

Verwende diese beim Einrichten oder Reparieren der Verbindung.

## 13. Menü Anzeige

Das Menü Anzeige ändert das Aussehen des Webclients.

### Brett

Wählt die Brettfarbe oder das Brettdesign. Beispiele sind Blau, Grün, Metall,
Naturholz, Zeitung, Sanft und Holz.

### Figuren

Wählt den Figurensatz: Cburnett, Chessnut, Fantasy oder Merida (die
Voreinstellung).

### Design

Wählt das Design der Web-Benutzeroberfläche:

- Dunkel
- Hell
- Zeitgesteuert
- Automatisch

### Uhr mit Zeigern

Im Aussehen „Elfenbein und Schwarz“ können die Uhren der Partieseite Zeiger und
ein Fähnchen haben, mit kleinen Ziffern darunter oder ohne. Das geht bei einer
festen Zeit für die ganze Partie, zum Beispiel 15 Minuten; bei jeder anderen
Bedenkzeit bleiben die Ziffern. Um 6 Uhr ist die Zeit um: Das Fähnchen fällt,
der Ring wird rot, und am Schachcomputer ertönt ein Gong. „Töne der Uhr mit
Zeigern“ wählt Gong, Ticken, beides oder keins davon.

### Bildschirm bleibt in der Partie an

Nur auf Handys und Computern im Netzwerk. Solange eine Partie läuft und diese
Seite zu sehen ist, geht der Bildschirm nicht aus und es kommt kein
Bildschirmschoner. Nach einer Stunde ohne Zug und ohne Berührung endet das. Der
Browser merkt sich die Wahl für dieses Gerät. In Safari und auf iPhone und iPad
geht es ohne HTTPS nicht; die Kachel sagt es dann.

## 14. Häufige Abläufe

### Von einer PGN-Stellung aus auf einem physischen E-Brett weiterspielen

1. Lade oder spiele eine Partie, sodass die PGN-Zugliste sichtbar ist.
2. Klicke auf den PGN-Zug, dessen entstehende Stellung du möchtest.
3. Öffne Stellung > Stellung setzen.
4. Stelle die physischen Figuren passend zur ausgewählten Stellung auf.
5. Warte, bis PicoChess die Stellung bestätigt.
6. Wähle Spielen, Analyse oder einen anderen Modus.

### Von einer Stellung aus beginnen, die schon auf dem E-Brett steht

1. Baue die Stellung auf dem physischen Brett auf.
2. Öffne Stellung.
3. Lege die Seite am Zug, die Brettseite, Chess960 und die Rochaderechte fest.
4. Wähle Scannen.
5. Spiele oder analysiere von der gescannten Stellung aus weiter.

### Eine beendete Partie analysieren

1. Öffne oder beende eine Partie.
2. Klicke auf Züge in der PGN-Liste, um Stellungen zu untersuchen.
3. Wähle Modus > Analyse für die Engine-Analyse ab der ausgewählten Stellung.
4. Nutze den Analysebereich und die PGN-Liste, um durch die Partie zu gehen.

### Eine Partie speichern oder exportieren

1. Verwende Partie > Sichern, um auf einem Speicherplatz von PicoChess zu
   speichern.
2. Verwende Partie > PGN herunterladen, um die PGN über den Browser
   herunterzuladen.
3. Verwende zuerst Partie > Partie beenden, wenn du das Ergebnis von Hand setzen
   musst.

## 15. Fehlerbehebung

### Webbrett und physisches Brett stimmen nicht überein

Verwende Stellung > Scannen, wenn das physische Brett richtig ist.

Verwende Stellung > Stellung setzen, wenn die Web- bzw. PGN-Stellung richtig ist
und du das physische Brett daran anpassen möchtest.

### Die Engine zieht nicht

Prüfe, ob du in einem Spielmodus wie Spielen oder Training bist. In Analyse,
Züge eingeben · Tipps, Züge eingeben · Wertung, Zwei-Spieler-Partie und
PGN-Wiedergabe kann die Engine analysieren oder zusehen, ohne als dein Gegner zu
spielen.

### Die PGN-Zugliste sieht falsch aus

Mache erst dann einen Zug, wenn PicoChess die Stellung synchronisiert hat. Wenn
du Stellung setzen verwendest, warte auf die Bestätigung des Stellungsaufbaus,
bevor du weitermachst.

### Es ist kein Ton zu hören

Prüfe System > Lautstärke, Computerstimme, Spielerstimme, Ton auf diesem Gerät und
Audio-Backend. Wenn du Native-Audio unter Wayland/PipeWire verwendest, braucht
das System möglicherweise die erforderliche ALSA-Unterstützung von PipeWire und
einen Neustart von PicoChess.

### Ein entferntes Handy scheint den Ton auf dem Raspberry Pi abzuspielen

Wenn das Handy per Bluetooth mit dem Raspberry Pi verbunden ist, wird der Ton
des Handys möglicherweise an die Lautsprecher des Pi zurückgeleitet. Trenne die
Audioverbindung über Bluetooth, bevor du den Ton im entfernten Webclient
testest.

## 16. Glossar

### Backend

Das Programm PicoChess, das auf dem Raspberry Pi oder dem Host-Computer läuft.

### E-Brett

Ein elektronisches Schachbrett wie DGT, Certabo, ChessLink, ChessNut oder
iChessOne.

### Engine

Das Schachprogramm, das Züge oder Analysen berechnet.

### FEN

Eine Textbeschreibung einer Schachstellung, einschließlich der Figuren, der
Seite am Zug, der Rochaderechte, des En-passant-Felds und der Zugzähler.

### PGN

Ein Textformat zum Aufzeichnen einer Schachpartie und ihrer Zugliste.

### Ply

Ein Halbzug. Der Zug von Weiß ist ein Ply; die Antwort von Schwarz ist ein
weiteres Ply.

### PicoTutor

Die Tutor-Komponente von PicoChess, die Partien beobachten, trainieren, bewerten
und kommentieren kann.
