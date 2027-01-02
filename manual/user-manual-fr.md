# Manuel d’utilisation du client Web de PicoChess

Première version, français

Traduit avec Claude (IA d'Anthropic), GPL-3.0-or-later ; pas encore relu par une personne de langue maternelle.

Ce manuel décrit le client Web moderne de PicoChess et les éléments de ses
menus. Il s’agit de la traduction du manuel anglais.

## 1. Ce que fait PicoChess

PicoChess te permet de jouer aux échecs contre un moteur d’échecs, d’analyser
des positions, de revoir des parties, d’utiliser un échiquier électronique
physique et de commander la partie depuis un navigateur Web.

L’une des caractéristiques essentielles de PicoChess est son large choix de
moteurs. Le menu Moderne contient des moteurs actuels, tandis que le menu Rétro
comprend des moteurs d’ordinateurs d’échecs classiques, dont des émulations
basées sur MAME. Tu peux ainsi jouer et analyser avec de nombreuses
personnalités de moteur et des styles de jeu historiques différents.

Tu peux aussi compléter la liste des moteurs avec tes propres moteurs modernes
ou rétro, en ajoutant l’exécutable d’un moteur et sa configuration. Consulte la
section **How to add more engines?** du README pour les détails d’installation.

Le client Web est pratique sur un écran tactile de Raspberry Pi, une tablette,
un téléphone ou un ordinateur du même réseau. Certaines fonctions sont surtout
destinées aux échiquiers électroniques physiques, et d’autres surtout à une
utilisation uniquement sur le Web. Les descriptions des menus ci-dessous
signalent ces différences lorsqu’elles comptent.

## 2. Les principales parties du client Web

### Échiquier

L’échiquier affiche la position actuelle de la partie. En mode uniquement Web,
tu peux déplacer les pièces sur l’échiquier Web. Lorsqu’un échiquier
électronique physique est connecté, c’est normalement de lui que viennent les
coups réels, et l’échiquier Web reproduit la partie.

### Zone de la pendule

La zone de la pendule affiche le temps, les messages du moteur, les messages
d’analyse et de courts messages d’état. Pendant une partie, elle affiche
normalement le temps restant des deux joueurs. Dans certains modes d’analyse,
elle peut afficher à la place le meilleur coup, le score ou la profondeur du
moteur.

### Commandes rapides

Les commandes rapides près de la pendule donnent un accès direct à des actions
courantes comme la pause ou la reprise, le conseil, l’évaluation et le
changement de camp. La commande pause/lecture dépend du contexte :

- pendant ton temps de réflexion, elle met la pendule en pause ;
- en pause, elle reprend la partie ;
- pendant que le moteur réfléchit, elle lui demande de jouer maintenant ;
- quand un coup du moteur attend d’être joué sur l’échiquier, elle peut
  demander un autre coup ;
- pendant la relecture PGN, elle met la relecture en pause ou la reprend.

### Liste des coups PGN

La liste des coups PGN affiche l’historique des coups. Un clic sur un coup de la
liste sélectionne cette position sur l’échiquier Web. C’est utile pour revoir
une partie, pour l’analyser et pour la fonction Position > Définir position.

### Zone d’analyse

La zone d’analyse peut afficher l’analyse du backend PicoChess et, si elle est
activée, l’analyse Stockfish du navigateur. L’analyse du backend vient de
PicoChess ou de PicoTutor. L’analyse du navigateur s’exécute dans le navigateur
Web et peut solliciter davantage le processeur de l’appareil qui affiche la
page.

### Onglets Livre d’ouvertures et Parties

L’ancienne zone à onglets contient toujours des informations utiles, comme les
coups du livre d’ouvertures, les lignes d’analyse, les informations de
l’observateur et les outils de recherche de parties ou de PGN.

### Menu principal

Ouvre le menu principal avec le bouton de menu du client Web. Le menu moderne
est organisé en tuiles :

- Mode
- Moteur
- Temps
- Livre moteur
- Tuteur
- Position
- Partie
- Système
- Affichage

Chaque tuile ouvre un groupe de réglages ou d’actions liés.

## 3. Commencer une partie normale

### Avec un échiquier électronique physique

1. Connecte l’échiquier électronique et mets-le sous tension.
2. Place les pièces dans la position de départ normale.
3. Choisis le moteur, la cadence et le mode de jeu si tu veux les changer.
4. Commence en jouant un coup sur l’échiquier physique, ou utilise les commandes
   de la pendule ou du Web pour laisser PicoChess jouer en premier.

Si l’échiquier est physiquement remis dans la position de départ normale,
PicoChess considère qu’il s’agit d’une nouvelle partie.

### Sans échiquier électronique physique

1. Règle le type d’échiquier électronique sur Aucun si nécessaire.
2. Utilise l’échiquier Web pour jouer les coups.
3. Choisis le mode, le moteur et les réglages de temps dans le menu Web.

### Choisir qui joue en premier

En mode Jouer, si c’est à toi de jouer, joue un coup. Si tu veux que le moteur
joue en premier, utilise Inverser les côtés ou la commande pause/lecture, selon
l’état actuel de la partie.

## 4. Conseils de base pour jouer

- Attends que PicoChess ait fini d’afficher ses messages avant de jouer le coup
  physique suivant.
- Si un coup du moteur est affiché, joue ce coup sur l’échiquier électronique,
  sauf si tu demandes un autre coup.
- Si l’échiquier Web et l’échiquier physique ne sont plus synchronisés, utilise
  le menu Position pour les resynchroniser.
- Avec un échiquier électronique physique, c’est le placement réel des pièces
  qui compte. L’échiquier Web sert à afficher et à commander, il ne fait pas foi
  sur la position physique.

## 5. Menu Mode

Le menu Mode détermine ce que PicoChess fait avec la position actuelle.

### Choisir un mode sur un échiquier électronique physique

Sur un échiquier électronique physique, tu peux choisir ces modes à partir de la
position de départ normale en plaçant une dame blanche supplémentaire sur la
cinquième rangée. PicoChess confirme le mode choisi ; remets ensuite
l’échiquier dans la position de départ normale.

Place la dame blanche supplémentaire sur :

- **a5** pour Jouer
- **b5** pour Relecture PGN
- **c5** pour Saisir les coups · Conseils
- **d5** pour Saisir les coups · Score
- **e5** pour Partie à deux
- **f5** pour Analyse
- **g5** pour Entraînement
- **h5** pour Deux joueurs à distance

Main & Cerveau se choisit dans le menu Mode du Web et n’a pas de raccourci par
dame supplémentaire.

### Jouer

Jouer est le mode habituel de jeu contre le moteur. Tu joues un camp et le
moteur joue l’autre. La pendule et le déroulement des coups se comportent comme
dans une partie normale.

Utilise-le quand tu veux une partie standard contre le moteur choisi.

### Entraînement

Entraînement est un mode de jeu prévu pour s’exercer de manière guidée. C’est
toujours un mode où tu affrontes le moteur, mais PicoChess peut adopter un
comportement pédagogique selon le moteur choisi et les réglages du tuteur.

Utilise-le quand tu veux t’entraîner plutôt que simplement jouer une partie dans
les conditions d’une partie classée.

### Saisir les coups · Conseils

Saisir les coups · Conseils te permet de saisir les coups des deux camps pendant
que PicoChess affiche des coups suggérés. Le moteur ne joue pas automatiquement
contre toi, et les coups sont enregistrés dans la notation de la partie.

Utilise-le quand tu veux de l’aide pour trouver des coups tout en gardant la
main sur les deux camps.

### Saisir les coups · Score

Saisir les coups · Score te permet de saisir les coups des deux camps pendant
que PicoChess affiche l’évaluation du moteur et la profondeur de recherche. Le
score est normalement donné du point de vue des blancs : un score positif
favorise les blancs et un score négatif favorise les noirs. Les coups sont
enregistrés dans la notation de la partie.

Utilise-le quand tu veux surtout savoir qui est mieux et de combien.

### Analyse

Analyse est le mode d’analyse libre avec le moteur principal choisi. PicoChess
analyse la position actuelle sans jouer de coups pour aucun des deux camps.

Utilise-le pour étudier une position, vérifier une position PGN ou analyser les
deux camps sans commencer une partie normale.

#### Exploration temporaire pendant une partie

Il y a deux façons d’examiner une position sans intégrer les coups d’essai à la
partie en cours.

**Explorer** est l’option réservée au client Web. Dans la zone d’analyse, mets
**Explorer** sur **Activé**, puis joue des coups d’essai légaux sur
l’échiquier Web. L’état de l’échiquier commence par `Explore:` tant que cette
variante temporaire est active. L’échiquier physique, la partie du backend et le
PGN enregistré ne changent pas. Remets **Explorer** sur **Désactivé** pour que
l’échiquier Web revienne à la position de la partie en cours.

Utilise **Mode > Analyse** quand tu veux que PicoChess lui-même analyse une
position temporaire, en particulier avec un échiquier électronique physique.
L’entrée dans Analyse enregistre un point de sauvegarde de la partie en cours.
Tu peux déplacer des pièces, saisir des coups, changer le trait ou mettre en
place une position à analyser sans remplacer cette partie sauvegardée.

Pour revenir, ouvre le menu Mode et utilise sa commande contextuelle
**Revenir à**. PicoChess restaure d’abord la partie sauvegardée. Avec un
échiquier électronique physique, replace les pièces dans la position restaurée
et attends la confirmation de la position avant que la partie reprenne dans le
mode précédent. Sans échiquier électronique physique, le retour est immédiat.

Si tu choisis un autre mode au lieu de la commande de retour, la position
actuelle d’Analyse est acceptée comme nouvelle position de la partie.

### Relecture PGN

Relecture PGN sert à parcourir pas à pas ou à rejouer une partie PGN chargée.
C’est distinct d’une nouvelle partie contre un moteur.

Utilise-le quand tu veux revoir une partie existante coup par coup.

### Main & Cerveau

Main & Cerveau propose de choisir entre les modes d’entraîneur Cerveau et Main.

- Cerveau : PicoChess t’aide automatiquement sur le type de coup ou d’idée à
  rechercher.
- Main : PicoChess te permet de soulever une pièce pour demander si cette pièce
  fait partie d’un bon coup.

Ces modes sont liés au comportement d’entraîneur de PicoTutor et servent surtout
à l’entraînement.

### Partie à deux

Partie à deux permet à deux personnes de jouer sur l’échiquier physique pendant
que PicoChess observe sans jouer aucun des deux camps. La pendule reste
utilisable et le moteur peut réfléchir en silence en arrière-plan.

Utilise-le pour des parties entre humains que PicoChess doit observer.

### Deux joueurs à distance

Deux joueurs à distance est destiné à une partie où un joueur utilise le client
Web et l’autre l’échiquier physique.

Utilise-le uniquement si tu comptes jouer avec un joueur distant sur le Web.

## 6. Menu Moteur

Le menu Moteur permet de choisir le moteur d’échecs et, s’il y en a, son niveau.

### Moderne

Les moteurs modernes sont des moteurs actuels destinés au jeu normal et à
l’analyse.

### Rétro

Les moteurs rétro émulent d’anciens ordinateurs d’échecs ou d’anciens styles de
jeu. Certains moteurs rétro ont des réglages particuliers de vitesse, de son,
d’affichage et d’illustrations dans le menu Système.

### Spécial

Spécial contient les moteurs marqués comme favoris dans la configuration des
moteurs de PicoChess.

### Niveaux du moteur

Après le choix d’un moteur, PicoChess peut afficher une liste de niveaux. Il
peut s’agir de niveaux Elo, de niveaux de force, de personnalités ou d’autres
options propres au moteur.

Changer de moteur ou de niveau agit sur les prochains coups et analyses du
moteur. Les coups déjà joués ne changent pas.

## 7. Menu Temps

Le menu Temps règle le temps utilisé par le moteur et les joueurs.

### Blitz : minutes par partie

Chaque camp reçoit un nombre fixe de minutes pour toute la partie.

Utilise-le pour des parties normales à la pendule, par exemple de 5 ou
15 minutes.

### Fischer : temps de partie plus incrément

Chaque camp reçoit un temps initial, plus un incrément ajouté après chaque coup.

Par exemple, 5+3 signifie 5 minutes pour la partie et 3 secondes ajoutées après
chaque coup.

### Tournoi

Les cadences de tournoi suivent un format plus structuré, avec un nombre de
coups, un temps principal et des incréments ou des périodes supplémentaires.

Utilise-les pour des parties plus longues qui doivent ressembler aux cadences de
tournoi.

### Temps fixe : secondes par coup

Le moteur reçoit un nombre fixe de secondes pour chaque coup.

Utilise-le quand tu veux des temps de réponse prévisibles du moteur plutôt
qu’une pendule pour toute la partie.

### Profondeur

Le moteur cherche jusqu’à une profondeur fixe en demi-coups.

Utilise-le pour des tests ou des analyses où tu veux que le moteur s’arrête à
une profondeur de recherche connue.

### Nœuds

Le moteur examine un nombre fixe de nœuds. Un nœud est une position examinée
dans l’arbre de recherche du moteur.

Utilise-le surtout pour des tests, des comparaisons ou des configurations
particulières du moteur.

## 8. Menu Livre moteur

Le menu Livre moteur permet de choisir le livre d’ouvertures utilisé par le
moteur qui joue.

Un livre d’ouvertures permet au moteur de jouer instantanément des coups
d’ouverture connus au lieu de calculer dès le premier coup. Si tu choisis
Désactivé ou Aucun livre, le moteur calcule dès le début.

Ce réglage concerne le livre du moteur qui joue. Il est indépendant des onglets
Web qui ne font qu’afficher des informations sur les ouvertures.

L’onglet **Livres** modifie uniquement les coups du livre d’ouvertures et les
statistiques affichés dans le client Web. Choisir un livre à cet endroit ne
change **pas** le livre d’ouvertures utilisé par le moteur. Pour changer le
livre du moteur, utilise **Menu > Livre moteur**.

## 9. Menu Tuteur

Le menu Tuteur commande les fonctions de PicoTutor. PicoTutor peut observer les
parties, évaluer les coups, donner des conseils et produire des commentaires.

### Observateur

Observateur active ou désactive l’observation par PicoTutor. Quand elle est
activée, PicoTutor suit la partie et peut signaler des erreurs ou des
informations utiles.

Utilise-le si tu veux des retours pendant que tu joues ou que tu revois une
partie.

### Entraîneur

Entraîneur règle le degré d’intervention de PicoTutor.

- Désactivé : aucune aide de l’entraîneur.
- Activé : retours normaux de l’entraîneur.
- Soulever : demander de l’aide en soulevant une pièce.
- Cerveau : conseils automatiques de type « cerveau ».
- Main : demander si une pièce soulevée est une bonne candidate.

Les réglages de l’entraîneur peuvent influencer le déroulement du jeu, car ils
changent le moment et la manière dont les conseils ou les retours
d’entraînement apparaissent.

### Explorateur

Explorateur active les informations d’exploration des ouvertures ou des
positions, lorsqu’elles sont disponibles.

Utilise-le pour obtenir des indications supplémentaires sur des positions
connues ou des choix d’ouverture.

### Commentaire

Commentaire détermine si PicoTutor enregistre des commentaires pour le PGN.

- Désactivé : aucun commentaire du tuteur.
- Moteur : commenter les évaluations importantes pour le moteur.
- Tous : inclure des commentaires plus larges du tuteur.

Ces commentaires peuvent ensuite apparaître dans les fichiers PGN enregistrés.

### Probabilité

Probabilité règle la fréquence de certains commentaires ou retours du tuteur.
Plus la valeur est élevée, plus PicoTutor est susceptible de commenter.

### Conseil

Conseil demande à PicoChess un conseil dans la position actuelle.

## 10. Menu Position

Le menu Position sert à garder PicoChess, l’échiquier Web et un échiquier
électronique physique synchronisés.

### Trait

Définit si le trait est aux blancs ou aux noirs lorsqu’on scanne une position
physique.

C’est important, car un même placement des pièces peut correspondre à des
positions légales différentes selon le camp qui a le trait.

### Côté de l’échiquier

Définit si l’échiquier physique est utilisé avec les blancs en bas, comme
d’habitude, ou avec les noirs en bas.

Utilise-le si tu as retourné l’échiquier physique.

### Chess960

Active l’interprétation du roque Chess960 pour la mise en place d’une position.

Utilise-le uniquement pour des positions Chess960/Fischer Random et vérifie que
le moteur choisi prend en charge le Chess960.

### Roque

Définit les droits de roque de la position scannée :

- Blancs O-O
- Blancs O-O-O
- Noirs O-O
- Noirs O-O-O

Les droits de roque ne se voient pas au seul placement des pièces ; PicoChess a
donc besoin de cette information pour mettre en place une position
personnalisée.

### Scanner : Lire l’échiquier

Scanner lit la position actuelle de l’échiquier électronique physique et la fait
utiliser par PicoChess. C’est utile quand les pièces sur l’échiquier
électronique forment la position d’où tu veux partir.

Utilisation habituelle :

1. Place les pièces sur l’échiquier électronique.
2. Règle le trait, le côté de l’échiquier, Chess960 et les droits de roque.
3. Choisis Scanner.
4. PicoChess part de la position scannée sur l’échiquier électronique.

### Définir position : Définir sur l’échiquier

Définir position envoie à PicoChess la position Web/PGN actuellement
sélectionnée. Si un échiquier électronique physique est connecté, tu places
ensuite les pièces sur celui-ci pour reproduire cette position.

Utilisation habituelle :

1. Clique sur un coup dans la liste des coups PGN pour sélectionner la position
   après ce coup.
2. Ouvre Position.
3. Choisis Définir position.
4. PicoChess oublie les coups PGN suivants et conserve l’historique de la partie
   jusqu’au point sélectionné.
5. Dispose les pièces de l’échiquier électronique selon la position
   sélectionnée.
6. Continue à jouer ou choisis un mode d’analyse.

Le résultat attendu est que le client Web, l’état de la partie dans le backend
et l’échiquier électronique physique concordent sur la même position et le même
historique des coups.

## 11. Menu Partie

Le menu Partie contient les actions directes sur la partie.

### Nouvelle partie

Commence une nouvelle partie. L’état de la partie en cours est effacé et tu
repars d’une partie vierge.

### Conseil

Demande à PicoChess un conseil dans la position actuelle.

### Reprendre le coup

Reprend le coup précédent. En répétant cette action, tu peux remonter la partie
pas à pas.

Sur un échiquier électronique physique, garde les pièces synchronisées avec la
position après la reprise.

### Enregistrer

Enregistre la partie en cours dans un emplacement.

### Charger

Charge une partie enregistrée depuis un emplacement, ou charge la dernière
partie.

### Terminer la partie

Définit manuellement le résultat de la partie :

- Les blancs gagnent
- Les noirs gagnent
- Nulle

Utilise-le quand le résultat est connu mais n’a pas été détecté
automatiquement.

### Autre coup

Demande un autre coup au moteur quand un coup du moteur est disponible ou en
attente.

Utilise-le si tu ne veux pas jouer la première proposition du moteur.

### Continuer la dernière

Reprend à partir de la dernière partie ou de la dernière position mémorisée,
lorsque c’est pris en charge.

### Inverser les côtés

Change le camp que tu joues. L’orientation de l’échiquier dans le client Web
peut aussi s’inverser.

### Abandonner

Abandonne la partie en cours. Disponible uniquement quand une partie est active.

### Jouer maintenant

Arrête la recherche du moteur et lui demande de jouer immédiatement. Disponible
uniquement quand le moteur réfléchit.

### Joueur

Définit le nom et l’Elo du joueur. Ces informations peuvent être utilisées dans
les en-têtes PGN.

### Télécharger le PGN

Télécharge la partie en cours sous forme de fichier PGN depuis le navigateur.

### Importer un PGN

Ouvre la page d’importation PGN pour charger un PGN dans PicoChess.

## 12. Menu Système

Le menu Système contient les réglages d’appareil, de son, de langue, de voix, de
rétro et de maintenance.

### Alimentation

Contient les actions système :

- Éteindre
- Redémarrer
- Quitter PicoChess
- Mettre PicoChess à jour

Utilise-les avec prudence. L’extinction et le redémarrage concernent le
Raspberry Pi ou le système hôte.

### Infos

Affiche des informations sur le système, comme la version de PicoChess, l’état
git, les adresses IP, l’emplacement et les informations sur la batterie,
lorsqu’elles sont disponibles.

### Picochess.ini

Ouvre la page des réglages pour modifier la configuration de PicoChess.

### Son sur cet appareil

Seuls les téléphones et les ordinateurs du réseau ont cette touche. Elle a le
même effet que la touche « Son » de la page de partie : quand elle est activée,
cet appareil parle avec la voix choisie sous Voix ordinateur et Voix joueur. Si
aucune n’y est choisie, le navigateur parle avec sa propre voix dans la langue
réglée. Le navigateur retient ce réglage ; après une nouvelle ouverture de la
page, il ne parle souvent qu’après le premier appui. Tant que tu n’as pas
utilisé la touche, le son s’active de lui-même quand tu joues contre le moteur
sur l’écran de cet appareil.

### Voix sur téléphone/PC seulement

Désactivé : l’ordinateur d’échecs parle lui-même, et les appareils dont
le son est activé parlent aussi. Il ne se tait que tant que le son de l’appareil
sur lequel tu joues s’est activé de lui-même et que la page y est visible. Activé : tant qu’au moins un appareil dont le
son est activé est connecté, le haut-parleur de l’ordinateur d’échecs se tait.

### Moteur audio

Choisit le moteur audio local :

- Native : prévu pour les systèmes Wayland/PipeWire.
- SoX : ancienne méthode de lecture pour X11 ou les systèmes hérités.

C’est un réglage technique qui peut nécessiter un redémarrage de PicoChess.

### Signaux sonores

PicoChess peut émettre des bips ou des sons pour les coups, les confirmations et une position erronée. Désactivé,
Quelques bips et Tous les bips concernent la pendule DGT. Les quatre sonorités sortent du haut-parleur, remplacent les
bips et s'appliquent aussitôt :

- Désactivé
- Quelques bips
- Tous les bips
- Bois
- Marimba
- Cloches
- Sons simples

### Langue

Définit la langue de PicoChess. Les choix actuels du menu comprennent l’anglais,
l’allemand, le néerlandais, le français, l’espagnol et l’italien.

### Voix ordinateur

Choisit la voix de l’ordinateur ou du moteur pour les annonces vocales des coups
et la sortie de PicoTalker. Muet désactive cette voix.
Les voix `clara` et `kristin` (anglais) et `thorsten` (allemand) font partie de PicoChess et
ont toutes les annonces. Si la voix choisie n’existe plus, l’une d’elles ou
une autre voix de la langue la remplace. Une étoile signale les voix que vous
avez ajoutées vous-même ; il vous revient de vérifier que vous avez le droit
de les utiliser. Voir `docs/voices.md`.

### Voix joueur

Choisit la voix du joueur. Muet désactive cette voix.

### Annonces

Les préférences pour les coups annoncés. Chaque choix prend effet aussitôt et
reste enregistré.

- **Coups annoncés** : aucun coup, seulement ceux de l'adversaire (d'origine) ou
  les deux camps. L'échec, le mat, le pat, la nulle et son offre, la fin de la
  partie, le temps écoulé et les coups illégaux sont toujours annoncés. Avec
  « aucun coup », PicoChess ne fait pas non plus de remarques. Les indications ne
  sont pas concernées. Quand les deux camps jouent sur un seul échiquier, aucun
  coup n'est celui d'un adversaire : ils ne sont tous annoncés qu'avec « les deux
  camps ». Quand une partie est rejouée, chaque coup est annoncé, sauf avec
  « aucun coup ». Deux joueurs à la pendule de l'écran ne sont pas dérangés.
