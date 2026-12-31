# Lichess direkt in PicoChess spielen

*English summary: this fork can play games on lichess.org straight from the
electronic board through the Lichess Board API. Every user of PicoChess plays with
their own account: open `http://<your-pi>/lichess` on a phone, sign in, tap "Connect
with Lichess" (or type in a personal token with the single scope `board:play`) and
switch Lichess on. While it is on, every engine in PicoChess is locked.*

Mit dieser Erweiterung spielst du auf [lichess.org](https://lichess.org) gegen
Menschen, direkt vom Brett aus. Gespielt wird nur mit angeschlossenem elektronischem Brett. Es braucht dafür weder DGT LiveChess noch einen
zweiten Rechner. Die Züge des Gegners erscheinen wie sonst die Züge der Engine
auf der Uhr und werden angesagt, die Bedenkzeit auf der Uhr kommt vom
Lichess-Server.

## Was du brauchst

- Ein elektronisches Brett, das PicoChess liest. Ohne Brett lässt sich Lichess nicht einschalten. Diese Anleitung beschreibt es mit DGT-Brett und
  DGT 3000. Mit anderen Brettern geht es genauso; statt der Uhr zeigen Display oder
  Browser Züge und Zeiten, und die Lampen des Bretts zeigen den Zug des Gegners. Was
  bei welchem Brett anders ist, steht in [boards.md](boards.md).
- Den Pi mit Internetverbindung.
- Ein normales Lichess-Konto. PicoChess benutzt die Board-Schnittstelle für
  elektronische Bretter. Die Bot-Schnittstelle wird nie angesprochen; ein
  Bot-Konto lehnt PicoChess ab.
- Einen Benutzer in PicoChess (Menü > System > Benutzer, siehe [accounts.md](accounts.md)).
  Vom Handy aus braucht er ein Passwort.

## Einmalig: Lichess-Konto verbinden

Jeder Benutzer von PicoChess verbindet sein eigenes Lichess-Konto und spielt nur damit.

1. Am Handy oder PC `http://<Name-oder-Adresse-des-Pi>/lichess` öffnen und als der Benutzer
   anmelden, der spielen will.
2. **Mit Lichess verbinden** tippen. Lichess fragt, ob PicoChess Partien am Brett spielen darf
   (nur dieses eine Recht, `board:play`). Erlauben, und das Konto ist verbunden.

Lichess weist dabei vielleicht darauf hin, dass die Verbindung zurück nicht gesichert ist. Das
stimmt: Die Seite von PicoChess ist im Heimnetz unverschlüsselt. Auf diesem Weg kommt aber nur ein
Code zurück, mit dem niemand sonst etwas anfangen kann (OAuth mit PKCE). Das Token selbst holt
sich der Pi verschlüsselt bei Lichess. Es gilt ein Jahr, danach einmal neu verbinden.

Das Display eines Geräts mit [Kiosk](appliance.md) kann lichess.org nicht öffnen. Es zeigt deshalb
die Adresse für das Handy.

**Oder ein Token eintippen:** Unter „Stattdessen ein Token eingeben" geht auch ein persönliches
Zugangs-Token, auch am Display. Anlegen bei Lichess auf dieser Seite, mit nur dem Recht „Partien mit
der Brett-API spielen":
<https://lichess.org/account/oauth/token/create?scopes[]=board:play&description=PicoChess>
Vom Handy aus geht das Token dabei unverschlüsselt durch das Heimnetz. Der Weg über „Mit Lichess
verbinden" ist deshalb besser.

PicoChess prüft jedes Token bei Lichess, bevor es gespeichert wird: ob es gilt, ob es am Brett
spielen darf und zu welchem Konto es gehört. Danach zeigt es das Token nirgends mehr an, auch nicht
im Protokoll.

**Das bisherige gemeinsame Token:** Lag bisher ein Token in `/opt/picochess/lichess.token`, geht es
nicht verloren. Die Lichess-Seite fragt am Display oder einen Verwalter, wem es gehört. Ein Tipp gibt es
diesem Benutzer; bis dahin spielt niemand damit. Danach geht es an der Uhr und nach einem Neustart
weiter wie bisher. (Ein anderer Ort dieser Datei: `lichess-token-file` in `picochess.ini`.)

**Konto trennen** geht auf derselben Seite. Eine Erlaubnis aus „Mit Lichess verbinden" zieht
PicoChess dabei auch bei Lichess zurück. Ein eingetipptes Token löschst du selbst unter
<https://lichess.org/account/oauth/token>.

## Wer spielt

- **Am Handy oder PC** spielt, wer angemeldet ist, mit seinem eigenen Konto. Auch ein Verwalter
  spielt nicht für andere.
- **Am Display** meldet sich niemand an. Dort wählst du unter „Wer spielt?" den Benutzer und gibst
  sein Passwort ein. Wer keins hat, spielt ohne.
- **„Am Schachcomputer ohne mein Passwort":** Mit diesem Haken verzichtet ein Benutzer dort auf die
  Frage. Nur ein solcher Benutzer kann Lichess auch über die Uhr oder beim Start von PicoChess
  einschalten. Sind es mehrere, spielt, wer zuletzt gespielt hat.
- **Ein Brett, eine Partie:** Solange Lichess eingeschaltet ist, gehört es dem, der es eingeschaltet
  hat. Nur er und das Display dürfen ziehen, aufgeben, Remis anbieten oder suchen, auch auf der
  Hauptseite. Andere Geräte sehen auf der Lichess-Seite nur, dass jemand spielt; auf der Hauptseite
  können sie der Partie zusehen, mit den Namen beider Spieler. Ein Verwalter kann Lichess zwischen zwei
  Partien ausschalten.
- **An- oder Abmelden** ändert an einer laufenden Partie nichts.
- **Neues Passwort durch jemand anderen:** Setzt ein Verwalter oder das Display das Passwort eines
  Benutzers neu, wird dessen Lichess-Konto getrennt. Sonst käme man auf diesem Weg an das Konto.
  Ändert er es selbst, bleibt es verbunden. Wird ein Benutzer gelöscht, geht sein Token mit. Läuft
  gerade eine Partie dieses Benutzers, geht sie am Brett und am Display weiter, aber auf keinem
  anderen Gerät mehr.

Die Token liegen auf dem Pi unter `~/.local/share/picochess-lichess/`, je Benutzer in einer Datei,
die nur der Benutzer von PicoChess lesen darf. Verschlüsselt sind sie dort nicht: Wer die
Speicherkarte in die Hand bekommt, kann sie lesen.

## Einschalten

- **An der Uhr:** Menü, dann „Partie", dann „Lichess", dann „Lichess ein" (für einen Benutzer mit
  dem Haken „ohne mein Passwort", sonst zeigt die Uhr „geht nicht").
