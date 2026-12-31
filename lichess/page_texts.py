# Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

"""The words of the page ``/lichess`` in the six languages of PicoChess.

The keys of ``REASONS`` are what ``host.py``, ``session.py``, ``links.py`` and ``web.py`` say when
something does not work; a test keeps them in step. Other answers of the Lichess server stay
as they come. ``{n}`` stands for a number in them.
"""

from __future__ import annotations

import re
from typing import Dict, Tuple

LANGUAGES = ("en", "de", "nl", "fr", "es", "it")

#: key -> the words in the order of LANGUAGES
PAGE: Dict[str, Tuple[str, str, str, str, str, str]] = {
    "board": ("Board", "Brett", "Bord", "Échiquier", "Tablero", "Scacchiera"),
    "on": ("Switch on", "Einschalten", "Inschakelen", "Activer", "Activar", "Attiva"),
    "engine_game": (
        "The game against the engine is not over. It ends without a result when Lichess is switched on.",
        "Die Partie gegen den Computer ist noch nicht zu Ende. Mit dem Einschalten von Lichess endet sie ohne Ergebnis.",
        "De partij tegen de computer is nog niet afgelopen. Als je Lichess inschakelt, eindigt ze zonder uitslag.",
        "La partie contre l'ordinateur n'est pas terminée. Elle prendra fin sans résultat si vous activez Lichess.",
        "La partida contra el ordenador no ha terminado. Al activar Lichess acaba sin resultado.",
        "La partita contro il computer non è finita. Attivando Lichess termina senza risultato.",
    ),
    "no_board": (
        "No electronic board answers. Connect it and go back, or move the pieces on the screen.",
        "Kein elektronisches Brett antwortet. Schließ es an und geh zurück, oder zieh die Figuren am Bildschirm.",
        "Er antwoordt geen elektronisch bord. Sluit het aan en ga terug, of verplaats de stukken op het scherm.",
        "Aucun échiquier électronique ne répond. Branchez-le et revenez, ou déplacez les pièces à l'écran.",
        "Ningún tablero electrónico responde. Conéctalo y vuelve, o mueve las piezas en la pantalla.",
        "Nessuna scacchiera elettronica risponde. Collegala e torna indietro, oppure muovi i pezzi sullo schermo.",
    ),
    "off": ("Switch off", "Ausschalten", "Uitschakelen", "Désactiver", "Desactivar", "Disattiva"),
    "lock": (
        "While Lichess is switched on, PicoChess gives no engine help at all: no engine moves, no evaluation, no hints, no tutor, no opening book.",
        "Solange Lichess eingeschaltet ist, gibt PicoChess keinerlei Engine-Hilfe: keine Engine-Züge, keine Bewertung, keine Tipps, kein Tutor, kein Eröffnungsbuch.",
        "Zolang Lichess is ingeschakeld, geeft PicoChess geen enkele enginehulp: geen enginezetten, geen beoordeling, geen tips, geen tutor, geen openingsboek.",
        "Tant que Lichess est activé, PicoChess ne donne aucune aide : ni coups du moteur, ni évaluation, ni conseils, ni tuteur, ni livre d'ouvertures.",
        "Mientras Lichess está activado, PicoChess no da ninguna ayuda: ni jugadas del motor, ni evaluación, ni consejos, ni tutor, ni libro de aperturas.",
        "Finché Lichess è attivo, PicoChess non dà alcun aiuto: niente mosse del motore, valutazioni, suggerimenti, tutor o libro di aperture.",
    ),
    "account": ("Lichess account", "Lichess-Konto", "Lichess-account", "Compte Lichess", "Cuenta de Lichess", "Account Lichess"),
    "who": ("Who plays?", "Wer spielt?", "Wie speelt er?", "Qui joue ?", "¿Quién juega?", "Chi gioca?"),
    "connected_as": (
        "{user} plays on Lichess as {account}.",
        "{user} spielt auf Lichess als {account}.",
        "{user} speelt op Lichess als {account}.",
        "{user} joue sur Lichess sous le nom {account}.",
        "{user} juega en Lichess como {account}.",
        "{user} gioca su Lichess come {account}.",
    ),
    "not_connected": (
        "{user} has no Lichess account connected yet.",
        "Für {user} ist noch kein Lichess-Konto verbunden.",
        "Voor {user} is nog geen Lichess-account verbonden.",
        "Aucun compte Lichess n'est encore relié pour {user}.",
        "{user} aún no tiene ninguna cuenta de Lichess conectada.",
        "Per {user} non è ancora collegato alcun account Lichess.",
    ),
    "connect": ("Connect with Lichess", "Mit Lichess verbinden", "Verbinden met Lichess", "Relier à Lichess", "Conectar con Lichess", "Collega a Lichess"),
    "connect_text": (
        "You sign in at lichess.org and allow PicoChess to play games on boards, nothing else. Lichess may warn that the way back is not encrypted: what comes back that way is worthless on its own.",
        "Du meldest dich bei lichess.org an und erlaubst PicoChess, Partien am Brett zu spielen, sonst nichts. Lichess warnt dabei vielleicht vor einer unverschlüsselten Verbindung: Was auf dem Rückweg durch dein Heimnetz geht, ist allein wertlos.",
        "Je meldt je aan bij lichess.org en staat PicoChess toe partijen op het bord te spelen, verder niets. Lichess waarschuwt misschien dat de terugweg niet versleuteld is: wat zo terugkomt, is op zichzelf waardeloos.",
        "Vous vous connectez sur lichess.org et autorisez PicoChess à jouer des parties sur l'échiquier, rien d'autre. Lichess signale peut-être une connexion non sécurisée : ce qui revient par là n'a aucune valeur à lui seul.",
        "Inicias sesión en lichess.org y permites que PicoChess juegue partidas en el tablero, nada más. Puede que Lichess avise de una conexión no segura: lo que vuelve por ahí no sirve de nada por sí solo.",
        "Accedi a lichess.org e consenti a PicoChess di giocare partite sulla scacchiera, nient'altro. Lichess potrebbe avvisare che la connessione non è sicura: ciò che torna indietro, da solo, non vale nulla.",
    ),
    "kiosk": (
        "This display cannot open lichess.org. Open this address on a phone or computer, sign in as {user} and connect the account there:",
        "Dieses Display kann lichess.org nicht öffnen. Öffne auf Handy oder PC diese Adresse, melde dich als {user} an und verbinde das Konto dort:",
        "Dit scherm kan lichess.org niet openen. Open dit adres op een telefoon of pc, meld je aan als {user} en verbind het account daar:",
        "Cet écran ne peut pas ouvrir lichess.org. Ouvrez cette adresse sur un téléphone ou un ordinateur, connectez-vous en tant que {user} et reliez-y le compte :",
        "Esta pantalla no puede abrir lichess.org. Abre esta dirección en un móvil u ordenador, inicia sesión como {user} y conecta allí la cuenta:",
        "Questo schermo non può aprire lichess.org. Apri questo indirizzo su un telefono o computer, accedi come {user} e collega lì l'account:",
    ),
    "needs_password": (
        "{user} needs a password for that first (Menu > System > Users).",
        "Dafür braucht {user} zuerst ein Passwort (Menü > System > Benutzer).",
        "Daarvoor heeft {user} eerst een wachtwoord nodig (Menu > Systeem > Gebruikers).",
        "Pour cela, {user} a d'abord besoin d'un mot de passe (Menu > Système > Utilisateurs).",
        "Para ello, {user} necesita antes una contraseña (Menú > Sistema > Usuarios).",
        "Per questo {user} ha prima bisogno di una password (Menu > Sistema > Utenti).",
    ),
    "type_token": ("Enter a token instead", "Stattdessen ein Token eingeben", "In plaats daarvan een token invoeren", "Saisir plutôt un jeton", "Introducir un token en su lugar", "Inserisci invece un token"),
    "token": ("Lichess token", "Lichess-Token", "Lichess-token", "Jeton Lichess", "Token de Lichess", "Token Lichess"),
    "token_text": (
        "Create it at lichess.org under Preferences > API access tokens, with the single permission “Play games with board API”. On its way to PicoChess it crosses your home network unencrypted.",
        "Du legst es bei lichess.org unter Einstellungen > API-Zugangstokens an, nur mit dem Recht „Partien mit der Brett-API spielen“. Auf dem Weg zu PicoChess geht es unverschlüsselt durch dein Heimnetz.",
        "Maak het aan op lichess.org onder Voorkeuren > API-toegangstokens, met alleen het recht om partijen met de bord-API te spelen. Op weg naar PicoChess gaat het onversleuteld door je thuisnetwerk.",
        "Créez-le sur lichess.org sous Préférences > Jetons d'accès API, avec le seul droit de jouer avec l'API de l'échiquier. Il traverse votre réseau domestique sans chiffrement.",
        "Créalo en lichess.org en Preferencias > Tokens de acceso a la API, solo con el permiso de jugar con la API del tablero. De camino a PicoChess cruza tu red doméstica sin cifrar.",
        "Crealo su lichess.org in Preferenze > Token di accesso API, con il solo permesso di giocare con la API della scacchiera. Verso PicoChess attraversa la rete di casa senza cifratura.",
    ),
    "save_token": ("Check and save", "Prüfen und speichern", "Controleren en opslaan", "Vérifier et enregistrer", "Comprobar y guardar", "Verifica e salva"),
    "remove": ("Disconnect account", "Konto trennen", "Account loskoppelen", "Dissocier le compte", "Desconectar la cuenta", "Scollega l'account"),
    "confirm_remove": (
        "Disconnect the Lichess account {account}? A typed-in token stays valid at Lichess until you delete it there.",
        "Lichess-Konto {account} trennen? Ein eingegebenes Token bleibt bei Lichess gültig, bis du es dort löschst.",
        "Lichess-account {account} loskoppelen? Een ingevoerd token blijft bij Lichess geldig tot je het daar verwijdert.",
        "Dissocier le compte Lichess {account} ? Un jeton saisi reste valable chez Lichess jusqu'à ce que vous l'y supprimiez.",
        "¿Desconectar la cuenta de Lichess {account}? Un token introducido sigue siendo válido en Lichess hasta que lo borres allí.",
        "Scollegare l'account Lichess {account}? Un token inserito resta valido su Lichess finché non lo elimini lì.",
    ),
    "here": (
        "At the chess computer without my password (also from the clock and after a restart)",
        "Am Schachcomputer ohne mein Passwort (auch über die Uhr und nach einem Neustart)",
        "Aan de schaakcomputer zonder mijn wachtwoord (ook via de klok en na een herstart)",
        "Sur l'ordinateur d'échecs sans mon mot de passe (aussi par la pendule et après un redémarrage)",
        "En el ordenador de ajedrez sin mi contraseña (también desde el reloj y tras un reinicio)",
        "Al computer da scacchi senza la mia password (anche dall'orologio e dopo un riavvio)",
    ),
    "device": (
        "This chess computer still holds a Lichess token from before, when there was one for everybody. Whose is it?",
        "Auf diesem Schachcomputer liegt noch ein Lichess-Token aus der Zeit, als es eins für alle gab. Wem gehört es?",
        "Op deze schaakcomputer staat nog een Lichess-token uit de tijd dat er één voor iedereen was. Van wie is het?",
        "Cet ordinateur d'échecs contient encore un jeton Lichess de l'époque où il y en avait un pour tous. À qui est-il ?",
        "Este ordenador de ajedrez aún guarda un token de Lichess de cuando había uno para todos. ¿De quién es?",
        "Questo computer da scacchi contiene ancora un token Lichess di quando ce n'era uno per tutti. Di chi è?",
    ),
    "take_device": ("It belongs to {user}", "Es gehört {user}", "Het is van {user}", "Il est à {user}", "Es de {user}", "È di {user}"),
    "no_users": (
        "There are no users yet. Add one first (Menu > System > Users).",
        "Es gibt noch keine Benutzer. Leg zuerst einen an (Menü > System > Benutzer).",
        "Er zijn nog geen gebruikers. Voeg er eerst een toe (Menu > Systeem > Gebruikers).",
        "Il n'y a pas encore d'utilisateurs. Ajoutez-en un d'abord (Menu > Système > Utilisateurs).",
        "Aún no hay usuarios. Añade uno primero (Menú > Sistema > Usuarios).",
        "Non ci sono ancora utenti. Aggiungine prima uno (Menu > Sistema > Utenti).",
    ),
    "password_of": ("Password of {user}", "Passwort von {user}", "Wachtwoord van {user}", "Mot de passe de {user}", "Contraseña de {user}", "Password di {user}"),
    "go_on": ("Continue", "Weiter", "Verder", "Continuer", "Continuar", "Continua"),
    "cancel_box": ("Back", "Zurück", "Terug", "Retour", "Volver", "Indietro"),
    "connected": (
        "The Lichess account is connected.",
        "Das Lichess-Konto ist verbunden.",
        "Het Lichess-account is verbonden.",
        "Le compte Lichess est relié.",
        "La cuenta de Lichess está conectada.",
        "L'account Lichess è collegato.",
    ),
    "seek": ("Find an opponent", "Gegner suchen", "Tegenstander zoeken", "Trouver un adversaire", "Buscar rival", "Cerca un avversario"),
    "rated": ("Rated game", "Gewertete Partie", "Partij met rating", "Partie classée", "Partida por puntos", "Partita classificata"),
    "cancel": ("Cancel search", "Suche abbrechen", "Zoeken annuleren", "Annuler la recherche", "Cancelar la búsqueda", "Annulla la ricerca"),
    "how": ("How you play here", "So spielst du hier", "Zo speel je hier", "Comment jouer ici", "Así se juega aquí", "Come si gioca qui"),
    "how_people": (
        "The search on this page finds people only. You play on the connected electronic board. Without a board you can play on the screen: you are asked when you switch Lichess on.",
        "Die Suche auf dieser Seite findet nur Menschen. Gespielt wird am angeschlossenen elektronischen Brett. Ohne Brett geht es auch am Bildschirm: Du wirst beim Einschalten gefragt.",
        "De zoekfunctie op deze pagina vindt alleen mensen. Je speelt op het aangesloten elektronische bord. Zonder bord kan het ook op het scherm: bij het inschakelen wordt het je gevraagd.",
        "La recherche sur cette page ne trouve que des humains. On joue sur l'échiquier électronique connecté. Sans échiquier, on peut jouer à l'écran : la question est posée à l'activation.",
        "La búsqueda de esta página solo encuentra personas. Se juega en el tablero electrónico conectado. Sin tablero también se puede jugar en la pantalla: se te pregunta al activar Lichess.",
        "La ricerca in questa pagina trova solo persone. Si gioca sulla scacchiera elettronica collegata. Senza scacchiera si può giocare anche sullo schermo: ti viene chiesto quando attivi Lichess.",
    ),
    "how_computer": (
        "Against the Lichess computer: switch Lichess on here. Then start a game against the computer on lichess.org, in a browser with the same account and with a clock, for example 10+5. PicoChess joins it automatically. The computer opponent in the Lichess app does not work for this.",
        "Gegen den Lichess-Computer: Schalte Lichess hier ein. Starte dann auf lichess.org, im Browser und mit demselben Konto, eine Partie gegen den Computer mit Uhr, zum Beispiel 10+5. PicoChess übernimmt sie von selbst. Der Computergegner in der Lichess-App geht dafür nicht.",
        "Tegen de Lichess-computer: schakel Lichess hier in. Start daarna op lichess.org, in een browser en met hetzelfde account, een partij tegen de computer met klok, bijvoorbeeld 10+5. PicoChess neemt die vanzelf over. De computertegenstander in de Lichess-app werkt hiervoor niet.",
        "Contre l'ordinateur de Lichess : activez Lichess ici. Commencez ensuite sur lichess.org, dans un navigateur et avec le même compte, une partie contre l'ordinateur avec pendule, par exemple 10+5. PicoChess la reprend de lui-même. L'ordinateur de l'application Lichess ne convient pas pour cela.",
        "Contra el ordenador de Lichess: activa Lichess aquí. Después empieza en lichess.org, en un navegador y con la misma cuenta, una partida contra el ordenador con reloj, por ejemplo 10+5. PicoChess la toma por sí solo. El rival ordenador de la aplicación de Lichess no sirve para esto.",
        "Contro il computer di Lichess: attiva Lichess qui. Poi inizia su lichess.org, in un browser e con lo stesso account, una partita contro il computer con orologio, per esempio 10+5. PicoChess la riprende da solo. L'avversario computer dell'app Lichess non va bene per questo.",
    ),
    "open_lichess": ("Open lichess.org", "lichess.org öffnen", "lichess.org openen", "Ouvrir lichess.org", "Abrir lichess.org", "Apri lichess.org"),
    "seekhint": (
        "A challenge sent to you appears here and on the clock. You can also start a game in the Lichess app; PicoChess joins it automatically. Lichess allows boards rapid and classical games; blitz only in direct challenges and against the computer.",
        "Eine Herausforderung an dich erscheint hier und auf der Uhr. Du kannst eine Partie auch in der Lichess-App starten; PicoChess übernimmt sie von selbst. Lichess erlaubt Brettern Rapid und klassische Partien; Blitz nur bei direkten Herausforderungen und gegen den Computer.",
        "Een uitdaging aan jou verschijnt hier en op de klok. Je kunt ook een partij in de Lichess-app starten; PicoChess neemt die vanzelf over. Lichess staat borden rapid en klassieke partijen toe; blitz alleen bij directe uitdagingen en tegen de computer.",
        "Un défi qui vous est lancé apparaît ici et sur la pendule. Vous pouvez aussi commencer une partie dans l'application Lichess ; PicoChess la reprend de lui-même. Lichess autorise aux échiquiers les parties rapides et classiques ; le blitz seulement en défi direct et contre l'ordinateur.",
        "Un desafío para ti aparece aquí y en el reloj. También puedes empezar una partida en la aplicación de Lichess; PicoChess la toma por sí solo. Lichess permite a los tableros partidas rápidas y clásicas; blitz solo en desafíos directos y contra el ordenador.",
        "Una sfida rivolta a te appare qui e sull'orologio. Puoi anche iniziare una partita nell'app Lichess; PicoChess la riprende da solo. Lichess consente alle scacchiere partite rapide e classiche; blitz solo nelle sfide dirette e contro il computer.",
    ),
    "game": ("Game", "Partie", "Partij", "Partie", "Partida", "Partita"),
    "opponent": ("Opponent", "Gegner", "Tegenstander", "Adversaire", "Rival", "Avversario"),
    "color": ("You play", "Du spielst", "Je speelt", "Vous jouez", "Juegas con", "Giochi con"),
    "clock": ("Clock", "Bedenkzeit", "Bedenktijd", "Cadence", "Tiempo", "Tempo"),
    "status": ("Status", "Stand", "Stand", "État", "Estado", "Stato"),
    "running": ("in progress", "läuft", "bezig", "en cours", "en curso", "in corso"),
    "moves_played": ("move", "Zug", "zet", "coup", "jugada", "mossa"),
    "drawoffer": ("Your opponent offers a draw.", "Dein Gegner bietet Remis an.", "Je tegenstander biedt remise aan.", "Votre adversaire propose la nulle.", "Tu rival ofrece tablas.", "Il tuo avversario offre patta."),
    "takeback": (
        "Your opponent asks to take back a move.",
        "Dein Gegner möchte einen Zug zurücknehmen.",
        "Je tegenstander wil een zet terugnemen.",
        "Votre adversaire demande à reprendre un coup.",
        "Tu rival pide deshacer una jugada.",
        "Il tuo avversario chiede di ritirare una mossa.",
    ),
    "gone": (
        "Your opponent has left the game. It goes on until they return or their time is up.",
        "Dein Gegner hat die Partie verlassen. Sie läuft weiter, bis er zurückkommt oder seine Zeit abgelaufen ist.",
        "Je tegenstander heeft de partij verlaten. Ze gaat door tot die terugkomt of de tijd om is.",
        "Votre adversaire a quitté la partie. Elle continue jusqu'à son retour ou la fin de son temps.",
        "Tu rival ha abandonado la partida. Sigue hasta que vuelva o se le acabe el tiempo.",
        "Il tuo avversario ha lasciato la partita. Continua finché non torna o scade il suo tempo.",
    ),
    "draw": ("Offer draw", "Remis anbieten", "Remise aanbieden", "Proposer la nulle", "Ofrecer tablas", "Offri patta"),
    "drawaccept": ("Accept draw", "Remis annehmen", "Remise aannemen", "Accepter la nulle", "Aceptar tablas", "Accetta patta"),
    "drawno": ("Decline draw", "Remis ablehnen", "Remise weigeren", "Refuser la nulle", "Rechazar tablas", "Rifiuta patta"),
    "tbyes": ("Allow takeback", "Rücknahme erlauben", "Terugnemen toestaan", "Autoriser la reprise", "Permitir deshacer", "Consenti il ritiro"),
    "tbno": ("Refuse takeback", "Rücknahme ablehnen", "Terugnemen weigeren", "Refuser la reprise", "No permitir deshacer", "Rifiuta il ritiro"),
    "resign": ("Resign", "Aufgeben", "Opgeven", "Abandonner", "Abandonar", "Abbandona"),
    "abort": ("Abort game", "Partie abbrechen", "Partij afbreken", "Annuler la partie", "Cancelar la partida", "Annulla la partita"),
    "last": ("Last game", "Letzte Partie", "Laatste partij", "Dernière partie", "Última partida", "Ultima partita"),
    "white": ("White", "Weiß", "Wit", "Blancs", "Blancas", "Bianco"),
    "black": ("Black", "Schwarz", "Zwart", "Noirs", "Negras", "Nero"),
    "random": ("random colour", "zufällige Farbe", "willekeurige kleur", "couleur au hasard", "color al azar", "colore casuale"),
    "ratedyes": ("rated", "gewertet", "met rating", "classée", "por puntos", "classificata"),
    "ratedno": ("casual", "ungewertet", "zonder rating", "amicale", "amistosa", "amichevole"),
    "challenge": ("Challenge", "Herausforderung", "Uitdaging", "Défi", "Desafío", "Sfida"),
    "from": ("From", "Von", "Van", "De", "De", "Da"),
    "accept": ("Accept", "Annehmen", "Aannemen", "Accepter", "Aceptar", "Accetta"),
    "decline": ("Decline", "Ablehnen", "Weigeren", "Refuser", "Rechazar", "Rifiuta"),
    "s_off": ("Switched off", "Ausgeschaltet", "Uitgeschakeld", "Désactivé", "Desactivado", "Disattivato"),
    "s_connecting": ("Connecting…", "Verbinde…", "Verbinden…", "Connexion…", "Conectando…", "Connessione…"),
    "s_idle": ("Connected, no game", "Verbunden, keine Partie", "Verbonden, geen partij", "Connecté, pas de partie", "Conectado, sin partida", "Connesso, nessuna partita"),
    "s_seeking": ("Looking for an opponent", "Suche Gegner", "Tegenstander zoeken", "Recherche d'un adversaire", "Buscando rival", "Ricerca di un avversario"),
    "s_playing": ("Game in progress", "Partie läuft", "Partij bezig", "Partie en cours", "Partida en curso", "Partita in corso"),
    "s_error": ("Error", "Fehler", "Fout", "Erreur", "Error", "Errore"),
    "s_busy": (
        "Somebody else is playing on Lichess at the board",
        "Am Brett spielt gerade jemand anders auf Lichess",
        "Iemand anders speelt nu op Lichess aan het bord",
        "Quelqu'un d'autre joue sur Lichess à l'échiquier",
        "Otra persona está jugando en Lichess en el tablero",
        "Qualcun altro sta giocando su Lichess alla scacchiera",
    ),
    "no_link": ("No connection to PicoChess.", "Keine Verbindung zu PicoChess.", "Geen verbinding met PicoChess.", "Pas de connexion à PicoChess.", "Sin conexión con PicoChess.", "Nessuna connessione a PicoChess."),
    "confirm_resign": ("Really resign this game?", "Diese Partie wirklich aufgeben?", "Deze partij echt opgeven?", "Vraiment abandonner cette partie ?", "¿Seguro que abandonas esta partida?", "Abbandonare davvero questa partita?"),
    "confirm_abort": ("Really abort this game?", "Diese Partie wirklich abbrechen?", "Deze partij echt afbreken?", "Vraiment annuler cette partie ?", "¿Seguro que cancelas esta partida?", "Annullare davvero questa partita?"),
    "won": ("You won", "Gewonnen", "Gewonnen", "Gagné", "Has ganado", "Hai vinto"),
    "lost": ("You lost", "Verloren", "Verloren", "Perdu", "Has perdido", "Hai perso"),
    "drawn": ("Draw", "Remis", "Remise", "Nulle", "Tablas", "Patta"),
    "nogame": ("Game not played", "Partie nicht gespielt", "Partij niet gespeeld", "Partie non jouée", "Partida no jugada", "Partita non giocata"),
    "st_mate": ("checkmate", "Matt", "schaakmat", "échec et mat", "jaque mate", "scacco matto"),
    "st_resign": ("resignation", "Aufgabe", "opgegeven", "abandon", "abandono", "abbandono"),
    "st_stalemate": ("stalemate", "Patt", "pat", "pat", "ahogado", "stallo"),
    "st_draw": ("draw", "Remis", "remise", "nulle", "tablas", "patta"),
    "st_outoftime": ("time ran out", "Zeit abgelaufen", "tijd om", "temps écoulé", "tiempo agotado", "tempo scaduto"),
    "st_timeout": ("a player left the game", "ein Spieler hat die Partie verlassen", "een speler heeft de partij verlaten", "un joueur a quitté la partie", "un jugador dejó la partida", "un giocatore ha lasciato la partita"),
    "st_aborted": ("aborted", "abgebrochen", "afgebroken", "annulée", "cancelada", "annullata"),
    "st_noStart": ("first move not made in time", "erster Zug nicht rechtzeitig gemacht", "eerste zet niet op tijd gedaan", "premier coup non joué à temps", "primera jugada no hecha a tiempo", "prima mossa non fatta in tempo"),
    "st_cheat": ("ended by Lichess", "von Lichess beendet", "door Lichess beëindigd", "terminée par Lichess", "terminada por Lichess", "terminata da Lichess"),
    "st_insufficientMaterialClaim": ("not enough material to win", "zu wenig Material zum Gewinnen", "te weinig materiaal om te winnen", "matériel insuffisant pour gagner", "material insuficiente para ganar", "materiale insufficiente per vincere"),
    "st_unknownFinish": ("ended", "beendet", "beëindigd", "terminée", "terminada", "terminata"),
}