- **Dire « pion »** : d'origine « pion, E quatre », sinon seulement « E quatre
  ».
- **Annoncer les prises** : en entier (« dame prend la tour en F trois ») ou en
  bref (« dame prend tour, F trois »). Si deux pions peuvent prendre, la colonne
  est dite aussi.
- **Dire la case de départ** : désactivé d'origine. Activé, chaque annonce nomme
  la case d'où vient la pièce (« cavalier de G un en F trois »). Si deux pièces
  du même type peuvent aller sur une case, elle est toujours dite.
- **Nom des roques** : petit et grand, ou court et long. La voix allemande dit «
  kurz » et « lang », ou « klein » et « groß ».
- **Prononciation du roque** : la façon de dire le mot allemand.

Les cinq dernières tuiles n'apparaissent que si la voix choisie possède les
enregistrements : toutes avec « thorsten » (allemand), toutes sauf la dernière avec
« clara » et « kristin » (anglais). Après un appui,
vous entendez un exemple. Si aucune voix n'est choisie et que le navigateur
parle, toutes apparaissent sauf la dernière.

Si la voix du joueur est muette, rien n'est dit après vos propres coups. Quand
personne ne dit une annonce nécessaire, par exemple parce que la voix est muette ou
le volume à zéro, elle apparaît un instant en grandes lettres sur la page. Un
téléphone ou un PC l'affiche quand son propre son est coupé.

