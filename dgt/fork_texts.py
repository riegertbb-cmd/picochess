# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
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

"""The clock texts of this fork in Dutch, French, Spanish and Italian.

English and German stand with the features (``lichess/texts.py``, ``appboard/texts.py``,
``trainer/texte.py``, ``retro_roms.py``, ``web/game_texts.py``, ``appliance/texts.py``). Each text has four lengths:
for the web clock (38), for 11 characters, for the 8 of a DGT 3000 behind the board and for 6.
The short ones are ASCII, which is all the clocks can show. ``{}`` takes the argument of the text.
Standard library only.
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

Forms = Tuple[str, str, str, str]
LANGUAGES = ("nl", "fr", "es", "it")

# text id -> the forms in the order of LANGUAGES
TEXTS: Dict[str, Tuple[Forms, Forms, Forms, Forms]] = {
    # Lichess: the menu
    "lichess_menu": (
        ("Lichess", "Lichess", "Lichess", "liches"),
        ("Lichess", "Lichess", "Lichess", "liches"),
        ("Lichess", "Lichess", "Lichess", "liches"),
        ("Lichess", "Lichess", "Lichess", "liches"),
    ),
    "lichess_on": (
        ("Lichess inschakelen", "Lichess aan", "Lich aan", "li aan"),
        ("Activer Lichess", "Lichess oui", "Lich oui", "li oui"),
        ("Activar Lichess", "Lichess si", "Lich si", "li si"),
        ("Attivare Lichess", "Lichess si", "Lich si", "li si"),
    ),
    "lichess_off": (
        ("Lichess uitschakelen", "Lichess uit", "Lich uit", "li uit"),
        ("Désactiver Lichess", "Lichess non", "Lich non", "li non"),
        ("Desactivar Lichess", "Lichess no", "Lich no", "li no"),
        ("Disattivare Lichess", "Lichess no", "Lich no", "li no"),
    ),
    "lichess_seek": (
        ("Tegenstander zoeken {}", "Zoek {}", "Zk {}", "{}"),
        ("Chercher un adversaire {}", "Cher. {}", "Ch {}", "{}"),
        ("Buscar un rival {}", "Busca {}", "Bu {}", "{}"),
        ("Cercare un avversario {}", "Cerca {}", "Ce {}", "{}"),
    ),
    "lichess_cancel": (
        ("Zoeken afbreken", "Stop zoeken", "zoekStop", "stop"),
        ("Arrêter la recherche", "Arret rech.", "ArretRec", "arret"),
        ("Cancelar la búsqueda", "Para buscar", "pararBus", "parar"),
        ("Annulla la ricerca", "Stop cerca", "stopCerc", "stop"),
    ),
    "lichess_accept": (
        ("Uitdaging aannemen", "Aannemen", "Aannemen", "aannem"),
        ("Accepter le défi", "Accepter", "Accepter", "accept"),
        ("Aceptar el reto", "Aceptar", "Aceptar", "acepta"),
        ("Accettare la sfida", "Accetta", "Accetta", "accett"),
    ),
    "lichess_decline": (
        ("Uitdaging afwijzen", "Afwijzen", "Afwijzen", "afwijs"),
        ("Refuser le défi", "Refuser", "Refuser", "refus"),
        ("Rechazar el reto", "Rechazar", "Rechazar", "rechaz"),
        ("Rifiutare la sfida", "Rifiuta", "Rifiuta", "rifiut"),
    ),
    "lichess_draw": (
        ("Remise aanbieden of aannemen", "Remise", "Remise", "remise"),
        ("Proposer ou accepter nulle", "Nulle", "Nulle", "nulle"),
        ("Ofrecer o aceptar tablas", "Tablas", "Tablas", "tablas"),
        ("Offrire o accettare patta", "Patta", "Patta", "patta"),
    ),
    "lichess_takeback_yes": (
        ("Terugnemen toestaan", "Terug ja", "Terug ja", "tg ja"),
        ("Autoriser la reprise", "Reprise oui", "Repr oui", "rp oui"),
        ("Permitir rectificar", "Atras si", "Atras si", "atr si"),
        ("Permettere di annullare", "Indietro si", "Indie si", "ind si"),
    ),
    "lichess_takeback_no": (
        ("Terugnemen weigeren", "Terug nee", "Terug ne", "tg nee"),
        ("Refuser la reprise", "Reprise non", "Repr non", "rp non"),
        ("Rechazar rectificar", "Atras no", "Atras no", "atr no"),
        ("Rifiutare di annullare", "Indietro no", "Indie no", "ind no"),
    ),
    "lichess_resign": (
        ("Partij opgeven", "Opgeven", "Opgeven", "opgeve"),
        ("Abandonner la partie", "Abandonner", "Abandon", "aband"),
        ("Abandonar la partida", "Abandonar", "Abandono", "abando"),
        ("Abbandonare la partita", "Abbandona", "Abbandon", "abband"),
    ),
    "lichess_resign_yes": (
        ("Echt opgeven? Ja", "Zeker ja", "OK? ja", "ok ja"),
        ("Vraiment abandonner ? Oui", "Sur ? oui", "OK? oui", "ok oui"),
        ("¿Abandonar de verdad? Sí", "Seguro si", "OK? si", "ok si"),
        ("Abbandonare davvero? Sì", "Sicuro si", "OK? si", "ok si"),
    ),
    "lichess_resign_no": (
        ("Echt opgeven? Nee", "Zeker nee", "OK? nee", "ok nee"),
        ("Vraiment abandonner ? Non", "Sur ? non", "OK? non", "ok non"),
        ("¿Abandonar de verdad? No", "Seguro no", "OK? no", "ok no"),
        ("Abbandonare davvero? No", "Sicuro no", "OK? no", "ok no"),
    ),
    "lichess_play_on": (
        ("Doorspelen", "Doorspelen", "Doorgaan", "door"),
        ("Continuer à jouer", "Continuer", "Continue", "suite"),
        ("Seguir jugando", "Seguir", "Seguir", "seguir"),
        ("Continuare a giocare", "Continua", "Continua", "contin"),
    ),
    "lichess_ok": (
        ("ok Lichess", "ok Lichess", "okLiches", "ok li"),
        ("ok Lichess", "ok Lichess", "okLiches", "ok li"),
        ("ok Lichess", "ok Lichess", "okLiches", "ok li"),
        ("ok Lichess", "ok Lichess", "okLiches", "ok li"),
    ),
    # Lichess: notices
    "lichess_is_off": (
        ("Lichess is uitgeschakeld", "Lichess uit", "Lich uit", "li uit"),
        ("Lichess est désactivé", "Lichess non", "Lich non", "li non"),
        ("Lichess está desactivado", "Lichess no", "Lich no", "li no"),
        ("Lichess è disattivato", "Lichess no", "Lich no", "li no"),
    ),
    "lichess_toofast": (
        ("Te snel voor het bord", "te snel", "te snel", "snel"),
        ("Trop rapide pour l'échiquier", "trop rapide", "trop vit", "vite"),
        ("Demasiado rápido para el tablero", "muy rapido", "muyrapid", "rapido"),
        ("Troppo veloce per la scacchiera", "troppo vel.", "troppo v", "veloce"),
    ),
    "lichess_variant": (
        ("Alleen standaardschaak met klok", "alleen std", "alleenst", "alstd"),
        ("Seulement échecs standard avec pendule", "std seul", "std seul", "std"),
        ("Solo ajedrez estándar con reloj", "solo std", "solo std", "solstd"),
        ("Solo scacchi standard con orologio", "solo std", "solo std", "solstd"),
    ),
    "lichess_gone": (
        ("Je tegenstander is uit de partij", "tegenst.weg", "teg. weg", "weg"),
        ("Ton adversaire a quitté la partie", "adv. parti", "adv.part", "parti"),
        ("Tu rival ha dejado la partida", "rival fuera", "sinrival", "fuera"),
        ("L'avversario ha lasciato la partita", "avv. uscito", "avv.via", "via"),
    ),
    "lichess_drawoffer": (
        ("Je tegenstander biedt remise aan", "Remise ?", "Remise ?", "remis?"),
        ("Ton adversaire propose nulle", "Nulle ?", "Nulle ?", "nulle?"),
        ("Tu rival ofrece tablas", "Tablas ?", "Tablas ?", "tabla?"),
        ("Il tuo avversario offre patta", "Patta ?", "Patta ?", "patta?"),
    ),
    "lichess_takeback": (
        ("Je tegenstander wil een zet terugnemen", "Zet terug ?", "terug ?", "terug?"),
        ("Ton adversaire veut reprendre un coup", "Reprise ?", "Reprise?", "repr ?"),
        ("Tu rival pide rectificar una jugada", "Atras ?", "Atras ?", "atras?"),
        ("L'avversario chiede di annullare", "Indietro ?", "Indietr?", "indie?"),
    ),
    "lichess_challenge": (
        ("Je bent uitgedaagd op Lichess", "uitdaging", "uitdagin", "uitdag"),
        ("On te défie sur Lichess", "defi", "defi", "defi"),
        ("Te retan en Lichess", "reto", "reto", "reto"),
        ("Ti sfidano su Lichess", "sfida", "sfida", "sfida"),
    ),
    "lichess_moveerror": (
        ("Lichess heeft de zet geweigerd", "zetfout", "zetfout", "zetfou"),
        ("Lichess a refusé le coup", "coup refuse", "coup non", "erreur"),
        ("Lichess rechazó la jugada", "mala jugada", "err.juga", "error"),
        ("Lichess ha rifiutato la mossa", "err. mossa", "errMossa", "errore"),
    ),
    "lichess_seekerror": (
        ("Het zoeken is mislukt", "zoekfout", "zoekfout", "zoekf"),
        ("La recherche a échoué", "err. rech.", "errRech", "errech"),
        ("La búsqueda ha fallado", "err. buscar", "errBusca", "errbus"),
        ("La ricerca è fallita", "err. cerca", "errCerca", "errcer"),
    ),
    "lichess_drawsent": (
        ("Remise aangeboden", "aangeboden", "aangebod", "remise"),
        ("Nulle proposée", "propose", "propose", "nulle"),
        ("Tablas ofrecidas", "ofrecidas", "ofrecido", "tablas"),
        ("Patta offerta", "offerta", "offerta", "patta"),
    ),
    "lichess_error": (
        ("Lichess-fout", "fout", "fout", "fout"),
        ("Erreur Lichess", "erreur", "erreur", "erreur"),
        ("Error de Lichess", "error", "error", "error"),
        ("Errore di Lichess", "errore", "errore", "errore"),
    ),
    "lichess_refused": (
        ("Dat gaat nu niet", "nu niet", "nu niet", "nuniet"),
        ("Impossible pour le moment", "pas dispo", "pas poss", "non"),
        ("Ahora no es posible", "ahora no", "ahora no", "ahorno"),
        ("Ora non è possibile", "ora no", "ora no", "ora no"),
    ),
    "lichess_gameon": (
        ("Je Lichess-partij loopt nog", "loopt nog", "partij", "partij"),
        ("La partie Lichess est en cours", "en cours", "en cours", "cours"),
        ("Tu partida de Lichess sigue", "sigue", "sigue", "sigue"),
        ("La partita Lichess è in corso", "in corso", "in corso", "corso"),
    ),
    "lichess_noboard": (
        ("Geen elektronisch bord verbonden", "geen bord", "geenbord", "gnbord"),
        ("Aucun échiquier connecté", "pas plateau", "pas plat", "noplat"),
        ("Ningún tablero conectado", "sin tablero", "sin tabl", "sintab"),
        ("Nessuna scacchiera collegata", "no scacch.", "noscacch", "noscac"),
    ),
    # the board for chess apps
    "appboard_menu": (
        ("Bord voor schaak-apps", "App-bord", "AppBord", "appbrd"),
        ("Échiquier pour applis d'échecs", "Plateau app", "AppPlat", "appbrd"),
        ("Tablero para apps de ajedrez", "Tablero app", "AppTabl", "apptab"),
        ("Scacchiera per app di scacchi", "Scacch. app", "AppScac", "appsca"),
    ),
    "appboard_pegasus": (
        ("DGT Pegasus", "Pegasus", "Pegasus", "pegass"),
        ("DGT Pegasus", "Pegasus", "Pegasus", "pegass"),
        ("DGT Pegasus", "Pegasus", "Pegasus", "pegass"),
        ("DGT Pegasus", "Pegasus", "Pegasus", "pegass"),
    ),
    "appboard_millennium": (
        ("Millennium ChessLink", "Millennium", "Millenni", "millen"),
        ("Millennium ChessLink", "Millennium", "Millenni", "millen"),
        ("Millennium ChessLink", "Millennium", "Millenni", "millen"),
        ("Millennium ChessLink", "Millennium", "Millenni", "millen"),
    ),
    "appboard_chessnut": (
        ("Chessnut Air", "Chessnut", "Chessnut", "chsnut"),
        ("Chessnut Air", "Chessnut", "Chessnut", "chsnut"),
        ("Chessnut Air", "Chessnut", "Chessnut", "chsnut"),
        ("Chessnut Air", "Chessnut", "Chessnut", "chsnut"),
    ),
    "appboard_off": (
        ("App-bord uitschakelen", "App uit", "App uit", "ap uit"),
        ("Désactiver le plateau app", "App non", "App non", "ap non"),
        ("Desactivar el tablero app", "App no", "App no", "ap no"),
        ("Disattivare la scacchiera app", "App no", "App no", "ap no"),
    ),
    "appboard_both": (
        ("Zetten op klok en met stem", "Klok+Stem", "Klk+Stem", "klk+st"),
        ("Coups sur la pendule et à la voix", "Pendu+Voix", "Pen+Voix", "pd+voi"),
        ("Jugadas en el reloj y por voz", "Reloj+Voz", "Reloj+Vz", "rlj+vz"),
        ("Mosse su orologio e a voce", "Orol.+Voce", "Oro+Voce", "or+vo"),
    ),
    "appboard_clock": (
        ("Zetten alleen op de klok", "alleen klok", "alleenKl", "klok"),
        ("Coups sur la pendule seulement", "pendule", "pendule", "pendul"),
        ("Jugadas solo en el reloj", "solo reloj", "solo rlj", "reloj"),
        ("Mosse solo sull'orologio", "solo orolog", "soloOrol", "orolog"),
    ),
    "appboard_voice": (
        ("Zetten alleen met stem", "alleen stem", "alleenSt", "stem"),
        ("Coups à la voix seulement", "voix seule", "voixSeul", "voix"),
        ("Jugadas solo por voz", "solo voz", "solo voz", "voz"),
        ("Mosse solo a voce", "solo voce", "soloVoce", "voce"),
    ),
    "appboard_none": (
        ("Zetten niet aankondigen", "geen zetten", "geen zet", "geen"),
        ("Ne pas annoncer les coups", "sans voix", "sansAnn", "sans"),
        ("No anunciar las jugadas", "sin avisos", "sinAviso", "sin"),
        ("Non annunciare le mosse", "senza voce", "senzaAnn", "senza"),
    ),
    "appboard_ok": (
        ("ok App-bord", "ok App", "ok App", "ok app"),
        ("ok plateau app", "ok App", "ok App", "ok app"),
        ("ok tablero app", "ok App", "ok App", "ok app"),
        ("ok scacchiera app", "ok App", "ok App", "ok app"),
    ),
    "appboard_starting": (
        ("Bluetooth overnemen", "Bluetooth", "BT start", "bt"),
        ("Je prends le Bluetooth", "Bluetooth", "BT start", "bt"),
        ("Tomando el Bluetooth", "Bluetooth", "BT start", "bt"),
        ("Prendo il Bluetooth", "Bluetooth", "BT start", "bt"),
    ),
    "appboard_waiting": (
        ("Wachten op de app", "wacht app", "wacht", "app ?"),
        ("J'attends l'appli", "att. appli", "attend", "app ?"),
        ("Esperando la app", "espera app", "esperApp", "app ?"),
        ("Aspetto l'app", "aspetta app", "aspApp", "app ?"),
    ),
    "appboard_connected": (
        ("De app is verbonden", "App is er", "App er", "app ok"),
        ("L'appli est connectée", "Appli la", "App ok", "app ok"),
        ("La app está conectada", "App lista", "App ok", "app ok"),
        ("L'app è collegata", "App c'e", "App ok", "app ok"),
    ),
    "appboard_error": (
        ("Het app-bord werkt niet", "App-fout", "AppFout", "apfout"),
        ("Le plateau app ne marche pas", "Erreur app", "AppErr", "aperr"),
        ("El tablero app no funciona", "Error app", "AppError", "aperr"),
        ("La scacchiera app non funziona", "Errore app", "AppErr", "aperr"),
    ),
    "appboard_switched_off": (
        ("Het app-bord is uit", "App uit", "App uit", "ap uit"),
        ("Le plateau app est désactivé", "App non", "App non", "ap non"),
        ("El tablero app está apagado", "App no", "App no", "ap no"),
        ("La scacchiera app è spenta", "App no", "App no", "ap no"),
    ),
    "appboard_your_move": (
        ("Jouw zet", "jouw zet", "jouw zet", "jij"),
        ("À toi de jouer", "a toi", "a toi", "a toi"),
        ("Te toca", "te toca", "te toca", "tu"),
        ("Tocca a te", "tocca a te", "tocca te", "tu"),
    ),
    "appboard_move_ok": (
        ("De zet staat op het bord", "zet ok", "zet ok", "ok"),
        ("Le coup est sur l'échiquier", "coup ok", "coup ok", "ok"),
        ("La jugada está en el tablero", "jugada ok", "jugad ok", "ok"),
        ("La mossa è sulla scacchiera", "mossa ok", "mossa ok", "ok"),
    ),
    "appboard_new_game": (
        ("Nieuwe partij", "nieuwe part", "nieuw", "nieuw"),
        ("Nouvelle partie", "nouv.partie", "nouvPart", "nouv"),
        ("Partida nueva", "nueva part.", "nuevPart", "nueva"),
        ("Nuova partita", "nuova part.", "nuovPart", "nuova"),
    ),
    "appboard_takeback": (
        ("Teruggenomen", "terug", "terug", "terug"),
        ("Coup repris", "repris", "repris", "repris"),
        ("Jugada retirada", "rectificado", "atras", "atras"),
        ("Mossa annullata", "annullata", "indietro", "indiet"),
    ),
    "appboard_squares": (
        ("De app laat {} oplichten", "{}", "{}", "{}"),
        ("L'appli allume {}", "{}", "{}", "{}"),
        ("La app ilumina {}", "{}", "{}", "{}"),
        ("L'app illumina {}", "{}", "{}", "{}"),
    ),
    "appboard_differs": (
        ("De app heeft een andere stelling", "stelling?", "stellin?", "stlg ?"),
        ("L'appli a une autre position", "position?", "positio?", "pos ?"),
        ("La app tiene otra posición", "posicion?", "posicio?", "pos ?"),
        ("L'app ha un'altra posizione", "posizione?", "posizio?", "pos ?"),
    ),
    "appboard_agreed": (
        ("Bord en app hebben dezelfde stelling", "stelling ok", "stellgok", "stl ok"),
        ("Plateau et appli sont d'accord", "position ok", "posit ok", "pos ok"),
        ("Tablero y app coinciden", "posicion ok", "posic ok", "pos ok"),
        ("Scacchiera e app coincidono", "posiz. ok", "posiz ok", "pos ok"),
    ),
    "appboard_refused": (
        ("Niet zolang een app het bord gebruikt", "App-bord", "AppBord", "appbrd"),
        ("Pas tant qu'une appli a le plateau", "Plateau app", "AppPlat", "appbrd"),
        ("No mientras una app usa el tablero", "Tablero app", "AppTabl", "apptab"),
        ("Non mentre un'app usa la scacchiera", "Scacch. app", "AppScac", "appsca"),
    ),
    "appboard_not_now": (
        ("Het app-bord kan nu niet aan", "nu niet", "nu niet", "nee"),
        ("Le plateau app ne peut pas s'activer", "pas dispo", "pas poss", "non"),
        ("Ahora no se puede activar", "ahora no", "ahora no", "no"),
        ("Ora non si può attivare", "ora no", "ora no", "no"),
    ),
    # the chess trainer
    "trainer_an": (
        ("Schaaktrainer", "Trainer", "Trainer", "train"),
        ("Entraîneur d'échecs", "Entraineur", "Entraine", "entr"),
        ("Entrenador de ajedrez", "Entrenador", "Entrena", "entren"),
        ("Allenatore di scacchi", "Allenatore", "Allena", "allena"),
    ),
    "trainer_aus": (
        ("Trainer uit", "Trainer uit", "Trn uit", "tr uit"),
        ("Entraîneur désactivé", "Entr. non", "Entr non", "en non"),
        ("Entrenador apagado", "Entren. no", "Entr no", "en no"),
        ("Allenatore spento", "Allen. no", "Alle no", "al no"),
    ),
    "trainer_gesperrt": (
        ("De trainer heeft het bord", "Trainer", "Trainer", "train"),
        ("L'entraîneur a le plateau", "Entraineur", "Entraine", "entr"),
        ("El entrenador usa el tablero", "Entrenador", "Entrena", "entren"),
        ("L'allenatore usa la scacchiera", "Allenatore", "Allena", "allena"),
    ),
    "trainer_aufbauen": (
        ("Zet de stukken op", "Opzetten", "Opzetten", "opzet"),
        ("Place les pièces", "Installer", "Placer", "placer"),
        ("Coloca las piezas", "Colocar", "Colocar", "coloca"),
        ("Disponi i pezzi", "Disponi", "Disponi", "dispon"),
    ),
    "trainer_steht": (
        ("Jij bent aan zet", "Jouw zet", "Jouw zet", "zet"),
        ("À toi de jouer", "A toi", "A toi", "a toi"),
        ("Te toca", "Te toca", "Te toca", "juega"),
        ("Tocca a te", "Tocca a te", "Tocca te", "muovi"),
    ),
    "trainer_weiter": (
        ("Goed, ga door", "Ga door", "Ga door", "verder"),
        ("Bien, continue", "Continue", "Continue", "suite"),
        ("Bien, sigue", "Sigue", "Sigue", "sigue"),
        ("Bene, continua", "Continua", "Continua", "avanti"),
    ),
    "trainer_richtig": (
        ("Goed", "Goed", "Goed", "goed"),
        ("Juste", "Juste", "Juste", "juste"),
        ("Correcto", "Correcto", "Correcto", "bien"),
        ("Giusto", "Giusto", "Giusto", "giusto"),
    ),
    "trainer_geloest": (
        ("Opgelost", "Opgelost", "Opgelost", "opgelo"),
        ("Résolu", "Resolu", "Resolu", "resolu"),
        ("Resuelto", "Resuelto", "Resuelto", "listo"),
        ("Risolto", "Risolto", "Risolto", "risolt"),
    ),
    "trainer_umweg": (
        ("Gelukt, maar het kan korter", "Omweg", "Omweg", "omweg"),
        ("Réussi, mais il y a plus court", "Detour", "Detour", "detour"),
        ("Hecho, pero hay un camino más corto", "Rodeo", "Rodeo", "rodeo"),
        ("Fatto, ma c'è una via più breve", "Giro lungo", "Giro", "giro"),
    ),
    "trainer_verboten": (
        ("Niet toegestaan", "Mag niet", "Mag niet", "nee"),
        ("Pas permis", "Interdit", "Interdit", "non"),
        ("No permitido", "Prohibido", "Prohibid", "no"),
        ("Non permesso", "Vietato", "Vietato", "no"),
    ),
    "trainer_nicht_gefragt": (
        ("Mag, maar was niet de vraag", "Andere zet", "Andere", "andere"),
        ("Permis, mais pas demandé", "Autre coup", "Autre", "autre"),
        ("Permitido, pero no era la pregunta", "Otra jugada", "Otra", "otra"),
        ("Permesso, ma non richiesto", "Altra mossa", "Altra", "altra"),
    ),
    "trainer_zurueck": (
        ("Zet de stukken terug", "Terugzetten", "Terug", "terug"),
        ("Remets les pièces", "Remettre", "Remettre", "remet"),
        ("Devuelve las piezas", "Devolver", "Devolver", "volver"),
        ("Rimetti i pezzi", "Rimetti", "Rimetti", "rimett"),
    ),
    "trainer_falsch": (
        ("Fout", "Fout", "Fout", "fout"),
        ("Faux", "Faux", "Faux", "faux"),
        ("Incorrecto", "Mal", "Mal", "mal"),
        ("Sbagliato", "Sbagliato", "Sbaglio", "errore"),
    ),
    "trainer_display": (
        ("Los het op het scherm op", "Op scherm", "Scherm", "scherm"),
        ("Résous-le à l'écran", "A l'ecran", "Ecran", "ecran"),
        ("Resuélvelo en la pantalla", "En pantalla", "Pantalla", "pantal"),
        ("Risolvilo sullo schermo", "Su schermo", "Schermo", "scherm"),
    ),
    "trainer_fertig": (
        ("Les geslaagd", "Geslaagd", "Klaar", "klaar"),
        ("Leçon réussie", "Reussi", "Fini", "fini"),
        ("Lección superada", "Superada", "Hecho", "hecho"),
        ("Lezione completata", "Completata", "Fatto", "fatto"),
    ),
    "trainer_partie": (
        ("Zet de partij op", "Partij", "Partij", "partij"),
        ("Place la partie", "Partie", "Partie", "partie"),
        ("Coloca la partida", "Partida", "Partida", "partid"),
        ("Disponi la partita", "Partita", "Partita", "partit"),
    ),
    # retro computers and the draw offer
    "missing_roms": (
        ("Geen ROM-bestanden voor deze computer", "geen ROMs", "geen ROM", "geenro"),
        ("Fichiers ROM manquants", "sans ROMs", "sans ROM", "noroms"),
        ("Faltan las ROM de este ordenador", "faltan ROMs", "sin ROMs", "sinrom"),
        ("Mancano le ROM di questo computer", "senza ROMs", "no ROMs", "noroms"),
    ),
    "not_here": (
        ("Niet op dit apparaat", "niet hier", "nt hier", "nthier"),
        ("Pas sur cet appareil", "pas ici", "pas ici", "pasici"),
        ("No en este aparato", "aqui no", "aqui no", "aquino"),
        ("Non su questo dispositivo", "qui no", "qui no", "qui no"),
    ),
    "update_in_game": (
        ("Beëindig eerst de partij", "in partij", "partij", "partij"),
        ("Terminez d'abord la partie", "en partie", "partie", "partie"),
        ("Termina antes la partida", "en partida", "partida", "partid"),
        ("Finisci prima la partita", "in partita", "partita", "partit"),
    ),
    "update_error": (
        ("Update niet mogelijk", "fout", "fout", "fout"),
        ("Mise à jour impossible", "erreur", "erreur", "erreur"),
        ("No se puede actualizar", "error", "error", "error"),
        ("Aggiornamento non possibile", "errore", "errore", "errore"),
    ),
    "draw_refused": (
        ("Remise geweigerd", "geen remise", "geenRem.", "geenre"),
        ("Nulle refusée", "pas nulle", "pasNulle", "refus"),
        ("Tablas rechazadas", "sin tablas", "noTablas", "no tab"),
        ("Patta rifiutata", "niente pat.", "no patta", "nopatt"),
    ),
    # somebody else asks for the board, see gamecontrol.py
    "control_ask": (
        ("Iemand wil spelen", "aanvraag", "aanvraag", "vraag?"),
        ("Quelqu'un voudrait jouer", "demande", "demande", "demand"),
        ("Alguien quiere jugar", "peticion", "peticion", "pide"),
        ("Qualcuno vorrebbe giocare", "richiesta", "richiest", "chiede"),
    ),
    # where the own king resigns
    "resign_square": (
        ("Opgeven: koning op {}", "opgeven K{}", "opgeef{}", "opg {}"),
        ("Abandonner : roi en {}", "abandon R{}", "aband.{}", "ab. {}"),
        ("Abandonar: rey a {}", "abandono {}", "aband.{}", "ab. {}"),
        ("Abbandono: re in {}", "abbandon {}", "abban.{}", "ab. {}"),
    ),
}


def forms(text_id: str, language: str, argument: str = "") -> Optional[Forms]:
    """Return the forms of a clock text in ``language``, or None if this module has none."""
    texts = TEXTS.get(text_id)
    if texts is None or language not in LANGUAGES:
        return None
    return tuple(form.format(argument) for form in texts[LANGUAGES.index(language)])  # type: ignore[return-value]
