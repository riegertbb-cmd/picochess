# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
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

"""The words of Lichess on the main page, see static/js/lichess-view.js.

They join the catalogs in web/menu_translate.py, together with what the page ``/lichess`` says
about results and refusals. The order of the languages is that of ``page_texts.LANGUAGES``.
"""

from lichess.page_texts import LANGUAGES, PAGE, REASONS

#: Words that the page /lichess needs as well
ON_BOTH_PAGES = ("off_running", "off_start", "resign_off", "abort_off", "play_screen", "to_board", "back_text", "board_screen")

VIEW: dict[str, tuple[str, str, str, str, str, str]] = {
    "off": ("Lichess off", "Lichess aus", "Lichess uit", "Quitter Lichess", "Salir de Lichess", "Esci da Lichess"),
    "search": ("Find opponent", "Gegner suchen", "Tegenstander zoeken", "Chercher un adversaire", "Buscar rival", "Cerca avversario"),
    "stop_search": ("Stop search", "Suche beenden", "Zoeken stoppen", "Arrêter la recherche", "Detener búsqueda", "Ferma ricerca"),
    "new_opponent": ("New opponent", "Neuer Gegner", "Nieuwe tegenstander", "Nouvel adversaire", "Nuevo rival", "Nuovo avversario"),
    "people": (
        "The search finds people only.",
        "Die Suche findet nur Menschen.",
        "De zoekfunctie vindt alleen mensen.",
        "La recherche ne trouve que des humains.",
        "La búsqueda solo encuentra personas.",
        "La ricerca trova solo persone.",
    ),
    "rated": ("Rated game", "Gewertete Partie", "Partij met rating", "Partie classée", "Partida por puntos", "Partita classificata"),
    "is_rated": ("rated", "gewertet", "met rating", "classée", "por puntos", "classificata"),
    "is_casual": ("unrated", "ungewertet", "zonder rating", "non classée", "amistosa", "amichevole"),
    "board_there": ("Board: connected", "Brett: verbunden", "Bord: verbonden", "Échiquier : connecté", "Tablero: conectado", "Scacchiera: collegata"),
    "board_away": (
        "Board: not connected",
        "Brett: nicht verbunden",
        "Bord: niet verbonden",
        "Échiquier : non connecté",
        "Tablero: no conectado",
        "Scacchiera: non collegata",
    ),
    "board_screen": (
        "You play on the screen.",
        "Du spielst am Bildschirm.",
        "Je speelt op het scherm.",
        "Vous jouez à l'écran.",
        "Juegas en la pantalla.",
        "Giochi sullo schermo.",
    ),
    "set_up": (
        "Set up the starting position first.",
        "Stell zuerst die Grundstellung auf.",
        "Zet eerst de beginstelling op.",
        "Placez d'abord les pièces en position initiale.",
        "Coloca primero la posición inicial.",
        "Disponi prima la posizione iniziale.",
    ),
    "computer": (
        "Against the Lichess computer: start a game with a clock, for example 10+5, on lichess.org in a browser. It then appears here.",
        "Gegen den Lichess-Computer: Starte auf lichess.org im Browser eine Partie mit Uhr, zum Beispiel 10+5. Sie erscheint dann hier.",
        "Tegen de Lichess-computer: start op lichess.org in een browser een partij met klok, bijvoorbeeld 10+5. Die verschijnt dan hier.",
        "Contre l'ordinateur de Lichess : lancez sur lichess.org, dans un navigateur, une partie avec pendule, par exemple 10+5. Elle apparaît ensuite ici.",
        "Contra el ordenador de Lichess: inicia en lichess.org, en un navegador, una partida con reloj, por ejemplo 10+5. Luego aparece aquí.",
        "Contro il computer di Lichess: avvia su lichess.org, in un browser, una partita con orologio, per esempio 10+5. Poi appare qui.",
    ),
    "idle": (
        "Lichess is on. No opponent yet.",
        "Lichess ist an. Noch kein Gegner.",
        "Lichess staat aan. Nog geen tegenstander.",
        "Lichess est activé. Pas encore d'adversaire.",
        "Lichess está activado. Aún sin rival.",
        "Lichess è attivo. Ancora nessun avversario.",
    ),
    "connecting": (
        "Connecting to Lichess …",
        "Verbindung zu Lichess wird aufgebaut …",
        "Verbinding met Lichess wordt gemaakt …",
        "Connexion à Lichess …",
        "Conectando con Lichess …",
        "Connessione a Lichess …",
    ),
    "seeking": (
        "Looking for an opponent, {clock} …",
        "Gegner wird gesucht, {clock} …",
        "Tegenstander wordt gezocht, {clock} …",
        "Recherche d'un adversaire, {clock} …",
        "Buscando rival, {clock} …",
        "Ricerca di un avversario, {clock} …",
    ),
    "offline": (
        "Lichess connection lost, reconnecting …",
        "Verbindung weg, wird wieder aufgebaut …",
        "Verbinding weg, wordt hersteld …",
        "Connexion perdue, rétablissement en cours …",
        "Conexión perdida, se está restableciendo …",
        "Connessione persa, ripristino in corso …",
    ),
    "nobody": ("No opponent yet", "Noch kein Gegner", "Nog geen tegenstander", "Pas d'adversaire", "Aún sin rival", "Nessun avversario"),
    "game": ("Lichess game, {clock}, {rated}", "Lichess-Partie, {clock}, {rated}", "Lichess-partij, {clock}, {rated}", "Partie Lichess, {clock}, {rated}", "Partida de Lichess, {clock}, {rated}", "Partita Lichess, {clock}, {rated}"),
    "opponent": ("Opponent: {name}", "Gegner: {name}", "Tegenstander: {name}", "Adversaire : {name}", "Rival: {name}", "Avversario: {name}"),
    "gone": (
        "Your opponent is away.",
        "Dein Gegner ist gerade nicht da.",
        "Je tegenstander is er even niet.",
        "Votre adversaire est absent.",
        "Tu rival no está.",
        "Il tuo avversario è assente.",
    ),
    "busy": (
        "Somebody is playing on Lichess.",
        "Hier spielt gerade jemand auf Lichess.",
        "Er speelt nu iemand op Lichess.",
        "Quelqu'un joue en ce moment sur Lichess.",
        "Alguien está jugando en Lichess.",
        "Qualcuno sta giocando su Lichess.",
    ),
    "off_question": ("Switch Lichess off?", "Lichess ausschalten?", "Lichess uitschakelen?", "Désactiver Lichess ?", "¿Desactivar Lichess?", "Disattivare Lichess?"),
    "off_running": (
        "The game is still running. What shall happen to it?",
        "Die Partie läuft noch. Was soll mit ihr geschehen?",
        "De partij loopt nog. Wat moet ermee gebeuren?",
        "La partie est encore en cours. Que faire ?",
        "La partida sigue en curso. ¿Qué hacer con ella?",
        "La partita è ancora in corso. Che cosa farne?",
    ),
    "off_start": (
        "The game has hardly begun. If you abort it now, it does not count.",
        "Die Partie hat kaum begonnen. Brichst du sie jetzt ab, zählt sie nicht.",
        "De partij is nauwelijks begonnen. Als je nu afbreekt, telt ze niet.",
        "La partie vient de commencer. Si vous l'annulez maintenant, elle ne compte pas.",
        "La partida apenas ha empezado. Si la cancelas ahora, no cuenta.",
        "La partita è appena iniziata. Se la annulli ora, non conta.",
    ),
    "resign_off": ("Resign and switch off", "Aufgeben und ausschalten", "Opgeven en uitschakelen", "Abandonner et désactiver", "Abandonar y desactivar", "Abbandona e disattiva"),
    "abort_off": ("Abort and switch off", "Partie abbrechen und ausschalten", "Afbreken en uitschakelen", "Annuler et désactiver", "Cancelar y desactivar", "Annulla e disattiva"),
    "lost_title": (
        "The board does not answer any more",
        "Das Brett antwortet nicht mehr",
        "Het bord antwoordt niet meer",
        "L'échiquier ne répond plus",
        "El tablero ya no responde",
        "La scacchiera non risponde più",
    ),
    "none_title": ("No board is connected", "Kein Brett verbunden", "Geen bord verbonden", "Aucun échiquier connecté", "Ningún tablero conectado", "Nessuna scacchiera collegata"),
    "lost_text": (
        "The game goes on at Lichess, and so does your time.",
        "Die Partie läuft auf Lichess weiter und deine Zeit auch.",
        "De partij gaat op Lichess door, en je tijd ook.",
        "La partie continue sur Lichess, et votre temps aussi.",
        "La partida sigue en Lichess, y tu tiempo también.",
        "La partita continua su Lichess, e anche il tuo tempo.",
    ),
    "lost_idle": (
        "Connect the board, or play on the screen.",
        "Schließ das Brett an, oder spiel am Bildschirm.",
        "Sluit het bord aan, of speel op het scherm.",
        "Branchez l'échiquier ou jouez à l'écran.",
        "Conecta el tablero o juega en la pantalla.",
        "Collega la scacchiera o gioca sullo schermo.",
    ),
    "time_left": ("Your time: {time}", "Deine Restzeit: {time}", "Jouw tijd: {time}", "Votre temps : {time}", "Tu tiempo: {time}", "Il tuo tempo: {time}"),
    "wait": ("Wait, I plug it in", "Warten, ich stecke es an", "Wachten, ik sluit het aan", "Attendre, je le branche", "Esperar, lo conecto", "Aspetta, la collego"),
    "anew": ("Connect anew", "Verbindung neu aufbauen", "Opnieuw verbinden", "Reconnecter", "Volver a conectar", "Ricollega"),
    "anew_failed": (
        "That did not help. Check the cable, and whether the board is switched on.",
        "Das hat nicht geholfen. Prüfe das Kabel und ob das Brett an ist.",
        "Dat heeft niet geholpen. Controleer de kabel en of het bord aan staat.",
        "Cela n'a pas aidé. Vérifiez le câble et si l'échiquier est allumé.",
        "No ha funcionado. Comprueba el cable y si el tablero está encendido.",
        "Non è servito. Controlla il cavo e se la scacchiera è accesa.",
    ),
    "go_on_screen": ("Play on on the screen", "Am Bildschirm weiterspielen", "Verder spelen op het scherm", "Continuer à l'écran", "Seguir en la pantalla", "Continua sullo schermo"),
    "play_screen": ("Play on the screen", "Am Bildschirm spielen", "Op het scherm spelen", "Jouer à l'écran", "Jugar en la pantalla", "Gioca sullo schermo"),
    "waiting": ("Waiting for the board …", "Warte auf das Brett …", "Wachten op het bord …", "En attente de l'échiquier …", "Esperando el tablero …", "In attesa della scacchiera …"),
    "other_way": ("Other choice", "Andere Wahl", "Andere keuze", "Autre choix", "Otra opción", "Altra scelta"),
    "back_title": ("The board is connected", "Das Brett ist verbunden", "Het bord is verbonden", "L'échiquier est connecté", "El tablero está conectado", "La scacchiera è collegata"),
    "back_text": (
        "To change to it, all pieces have to stand as in the game. On your turn, setting them up costs your time.",
        "Zum Wechseln müssen alle Figuren wie in der Partie stehen. Bist du am Zug, geht das Aufstellen von deiner Zeit ab.",
        "Om te wisselen moeten alle stukken staan zoals in de partij. Ben je aan zet, dan kost het opzetten jouw tijd.",
        "Pour y passer, toutes les pièces doivent être placées comme dans la partie. Si c'est à vous de jouer, cela prend sur votre temps.",
        "Para cambiar, todas las piezas deben estar como en la partida. Si te toca jugar, colocarlas consume tu tiempo.",
        "Per passarci, tutti i pezzi devono stare come nella partita. Se tocca a te, disporli consuma il tuo tempo.",
    ),
    "back_idle": ("Do you want to play on it?", "Willst du darauf spielen?", "Wil je erop spelen?", "Voulez-vous y jouer ?", "¿Quieres jugar en él?", "Vuoi giocarci?"),
    "to_board": ("Change to the board", "Aufs Brett wechseln", "Naar het bord wisselen", "Passer à l'échiquier", "Cambiar al tablero", "Passa alla scacchiera"),
    "stay": ("Stay on the screen", "Am Bildschirm bleiben", "Op het scherm blijven", "Rester à l'écran", "Quedarse en la pantalla", "Resta sullo schermo"),
    "moving": (
        "{n} squares do not match yet",
        "Noch {n} Felder stimmen nicht",
        "Nog {n} velden kloppen niet",
        "{n} cases ne correspondent pas encore",
        "Aún no coinciden {n} casillas",
        "{n} case non corrispondono ancora",
    ),
    "moving_one": (
        "{square} does not match yet",
        "Nur noch {square} stimmt nicht",
        "Alleen {square} klopt nog niet",
        "Il ne reste que {square}",
        "Solo falta {square}",
        "Manca solo {square}",
    ),
    "moving_done": ("The pieces stand right.", "Die Figuren stehen richtig.", "De stukken staan goed.", "Les pièces sont bien placées.", "Las piezas están bien.", "I pezzi sono a posto."),
    "move_question": ("Play {move}?", "{move} ziehen?", "{move} spelen?", "Jouer {move} ?", "¿Jugar {move}?", "Giocare {move}?"),
    "move_yes": ("Play", "Ziehen", "Spelen", "Jouer", "Jugar", "Gioca"),
    "confirm": (
        "Ask before a move is sent",
        "Züge vor dem Senden bestätigen",
        "Zetten bevestigen voor het verzenden",
        "Confirmer les coups avant l'envoi",
        "Confirmar las jugadas antes de enviarlas",
        "Conferma le mosse prima dell'invio",
    ),
    "challenge": ("{name} challenges you", "{name} fordert dich heraus", "{name} daagt je uit", "{name} vous défie", "{name} te reta", "{name} ti sfida"),
    "accept": ("Accept", "Annehmen", "Accepteren", "Accepter", "Aceptar", "Accetta"),
    "decline": ("Decline", "Ablehnen", "Weigeren", "Refuser", "Rechazar", "Rifiuta"),
    "later": ("Later", "Später", "Later", "Plus tard", "Más tarde", "Più tardi"),
    "takeback": (
        "Your opponent asks to take back a move.",
        "Dein Gegner möchte einen Zug zurücknehmen.",
        "Je tegenstander wil een zet terugnemen.",
        "Votre adversaire voudrait reprendre un coup.",
        "Tu rival quiere retirar una jugada.",
        "Il tuo avversario vuole ritirare una mossa.",
    ),
    "allow": ("Allow", "Erlauben", "Toestaan", "Autoriser", "Permitir", "Consenti"),
    "against_people": ("Against people (Lichess)", "Gegen Menschen (Lichess)", "Tegen mensen (Lichess)", "Contre des humains (Lichess)", "Contra personas (Lichess)", "Contro persone (Lichess)"),
    "ends": (
        "A game is still running on Lichess. Your time goes on there, and you can lose it.",
        "Auf Lichess läuft noch eine Partie. Deine Zeit läuft dort weiter, und du kannst sie verlieren.",
        "Op Lichess loopt nog een partij. Je tijd loopt daar door en je kunt verliezen.",
        "Une partie est encore en cours sur Lichess. Votre temps y continue, et vous pouvez perdre.",
        "Aún hay una partida en Lichess. Tu tiempo sigue corriendo allí y puedes perderla.",
        "Su Lichess c'è ancora una partita in corso. Il tuo tempo continua a scorrere e puoi perderla.",
    ),
}

#: What the page ``/lichess`` says about the end of a game
_RESULTS = {key: words for key, words in PAGE.items() if key in ("won", "lost", "drawn", "nogame") or key.startswith("st_")}


def for_lichess_page(language: str) -> dict[str, str]:
    index = LANGUAGES.index(language)
    return {key: VIEW[key][index] for key in ON_BOTH_PAGES}


LICHESS_TEXTS: dict[str, dict[str, str]] = {
    language: {
        **{"lv." + key: words[index] for key, words in {**_RESULTS, **VIEW}.items()},
        **{
            "lv.reason." + reason: words[index - 1] if index else reason[:1].upper() + reason[1:]
            for reason, words in REASONS.items()
        },
    }
    for index, language in enumerate(LANGUAGES)
}