### Vitesse de la voix

Modifie la vitesse de lecture de la voix. Les valeurs basses sont plus lentes et
les valeurs élevées plus rapides.

### Volume

Modifie le volume de la voix.

### Vitesse rétro

Règle la vitesse de lecture des moteurs rétro. Ce réglage concerne les moteurs
rétro de type MAME et peut aller de pourcentages lents à la vitesse maximale.

### Son rétro

Active ou désactive le son des moteurs rétro, lorsque c’est pris en charge.

### Affichage rétro

Active ou désactive la prise en charge de l’affichage ou des illustrations des
moteurs rétro, lorsque c’est possible.

### Fenêtre rétro

Détermine si les illustrations rétro démarrent en mode fenêtré ou en plein
écran, lorsque c’est pris en charge.

### Vue rétro

Affiche la vue suivante de l’illustration du moteur rétro. Touche encore une fois pour la
suivante. Sur un échiquier électronique, soulève les deux rois et repose-les pour obtenir le
même effet. La vue est conservée pour le prochain démarrage de ce moteur.

### Infos rétro

Affiche les indicateurs de fonctionnalités du moteur rétro actuel.

### Préférences

Contient les préférences d’affichage et de notation :

- Côté de l’horloge : choisir d’afficher la pendule à gauche ou à droite.
- Notation : choisir la notation courte ou longue des coups.
- Confirmer : activer ou désactiver les messages de confirmation.
- Majuscules : afficher le texte de la pendule en majuscules ou en casse
  normale.
