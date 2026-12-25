# Schachcomputer mit Display: Kiosk, Updates, Ausschalten

*English summary: `sudo ./install-appliance.sh` turns a Raspberry Pi OS Lite (64 bit,
Trixie) into a chess computer. PicoChess fills the connected display, can be updated and
switched off from there, and nobody gets to the operating system. The script prints
English messages unless the language is German; `--help` lists its options.*

Nach dem Einschalten erscheint PicoChess direkt auf dem Display. Tippen genügt für
alles: spielen, einstellen, Updates einspielen, herunterfahren. Auf das Betriebssystem
kommt man vom Display aus nicht. Die Wartung über SSH und die Bedienung vom Handy
(`http://<Name-des-Pi>/`) gehen weiter wie bisher.

Es gibt keinen Desktop. Gebraucht werden nur ein kleiner Fensterverwalter (labwc) und
der Browser Chromium.

## Was du brauchst

- Raspberry Pi 4 oder 5 mit mindestens 2 GB Speicher. Ohne eigenes Display
  (`display=off`) genügt weniger.
- **Raspberry Pi OS Lite, 64 Bit, Version 13 (Trixie)**, frisch installiert reicht. Der
  Benutzername ist frei wählbar. Beim Beschreiben der Karte mit dem Raspberry Pi Imager
  gleich Benutzer, WLAN und SSH einstellen, denn die Installation läuft über SSH.
- Eine Internetverbindung und 6 GB freien Platz.
- Für das Display: ein Touch-Display am DSI-Anschluss (zum Beispiel das Raspberry Pi
  Touch Display 2) oder ein beliebiger Bildschirm an HDMI.

## Installieren

Als normaler Benutzer anmelden, nicht als root:

```sh
curl -fsSLO https://raw.githubusercontent.com/riegertbb-cmd/picochess/master/install-appliance.sh
chmod +x install-appliance.sh
sudo ./install-appliance.sh check                  # sieht nur nach, ob alles passt
sudo ./install-appliance.sh language=de fan=steps  # installiert, hier mit Lüfter
sudo reboot
```

Fehlt PicoChess, wird es mitinstalliert (10 bis 30 Minuten). Ist es schon da, bleiben
`picochess.ini`, Schachprogramme, Bücher, Partien und ROMs unverändert. In diesem Fall
liegt das Skript auch in `/opt/picochess`.

Das Skript darf beliebig oft laufen. Bricht es ab, nennt es den Schritt und den Grund;
nach dem Beheben gibt man denselben Befehl noch einmal ein, und es macht dort weiter, wo
es aufgehört hat.

### Optionen

Eine Option, die man nicht nennt, bleibt, wie sie ist. In der Tabelle steht der Wert einer
neuen Installation.

| Option | Neu | Bedeutung |
| --- | --- | --- |
| `board=` | `noeboard` | Brett: `noeboard` (noch keines), `dgt`, `certabo`, `chesslink`, `chessnut`, `ichessone`, `citrine` |
| `port=` | leer | Serieller Anschluss des Bretts, zum Beispiel `/dev/ttyUSB0`. Nur der Novag Citrine braucht ihn, die anderen Bretter findet PicoChess selbst. Mehr dazu in [boards.md](boards.md). |
| `clock=` | `none` | Uhr: `none`, `dgt3000` (steckt am Brett), `dgtpi` (eingebaut in einen DGT Pi) |
| `engines=` | `small` | Schachprogramme: `small` (Stockfish und Lc0), `none`. Vorhandene bleiben immer, wie sie sind. |
| `language=` | `en` | Sprache: `en`, `de`, `nl`, `fr`, `es`, `it` |
| `voice=` | `de:thorsten` | Stimme, `Sprache:Sprecher`, ein Ordner unter `talker/voices` |
| `display=` | `on` | `off`: kein Kiosk, Bedienung nur von Handy oder PC; Updates und Ausschalten gehen auch dort |
| `rotate=` | `auto` | Bild drehen: `auto`, `0`, `90`, `180`, `270`. `auto` dreht ein hochkantes eingebautes Display ins Querformat. |
| `zoom=` | `1` | Größe der Darstellung, `0.5` bis `3` |
| `sound=` | `keep` | `wm8960`: Audio-HAT mit WM8960 einrichten; `keep`: Ton lassen, wie er ist |
| `fan=` | `off` | Lüfter mit Steuerleitung an GPIO 14: `steps` (vier Drehzahlen), `switch` (an oder aus), `off` |
| `quiet=` | `off` | `on`: keine Textzeilen auf dem Display, während der Computer startet |

Eine einzelne Einstellung ändert man später zum Beispiel so:
`sudo ./install-appliance.sh rotate=270`, danach `sudo reboot`.

