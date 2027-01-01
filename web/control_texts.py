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

"""The words around who may control a game, see gamecontrol.py and static/js/control.js.

They join the catalogs in web/menu_translate.py with "control." before the key. ``say()`` gives one of them to the
server, for the pages that only show what it answers.
"""

LANGUAGES = ("en", "de", "nl", "fr", "es", "it")

#: On the clocks, in the order English, German: web, 11, 8 and 6 characters. The others stand in dgt/fork_texts.py.
ASK_TEXT_ID = "control_ask"
CLOCK_TEXTS = (
    ("Somebody would like to play", "request", "request", "ask?"),
    ("Jemand möchte spielen", "Anfrage", "Anfrage", "frage?"),
)

WORDS: dict[str, tuple[str, str, str, str, str, str]] = {
    # who watches: the strip and its keys
    "watch_user": ("{name} is playing.", "{name} spielt gerade.", "{name} speelt nu.", "{name} est en train de jouer.", "{name} está jugando.", "{name} sta giocando."),
    "watch_device": (
        "Somebody is playing on another device.",
        "Auf einem anderen Gerät wird gespielt.",
        "Op een ander apparaat wordt gespeeld.",
        "Une partie est en cours sur un autre appareil.",
        "Alguien juega en otro dispositivo.",
        "Qualcuno gioca su un altro dispositivo.",
    ),
    "watch_display": (
        "Somebody is playing on the display.",
        "Am Display wird gespielt.",
        "Op het beeldscherm wordt gespeeld.",
        "Une partie est en cours sur l'afficheur.",
        "Alguien juega en la pantalla del ordenador.",
        "Qualcuno gioca sul display.",
    ),
    "watch_board": (
        "Somebody is playing on the board.",
        "Am Brett wird gespielt.",
        "Op het bord wordt gespeeld.",
        "Une partie est en cours sur l'échiquier.",
        "Alguien juega en el tablero.",
        "Qualcuno gioca sulla scacchiera.",
    ),
    "elsewhere": (
        "Your game is running on another device.",
        "Deine Partie läuft auf einem anderen Gerät.",
        "Je partij loopt op een ander apparaat.",
        "Votre partie continue sur un autre appareil.",
        "Tu partida sigue en otro dispositivo.",
        "La tua partita continua su un altro dispositivo.",
    ),
    "held": (
        "Somebody else is beginning a game.",
        "Jemand anderes beginnt gerade eine Partie.",
        "Iemand anders begint net een partij.",
        "Quelqu'un d'autre commence une partie.",
        "Otra persona está empezando una partida.",
        "Qualcun altro sta iniziando una partita.",
    ),
    "here": ("Play on here", "Hier weiterspielen", "Hier verder spelen", "Continuer ici", "Seguir aquí", "Continua qui"),
    "take": ("Take over", "Übernehmen", "Overnemen", "Reprendre", "Tomar el mando", "Subentra"),
    "take_board": ("Control it too", "Mitsteuern", "Meebedienen", "Commander aussi", "Controlar también", "Controlla anche tu"),
    "own": ("Play myself", "Selbst spielen", "Zelf spelen", "Jouer moi-même", "Jugar yo", "Gioca tu"),
    "mine": ("It is my game", "Das ist meine Partie", "Het is mijn partij", "C'est ma partie", "Es mi partida", "È la mia partita"),
    "asking": (
        "Who plays there is being asked.",
        "Wer dort spielt, wird gerade gefragt.",
        "Wie daar speelt, wordt nu gevraagd.",
        "La personne qui joue est interrogée.",
        "Se está preguntando a quien juega.",
        "Si sta chiedendo a chi gioca.",
    ),
    "left": ("{time} left", "noch {time}", "nog {time}", "encore {time}", "quedan {time}", "ancora {time}"),
    "happens": ("Without an answer in {time}.", "Ohne Antwort in {time}.", "Zonder antwoord over {time}.", "Sans réponse dans {time}.", "Sin respuesta en {time}.", "Senza risposta tra {time}."),
    # the question before the game of a user is ended
    "own_title": ("Begin a game of your own?", "Eigene Partie beginnen?", "Een eigen partij beginnen?", "Commencer votre propre partie ?", "¿Empezar tu propia partida?", "Iniziare una tua partita?"),
    "own_text": (
        "{name} is asked first. Without an answer that game is saved and ended after {time}. {name} can go on with it later.",
        "{name} wird zuerst gefragt. Ohne Antwort wird die Partie nach {time} gespeichert und beendet. {name} kann sie später weiterspielen.",
        "{name} wordt eerst gevraagd. Zonder antwoord wordt de partij na {time} opgeslagen en beëindigd. {name} kan later verder spelen.",
        "{name} est d'abord interrogé. Sans réponse, la partie est enregistrée et arrêtée après {time}. {name} pourra la continuer plus tard.",
        "Primero se pregunta a {name}. Sin respuesta, la partida se guarda y termina después de {time}. {name} podrá seguirla más tarde.",
        "Prima si chiede a {name}. Senza risposta la partita viene salvata e terminata dopo {time}. {name} potrà continuarla più tardi.",
    ),
    "one_minute": ("one minute", "einer Minute", "een minuut", "une minute", "un minuto", "un minuto"),
    "five_minutes": ("five minutes", "fünf Minuten", "vijf minuten", "cinq minutes", "cinco minutos", "cinque minuti"),
    "ask": ("Ask", "Anfragen", "Vragen", "Demander", "Preguntar", "Chiedi"),
    "the_player": ("The player", "Der Spieler", "De speler", "Le joueur", "quien juega", "chi gioca"),
    # who plays and is asked
    "asked_take": (
        "{name} would like to take over this game.",
        "{name} möchte diese Partie übernehmen.",
        "{name} wil deze partij overnemen.",
        "{name} voudrait reprendre cette partie.",
        "{name} quiere seguir esta partida.",
        "{name} vorrebbe continuare questa partita.",
    ),
    "asked_board": (
        "{name} would like to control this game too.",
        "{name} möchte diese Partie mitsteuern.",
        "{name} wil deze partij meebedienen.",
        "{name} voudrait aussi commander cette partie.",
        "{name} quiere controlar también esta partida.",
        "{name} vorrebbe controllare anche questa partita.",
    ),
    "asked_own": (
        "{name} would like to play. Your game would be saved and ended.",
        "{name} möchte spielen. Deine Partie würde gespeichert und beendet.",
        "{name} wil spelen. Je partij wordt dan opgeslagen en beëindigd.",
        "{name} voudrait jouer. Votre partie serait enregistrée et arrêtée.",
        "{name} quiere jugar. Tu partida se guardaría y terminaría.",
        "{name} vorrebbe giocare. La tua partita verrebbe salvata e terminata.",
    ),
    "somebody": ("Somebody", "Jemand", "Iemand", "Quelqu'un", "Alguien", "Qualcuno"),
    "yes": ("Agree", "Zustimmen", "Goed", "Accepter", "Aceptar", "Accetta"),
    "no": ("Decline", "Ablehnen", "Weigeren", "Refuser", "Rechazar", "Rifiuta"),
    "never": ("Don't ask again", "Nicht mehr fragen", "Niet meer vragen", "Ne plus demander", "No preguntar más", "Non chiedere più"),
    # what came of it
    "refused": (
        "Declined. The game goes on there.",
        "Abgelehnt. Die Partie geht dort weiter.",
        "Geweigerd. De partij gaat daar verder.",
        "Refusé. La partie continue là-bas.",
        "Rechazado. La partida sigue allí.",
        "Rifiutato. La partita continua lì.",
    ),
    "still_there": (
        "Somebody is still playing there.",
        "Dort wird noch gespielt.",
        "Daar wordt nog gespeeld.",
        "On joue encore là-bas.",
        "Allí se sigue jugando.",
        "Lì si sta ancora giocando.",
    ),
    "quiet": (
        "Who plays there does not want to be asked at the moment.",
        "Wer dort spielt, möchte gerade nicht gefragt werden.",
        "Wie daar speelt, wil nu niet gevraagd worden.",
        "La personne qui joue ne souhaite pas être interrogée pour le moment.",
        "Quien juega no quiere que le pregunten ahora.",
        "Chi gioca non vuole essere interrotto adesso.",
    ),
    "granted": (
        "You control the game now.",
        "Du steuerst jetzt die Partie.",
        "Jij bedient nu de partij.",
        "Vous commandez maintenant la partie.",
        "Ahora controlas tú la partida.",
        "Ora controlli tu la partita.",
    ),
    "begin": (
        "You can begin your game now.",
        "Du kannst jetzt deine Partie beginnen.",
        "Je kunt nu je partij beginnen.",
        "Vous pouvez maintenant commencer votre partie.",
        "Ya puedes empezar tu partida.",
        "Ora puoi iniziare la tua partita.",
    ),
    "over": (
        "The game there is over. Now you can play.",
        "Die Partie dort ist zu Ende. Jetzt kannst du spielen.",
        "De partij daar is afgelopen. Nu kun jij spelen.",
        "La partie est terminée là-bas. Vous pouvez jouer.",
        "La partida de allí ha terminado. Ahora puedes jugar tú.",
        "La partita lì è finita. Ora puoi giocare.",
    ),
    # why something does not work
    "busy": ("Somebody else is asking already.", "Es fragt schon jemand anderes.", "Er vraagt al iemand anders.", "Quelqu'un d'autre demande déjà.", "Ya pregunta otra persona.", "Sta già chiedendo qualcun altro."),
    "wait": (
        "You have just been declined. Ask again in two minutes.",
        "Gerade wurde abgelehnt. In zwei Minuten kannst du wieder fragen.",
        "Er is net geweigerd. Over twee minuten kun je weer vragen.",
        "On vient de refuser. Redemandez dans deux minutes.",
        "Acaban de rechazarlo. Pregunta otra vez en dos minutos.",
        "È stato appena rifiutato. Chiedi di nuovo tra due minuti.",
    ),
    "not_now": ("Not possible now.", "Das geht gerade nicht.", "Dat kan nu niet.", "Impossible pour le moment.", "Ahora no es posible.", "Ora non è possibile."),
    "not_read": (
        "The saved game cannot be read.",
        "Die gespeicherte Partie lässt sich nicht lesen.",
        "De opgeslagen partij kan niet worden gelezen.",
        "La partie enregistrée est illisible.",
        "No se puede leer la partida guardada.",
        "La partita salvata non si può leggere.",
    ),
    "refused_here": (
        "Somebody else is playing against PicoChess. Here you only watch.",
        "Jemand anderes spielt gerade gegen PicoChess. Hier siehst du nur zu.",
        "Iemand anders speelt nu tegen PicoChess. Hier kijk je alleen toe.",
        "Quelqu'un d'autre joue contre PicoChess. Ici, vous regardez seulement.",
        "Otra persona juega contra PicoChess. Aquí solo miras.",
        "Qualcun altro gioca contro PicoChess. Qui guardi soltanto.",
    ),
    "refused_over": (
        "Somebody else has played this game. You can begin a new one.",
        "Diese Partie hat jemand anderes gespielt. Du kannst eine neue beginnen.",
        "Iemand anders heeft deze partij gespeeld. Je kunt een nieuwe beginnen.",
        "Quelqu'un d'autre a joué cette partie. Vous pouvez en commencer une nouvelle.",
        "Otra persona ha jugado esta partida. Puedes empezar una nueva.",
        "Qualcun altro ha giocato questa partita. Puoi iniziarne una nuova.",
    ),
    "menu": (
        "Somebody else is playing: engine, mode and time have to wait.",
        "Jemand anderes spielt gerade: Engine, Modus und Bedenkzeit müssen warten.",
        "Iemand anders speelt nu: engine, modus en bedenktijd moeten wachten.",
        "Quelqu'un d'autre joue : moteur, mode et cadence doivent attendre.",
        "Otra persona juega: motor, modo y tiempo tienen que esperar.",
        "Qualcun altro sta giocando: motore, modalità e tempo devono aspettare.",
    ),
    "ends": (
        "Somebody is playing against PicoChess just now.",
        "Gerade spielt jemand gegen PicoChess.",
        "Er speelt nu iemand tegen PicoChess.",
        "Quelqu'un joue en ce moment contre PicoChess.",
        "Alguien está jugando contra PicoChess.",
        "In questo momento qualcuno gioca contro PicoChess.",
    ),
    # a game that was interrupted
    "parked": (
        "Your interrupted game is saved.",
        "Deine unterbrochene Partie ist gespeichert.",
        "Je onderbroken partij is opgeslagen.",
        "Votre partie interrompue est enregistrée.",
        "Tu partida interrumpida está guardada.",
        "La tua partita interrotta è salvata.",
    ),
    "parked_row": ("Interrupted", "Unterbrochen", "Onderbroken", "Interrompue", "Interrumpida", "Interrotta"),
    "resume": ("Play on", "Weiterspielen", "Verder spelen", "Continuer", "Seguir", "Continua"),
    "drop": ("Discard", "Verwerfen", "Weggooien", "Abandonner", "Descartar", "Scarta"),
    "drop_title": ("Discard the saved game?", "Gespeicherte Partie verwerfen?", "Opgeslagen partij weggooien?", "Abandonner la partie enregistrée ?", "¿Descartar la partida guardada?", "Scartare la partita salvata?"),
    # on the display, where nobody signs in
    "password_title": ("The game of {name}", "Partie von {name}", "De partij van {name}", "La partie de {name}", "La partida de {name}", "La partita di {name}"),
    "password": ("Your password", "Dein Passwort", "Je wachtwoord", "Votre mot de passe", "Tu contraseña", "La tua password"),
}  # fmt: skip

CONTROL_TEXTS: dict[str, dict[str, str]] = {
    language: {"control." + key: words[number] for key, words in WORDS.items()} for number, language in enumerate(LANGUAGES)
}


def say(key: str, language: str) -> str:
    """Return the words for a key, in English for an unknown language. What has no words stays as it is."""
    return CONTROL_TEXTS.get(language, CONTROL_TEXTS["en"]).get("control." + key, key)