- Nom du moteur : afficher ou masquer le nom du moteur.

### Échiquier électronique

Choisit le type d’échiquier physique :

- DGT
- Certabo
- ChessLink
- ChessNut
- iChessOne
- Aucun

Choisis Aucun pour une utilisation uniquement sur le Web.

### WiFi/BT

Contient des actions d’aide pour le réseau et le Bluetooth :

- Basculer le point d’accès
- Basculer Bluetooth
- Réparer Bluetooth

Utilise-les pour configurer ou réparer la connexion.

## 13. Menu Affichage

Le menu Affichage modifie l’apparence du client Web.

### Échiquier

Choisit la couleur ou le thème de l’échiquier. Par exemple : Bleu, Vert, Métal,
Bois naturel, Journal, Doux et Bois.

### Pièces

Choisit le jeu de pièces : Cburnett, Chessnut, Fantasy ou Merida (par défaut).

### Thème

Choisit le thème de l’interface Web :

- Sombre
- Clair
- Selon l’heure
- Auto

### Pendule à aiguilles

Avec l’apparence « Ivoire et noir », les pendules de la page de la partie
peuvent avoir des aiguilles et un drapeau, avec de petits chiffres en dessous
ou sans. Il faut un temps fixe pour toute la partie, par exemple 15 minutes ;
avec toute autre cadence, les chiffres restent. À 6 heures, le temps est
écoulé : le drapeau tombe, l’anneau devient rouge et un gong retentit sur
l’ordinateur d’échecs. « Sons de la pendule à aiguilles » permet de choisir le gong, le tic-tac, les
deux ou aucun.

