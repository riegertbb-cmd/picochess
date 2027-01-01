# Anmelden auf Handy, Tablet und PC

*English summary: other devices sign in with a name and a password of PicoChess, no longer with the user of the Raspberry
Pi. The users are the players of the chess trainer. A setup code, shown once on the display or by a command, makes the
first administrator in the browser; the display can do it as well. Administrators may do everything, all other users only
reach the trainer and see only themselves. Administrators decide whether every user may add users or only those they allow.
On the display of the chess computer nobody signs in; it asks for a password only for rights and new users.*

> **Stand:** Geprüft mit dem laufenden Programm und einem Browser in den Größen von Display, PC und Handy. Auf dem echten
> Raspberry Pi, einem echten Handy und mit der Bildschirmtastatur des Geräts noch nicht.

## Der Anfang

**Direkt am Display:** **Menü > System > Benutzer** öffnen, **Ersten Verwalter anlegen** antippen, einen Namen und ein
neues Passwort mit mindestens 8 Zeichen eingeben. Das geht nur, solange es noch keinen Verwalter gibt.

**Oder auf dem Handy oder PC:**

1. Am Display **Menü > System > Benutzer** öffnen. Dort stehen eine Adresse und der **Einrichtungscode**, zum Beispiel
   `7KQM-2XTB`.
2. Auf dem Handy oder PC, das im selben Netz ist, diese Adresse öffnen. Code, einen Namen und ein neues Passwort mit
   mindestens 8 Zeichen eingeben.

Damit ist der erste **Verwalter** angelegt, und das Handy oder der PC ist angemeldet. Der Code ist verbraucht. Gibt es im Trainer schon
einen Spieler mit diesem Namen, wird er zum Verwalter und behält seinen Lernstand.

**Ohne Display** zeigen `install-picochess.sh` und `install-appliance.sh` den Code am Ende an. Wer PicoChess schon länger
installiert hat, bekommt ihn nach dem Update mit diesem Befehl auf dem Schachcomputer (per SSH, ohne `sudo`):

    cd /opt/picochess && venv/bin/python3 -m accounts code

## Wer was darf

