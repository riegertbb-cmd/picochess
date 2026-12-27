# Anmelden auf Handy, Tablet und PC

*English summary: other devices sign in with a name and a password of PicoChess, no longer with the user of the Raspberry
Pi. The users are the players of the chess trainer. A setup code, shown once on the display or by a command, makes the
first administrator in the browser. Administrators may do everything, all other users only reach the trainer and see only
themselves. On the display of the chess computer nobody signs in.*

> **Stand:** Geprüft mit dem laufenden Programm und einem Browser in den Größen von Display, PC und Handy. Auf dem echten
> Raspberry Pi, einem echten Handy und mit der Bildschirmtastatur des Geräts noch nicht.

## Der Anfang

1. Am Display **Menü > System > Benutzer** öffnen. Dort stehen eine Adresse und der **Einrichtungscode**, zum Beispiel
   `7KQM-2XTB`.
2. Auf dem Handy oder PC, das im selben Netz ist, diese Adresse öffnen. Code, einen Namen und ein neues Passwort mit
   mindestens 8 Zeichen eingeben.

Damit ist der erste **Verwalter** angelegt und das Gerät angemeldet. Der Code ist verbraucht. Gibt es im Trainer schon
einen Spieler mit diesem Namen, wird er zum Verwalter und behält seinen Lernstand.

**Ohne Display** zeigen `install-picochess.sh` und `install-appliance.sh` den Code am Ende an. Wer PicoChess schon länger
installiert hat, bekommt ihn nach dem Update mit diesem Befehl auf dem Schachcomputer (per SSH, ohne `sudo`):

    cd /opt/picochess && venv/bin/python3 -m accounts code

## Wer was darf

| | Verwalter | Andere Benutzer | Ohne Anmeldung |
| --- | --- | --- | --- |
| Zuschauen, auf der Hauptseite spielen, Schachuhr drücken | ja | ja | ja, wie bisher |
| Schachtrainer | alle Spieler | nur sich selbst | nein |
| Einstellungen, Engine, WLAN, Updates, Ausschalten, PGN hochladen | ja | nein | nein |
| Benutzer und Passwörter | alle | nur das eigene Passwort | nein |

**Am Schachcomputer selbst** braucht niemand ein Passwort. Wer davor steht, darf alles.

Ein Spieler ohne Passwort übt nur am Gerät. Übt gerade jemand anders, sieht ein Spieler auf seinem Handy nur, dass
besetzt ist, nicht wer.

## Die Seite Benutzer

Zu finden unter **Menü > System > Benutzer**, im Trainer unter **Benutzer und Passwörter** oder unter `/users`.

- **Neuer Benutzer** legt einen Spieler an, wenn gewünscht gleich mit Passwort (mindestens 4 Zeichen).
- **Passwort geben / ändern** setzt ein neues. Alle Geräte dieses Benutzers müssen sich danach neu anmelden. Für das eigene
  Passwort fragt die Seite nach dem bisherigen.
- **Mehr…** macht jemanden zum Verwalter oder nimmt ihm das wieder, meldet alle seine Geräte ab oder nimmt das Passwort
  weg. Der Spieler und sein Lernstand bleiben.
- Bild, Stufe und Löschen stehen im Trainer. Ein gelöschter Spieler ist sofort überall abgemeldet. Der einzige Verwalter
  lässt sich weder löschen noch herabstufen.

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
- Nach fünf falschen Versuchen muss ein Gerät eine Minute warten, danach immer länger, höchstens 15 Minuten.
- **Name und Passwort gehen unverschlüsselt durch das Heimnetz**, weil PicoChess noch kein HTTPS kann. Nimm deshalb ein
  Passwort, das du sonst nirgends benutzt, und gib PicoChess nicht im Router für das Internet frei.
- Die Spielaktionen der Hauptseite sind für jeden im Heimnetz offen, wie im ursprünglichen PicoChess.
- Der Browser fragt nicht mehr nach dem Benutzer des Raspberry Pi. Programme, die ihn bisher mitgeschickt haben (HTTP
  Basic), funktionieren weiter, mit den Rechten eines Verwalters.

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
| `POST /users/action` | `action`: `add`, `password`, `admin`, `remove`, `sign_out_all` |

Wird etwas abgelehnt, antwortet PicoChess mit 401 (nicht angemeldet) oder 403 (kein Verwalter), und
`X-PicoChess-Login` nennt `user` oder `admin`.
