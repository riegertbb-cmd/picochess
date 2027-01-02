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
| `fan=` | `off` | `pwm`: Lüfter mit vier Adern, PWM-Leitung an GPIO 12 (nur Raspberry Pi 4). Lüfter mit Steuerleitung an GPIO 14: `steps` (vier Drehzahlen), `switch` (an oder aus). `off`: keiner |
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
(`System`, `Power`) tut auf diesem Gerät deshalb nichts und zeigt `hier nicht`: Im
Originalprogramm räumt er den Ordner der Schachprogramme samt eigener Einträge beiseite und
lädt beim nächsten Start das große Paket. Wer das große Paket möchte, nimmt den Weg oben, der
Vorhandenes erhält.

**Lüfter mit vier Adern (`fan=pwm`).** Gemacht für den Noctua NF-A4x10 5V PWM am Raspberry Pi 4:

| Ader | Pin | |
| --- | --- | --- |
| Gelb | 4 | 5 V |
| Schwarz | 6 | GND |
| Blau | 32 | GPIO 12, PWM mit 25 kHz |
| Grün | frei | Drehzahlsignal, wird nicht gelesen |

- **Vor dem Anschließen messen:** Der Lüfter zieht Blau innen auf 3,3 oder 5 V hoch
  ([Noctua](https://cdn.noctua.at/preview/media/Noctua_PWM_specifications_white_paper.pdf)). Gelb und Schwarz
  anschließen, Blau frei lassen und die Spannung zwischen Blau und Schwarz messen. Bis 3,4 V darf Blau
  direkt an den Pi. Sonst gehört ein Pegelwandler dazwischen, der das Signal **nicht umkehrt**, zum
  Beispiel ein 74AHCT125 an 5 V mit 10 kOhm von seinem Eingang nach 3,3 V.
- **Drehzahl:** Unter 50 Grad steht der Lüfter. Ab 55 Grad läuft er mit 30 %, ab 60 mit 45 %, ab 67,5 mit
  65 % und ab 75 Grad voll. Zurück geht es jeweils 5 Grad tiefer.
- **Beim Einschalten** läuft er kurz voll, bis der Kernel die Steuerung übernimmt. Er läuft auch voll,
  wenn die Steuerung nicht geladen werden kann. Danach regelt der Kernel ohne PicoChess; stürzt PicoChess ab,
  ändert sich nichts. Hängt das ganze System, bleibt die letzte Drehzahl, auch „aus“; gegen Überhitzung
  drosselt der Pi sich dann selbst.
- **Ton:** Das Audio-HAT (`sound=wm8960`) stört nicht. Die Kopfhörerbuchse des Pi hängt am selben Takt wie
  die Lüftersteuerung und sollte mit `fan=pwm` nicht benutzt werden.
- **Nachsehen:** `cat /sys/class/thermal/cooling_device*/type` nennt `pwm-fan`, `cat /sys/class/hwmon/hwmon*/pwm1`
  die Stärke von 0 bis 255. Die Seite „Netzwerk und System“ zeigt die Stufe.

Mit echtem Lüfter und echtem Pi ist `fan=pwm` noch nicht erprobt, nur mit dem Kernel von Raspberry Pi OS in
einem nachgebildeten Computer.

**Lüfter mit drei Adern (`fan=steps`).** Für den Raspberry Pi 4 Case Fan: Rot an 5 V, Schwarz an GND, Blau an GPIO 14.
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
- **WLAN, Netzwerk- und Systemdaten:** Zahnrad, `System`, `Netzwerk und System`, siehe unten.
- **Dateien** (PGN) laden und speichern geht am Handy oder PC, nicht am Display.
- Hängt PicoChess oder der Browser, startet beides von selbst neu.

## WLAN

Die Seite `Netzwerk und System` (am Display Zahnrad, `System`, `Netzwerk und System`, am Handy `http://<Name-des-Pi>/network`) zeigt, womit der
Schachcomputer verbunden ist, und die Netze in Reichweite. Ein Netz antippen, Passwort eingeben, `Verbinden`.

- **Klappt es nicht**, sagt die Seite, warum, und der Computer geht in das bisherige Netz zurück. Ein neues Netz wird erst
  gespeichert, wenn es funktioniert hat; auch ein falsches neues Passwort für ein schon bekanntes Netz schadet deshalb
  nicht. Fällt dabei der Strom aus, startet der Computer mit dem alten Netz.
- **Gespeicherte Netze** wählt der Computer von selbst wieder, sobald sie da sind. Antippen verbindet sie, `Vergessen`
  löscht sie samt Passwort. Das Netz, das gerade verbunden ist, lässt sich nur am Display vergessen, damit sich niemand
  vom Handy aus aussperrt.
- **`Anderes Netz …`** ist für Netze, die ihren Namen verstecken.
- **WLAN aus:** Ein Raspberry Pi schaltet das WLAN erst ein, wenn er das Land kennt. Die Seite fragt dann danach.
- **Vom Handy aus** muss ein Verwalter angemeldet sein, siehe [accounts.md](accounts.md). Wechselt der Schachcomputer das Netz,
  muss auch das Handy dorthin wechseln. Ein WLAN-Passwort, das du am Handy eintippst, geht unverschlüsselt durch das
  Heimnetz; am Display bleibt es im Gerät.

Nicht möglich sind Firmennetze mit Benutzernamen (802.1X), das veraltete WEP, versteckte Netze, die nur WPA3 können, und Netze, bei denen man sich erst auf
einer Webseite anmeldet (Hotel): Der Browser am Display zeigt keine fremden Seiten. Es braucht den NetworkManager, den
Raspberry Pi OS mitbringt.

Die Freigabe aus `enable-wifi-setup.sh` (`/etc/sudoers.d/picochess-nmcli`) ist auf diesem Gerät überflüssig und erlaubt
mehr als nötig; das Installationsskript weist darauf hin, wenn es sie findet. Die alte Seite `/onboard` führt hierher, und die alten
Befehle dahinter lehnt PicoChess auf diesem Gerät ab.

> **Stand der Prüfung:** Erprobt in einem virtuellen Computer mit dem NetworkManager 1.52 und nachgemachten Funknetzen
> (WPA2, WPA3, offen, versteckt, ohne Adresse, falsche Passwörter). Auf einem echten Raspberry Pi noch nicht.

## Netzwerk- und Systemdaten, Warnungen

Dieselbe Seite zeigt Adresse, Router, Namensauflösung und ob das Internet erreichbar ist, dazu Temperatur, Lüfter,
Auslastung, Takt, Arbeitsspeicher, Speicherkarte, Laufzeit und Versionen. Was ein Computer nicht meldet, fehlt. Ob das
Internet da ist, prüft sie nur, solange sie offen ist, höchstens einmal in der Minute, mit einer Verbindung zu
github.com (Updates) und lichess.org.

Gewarnt wird, wenn

- das **Netzteil** oder sein Kabel zu wenig Spannung liefert. Der Pi wird dann langsamer und kann abstürzen.
- der Computer **zu heiß** wird und sich deshalb bremst (ein Raspberry Pi 4 oder 5 ab 80 °C).
- auf der **Speicherkarte** weniger als 500 MB frei sind.

Die Warnung steht oben auf der Seite. Auf den anderen Seiten erscheint eine kleine Meldung, aber nie während einer
Partie, sondern danach, wenn es höchstens eine halbe Stunde her ist. Steht sie noch da, wenn eine Partie beginnt,
verschwindet sie nach wenigen Sekunden. `Später` hält sie einen Tag lang zurück, jede Art von Warnung für sich. Auch ein
kurzer Einbruch der Spannung wird gemeldet. Was schon vor dem Start von PicoChess war, steht nur auf dieser Seite.

Die Seite gibt es auch auf einem Computer, der nicht als Schachcomputer eingerichtet ist. Dort zeigt sie die Daten,
ändert aber kein WLAN, und die Meldung auf den anderen Seiten entfällt.

> **Stand der Prüfung:** Die Werte und Warnungen sind mit nachgemachten Meldungen des Raspberry Pi erprobt, nicht mit
> einem echten.

## Proxy

Zu Hause braucht man keinen. In manchen Firmen-, Schul- und Vereinsnetzen geht es nur über einen Proxy ins Internet. Dann
auf der Seite `Netzwerk und System` unter `Proxy` Adresse und Port eintragen, falls nötig auch Benutzer und Passwort.
Danach zeigt die Zeile `Internet`, ob es klappt.

- Er gilt für die Updates von PicoChess und Betriebssystem, für Lichess und für alles andere, was PicoChess selbst aus dem
  Internet holt. Lichess und die Updates von GitHub laufen verschlüsselt durch den Proxy hindurch.
- Das Gerät selbst wird nie über den Proxy angesprochen. Weitere Ausnahmen trägt man als Namen oder IP-Adresse ein;
  `.lan` steht für alles, was so endet.
- Die Angaben stehen in `proxy.env` im PicoChess-Ordner. Die Datei darf nur der Benutzer von PicoChess lesen, und das
  Passwort steht im Klartext darin, sonst könnte der Computer es nicht benutzen. Die Seite zeigt es nicht wieder an. Mit
  `Keinen Proxy verwenden` ist die Datei weg.
- Möglich sind HTTP-Proxys, die Verbindungen durchreichen (`CONNECT`) und keine Anmeldung oder eine mit Benutzername und
  Passwort (`Basic`) verlangen. Nicht möglich sind SOCKS, automatische Einstellungen (PAC) und Proxys, die verschlüsselte
  Verbindungen aufbrechen. Umlaute im Passwort verstehen nicht alle Programme.
- Die Installation selbst (`install-appliance.sh`) kennt die Einstellung nicht.

> **Stand der Prüfung:** Erprobt mit nachgemachten Proxys: Lichess-Verbindung, Git, apt und pip, auch mit Sonderzeichen
> im Passwort. In einem echten Firmennetz noch nicht.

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
  selbst zurück. Das gilt auch, wenn mitten im Update der Strom ausfällt. Gelingt der Rückweg
  nicht ganz, zum Beispiel weil die Speicherkarte voll ist, versucht es der Computer bei den
  nächsten Starts noch einmal. So lange spielt er keine weitere Version ein.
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
| `appliance/picochess-fan.dts` | Steuerung eines Lüfters mit vier Adern, für den Kernel |
| `appliance/kiosk.py` | Display suchen, labwc und Chromium starten und beobachten, eigene Startseite |
| `appliance/update.py` | nach Updates suchen, einspielen, zurückkehren |
| `appliance/web.py`, `update.html`, `appliance.js` | Update-Seite, Meldung, Bildschirmtastatur |
| `appliance/network.py`, `network.html` | Seite für Netzwerk und System |
| `appliance/proxy.py` | Proxy für Updates, Lichess und PicoChess |
| `appliance/health.py` | Temperatur, Takt, Speicher, Lüfter und Warnungen |
| `appliance/wifi.py` | WLAN suchen, verbinden und vergessen, läuft als root |

**Rechte.** PicoChess und der Browser laufen als normaler Benutzer. Der Kiosk gibt
diesem Benutzer genau sechs Befehle ohne Passwort frei (`/etc/sudoers.d/picochess-appliance`):
herunterfahren, neu starten, drei Dienste anstoßen (suchen, PicoChess aktualisieren,
System aktualisieren) und das WLAN ändern. Keiner davon nimmt in der Befehlszeile Angaben entgegen. Nur das
WLAN-Programm (`appliance/wifi.py`) liest, was es tun soll; es prüft jede Angabe und kann nichts anderes als Netze suchen,
verbinden und vergessen und das WLAN einschalten. Passwörter stehen dabei weder in der Prozessliste noch in einem
Protokoll; gespeichert sind sie, wie beim NetworkManager üblich, in Dateien, die nur root lesen darf. Alles, was als root läuft,
liegt in `/usr/local/lib/picochess-appliance` und gehört root; der Quelltext dafür kommt aus einem
eigenen Abbild des Forks in `/var/lib/picochess-appliance`, nicht aus dem Ordner des
Benutzers. Gestartet werden kann ein Update von jedem Gerät im Heimnetz, das auch die
Oberfläche von PicoChess bedienen kann, aber nie von einer fremden Webseite aus. Am Display
und auf demselben Computer geht das ohne Passwort, von einem anderen Gerät aus nur
als angemeldeter Verwalter, siehe [accounts.md](accounts.md). Das Passwort geht dabei unverschlüsselt durch das
Heimnetz, wie bei den übrigen Einstellungen von PicoChess.

Diese Grenze schützt davor, dass ein Fehler in PicoChess oder ein manipulierter Aufruf mehr
auslöst als diese sechs Befehle. Sie gilt nur, soweit nichts anderes dem Benutzer mehr erlaubt:

- Raspberry Pi OS vor Version 6.2 (April 2026) lässt den ersten Benutzer mit `sudo` alles
  ohne Passwort tun. `install-appliance.sh` weist am Ende darauf hin. Ob es so ist, zeigt
  `sudo -k -n true && echo offen`.

Das Originalprogramm führt beim Start des Computers auf Anforderung Installationsskripte aus dem
PicoChess-Ordner als root aus (`picochess-update.service`). Hier gibt es diesen Dienst nicht, weil das
Gerät seinen eigenen Updater hat; `remove` bringt ihn zurück. Die Partiedatenbank (`gamesdb.service`),
die jedes Gerät im Heimnetz fragen kann, läuft nicht mehr als root, sondern unter einem eigenen Benutzer
ohne Rechte. Eine eigene Datenbank in `gamesdb` muss deshalb für alle lesbar sein
(`chmod -R a+rX /opt/picochess/gamesdb`); Installation und Updates sorgen dafür.
Den Ordner `/opt/picochess` selbst ändert dabei niemand. Wer ihn für andere gesperrt hat (`chmod 700`), bekommt
auf der Seite keine Partien mehr angezeigt. Dann andere wieder hineinlassen (`chmod a+x /opt/picochess`) und den Rechner
neu starten, denn der Dienst läuft nicht von selbst noch einmal an.

Zwei ältere Lücken sind seit PicoChess 4.4.2 geschlossen: Die beiden Bluetooth-Hilfen, die
der Benutzer als root starten darf, liegen jetzt in `/usr/local/libexec/picochess`, wo nur root
sie ändern kann. Und das Recht für Port 80 hat nur noch der Dienst von PicoChess, nicht mehr
das Python des Systems. Ein Update vom Display bringt beides mit; Python verliert die alten
Rechte beim nächsten Start des Computers.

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