### Écran allumé pendant la partie

Seulement sur les téléphones et ordinateurs du réseau. Tant qu'une partie est en
cours et que cette page est visible, l'écran ne s'éteint pas et aucun
économiseur ne se lance. Cela prend fin après une heure sans coup ni toucher. Le
navigateur retient le choix pour cet appareil. Dans Safari et sur iPhone ou iPad,
c'est impossible sans HTTPS ; la tuile l'indique alors.

## 14. Procédures courantes

### Continuer à partir d’une position PGN sur un échiquier électronique physique

1. Charge ou joue une partie pour que la liste des coups PGN soit visible.
2. Clique sur le coup PGN qui mène à la position voulue.
3. Ouvre Position > Définir position.
4. Place les pièces physiques selon la position sélectionnée.
5. Attends que PicoChess confirme la position.
6. Choisis Jouer, Analyse ou un autre mode.

### Partir d’une position déjà sur l’échiquier électronique

1. Mets la position en place sur l’échiquier physique.
2. Ouvre Position.
3. Règle le trait, le côté de l’échiquier, Chess960 et les droits de roque.
4. Choisis Scanner.
5. Continue à jouer ou à analyser à partir de la position scannée.

### Analyser une partie terminée

1. Ouvre ou termine une partie.
2. Clique sur les coups de la liste PGN pour examiner les positions.
3. Choisis Mode > Analyse pour que le moteur analyse à partir de la position
   sélectionnée.