- **Am Handy:** im Browser `http://<Name-oder-Adresse-des-Pi>/lichess` öffnen
  und „Einschalten" tippen. Die Seite ist auch über das Menü der Weboberfläche
  erreichbar (System, dann „Lichess").
- Oder dauerhaft: `lichess = true` in `picochess.ini`. Dann ist Lichess nach
  jedem Start für diesen Benutzer eingeschaltet, und eine laufende Partie wird nach einem Neustart
  wieder aufgenommen.

Einschalten geht nur im normalen Spielmodus mit einer gewöhnlichen
Schach-Engine (nicht mit einer Retro-Emulation, nicht im PGN-Modus und nicht
mit der alten „Online"-Engine). Die Uhr zeigt „Lichess" und „login...", bis die
Verbindung steht; dann erscheinen wieder die Zeiten. Bleibt „login..." stehen,
hat der Pi keine Verbindung zu Lichess. Er versucht es von selbst weiter.

**Nur mit Brett:** Ist kein elektronisches Brett verbunden oder als Brett-Typ „kein Brett"
eingestellt, bleibt Lichess aus. Auch einen Gegner suchen oder eine Herausforderung annehmen geht
dann nicht. Die Seite nennt den Grund und zeigt von selbst, wenn das Brett wieder da ist; die Uhr
zeigt „kein Brett", und die Stimme sagt es an. Dein Lichess-Konto kannst du auch ohne Brett
verbinden. Mit `lichess = true` schaltet PicoChess Lichess beim Start schon ein, während das Brett
sich noch meldet, damit in einer laufenden Partie keine Engine rechnet; einen Gegner findest du
erst, wenn das Brett da ist.

Eine angefangene Partie gegen die Engine ist mit dem Einschalten zu Ende: Die
Engine zieht nicht mehr, und sobald eine Lichess-Partie beginnt, speichert
PicoChess die alte als abgebrochen. Deine eigene Bedenkzeit-Einstellung für
Engine-Partien bleibt erhalten und gilt nach dem Ausschalten wieder.

## Spielen

- **Gegner suchen:** Die Suche findet nur Menschen. Auf der Seite oder im Uhrmenü eine Bedenkzeit wählen
  (10+0, 10+5, 15+10, 30+0, 30+20). Gewertete Partien gibt es nur über die
  Seite; von der Uhr aus sucht PicoChess immer ungewertet. Solange die Suche
  läuft, zeigt die Uhr „Suche...". Lehnt Lichess sie ab, zum Beispiel wegen einer
  Spielsperre, meldet die Uhr „Suchfehler", und die Seite nennt den Grund.
- **Herausforderung annehmen:** Fordert dich jemand heraus, meldet die Uhr
  „Herausforderung", und die Seite zeigt, wer es ist und mit welcher
  Bedenkzeit. Annehmen oder ablehnen geht auf der Seite und im Uhrmenü. Auch
  die Bitte um eine Revanche nach der Partie kommt so an. Zieht der andere sie
  zurück, sagt Lichess das nicht immer weiter; dann heißt es erst beim Annehmen,
  dass es sie nicht mehr gibt. PicoChess nimmt nie von selbst an.
- **Oder in der Lichess-App:** dort eine Partie starten. PicoChess übernimmt
  jede laufende Partie des Kontos von selbst.
- **Zum Ausprobieren gegen den Lichess-Computer:** im Browser auf
  [lichess.org](https://lichess.org) mit demselben Konto „Gegen den Computer
  spielen" wählen. Dabei wartet kein Mensch, und die Partie zählt nicht für die
  Wertung. Stell die Bedenkzeit dort von „Unbegrenzt" auf „Normale Bedenkzeit"
  um, zum Beispiel 10+5: Eine Partie ohne Uhr übernimmt PicoChess nicht. Der
  Computergegner in der Lichess-App taugt dafür nicht. Er rechnet auf dem Handy,
  und PicoChess erfährt nichts von dieser Partie.
- Lichess erlaubt elektronischen Brettern nur Rapid, klassische Partien und
  Fernschach. Blitz geht nur bei direkten Herausforderungen und gegen den
  Lichess-Computer. Schnellere Partien übernimmt PicoChess nicht
  ([Regel bei Lichess](https://lichess.org/page/eboards)), Fernschach und Partien
  ohne Uhr auch nicht.
- Zu Partiebeginn meldet PicoChess „Gegner gefunden", zeigt den Namen des
  Gegners auf der Uhr und sagt bei jeder Partie deine Farbe an. Hast du
  Schwarz, kommt der erste Zug des Gegners von selbst.
- **Der erste Zug eilt:** Bei Partien aus der Gegnersuche bricht Lichess die
  Partie ab, wenn ein Spieler seinen ersten Zug nicht in etwa 30 Sekunden
  macht (Rapid; klassisch 35 Sekunden). Mit Schwarz heißt das: den ersten Zug
  des Gegners ausführen und gleich selbst ziehen. Die Uhr meldet dann „Partie
  abgebrochen". Wer öfter zu spät zieht, bekommt von Lichess eine kurze
  Spielsperre. Bei Herausforderungen gibt es diese Frist nicht.
- Du ziehst auf dem Brett. Den Zug des Gegners zeigt die Uhr und sagt die
  Stimme an; führe ihn auf dem Brett aus. Deine Zeit läuft bei Lichess schon ab
  dem Zug des Gegners, nicht erst ab dem Ausführen. Sobald der Zug auf dem
  Brett steht, zeigt die Uhr die richtige Restzeit.
- **Schnelle Hände sind in Ordnung:** Du kannst den Zug des Gegners ausführen
  und gleich danach selbst ziehen, ohne dazwischen zu warten. Steht der Zug des
  Gegners schon auf dem Brett, bevor die Uhr ihn ansagt (etwa weil du ihn in
  der Lichess-App gesehen hast), übernimmt PicoChess ihn ein bis zwei Sekunden
  nach der Ansage von selbst. Ein eigener Zug braucht vom Hinstellen der Figur
  bis zum Lichess-Server rund eine Sekunde, die von deiner Bedenkzeit abgeht.
- **Figuren heben, nicht schieben:** PicoChess nimmt einen Zug an, sobald die
  Figur etwa eine Viertelsekunde ruhig auf einem Feld steht, und schickt ihn
  sofort an Lichess. Dort lässt er sich nicht mehr ändern. Wer eine Figur über
  das Brett schiebt und unterwegs kurz anhält, hat den Zwischenhalt gezogen.
  Passiert dir das, trage in `picochess.ini` die Zeile `slow-slide = 9` ein:
  Dann wartet PicoChess etwa eine halbe Sekunde.
- **Rochade: zuerst den König.** Zieh den König zwei Felder und stell dann den
  Turm daneben; dazwischen darfst du dir Zeit lassen. Wer zuerst den Turm
  zieht und loslässt, hat den Turmzug gemacht, und der steht dann bei Lichess.
- **Die Uhr drückst du nicht:** Die Zeit läuft beim Server, der Hebel der Uhr
  hat bei Lichess keine Aufgabe. Ein Druck aus Gewohnheit schadet nicht. Die
  mittlere Taste zeigt den angesagten Zug des Gegners noch einmal; Pause und
  „anderer Zug" gibt es bei Lichess nicht.
- **Uhr:** Maßgeblich ist die Zeit des Lichess-Servers. PicoChess stellt die
  Uhr bei jedem Zug auf die Serverzeit. Wie bei Lichess beginnt die Zeit erst
  zu laufen, wenn beide ihren ersten Zug gemacht haben.
- **Remis:** auf der Seite, auf der PicoChess-Hauptseite, im Uhrmenü oder mit dem Zeichen auf dem Brett. Ein
  Angebot des Gegners meldet die Uhr und zeigt die Seite. Lichess gibt ein
  Angebot nicht immer weiter: nicht vor dem zweiten Zug, nicht innerhalb von
  20 Halbzügen nach deinem letzten Angebot und nicht gegen den
  Lichess-Computer. „angeboten" zeigt die Uhr nur, wenn das Angebot wirklich
  beim Gegner steht, sonst „geht nicht". Steht dieselbe Stellung zum dritten
  Mal auf dem Brett, beendet Lichess die Partie von selbst mit Remis, wenn du
  oder dein Gegner das in den Lichess-Einstellungen so stehen hat (das ist die
  Voreinstellung); sonst genügt dann der Befehl „Remis". Nach 50 Zügen ohne
  Bauernzug und Schlagen ist die Partie immer remis.
- **Zugrücknahme:** Eine Bitte des Gegners meldet die Uhr und zeigt die Seite;
  erlauben oder ablehnen geht auf der Seite und im Uhrmenü. „Rücknahme ja" im
  Uhrmenü ohne Bitte des Gegners bittet selbst um Rücknahme. Nach einer
  Rücknahme läuft die Partie weiter: Die Uhr zeigt „neue Stellung" und
  „Figuren aufstellen", bis das Brett wieder die Stellung des Servers zeigt.
  Stell zuerst diese Stellung auf und zieh erst nach „Position ok".
- **Gegner weg:** Verlässt der Gegner die Partie, meldet die Uhr einmal
  „Gegner weg", und die Seite zeigt es an, bis er zurück ist. Die Partie läuft
  weiter, bis er wiederkommt oder seine Zeit abgelaufen ist.
- **Aufgabe:** über den Knopf auf der Seite oder der PicoChess-Hauptseite (vor
  dem zweiten Zug heißt es „Partie abbrechen") oder im Lichess-Menü der Uhr mit
  dem letzten Eintrag „Aufgeben". Alle fragen nach; an der Uhr steht zuerst „nein", mit einer
  Pfeiltaste wechselst du auf „ja" und bestätigst. Aus „Partie abbrechen"
  wird nie eine Aufgabe, auch wenn der Gegner zieht, während die Frage noch
  offen ist: Die Seite meldet dann, dass Abbrechen nicht mehr geht. Andere
  Wege sind gesperrt, damit keine Partie aus Versehen verloren geht: Beide
  Könige in der Brettmitte, „Partie beenden" an der Uhr und „Ergebnis setzen" im
  Menü der PicoChess-Hauptseite wirken in einer Lichess-Partie nicht, die Uhr
  zeigt dann „geht nicht". Das Zeichen für Remis (beide Könige nebeneinander in der
  Brettmitte) bietet weiterhin Remis an.
- **Einstellungen:** Engine, Modus, Stellung und Trainer lassen sich erst
  ändern, wenn Lichess ausgeschaltet ist, die Bedenkzeit für Engine-Partien nur
  zwischen zwei Partien. Sonst antwortet die Uhr mit „Lichess", und alles
  bleibt, wie es war. Töne, Sprache, Stimme und Anzeige darfst du jederzeit
  umstellen. „Sichern" geht auch mitten in der Partie: Die Uhr auf dem Tisch
  steht dabei kurz und läuft nach wenigen Sekunden mit der Zeit des Servers
  weiter.
- Das Partieende meldet PicoChess wie gewohnt; die Seite zeigt das Ergebnis
  in Worten („Gewonnen (Aufgabe)"). Die Partie wird als PGN mit den Namen
  beider Spieler und dem Link zur Lichess-Partie gespeichert, vollständig auch
  dann, wenn der letzte Zug des Gegners nicht mehr auf dem Brett ausgeführt
  wurde. Das gilt auch für ein Matt: Setzt dich der Gegner matt und du baust
  die Figuren gleich neu auf, meldet PicoChess dabei das Matt und speichert
  die Partie mit dem Mattzug. Stehen die Figuren am Ende schon in der
  Grundstellung (etwa weil die Partie vor deinem ersten Zug abgebrochen wurde),
  meldet PicoChess erst das Ergebnis und dann von selbst „neues Spiel".

Zum normalen Spiel gegen die Engine zurück: auf der Seite „Ausschalten" oder
im Uhrmenü „Lichess aus". Das geht erst, wenn die Lichess-Partie beendet ist.

## Das Lichess-Menü der Uhr

Der Eintrag liegt unter Menü, „Partie", „Lichess". Solange Lichess
eingeschaltet ist, führt die Menütaste direkt dorthin: viermal dieselbe Taste
drücken wählt den jeweils naheliegenden Schritt aus und führt ihn aus.

| Lage | Vorgeschlagener Eintrag |
| --- | --- |
| Lichess ist aus | Lichess ein |
| verbunden, keine Partie | Suche 10+0 (mit den Pfeiltasten weiter zu den anderen Zeiten) |
| eine Herausforderung wartet | Annehmen |
| Suche läuft | Suche stopp |
| Partie läuft | Remis (anbieten oder annehmen) |
| der Gegner bittet um Rücknahme | Rücknahme erlauben |

Mit den Pfeiltasten erreichst du alle Einträge: Lichess ein, die fünf
Bedenkzeiten, Suche stopp, Annehmen, Ablehnen, Remis, Rücknahme ja, Rücknahme
nein, Lichess aus, Aufgeben (mit Rückfrage). Geht ein Befehl gerade nicht, zeigt
die Uhr „geht nicht"; den Grund nennt die Seite.

Ein offenes Menü bleibt sichtbar, auch wenn zwischendurch eine Meldung kommt
oder Lichess neue Zeiten schickt. Ein Zug (deiner oder der des Gegners), das
Ende der Partie und eine neue Partie schließen es; die Menütaste beginnt danach
wieder bei „Partie".

Die Texte der Uhr gibt es auf Deutsch und Englisch, je nach eingestellter
Sprache.

## Sprachansagen

Züge, Partieende und Gegnersuche sagt jeder Sprecher von PicoChess an. Die
Lichess-Meldungen (Herausforderung, Remisangebot, Rücknahmebitte, Fehler)
spricht auf Deutsch nur der Sprecher „Thorsten"; mit den anderen deutschen
Sprechern erscheinen sie nur als Text auf der Uhr. Auf Englisch, Niederländisch,
Französisch, Spanisch und Italienisch sagt sie bei jedem Sprecher eine
Computerstimme der Sprache an, siehe
[`talker/fork-voices/README.md`](../talker/fork-voices/README.md).

„Thorsten" spricht außerdem jeden Zug als einen ganzen Satz („Springer f3",
„Dame schlägt den Turm auf d8", „Bauer E schlägt den Springer auf d5"). Die
anderen Sprecher setzen einen Zug aus einzelnen Wörtern zusammen.

Die Rochade spricht „Thorsten" als „Rochade" mit ch wie in „Dach". Wer lieber
„Roschade" hört, wählt im Menü Ton > Ansagen „Aussprache der Rochade" oder
trägt in `picochess.ini` ein:

    castling-voice = roschade

Dort stellst du auch ein, wie ein Zug klingt: mit oder ohne „Bauer", beim Schlagen
„Dame schlägt den Turm auf F drei" oder „Dame schlägt Turm, F drei", mit oder ohne
Ursprungsfeld, und ob die Rochaden kurz und lang oder klein und groß heißen.

Deine eigenen Züge sagt PicoChess ab Werk nicht an, nur Schach, Matt und Remis
danach. Das ändert im selben Menü „Eigene Züge ansagen"
(`announce-own-moves = True`).

„Thorsten" ist eine Computerstimme. Du wählst ihn bei den Stimmen im
System-Menü der Uhr oder der Weboberfläche, oder in `picochess.ini`:

    computer-voice = de:thorsten
    user-voice = de:thorsten

Woher die Stimme kommt und unter welcher Lizenz sie steht, steht in
[`talker/voices/de/thorsten/README.md`](../talker/voices/de/thorsten/README.md).
Auf einer älteren Installation fehlt der Sprecher im Menü der Uhr, bis er in
`talker/voices/voices.ini` eingetragen ist (Vorlage: `voices-example.ini`); in
der Weboberfläche erscheint er sofort.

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

- Nur Standardschach mit Uhr. Varianten, Partien ohne Uhr, Fernschach und
  Partien, die nicht aus der Grundstellung beginnen, werden nicht übernommen.
- Selbst jemanden herausfordern geht nur in der Lichess-App. PicoChess zeigt
  nur Herausforderungen an, die am Brett spielbar sind (Standardschach mit
  Uhr); andere bleiben für die App liegen.
- Den Sieg beanspruchen, wenn der Gegner die Partie verlassen hat, geht nur in
  der Lichess-App. Ohne das endet die Partie, wenn seine Zeit abgelaufen ist.
- Wer am Display steht, darf in eine laufende Partie eingreifen, auch in die eines anderen.
- Das Anmelden bei Lichess ist gegen einen nachgebauten Server geprüft, noch nicht gegen
  lichess.org selbst.
- Geprüft wurde mit einem nachgebauten DGT-Brett samt DGT 3000, das dieselben
  Daten schickt wie die Geräte über das Kabel, gegen einen nachgebauten Server
  und gegen die echte Lichess-Server-Software auf einem eigenen Rechner. Am
  echten DGT-Brett mit DGT 3000 und gegen lichess.org selbst ist diese Fassung
  noch nicht erprobt, ebenso wenig an echten Brettern anderer Hersteller; für diese
  gibt es ebenfalls Nachbildungen. Für den ersten Versuch empfiehlt sich eine Partie gegen
  den Lichess-Computer (siehe „Spielen"), danach eine ungewertete Partie.

## Wenn etwas nicht geht

| Anzeige | Bedeutung |
| --- | --- |
| „Wähle zuerst auf der Lichess-Seite, wer spielt" | An der Uhr oder beim Start: Kein Benutzer erlaubt es am Schachcomputer ohne Passwort. |
| „Lichess kennt dieses Token nicht" (Seite) | Es wurde bei Lichess gelöscht oder nicht ganz eingetippt. |
| „darf nicht am Brett spielen" (Seite) | Dem Token fehlt das Recht `board:play`. Ein neues anlegen. |
| „Das hat zu lange gedauert" (Seite) | Zwischen „Mit Lichess verbinden" und der Erlaubnis lagen mehr als 15 Minuten, oder PicoChess wurde neu gestartet. Noch einmal beginnen. |
| „kein Brett" (Uhr) / „Es ist kein Brett verbunden" (Seite) | Das elektronische Brett anschließen und einschalten. Findet PicoChess es, verschwindet der Hinweis. |
| „Lichess braucht ein elektronisches Brett" (Seite) | Als Brett-Typ ist „kein Brett" eingestellt (Menü > System > E-Brett-Typ). |
| „login..." bleibt stehen (Uhr) / „Verbinde…" (Seite) | Der Pi erreicht Lichess nicht. WLAN und Internet prüfen; er versucht es von selbst weiter. |
| „login error" (Uhr) / „lässt PicoChess mit diesem Konto nicht mehr spielen" (Seite) | Das Konto trennen und neu verbinden. |
| „zu schnell" | Die Partie ist für die Brett-Schnittstelle zu schnell (Blitz oder Bullet). |
| „nur Standard" | Keine Standardpartie aus der Grundstellung mit Uhr. Oft ist es die Bedenkzeit „Unbegrenzt", die Lichess gegen den Computer und gegen Freunde vorschlägt. |
| „Zug Fehler" | Lichess hat einen Zug abgelehnt; PicoChess stellt die Stellung des Servers wieder her. |
| „geht nicht" | Der Befehl passt gerade nicht, zum Beispiel Annehmen ohne Herausforderung oder ein Remisangebot, das Lichess nicht weitergibt. Den Grund nennt die Seite. |
| „Ausschalten geht erst, wenn die Lichess-Partie beendet ist" (Seite) | Lichess lässt sich während einer Partie nicht ausschalten. |
| „Partie abgebrochen" gleich zu Beginn | Lichess hat die Partie beendet, weil ein erster Zug zu spät kam (siehe „Der erste Zug eilt"). |

Die Seite spricht die Sprache von PicoChess (`language` in `picochess.ini`), auch bei den Gründen. Antworten des Lichess-Servers selbst erscheinen auf Englisch,
bis auf die wichtigsten (Spielsperre, zu viele Anfragen).

Bei Verbindungsabbrüchen versucht PicoChess es von selbst erneut, während
einer Partie spätestens alle vier Sekunden, und gleicht danach Stellung und
Uhr mit dem Server ab. Ein Zug, den du ohne Verbindung machst, geht hinaus,
sobald sie wieder steht. Solange die Verbindung fehlt, zeigt die Uhr nichts
davon an; die Zeit läuft beim Server weiter. Hat der Gegner inzwischen
gezogen, sagt die Uhr seinen Zug wenige Sekunden nach der Rückkehr des Netzes
an.

Startet der Pi mitten in einer Partie neu und steht `lichess = true` in
`picochess.ini`, übernimmt PicoChess die Partie wieder. Hat der Gegner
inzwischen gezogen und stehen die Figuren noch wie vor seinem Zug, sagt die
Uhr den Zug an wie jeden anderen.

Einzelheiten stehen im Protokoll von PicoChess (`/opt/picochess/logs/`),
Suchwort `lichess`.

## Lizenz

PicoChess steht unter der GNU General Public License, Version 3 oder später.
Die Lichess-Erweiterung ist eine Änderung dieses Forks und steht unter
derselben Lizenz. Welche Dateien geändert wurden, steht in
[`FORK-CHANGES.md`](../FORK-CHANGES.md).