Steht das Bild auf dem Kopf, hilft `rotate=270` statt der automatischen 90 Grad (oder
umgekehrt). Das Tippen dreht sich mit.

**Großes Programmpaket.** Das Originalprojekt PicoChess bietet neben `small` auch `large` an:
viele weitere Schachprogramme, darunter die Emulation alter Schachcomputer (MAME). Dieses
Skript lädt das Paket nicht. Wer es möchte, holt es nach der Installation so nach (rund 1,3 GB
Download, Einzelheiten in [install-engines.md](../install-engines.md)):

```sh
cd /opt/picochess
sudo systemctl stop picochess
./update-engines.py large
sudo systemctl start picochess
```

Vorhandene ROMs und die eigene Auswahl alter Schachcomputer bleiben dabei erhalten.

**ROMs.** Die alten Schachcomputer brauchen die ROMs der Originalgeräte. Dieser Fork
installiert keine, auch nicht mit `large`. Fehlen sie, lässt sich der Schachcomputer nicht
wählen; auf der Uhr steht `no ROMs` oder `ROMs fehlen`, und es spielt weiter das bisherige
Programm. Eigene ROMs, die du rechtmäßig besitzt, gehören nach
`/opt/picochess/engines/mame_emulation/roms/`. Wie die Dateien heißen müssen, steht in
[install-engines.md](../install-engines.md#roms-of-historic-chess-computers). Ist beim Start ein
Schachcomputer ohne ROMs eingestellt, meldet PicoChess das und spielt mit einem anderen
Programm.

**Lizenzen.** Das Paket `large` kommt vom Originalprojekt; bei einem Teil davon sind die Rechte
ungeklärt oder eingeschränkt. Was du selbst hinzufügst (zum Beispiel Stimmen, Figuren,
Eröffnungsbücher, Netze, Schachprogramme oder ROMs), gehört nicht zu diesem Projekt. In beiden
Fällen bist du selbst dafür verantwortlich, dass du es nutzen darfst. Was PicoChess selbst mitbringt oder lädt, samt
Lizenz und Quelle, steht in der Weboberfläche unter „Lizenzen und Quellen“ und in
[THIRD-PARTY.md](../THIRD-PARTY.md).

**Weitere alte Schachcomputer.** Andere ROMs sind weder in diesem Skript noch im großen
Paket enthalten. Wer Programme und
ROMs rechtmäßig besitzt, rüstet sie selbst nach, siehe [install-engines.md](../install-engines.md).
Updates lassen sie unverändert. Der Menüpunkt der Uhr zum Aktualisieren der Schachprogramme
(`System`, `Power`) tut auf diesem Gerät deshalb nichts und zeigt `not here`: Im
Originalprogramm räumt er den Ordner der Schachprogramme samt eigener Einträge beiseite und
lädt beim nächsten Start das große Paket. Wer das große Paket möchte, nimmt den Weg oben, der
Vorhandenes erhält.

**Lüfter.** Für den Raspberry Pi 4 Case Fan: Rot an 5 V, Schwarz an GND, Blau an GPIO 14.
Mit `steps` läuft er ab 55 Grad langsam und ab 60, 67,5 und 75 Grad jeweils schneller, mit
`switch` ab 60 Grad voll. GPIO 14 ist sonst die serielle Schnittstelle; sie wird dafür
abgeschaltet.

### Meldungen und Rückgabewerte

| Rückgabewert | Letzte Meldung | Bedeutung |
| --- | --- | --- |
| 0 | `FERTIG. Nach einem Neustart erscheint PicoChess auf dem Display: sudo reboot` | Alles eingerichtet und geprüft |
| 0 | `Alles passt.` | nur bei `check` |
| 1 | `ABGEBROCHEN bei: <Schritt>`, darunter der Grund | Grund beheben, denselben Befehl noch einmal |
| 2 | die Hilfe | Eine Option ist falsch geschrieben; es wurde nichts geändert |

Das ganze Protokoll steht in `/var/log/picochess-appliance-install.log`. Am Ende prüft das
Skript sein Ergebnis selbst und zeigt für jeden Teil `ok` oder `FEHLER`.

| Grund | Abhilfe |
| --- | --- |
| `Es braucht ein 64-Bit-System` | Raspberry Pi OS Lite (64 Bit) auf die Karte schreiben |
| `Es braucht Raspberry Pi OS oder Debian ab Version 13 (Trixie)` | dasselbe, mit der aktuellen Fassung |
| `Es sind … MB freier Platz nötig` | größere Karte |
| `GitHub ist nicht erreichbar` | Netzwerk prüfen (`sudo raspi-config`); auch eine falsche Uhrzeit verhindert die Verbindung |
| `Bitte als normaler Benutzer anmelden und mit sudo starten` | nicht als root anmelden |
| `PicoChess ist nicht vollständig, es fehlt: …` | meist ein abgebrochener Download; denselben Befehl noch einmal |
| `Die Schachprogramme ließen sich nicht vollständig laden` | denselben Befehl noch einmal; halbe Downloads werden nicht übernommen |
| `Diese Pakete ließen sich nicht installieren: …` | denselben Befehl noch einmal; der Grund steht im Protokoll |
| `Das stimmt noch nicht: …` | die Prüfung am Ende hat etwas gefunden; mit dem Protokoll nach Hilfe fragen |

## Bedienen

- **Ausschalten:** Zahnrad ⚙ rechts, `System`, `Ein/Aus`, `Herunterfahren`, dann bestätigen. Danach den
  Strom erst trennen, wenn die grüne Lampe am Pi aus bleibt. An der DGT-Uhr geht es
  wie bisher über deren Menü.
- **Texte eingeben:** Tippt man in ein Textfeld, erscheint eine Tastatur.
- **Dateien** (PGN) laden und speichern geht am Handy oder PC, nicht am Display.
- Hängt PicoChess oder der Browser, startet beides von selbst neu.

## Updates

Vier Minuten nach dem Einschalten und dann alle zwölf Stunden sieht der Computer nach, ob
es etwas Neues gibt. Ohne Internet bleibt er still. Gibt es etwas, erscheint oben eine
Leiste mit `Ansehen` und `Später`, aber **nie während einer Partie**, auch nicht, solange
Lichess oder die Brett-Nachahmung für andere Schach-Apps eingeschaltet ist. Es wird nur
gemeldet, installiert wird erst nach dem Tippen.

Die Update-Seite (`System`, `Ein/Aus`, `PicoChess aktualisieren`, oder am Handy
`http://<Name-des-Pi>/update`) zeigt zwei Dinge getrennt:

- **PicoChess**, mit einer Liste der Änderungen. Quelle ist der Branch `master` dieses
  Forks. Die neue Version wird neben der laufenden vorbereitet und geprüft und erst dann
  eingesetzt. Startet sie nicht oder erscheint sie nicht auf dem Display, kommt die alte von
  selbst zurück. Das gilt auch, wenn mitten im Update der Strom ausfällt.
- **Betriebssystem**, die Pakete des Raspberry Pi OS. Das kann eine Viertelstunde und
  länger dauern, danach startet der Computer neu. In dieser Zeit bitte nicht
  ausschalten: Hier gibt es keinen Weg zurück zum alten Stand.

Ein Update von PicoChess frischt auch den Bluetooth-Dienst auf, mit dem Schach-Apps vom
Handy das Brett benutzen ([docs/appboard.md](appboard.md)). Neue Python-Pakete dafür lädt der
Computer danach im Hintergrund.

Bei einem Update von PicoChess bleiben `picochess.ini`, die Schachprogramme samt eigener
Einträge, ROMs, Bücher, Partien und das Lichess-Token, wie sie sind. Hast du eine Datei des
Programms selbst geändert, liegt deine Fassung danach in `~/pico_backups/update-…`.

Wer lieber über SSH arbeitet, kann weiterhin `git pull` in `/opt/picochess` verwenden.
Danach einmal `sudo ./install-appliance.sh` ausführen, damit auch die Systemdateien dazu passen.

## Entfernen

```sh
cd /opt/picochess
sudo ./install-appliance.sh remove
sudo reboot
```

PicoChess bleibt, auch sein Bluetooth-Dienst für Schach-Apps (den entfernt
`sudo ./install-appboard.sh remove`). Kiosk, Rechte, automatische Suche, Lüfter- und Toneinstellung
verschwinden, `config.txt` und `cmdline.txt` sind wieder wie vorher (Sicherungen daneben mit
der Endung `.before-picochess-appliance`). Das Skript nennt zum Schluss den Befehl, der auch
die mitgekommenen Pakete entfernt.

## Wenn etwas nicht geht

Von einem anderen Rechner aus mit SSH anmelden:

```sh
systemctl status picochess picochess-kiosk          # läuft beides?
journalctl -b -u picochess                          # Meldungen von PicoChess
journalctl -b -t picochess-kiosk                    # Meldungen von Display und Browser
journalctl -u picochess-appliance-update            # das letzte Update von PicoChess
journalctl -u picochess-appliance-system-update     # das letzte Update des Systems
journalctl -u picochess-appliance-appboard          # Python-Pakete für Schach-Apps über Bluetooth
sudo /opt/picochess/install-appliance.sh            # alles noch einmal prüfen und richten
```

- **Display bleibt schwarz:** `cat /sys/class/drm/*/status` zeigt, ob der Pi es erkennt.
  Der Kiosk wartet, bis ein Display `connected` ist; PicoChess läuft so lange ohne.
- **Kein Ton:** `wpctl status` zeigt die Ausgabegeräte. Beim HAT hilft `sound=wm8960`.
- **Die Update-Seite sagt, PicoChess dürfe nicht:** das Skript noch einmal ausführen, es
  richtet die Rechte.

## Wie es gebaut ist

| Teil | Aufgabe |
| --- | --- |
| `install-appliance.sh` | prüfen, PicoChess installieren, Pakete holen, Ergebnis prüfen |
| `appliance/system.py` | Dienste, Rechte und Browser-Regeln einrichten, auffrischen und entfernen |
| `appliance/boot.py` | `config.txt` und `cmdline.txt` für Lüfter, Ton und stillen Start |
| `appliance/kiosk.py` | Display suchen, labwc und Chromium starten und beobachten, eigene Startseite |
| `appliance/update.py` | nach Updates suchen, einspielen, zurückkehren |
| `appliance/web.py`, `update.html`, `appliance.js` | Update-Seite, Meldung, Bildschirmtastatur |

**Rechte.** PicoChess und der Browser laufen als normaler Benutzer. Der Kiosk gibt
diesem Benutzer genau fünf Befehle ohne Passwort frei (`/etc/sudoers.d/picochess-appliance`):
herunterfahren, neu starten und drei Dienste anstoßen: suchen, PicoChess aktualisieren,
System aktualisieren. Keiner davon nimmt Angaben entgegen. Alles, was als root läuft,
liegt in `/usr/local/lib/picochess-appliance` und gehört root; der Quelltext dafür kommt aus einem
eigenen Abbild des Forks in `/var/lib/picochess-appliance`, nicht aus dem Ordner des
Benutzers. Gestartet werden kann ein Update von jedem Gerät im Heimnetz, das auch die
Oberfläche von PicoChess bedienen kann, aber nie von einer fremden Webseite aus. Am Display
und auf demselben Computer geht das ohne Passwort, von einem anderen Gerät aus nur mit Namen
und Passwort eines Benutzers des Pi. Das Passwort geht dabei unverschlüsselt durch das
Heimnetz, wie bei den übrigen Einstellungen von PicoChess.

Diese Grenze schützt davor, dass ein Fehler in PicoChess oder ein manipulierter Aufruf mehr
auslöst als diese fünf Befehle. Sie gilt nur, soweit nichts anderes dem Benutzer mehr erlaubt:

- Raspberry Pi OS vor Version 6.2 (April 2026) lässt den ersten Benutzer mit `sudo` alles
  ohne Passwort tun. `install-appliance.sh` weist am Ende darauf hin. Ob es so ist, zeigt
  `sudo -k -n true && echo offen`.
- Das Originalprogramm bringt eigene Freigaben mit, die dieser Umbau nicht anfasst:
  `install-picochess.sh` erlaubt dem Benutzer, Skripte aus dem PicoChess-Ordner als root zu
  starten (Bluetooth-Hilfen), führt beim Start des Computers auf Anforderung
  Installationsskripte aus diesem Ordner als root aus und gibt dem Python des Systems auf
  dem Raspberry Pi das Recht, Dateizugriffsrechte zu übergehen. Wer PicoChess selbst
  übernimmt, kommt darüber weiter als über die fünf Befehle.

Vom Display aus erreicht man davon nichts: Der Browser zeigt nur PicoChess.

**Fremde Programme und Lizenzen.** Das Skript selbst steht unter der GPL-3.0-or-later. Alles
Weitere holt es zur Installationszeit aus den Paketquellen von Raspberry Pi OS und Debian,
und zwar nur Pakete aus dem freien Teil (`main`): labwc (GPL-2.0), wlr-randr (MIT), Chromium
(BSD und andere freie Lizenzen), DejaVu-Schriften (Bitstream-Vera-Lizenz), Noto Color Emoji
(SIL OFL 1.1 und Apache 2.0), dazu Systempakete wie Git und die ALSA-Werkzeuge. Installiert wird immer die
neueste Fassung, die das Betriebssystem anbietet. Bewusst wird nichts an diesen Quellen
vorbei installiert: Nur so kommen Sicherheitsupdates von selbst mit. Ausgenommen sind die
Python-Pakete: Die von PicoChess und die des Bluetooth-Dienstes für Schach-Apps (Bumble,
Apache 2.0, und was es braucht) kommen von PyPI, in fester Fassung und jeweils in eine eigene
Umgebung im PicoChess-Ordner. Eigene Bilder, Schriften
oder Klänge bringt der Kiosk nicht mit; Schachbrett und Schaltflächen seiner Seiten sind
gezeichnet.