4. Utilise la zone d’analyse et la liste PGN pour parcourir la partie.

### Enregistrer ou exporter une partie

1. Utilise Partie > Enregistrer pour enregistrer dans un emplacement de
   PicoChess.
2. Utilise Partie > Télécharger le PGN pour télécharger le PGN avec le
   navigateur.
3. Utilise d’abord Partie > Terminer la partie si tu dois définir le résultat
   manuellement.

## 15. Dépannage

### L’échiquier Web et l’échiquier physique ne concordent pas

Utilise Position > Scanner si l’échiquier physique est correct.

Utilise Position > Définir position si la position Web/PGN est correcte et que
tu veux mettre l’échiquier physique en conformité avec elle.

### Le moteur ne joue pas

Vérifie que tu es dans un mode de jeu comme Jouer ou Entraînement. Dans les
modes Analyse, Saisir les coups · Conseils, Saisir les coups · Score, Partie à
deux et Relecture PGN, le moteur peut analyser ou observer sans jouer contre
toi.

### La liste des coups PGN semble incorrecte

Ne joue un coup qu’une fois que PicoChess a synchronisé la position. Si tu
utilises Définir position, attends la confirmation de la mise en place de la
position avant de continuer.

### Il n’y a pas de son

Vérifie Système > Volume, Voix ordinateur, Voix joueur, Son sur cet appareil et Moteur audio. Si tu utilises l’audio Native sous Wayland/PipeWire,
le système peut avoir besoin de la prise en charge ALSA de PipeWire et d’un
redémarrage de PicoChess.

### Un téléphone distant semble jouer le son sur le Raspberry Pi

Si le téléphone est connecté au Raspberry Pi par Bluetooth, le son du téléphone
peut être renvoyé vers les haut-parleurs du Pi. Déconnecte l’audio Bluetooth
avant de tester le son Web à distance.

## 16. Glossaire

### Backend

Le programme PicoChess qui s’exécute sur le Raspberry Pi ou l’ordinateur hôte.

### Échiquier électronique

Un échiquier électronique tel que DGT, Certabo, ChessLink, ChessNut ou
iChessOne.

### Moteur

Le programme d’échecs qui calcule les coups ou les analyses.

### FEN

Une description textuelle d’une position d’échecs, comprenant les pièces, le
trait, les droits de roque, la case de prise en passant et les compteurs de
coups.

### PGN

Un format texte pour enregistrer une partie d’échecs et la liste de ses coups.

### Demi-coup

La moitié d’un coup. Le coup des blancs est un demi-coup ; la réponse des noirs
en est un autre.

### PicoTutor

Le composant tuteur de PicoChess, qui peut observer, entraîner, évaluer et
commenter les parties.