| | Verwalter | Andere Benutzer | Ohne Anmeldung |
| --- | --- | --- | --- |
| Zuschauen, auf der Hauptseite spielen, Schachuhr drücken | ja | ja | ja |
| In eine laufende Partie gegen die Engine eingreifen, siehe [unten](#wer-die-partie-steuert) | nur wer spielt | nur wer spielt | nur wer spielt |
| Spieltasten der virtuellen Uhr (letzter Zug, Bewertung, Pause, Tipp, Seitenwechsel), solange ihr Menü zu ist | ja | ja | ja |
| Schach-Apps starten und beenden | ja | ja | ja |
| Auf Lichess spielen, siehe [lichess.md](lichess.md) | nur mit dem eigenen Konto | nur mit dem eigenen Konto | nein |
| Mitspielen auf der Hauptseite, während jemand auf Lichess spielt | nur der Spieler | nur der Spieler | nein |
| Schachtrainer | alle Spieler | nur sich selbst | nein |
| Stimme, Sprechtempo und Lautstärke, siehe [unten](#stimme-lautstärke-und-sprechtempo) | ja | nur wer gerade spielt | nur wer gerade spielt |
| Andere Einstellungen, Engine, WLAN, Updates, Ausschalten, Neustart, PGN hochladen | ja | nein | nein |
| Menü der virtuellen Uhr; Befehle, die eine Brettstellung vortäuschen | ja | nein | nein |
| Benutzer und Passwörter | alle | nur das eigene Passwort | nein |
| Neue Benutzer anlegen | ja | je nach Einstellung, siehe unten | nein |

Zum Spielen gehört auch: Stellung setzen, Partie speichern und laden, Zug zurücknehmen, Tutor und
andere Züge der Engine an oder aus.

**Am Schachcomputer selbst** meldet sich niemand an. Wer davor steht, darf fast alles. Nach einem Passwort fragt er nur

- für das Lichess-Konto eines Benutzers nach dessen Passwort,
- für neue Benutzer, wenn nicht jeder sie anlegen darf, nach dem eines Verwalters oder Berechtigten,
- wenn es um Rechte geht (wer Verwalter ist und wer Benutzer anlegen darf), nach dem eines Verwalters.

Solange es keinen Verwalter gibt, entfallen die beiden letzten. Das gilt für seinen eigenen Browser
mit der Adresse `127.0.0.1` oder `localhost`. Unter einem anderen Namen, etwa `http://raspberrypi`, muss man sich auch dort
anmelden.

**WLAN ohne Anmeldung einrichten** (`/onboard`, nur ohne Kiosk-Installation) geht aus dem Heimnetz, bis der erste Verwalter
angelegt ist. Danach braucht es einen Verwalter. Mit `allow-onboard-without-auth = false` ist es von Anfang an zu.

Ein Spieler ohne Passwort übt nur am Gerät. Übt gerade jemand anders, sieht ein Spieler auf seinem Handy nur, dass
besetzt ist, nicht wer.

## Wer neue Benutzer anlegen darf

Das stellt ein Verwalter auf der Seite **Benutzer** unter **Wer darf neue Benutzer anlegen?** ein. Es gilt auf dem Handy,
am PC und am Display, auf der Seite **Benutzer** und im Trainer.

- **Nur Verwalter und Berechtigte** (ab Werk): Einen Benutzer berechtigt ein Verwalter unter **Mehr… > Darf Benutzer
  anlegen**. Der Benutzer braucht dafür ein Passwort. Am Display wählt man, wer es erlaubt, und gibt dessen Passwort ein.
- **Jeder Benutzer**: Auf einem anderen Gerät muss man angemeldet sein. Am Display geht es ohne Passwort.

Wer anlegen darf, bekommt damit keine weiteren Rechte: Er sieht die anderen Benutzer nicht, macht niemanden zum Verwalter und
ändert keine Passwörter. Er kann dem neuen Benutzer nur gleich beim Anlegen eins geben. Einen Namen, den es schon gibt, kann nur
ein Verwalter noch einmal vergeben.

**Grenze:** Ein vergessenes Passwort lässt sich am Display ohne Anmeldung neu setzen. Wer am Schachcomputer steht, kann also
das Passwort eines Verwalters ändern und dann alles erlauben. Das fällt auf, denn das alte Passwort gilt nicht mehr und alle
Geräte dieses Verwalters sind abgemeldet.

## Auf der Partieseite an- und abmelden

- Unter der Kopfzeile des Menüs steht, wer angemeldet ist, daneben **Abmelden** oder **Anmelden**. Im Aussehen „Elfenbein und
  Schwarz“ geht es auch mit einem Tipp auf den eigenen Namen in der Uhr.
- Wer ohne das Recht dazu etwas auswählt, sieht im Menü „Nicht geändert“ und meldet sich von dort an. Die Auswahl wird
  danach übernommen, wenn die Anmeldung im selben Browserfenster innerhalb von zehn Minuten gelingt. Das gilt nur für
  Einstellungen wie Engine, Bedenkzeit, Modus, Tutor und Stimme, nie für Ausschalten, Neustart oder etwas in der Partie.
- Am Schachcomputer selbst steht dort nichts, weil sich niemand anmelden muss.

## Stimme, Lautstärke und Sprechtempo

*In short: whoever plays just now may set the voice, its speed and the volume from their own device, even without signing in. Who
only watches may not. The change counts for the whole chess computer and stays after the game.*

Wer gerade spielt, stellt diese drei im Menü unter **Ton** auch ohne Anmeldung auf dem eigenen Gerät ein. Wer nur zuschaut, kann
das nicht, damit niemand dem Spieler die Ansage verstellt. Am Display und als Verwalter geht es immer.

- Die Änderung gilt für den **ganzen Schachcomputer** und bleibt nach der Partie so. Wer mithört, hört sie auch.
- **Gegen die Engine** sind es die Geräte, die [die Partie steuern](#wer-die-partie-steuert): am Bildschirm das eine, auf dem
  gespielt wird, am elektronischen Brett alle, die dort die Tasten haben.
- **Auf Lichess** ist es der angemeldete Benutzer, mit dessen Konto gespielt wird.
- **Zwei Spieler an der Schachuhr**, eine Lektion im Trainer, eine Schach-App und die Analyse zählen nicht, denn dort weiß PicoChess
  nicht, welches Gerät einem Spieler gehört. Dann geht es am Display oder als Verwalter.
- Eine Partie läuft ab dem ersten Zug oder sobald die Uhr läuft, bis zum Ergebnis.
- Welche Züge angesagt werden, die Töne und „Nur Handy/PC spricht“ ändert weiter nur ein Verwalter.

## Dein Name in der Partie

*In short: your name is in the game, on the page and in the PGN, as soon as you open the page of the game signed in, unless
somebody else is playing. Without signing in, at the display and on the board, it is the name of `pgn-user`; as long as that
is only "Player", the one user who has the page open lends their name.*

- Öffnest du angemeldet die Partieseite, steht dein Name sofort in der Uhr, im Verlauf und in der gespeicherten PGN-Datei,
  solange noch **kein Zug** gespielt ist. Das gilt auch, wenn das Gerät dich noch kennt und du die Seite nur neu lädst.
- Startest du auf einem angemeldeten Gerät eine **neue Partie**, ist es deine. Dein Name bleibt, auch wenn du dich dabei
  abmeldest.
- **Niemand verdrängt den Namen eines anderen Benutzers** aus dessen Partie, auch nicht, wer angemeldet nur zuschaut. Beendete und
  geladene Partien behalten ihre Namen.
- Startest du ohne Anmeldung, am Display oder durch Aufstellen der Figuren nach einer gespielten Partie, steht dort der
  Name aus `picochess.ini` (`pgn-user`, im Menü unter **Partie > Spielerinfo**). Die Anmeldung ändert ihn nicht.
- Ist dort kein Name eingetragen (ab Werk „Spieler“), springt der Benutzer ein, der gerade als **einziger** angemeldet die
  Partieseite offen hat, auch mitten in der Partie. Sind es mehrere, weiß PicoChess nicht, wer spielt, und es bleibt bei „Spieler“.
  Hat jemand die Partie auf einem eigenen Gerät ohne Anmeldung gestartet, bleibt es ebenfalls dabei, bis der Benutzer die Seite
  neu öffnet.
- **Spielt jemand anderes am Brett**, während nur du die Seite offen hast, steht also dein Name in dieser Partie. Schließ dann die
  Seite, bevor die Partie beginnt, oder trag unter **Partie > Spielerinfo** einen Namen ein. Der bleibt dann stehen, wenn niemand vor dem ersten Zug die Seite öffnet.
- Meldest du dich vor dem ersten Zug ab, geht dein Name wieder, es sei denn, du hast die Partie selbst gestartet.
- Die Wertungszahl gehört zu diesem eingestellten Namen. Bei anderen steht ein Strich, und ihre Ergebnisse gegen eine
  Engine, die sich der Spielstärke anpasst, ändern die Zahl nicht. Steht in `pgn-user` nur „Player“, gehört sie
  niemandem bestimmtes, und jede Partie zählt.
- Die laufende Partie sieht jeder im Heimnetz, also auch den Namen. Hast du in `picochess.ini` eine Mail-Adresse
  eingetragen, geht er mit den Partien dorthin.

## Wer die Partie steuert

*In short: a game against the engine is controlled by the device it is played on, all others watch. On an electronic board the
board, its clock and the display always count, and so does the device the game was begun on. Others can ask. The game of a guest
is handed over to them; that of a user only goes to the same user, for anybody else it is saved and ended first. Who plays can
agree, decline or switch the questions off. Without an answer it happens after one minute, on a board after five.*

PicoChess kann auf vielen Geräten zugleich offen sein. In einer Partie gegen die Engine steuert nur, wer spielt: Züge, neue
Partie, Zug zurück, Aufgeben, Pause, Engine, Modus und Bedenkzeit. Alle anderen sehen zu, und ein Streifen über den Tasten sagt,
wer spielt. Ein Gerät ist ein Browser. Neu laden, ein kurzer Ausfall des WLANs oder ein zweites Fenster ändern nichts.

- **Am Bildschirm** steuert das eine Gerät, auf dem gespielt wird.
- **Am elektronischen Brett** zählen das Brett, seine Uhr und das Display immer. Dazu kommen das Gerät, auf dem die Partie
  begonnen wurde, und jedes Gerät, das mit demselben Namen angemeldet ist. Begann die Partie am Brett oder am
  Display und steht dein Name darin, weil du als Einziger die Seite offen hast, gilt das auch für dein Gerät. Begann sie jemand
  auf seinem eigenen Gerät, bleibt sie seine, auch wenn du die Seite öffnest.

### Von einem anderen Gerät aus

| Wessen Partie läuft? | Was geht |
| --- | --- |
| deine eigene, du bist hier genauso angemeldet | **Hier weiterspielen**, sofort und ohne Frage |
| deine eigene, und du stehst am Display | **Das ist meine Partie** und dein Passwort |
| die eines Gastes, am Bildschirm | **Übernehmen**: fragt dort an |
| die eines Gastes, am Brett | **Mitsteuern**: fragt dort an. Du bekommst die Tasten, gezogen wird weiter am Brett |
| die eines anderen Benutzers | **Selbst spielen**: fragt dort an. Seine Partie wird gespeichert und beendet, und du beginnst eine eigene |

Die Partie eines angemeldeten Benutzers bekommt niemand sonst, auch kein Verwalter.

### Wenn jemand anfragt

Auf dem Gerät, auf dem gespielt wird, und am Display steht im Streifen, wer spielen möchte und wie lange noch Zeit ist. An
einem Brett sagen es auch die Uhr („Anfrage“) und die Stimme.

- **Zustimmen**, **Ablehnen** oder **Nicht mehr fragen**. Nach einem Nein darf dasselbe Gerät erst in zwei Minuten wieder
  fragen. „Nicht mehr fragen“ gilt für alle, bis die Partie endet oder zehn Minuten lang nichts geschieht.
- **Einfach weiterspielen** lehnt ebenfalls ab: ein Zug, ein Tipp auf die Seite oder eine bewegte Figur auf dem Brett.
- **Ohne Antwort** wird übergeben, am Bildschirm nach einer Minute, an einem Brett nach fünf.
- Die Bedenkzeit läuft weiter. Endet die Partie vorher, ist die Anfrage erledigt.
- Wer anfragt, lässt die Seite offen. Ist sie länger als zehn Sekunden weg, weil sie geschlossen oder das Handy gesperrt wurde,
  verfällt die Anfrage.

### Eine unterbrochene Partie weiterspielen

Wurde deine Partie für jemand anderen beendet, ist sie mit den Restzeiten gespeichert. Auf der Partieseite steht dann **Deine
unterbrochene Partie ist gespeichert** mit **Weiterspielen** und **Verwerfen**, am Display steht sie in der Frage zu „Neue Partie“
und verlangt dein Passwort. Aufgehoben wird nur die letzte. Mit einem elektronischen Brett stellst du danach die Figuren auf.

### Was sonst noch gilt

- Meldest du dich als Gast mitten in der Partie an, ist sie ab dann deine. Meldest du dich ab, bleibt sie deine; zum
  Weiterspielen meldest du dich wieder an.
- Lichess, eine Schach-App und der Trainer beginnen während einer Partie nur, wenn du es willst oder jemand am Display. Zwei Spieler an
  der Schachuhr drücken sie so lange von Hand, das Brett gehört der laufenden Partie.
- Ausschalten und Neustart fragen vorher, wenn jemand spielt.
- Nach einem Neustart gehört eine fortgesetzte Partie wieder demselben Spieler.
- In der Analyse und beim Nachspielen steuern alle wie bisher, denn dort spielt niemand gegen die Engine. Eine Partie, die so
  lange oder während einer Lektion ruht, gehört danach wieder dem, der sie spielt.
- Nach dem Ende darf jeder eine neue Partie beginnen. Mit der alten weitermachen, etwa nach „Zug zurück“, kann nur, wer sie
  gespielt hat.
- Auch eine hochgeladene PGN-Datei ersetzt keine Partie, die jemand anderes spielt.
- Programme ohne Browser, etwa der [MCP-Server](../mcp-server/README.md), zählen als Gast.

> **Stand der Prüfung:** Mit dem echten Programm, mehreren Browsern und einem nachgebauten DGT-Brett erprobt, nicht mit einem
> echten Brett, einem echten Handy oder auf dem Raspberry Pi.

## Die Seite Benutzer

Zu finden unter **Menü > System > Benutzer**, im Trainer unter **Benutzer und Passwörter** oder unter `/users`.

- **Neuer Benutzer** legt einen Spieler an, wenn gewünscht gleich mit Passwort (mindestens 4 Zeichen).
- **Passwort geben / ändern** setzt ein neues. Alle Geräte dieses Benutzers müssen sich danach neu anmelden. Für das eigene
  Passwort fragt die Seite nach dem bisherigen. Setzt es jemand anders, wird das Lichess-Konto dieses Benutzers getrennt.
- **Mehr…** macht jemanden zum Verwalter oder nimmt ihm das wieder, meldet alle seine Geräte ab oder nimmt das Passwort
  weg. Der Spieler und sein Lernstand bleiben.
- Bild, Stufe und Löschen stehen im Trainer. Ein gelöschter Spieler ist sofort überall abgemeldet.
- Am Display braucht es dafür das Passwort eines Verwalters. Nur ein neues Passwort setzen geht dort ohne.
- Wer auf einem anderen Gerät jemanden zum Verwalter macht oder einem Verwalter das Recht oder das Passwort nimmt, gibt dabei
  **sein eigenes Passwort** ein. Ein liegen gelassenes Handy reicht dafür also nicht.
- Ein Verwalter lässt sich nicht löschen, erst muss er hier das Recht verlieren. Der einzige Verwalter kann es nicht verlieren.
- Ein Benutzer kann sich im Trainer umbenennen, aber nicht so, wie schon ein anderer heißt.

Ein Gerät bleibt angemeldet, bis man sich abmeldet oder es 90 Tage nicht benutzt. Je Benutzer sind es höchstens zehn.

## Passwort vergessen

- Ein Verwalter setzt auf der Seite **Benutzer** ein neues.
- Am Display geht das für jeden, auch für den Verwalter, ohne Anmeldung.
- Ohne Display hilft der Befehl von oben. Der neue Code gilt eine Stunde. Auf der Anmeldeseite **Passwort vergessen?** und
  **Einrichtungscode eingeben** antippen.

## Sicherheit

- Passwörter werden nur als Hash gespeichert (scrypt mit eigenem Salz), angemeldete Geräte nur als SHA-256 eines
  Zufallswerts. Sie liegen in `~/.local/share/picochess-trainer/zugang.json`, die nur der Benutzer von PicoChess lesen
  darf.
- Nach fünf falschen Versuchen muss ein Gerät eine Minute warten, danach immer länger, höchstens 15 Minuten. Das Display
  zählt dabei als ein Gerät, auch wenn dort verschiedene Leute ein Passwort eingeben.
- Die Datei trägt eine Versionsnummer. Wer neue Benutzer anlegen darf, steht erst darin, wenn ein Verwalter die Einstellung
  oder eine Berechtigung benutzt hat; bis dahin liest sie auch ein älteres PicoChess. Stammt die Datei von einem neueren
  PicoChess, etwa nach einem zurückgenommenen Update, ändert das ältere nichts an ihr: Niemand kann sich anmelden und niemand
  legt neue Benutzer an, bis das Update wieder eingespielt ist. Spielen und Üben gehen weiter.
- **Name und Passwort gehen unverschlüsselt durch das Heimnetz**, weil PicoChess noch kein HTTPS kann. Nimm deshalb ein
  Passwort, das du sonst nirgends benutzt, und gib PicoChess nicht im Router für das Internet frei.
- Die Spielaktionen der Hauptseite sind für jeden im Heimnetz offen, wie im ursprünglichen PicoChess.
- Der Benutzer des Raspberry Pi spielt hier keine Rolle mehr. Wer ein eigenes Programm hat, das ihn mitschickt (HTTP
  Basic), kann das mit `web-system-login = True` in `picochess.ini` erlauben, nach einem Neustart mit den Rechten eines
  Verwalters. Besser nicht ohne Grund: Dann lässt sich dort auch das Passwort für SSH raten, und jeder falsche Versuch hält
  PicoChess einige Sekunden an.

## Technik

Das Paket `accounts/`: `store.py` (Datei, Passwörter, Code), `service.py` (Regeln, Bremse), `web.py` (Seiten, `Guard`),
`login.js` (bietet auf jeder Seite die Anmeldung an, wenn PicoChess etwas ablehnt). Regeln für Änderungen stehen in
[`AGENTS.md`](../AGENTS.md), Abschnitt „Signing In On Other Devices".

| Adresse | Zweck |
| --- | --- |
| `/login?next=…` | Seite zum Anmelden und für den Einrichtungscode |
| `GET /login/status` | `has_admin`, `signed_in`, `admin`, `name`, `here` |
| `POST /login/action` | `action`: `in` (`name`, `password`), `setup` (auch `code`), `out` |
| `/users` | Seite der Benutzer |
| `GET /users/status` | die Benutzer, die dieses Gerät sehen darf; am Display auch Code und Adresse |
| `POST /users/action` | `action`: `first` (erster Verwalter, nur am Display), `add`, `password`, `admin`, `may_add`, `adding` (`everyone`), `remove`, `sign_out_all`; `old` ist das Passwort dessen, der fragt, am Display das von `by`, der es erlaubt |

Wird etwas abgelehnt, antwortet PicoChess mit 401 (nicht angemeldet) oder 403 (kein Verwalter), und
`X-PicoChess-Login` nennt `user` oder `admin`.
