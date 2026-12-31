# Guide rapide de PicoChess

Écrit pour cette version de PicoChess par Andreas Rieger et Claude (IA d'Anthropic), 2026. Licence : CC BY-SA 4.0.

La plupart des réglages se font avec les seules pièces : place la position de départ et pose une **deuxième dame** sur l'une des cases ci-dessous, puis retire-la. La page web et le menu de la pendule permettent la même chose.

## Nouvelle partie

Remets toutes les pièces à leur place de départ, choisis tes réglages et joue ton coup. Pour jouer les noirs, appuie sur le levier de la pendule avant le premier coup, ou choisis la couleur avec Nouvelle partie sur la page web.

## Force de jeu (dame noire)

a5 est le niveau le plus facile, h5 le plus fort. Les moteurs n'ont pas tous des niveaux ; certains ont des valeurs Elo ou des personnalités.

## Moteur (dame noire)

a6 à h6 choisissent l'un des huit premiers moteurs de ta liste.

## Bibliothèque d'ouvertures (dame noire)

a3 à h3 choisissent les livres 1 à 8 de ta liste, a4 à h4 les livres 9 à 16.

## Cadence (dame blanche)

- **Temps fixe par coup, a6 à h6** : a6 = 1 s, b6 = 3 s, c6 = 5 s, d6 = 10 s, e6 = 15 s, f6 = 30 s, g6 = 60 s, h6 = 90 s
- **Temps pour toute la partie, a4 à h4** : a4 = 1 min, b4 = 3 min, c4 = 5 min, d4 = 10 min, e4 = 15 min, f4 = 30 min, g4 = 60 min, h4 = 90 min
- **Fischer : temps de la partie plus incrément en secondes, a3 à h3** : a3 = 1 min + 1 s, b3 = 3 min + 2 s, c3 = 5 min + 3 s, d3 = 10 min + 5 s, e3 = 15 min + 10 s, f3 = 30 min + 15 s, g3 = 60 min + 20 s, h3 = 90 min + 30 s

## Mode (dame blanche)

- a5 **Normal** : tu joues contre l'ordinateur (mode habituel)
- b5 **PGN Replay** : rejoue une partie enregistrée
- c5 **Move hint** : propose des coups pendant que tu joues les deux camps
- d5 **Evaluer** : montre l'évaluation de la position
- e5 **Observer** : regarde et montre le temps restant
- f5 **Analyser** : analyse la position, avec coups et évaluation
- g5 **Training** : jouer avec des conseils et des commentaires
- h5 **Remote** : jouer contre quelqu'un par le réseau

## Abandon ou nulle (rois au centre)

Les autres pièces peuvent rester ; libère seulement les deux cases d'arrivée. S'il y a d'autres pièces sur les rangées 4 et 5, laisse les rois un instant et les autres pièces comme dans la partie. Si un roi était déjà au centre et que l'autre n'a qu'un pas à faire pour le rejoindre, ces deux rangées doivent être vides par ailleurs.

- Les blancs gagnent : rois en d5 et e4
- Les noirs gagnent : rois en d4 et e5
- Nulle : les rois côte à côte en d4 et e4, ou en d5 et e5

**Abandonner avec ton seul roi** (contre l'ordinateur) : pose-le sur une case où il ne peut pas aller. Au bout d'environ quatre secondes, l'écran et la pendule indiquent une autre case. Pose le roi sur cette case et laisse-le trois secondes : tu as abandonné. Si tu le remets à sa place, la partie continue.

Rien de cela ne fonctionne quand le menu de la pendule est ouvert. Sur Lichess, personne n'abandonne ainsi ; seul le signe de nulle, avec les rangées 4 et 5 vides par ailleurs, y fonctionne : il propose la nulle ou accepte celle de l'adversaire.

## Éteindre et redémarrer

- **Éteindre :** remplace le roi blanc en e1 par une deuxième dame blanche.
- **Redémarrer :** remplace le roi noir en e8 par une deuxième dame noire.

Ne débranche que lorsque l'ordinateur est arrêté.

Tant que Lichess est activé, la dame ne change ni le moteur, ni le niveau, ni le mode. Tant qu'une application d'échecs, l'entraîneur ou deux joueurs à la pendule utilisent l'échiquier, une dame n'a aucun effet, pas même pour éteindre ; passe alors par la page web.