#: reason, in English -> German, Dutch, French, Spanish, Italian
REASONS: Dict[str, Tuple[str, str, str, str, str]] = {
    "switch the app board off first": (
        "Erst das App-Brett ausschalten: Beides zusammen geht nicht.",
        "Schakel eerst het app-bord uit: beide samen gaat niet.",
        "Désactivez d'abord l'échiquier pour applications : les deux ensemble, ce n'est pas possible.",
        "Desactiva primero el tablero para aplicaciones: los dos a la vez no es posible.",
        "Disattiva prima la scacchiera per app: insieme non è possibile.",
    ),
    "Lichess needs the normal playing mode": (
        "Lichess braucht den normalen Spielmodus.",
        "Lichess heeft de normale speelmodus nodig.",
        "Lichess a besoin du mode de jeu normal.",
        "Lichess necesita el modo de juego normal.",
        "Lichess richiede la modalità di gioco normale.",
    ),
    "Lichess needs standard chess": (
        "Lichess braucht Standardschach.",
        "Lichess heeft standaardschaak nodig.",
        "Lichess a besoin des échecs standard.",
        "Lichess necesita ajedrez estándar.",
        "Lichess richiede gli scacchi standard.",
    ),
    "select a normal chess engine first": (
        "Wähle zuerst eine gewöhnliche Schach-Engine.",
        "Kies eerst een gewone schaakengine.",
        "Choisissez d'abord un moteur d'échecs ordinaire.",
        "Elige primero un motor de ajedrez normal.",
        "Scegli prima un normale motore di scacchi.",
    ),
    "no electronic board is set, so you play on the screen": (
        "Es ist kein elektronisches Brett eingestellt (Menü > System > E-Brett-Typ). Du spielst dann am Bildschirm.",
        "Er is geen elektronisch bord ingesteld (Menu > Systeem > E-bordtype). Je speelt dan op het scherm.",
        "Aucun échiquier électronique n'est réglé (Menu > Système > Type d'échiquier électronique). On joue alors à l'écran.",
        "No hay ningún tablero electrónico configurado (Menú > Sistema > Tipo de tablero electrónico). Entonces se juega en la pantalla.",
        "Nessuna scacchiera elettronica è impostata (Menu > Sistema > Tipo scacchiera elettronica). In questo caso si gioca sullo schermo.",
    ),
    "Lichess was switched off, because nobody played for {n} minutes": (
        "Lichess wurde ausgeschaltet, weil {n} Minuten lang niemand gespielt hat.",
        "Lichess is uitgeschakeld, omdat er {n} minuten lang niemand heeft gespeeld.",
        "Lichess a été désactivé, car personne n'a joué pendant {n} minutes.",
        "Lichess se ha desactivado porque nadie ha jugado durante {n} minutos.",
        "Lichess è stato disattivato perché nessuno ha giocato per {n} minuti.",
    ),
    "this board cannot join a running game": (
        "Dieses Brett führt die Partie selbst und kann nicht mittendrin einsteigen. Spiel sie am Bildschirm zu Ende.",
        "Dit bord houdt de partij zelf bij en kan niet halverwege instappen. Speel de partij op het scherm uit.",
        "Cet échiquier gère lui-même la partie et ne peut pas la rejoindre en cours. Terminez-la à l'écran.",
        "Este tablero lleva la partida por sí mismo y no puede incorporarse a mitad. Termínala en la pantalla.",
        "Questa scacchiera gestisce da sola la partita e non può entrare a metà. Finiscila sullo schermo.",
    ),
    "connect the electronic board first": (
        "Es ist kein Brett verbunden. Schließ zuerst das elektronische Brett an und schalte es ein.",
        "Er is geen bord verbonden. Sluit eerst het elektronische bord aan en zet het aan.",
        "Aucun échiquier n'est connecté. Branchez d'abord l'échiquier électronique et allumez-le.",
        "No hay ningún tablero conectado. Conecta primero el tablero electrónico y enciéndelo.",
        "Nessuna scacchiera è collegata. Collega prima la scacchiera elettronica e accendila.",
    ),
    "two players use the board beside the chess clock": (
        "Zwei Spieler benutzen gerade das Brett mit der Schachuhr. Beende dort zuerst die Partie.",
        "Twee spelers gebruiken het bord met de schaakklok. Beëindig daar eerst de partij.",
        "Deux joueurs utilisent l'échiquier avec la pendule. Terminez-y d'abord la partie.",
        "Dos jugadores usan el tablero con el reloj. Termina allí primero la partida.",
        "Due giocatori usano la scacchiera con l'orologio. Termina prima lì la partita.",
    ),
    "the chess trainer uses the board": (
        "Der Schachtrainer benutzt gerade das Brett. Beende dort zuerst die Lektion.",
        "De schaaktrainer gebruikt het bord. Beëindig daar eerst de les.",
        "L'entraîneur d'échecs utilise l'échiquier. Terminez-y d'abord la leçon.",
        "El entrenador de ajedrez usa el tablero. Termina allí primero la lección.",
        "L'allenatore di scacchi usa la scacchiera. Termina prima lì la lezione.",
    ),
    "choose who plays": (
        "Wähle zuerst auf der Lichess-Seite, wer spielt.",
        "Kies eerst op de Lichess-pagina wie er speelt.",
        "Choisissez d'abord sur la page Lichess qui joue.",
        "Elige primero en la página de Lichess quién juega.",
        "Scegli prima nella pagina Lichess chi gioca.",
    ),
    "no Lichess account is connected": (
        "Es ist noch kein Lichess-Konto verbunden.",
        "Er is nog geen Lichess-account verbonden.",
        "Aucun compte Lichess n'est encore relié.",
        "Aún no hay ninguna cuenta de Lichess conectada.",
        "Non è ancora collegato alcun account Lichess.",
    ),
    "somebody else plays on Lichess": (
        "Am Brett spielt gerade jemand anders auf Lichess.",
        "Iemand anders speelt nu op Lichess aan het bord.",
        "Quelqu'un d'autre joue sur Lichess à l'échiquier.",
        "Otra persona está jugando en Lichess en el tablero.",
        "Qualcun altro sta giocando su Lichess alla scacchiera.",
    ),
    "switch Lichess off first": (
        "Schalte zuerst Lichess aus.",
        "Schakel eerst Lichess uit.",
        "Désactivez d'abord Lichess.",
        "Desactiva primero Lichess.",
        "Disattiva prima Lichess.",
    ),
    "wrong password": (
        "Dieses Passwort stimmt nicht.",
        "Dit wachtwoord klopt niet.",
        "Ce mot de passe n'est pas correct.",
        "Esta contraseña no es correcta.",
        "Questa password non è corretta.",
    ),
    "this could not be saved": (
        "Das ließ sich nicht speichern.",
        "Dit kon niet worden opgeslagen.",
        "Impossible d'enregistrer.",
        "No se ha podido guardar.",
        "Impossibile salvare.",
    ),
    "this is no Lichess token": (
        "Das ist kein Lichess-Token. Es besteht nur aus Buchstaben, Ziffern und Strichen.",
        "Dit is geen Lichess-token. Het bestaat alleen uit letters, cijfers en streepjes.",
        "Ce n'est pas un jeton Lichess. Il ne contient que des lettres, des chiffres et des tirets.",
        "Esto no es un token de Lichess. Solo tiene letras, cifras y guiones.",
        "Questo non è un token Lichess. Contiene solo lettere, cifre e trattini.",
    ),
    "Lichess does not know this token": (
        "Lichess kennt dieses Token nicht. Vielleicht wurde es gelöscht oder nicht vollständig eingegeben.",
        "Lichess kent dit token niet. Misschien is het verwijderd of niet volledig ingevoerd.",
        "Lichess ne connaît pas ce jeton. Il a peut-être été supprimé ou saisi incomplètement.",
        "Lichess no conoce este token. Quizá se borró o no está completo.",
        "Lichess non conosce questo token. Forse è stato eliminato o non è completo.",
    ),
    "this token may not play on boards": (
        "Dieses Token darf nicht am Brett spielen. Es braucht das Recht „Partien mit der Brett-API spielen“ (board:play).",
        "Dit token mag niet op het bord spelen. Het heeft het recht board:play nodig.",
        "Ce jeton ne permet pas de jouer sur l'échiquier. Il lui faut le droit board:play.",
        "Este token no permite jugar en el tablero. Necesita el permiso board:play.",
        "Questo token non può giocare sulla scacchiera. Serve il permesso board:play.",
    ),
    "Lichess does not answer": (
        "Lichess antwortet nicht. Prüfe die Internetverbindung des Schachcomputers.",
        "Lichess antwoordt niet. Controleer de internetverbinding van de schaakcomputer.",
        "Lichess ne répond pas. Vérifiez la connexion Internet de l'ordinateur d'échecs.",
        "Lichess no responde. Comprueba la conexión a Internet del ordenador de ajedrez.",
        "Lichess non risponde. Controlla la connessione Internet del computer da scacchi.",
    ),
    "Lichess was not allowed": (
        "PicoChess hat bei Lichess keine Erlaubnis bekommen. Es wurde nichts geändert.",
        "PicoChess heeft bij Lichess geen toestemming gekregen. Er is niets veranderd.",
        "PicoChess n'a pas reçu l'autorisation de Lichess. Rien n'a été modifié.",
        "PicoChess no recibió permiso en Lichess. No se ha cambiado nada.",
        "PicoChess non ha ricevuto il permesso da Lichess. Non è stato cambiato nulla.",
    ),
    "this took too long, please try again": (
        "Das hat zu lange gedauert oder wurde auf einem anderen Gerät begonnen. Versuch es bitte noch einmal.",
        "Dit duurde te lang of is op een ander apparaat begonnen. Probeer het opnieuw.",
        "Cela a pris trop de temps ou a commencé sur un autre appareil. Veuillez réessayer.",
        "Ha tardado demasiado o se empezó en otro dispositivo. Inténtalo de nuevo.",
        "Ci è voluto troppo tempo o è iniziato su un altro dispositivo. Riprova.",
    ),
    "PicoChess is still starting": (
        "PicoChess startet noch. Einen Moment, bitte.",
        "PicoChess start nog op. Een ogenblik.",
        "PicoChess démarre encore. Un instant.",
        "PicoChess aún está arrancando. Un momento.",
        "PicoChess si sta ancora avviando. Un momento.",
    ),
    "request from another web site": (
        "Diese Anfrage kam von einer anderen Webseite.",
        "Dit verzoek kwam van een andere website.",
        "Cette demande venait d'un autre site.",
        "Esta petición venía de otro sitio web.",
        "Questa richiesta veniva da un altro sito.",
    ),
    "no Lichess token found": (
        "Die Datei mit dem Lichess-Token ist nicht mehr da.",
        "Het bestand met het Lichess-token is er niet meer.",
        "Le fichier du jeton Lichess n'existe plus.",
        "El archivo con el token de Lichess ya no está.",
        "Il file con il token Lichess non c'è più.",
    ),
    "the Lichess token file cannot be read": (
        "PicoChess darf die Datei mit dem Lichess-Token nicht lesen. Sie muss dem Benutzer gehören, unter dem PicoChess läuft.",
        "PicoChess mag het bestand met het Lichess-token niet lezen. Het moet van de gebruiker zijn waaronder PicoChess draait.",
        "PicoChess ne peut pas lire le fichier du jeton Lichess. Il doit appartenir à l'utilisateur de PicoChess.",
        "PicoChess no puede leer el archivo con el token de Lichess. Debe pertenecer al usuario de PicoChess.",
        "PicoChess non può leggere il file con il token Lichess. Deve appartenere all'utente di PicoChess.",
    ),
    "the Lichess token file holds no valid token": (
        "In der Datei mit dem Lichess-Token steht kein gültiges Token. Sie darf nur das Token enthalten, als einfachen Text.",
        "Het bestand met het Lichess-token bevat geen geldig token. Er mag alleen het token in staan, als platte tekst.",
        "Le fichier du jeton Lichess ne contient pas de jeton valable. Il ne doit contenir que le jeton, en texte brut.",
        "El archivo con el token de Lichess no contiene un token válido. Solo debe contener el token, como texto sin formato.",
        "Il file con il token Lichess non contiene un token valido. Deve contenere solo il token, come testo semplice.",
    ),
    "finish the Lichess game first": (
        "Ausschalten geht erst, wenn die Lichess-Partie beendet ist.",
        "Uitschakelen kan pas als de Lichess-partij is afgelopen.",
        "Terminez d'abord la partie Lichess.",
        "Termina primero la partida de Lichess.",
        "Termina prima la partita su Lichess.",
    ),
    "Lichess is switched off": ("Lichess ist ausgeschaltet.", "Lichess is uitgeschakeld.", "Lichess est désactivé.", "Lichess está desactivado.", "Lichess è disattivato."),
    "unknown command": ("Unbekannter Befehl.", "Onbekende opdracht.", "Commande inconnue.", "Orden desconocida.", "Comando sconosciuto."),
    "not connected": ("Keine Verbindung zu Lichess.", "Geen verbinding met Lichess.", "Pas de connexion à Lichess.", "Sin conexión con Lichess.", "Nessuna connessione a Lichess."),
    "game in progress": ("Es läuft schon eine Partie.", "Er loopt al een partij.", "Une partie est déjà en cours.", "Ya hay una partida en curso.", "C'è già una partita in corso."),
    "too fast for the Board API": (
        "Lichess erlaubt Brettern nur Rapid und langsamer.",
        "Lichess staat borden alleen rapid en langzamer toe.",
        "Lichess n'autorise aux échiquiers que le rapide et plus lent.",
        "Lichess solo permite a los tableros partidas rápidas o más lentas.",
        "Lichess consente alle scacchiere solo partite rapide o più lente.",
    ),
    "this game is too fast for the board": (
        "Diese Partie ist zu schnell für das Brett.",
        "Deze partij is te snel voor het bord.",
        "Cette partie est trop rapide pour l'échiquier.",
        "Esta partida es demasiado rápida para el tablero.",
        "Questa partita è troppo veloce per la scacchiera.",
    ),
    "the board plays only standard chess with a clock": (
        "Am Brett geht nur Standardschach mit Uhr.",
        "Op het bord kan alleen standaardschaak met klok.",
        "L'échiquier ne joue que les échecs standard avec pendule.",
        "En el tablero solo se juega ajedrez estándar con reloj.",
        "Alla scacchiera si giocano solo scacchi standard con orologio.",
    ),
    "no challenge": (
        "Die Herausforderung gibt es nicht mehr.",
        "De uitdaging bestaat niet meer.",
        "Le défi n'existe plus.",
        "El desafío ya no existe.",
        "La sfida non esiste più.",
    ),
    "no game": ("Es läuft keine Partie.", "Er loopt geen partij.", "Aucune partie en cours.", "No hay ninguna partida en curso.", "Nessuna partita in corso."),
    "Lichess does not pass a draw offer on right now": (
        "Lichess gibt gerade kein Remisangebot weiter: zu früh in der Partie, zu bald nach dem letzten Angebot oder gegen den Lichess-Computer.",
        "Lichess geeft nu geen remiseaanbod door: te vroeg in de partij, te snel na het vorige of tegen de Lichess-computer.",
        "Lichess ne transmet pas de proposition de nulle : trop tôt, trop vite après la précédente ou contre l'ordinateur.",
        "Lichess no transmite ahora una oferta de tablas: demasiado pronto, poco después de la anterior o contra el ordenador.",
        "Lichess ora non inoltra l'offerta di patta: troppo presto, poco dopo la precedente o contro il computer.",
    ),
    "bot account": (
        "Das ist ein Bot-Konto. Die Brett-Schnittstelle braucht ein normales Konto.",
        "Dit is een botaccount. De bord-API heeft een gewoon account nodig.",
        "C'est un compte bot. L'API de l'échiquier demande un compte normal.",
        "Es una cuenta de bot. La API del tablero necesita una cuenta normal.",
        "Questo è un account bot. La API della scacchiera richiede un account normale.",
    ),
    "token rejected": (
        "Lichess lässt PicoChess mit diesem Konto nicht mehr spielen. Verbinde es neu.",
        "Lichess laat PicoChess met dit account niet meer spelen. Verbind het opnieuw.",
        "Lichess n'autorise plus PicoChess à jouer avec ce compte. Reliez-le à nouveau.",
        "Lichess ya no deja jugar a PicoChess con esta cuenta. Conéctala de nuevo.",
        "Lichess non consente più a PicoChess di giocare con questo account. Collegalo di nuovo.",
    ),
    "nobody answered the search": (
        "Es hat sich kein Gegner gefunden.",
        "Er is geen tegenstander gevonden.",
        "Aucun adversaire trouvé.",
        "No se ha encontrado rival.",
        "Nessun avversario trovato.",
    ),
    "This game can no longer be aborted": (
        "Abbrechen geht nicht mehr, weil beide schon gezogen haben.",
        "Afbreken kan niet meer, want beiden hebben al gezet.",
        "La partie ne peut plus être annulée : les deux joueurs ont déjà joué.",
        "Ya no se puede cancelar: ambos han movido.",
        "Non si può più annullare: entrambi hanno già mosso.",
    ),
    "Too many requests. Try again later.": (
        "Das waren zu viele Anfragen an Lichess. Bitte warte eine Minute.",
        "Te veel verzoeken aan Lichess. Wacht een minuut.",
        "Trop de demandes à Lichess. Attendez une minute.",
        "Demasiadas peticiones a Lichess. Espera un minuto.",
        "Troppe richieste a Lichess. Aspetta un minuto.",
    ),
    "Banned from playing for {n} minutes. Reason: Too many aborts, unplayed games, or rage quits.": (
        "Lichess lässt dich noch {n} Minuten lang nicht spielen: Zu viele Partien wurden abgebrochen, nicht begonnen oder verlassen.",
        "Lichess laat je nog {n} minuten niet spelen: te veel partijen zijn afgebroken, niet begonnen of verlaten.",
        "Lichess vous empêche de jouer pendant encore {n} minutes : trop de parties annulées, non commencées ou quittées.",
        "Lichess no te deja jugar durante {n} minutos más: demasiadas partidas canceladas, sin empezar o abandonadas.",
        "Lichess non ti lascia giocare per altri {n} minuti: troppe partite annullate, non iniziate o abbandonate.",
    ),
}


def page(language: str) -> Dict[str, str]:
    """Return the words of the page in one language."""
    index = LANGUAGES.index(language)
    return {key: words[index] for key, words in PAGE.items()}


def reasons(language: str) -> Dict[str, str]:
    """Return the reasons in one language, for the page: what the server says is English."""
    index = LANGUAGES.index(language)
    return {reason: (words[index - 1] if index else reason[:1].upper() + reason[1:]) for reason, words in REASONS.items()}


def reason(said: str, language: str) -> str:
    """Return one reason in one language. An unknown one, from the Lichess server, stays as it is."""
    number = re.search(r"\d+", said)
    pattern = said.replace(number[0], "{n}", 1) if number else said
    own = reasons(language).get(said) or reasons(language).get(pattern)
    return own.replace("{n}", number[0] if number else "") if own else said
