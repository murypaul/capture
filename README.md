# Dépoli Capture

Capture d'écran pour Linux : une zone tracée est copiée au relâchement, et se retouche sur demande.

![La fenêtre de retouche : deux zones floutées, une flèche et un texte](docs/captures/retouche.png)

L'image copiée ou enregistrée est aplatie et sans métadonnée. Dépoli Capture n'envoie aucune donnée et ne reste pas en mémoire entre deux captures, sauf pour garder une image collable quand aucun gestionnaire de presse-papiers ne s'en charge.

## Capture

L'écran se fige ; tracer la zone et relâcher. Elle est dans le presse-papiers. Échap ou clic droit annule, et le presse-papiers reste tel quel.

Une vignette apparaît 4 secondes, ou tant que la souris reste dessus. Un clic l'ouvre dans la retouche. Maj tenue au relâchement ouvre directement la retouche, sans rien copier.

![La vignette, après une capture](docs/captures/vignette.png)

| Option | Effet |
|---|---|
| `--zone` | tracer une zone (par défaut) |
| `--ecran` | prendre l'écran sous la souris |
| `--tout` | prendre tous les écrans |
| `--fichier` | enregistrer un fichier au lieu de copier |
| `--version` | afficher la version |

## Retouche

- Cadre et dessin libre : intérieur vide, coloré ou flouté, avec ou sans contour.
- Flèche et texte : couleur, taille, gras, italique, trois polices, fond.
- Rogner, tourner par quarts de tour, retourner.
- Zoom de 10 à 1600 %, à l'écran seulement.

Un clic sur un objet le sélectionne : il se déplace, change de réglages ou se retire. Tout reste modifiable jusqu'à la fermeture. Un objet coloré ou flouté qui vient d'être tracé se tire par son bord, ce qui permet de tracer à l'intérieur ; un cadre vide, toujours par son trait.

« Copier » et « Enregistrer » laissent la fenêtre ouverte. Une question est posée à la fermeture si l'image affichée n'est ni au presse-papiers ni enregistrée.

### Presse-papiers

Ouverte par la vignette, la retouche tient le presse-papiers à jour après chaque modification, tant qu'aucune autre copie ne l'a remplacé. Le bouton affiche « Copié » quand le presse-papiers contient l'image affichée.

Si une modification remontrait ce qui était caché, le presse-papiers n'est pas touché et le bouton redevient « Copier ». Est caché ce que couvrent un flou, un aplat de couleur, le fond d'un texte ou un trait de dessin de 8 px ou plus, ainsi que ce qu'un rognage a ôté. Les traits plus fins, les flèches, les contours et les lettres d'un texte sans fond ne comptent pas.

Un gestionnaire qui garde un historique des copies conserve aussi l'image d'origine. Pour un secret, tenir Maj au relâchement : rien n'est copié avant « Copier ».

### Flou

Le flou est une mosaïque calculée à partir d'un résumé de la zone : quelques couleurs et leur répartition par grands carreaux. Les caractères n'y sont pas. Restent lisibles :

- la couleur du fond, et une teinte approchée de ce qui est écrit dessus ;
- un surlignage, une pastille ou toute autre grande surface colorée ;
- souvent, qu'une case est cochée ou qu'une zone est pleine ;
- la longueur : un flou tracé au ras d'un mot de passe en donne la largeur.

Un flou posé sur un aplat est calculé sur ce qu'on voit, aplat compris. Retirer ensuite l'aplat recalcule le flou sur ce qui était dessous.

Pour un secret, préférer le cadre à l'intérieur coloré, tracé plus large que le texte.

## Fichiers

PNG, ou JPEG de qualité réglable (80 au départ, sans sous-échantillonnage de la couleur). Le nom est `Capture AAAA-MM-JJ HH.MM.SS`, dans le dossier `Captures` du dossier Images. Un nom déjà pris reçoit « (2) ».

Quand la capture brute a été enregistrée au lancement, le premier enregistrement depuis la retouche la remplace, sauf si le fichier a changé entre-temps.

Les derniers réglages de la retouche sont gardés dans `~/.config/depoli-capture/reglages.json`. Deux clés se changent à la main :

- `sortie` : `presse-papiers` (défaut), `fichier` ou `les-deux` ;
- `dossier` : dossier d'enregistrement. Vide : `Captures` du dossier Images.

## Installation

Il faut une session X11 et le Python du système (3.10 ou plus) avec PyGObject, GTK 3, cairo et Pillow. L'installation se fait dans le dossier personnel, sans droits d'administration.

```
git clone https://github.com/murypaul/capture
cd capture
./installer.sh --touche
```

Sans git : télécharger le code source de la [dernière version](https://github.com/murypaul/capture/releases/latest), décompresser, puis lancer `./installer.sh`.

`--touche` donne à Dépoli Capture, sous Cinnamon, Impr. écran seule et avec Maj, Ctrl ou Ctrl+Maj. Une combinaison déjà prise par un autre raccourci personnel lui reste, et le script le dit ; si c'est Impr. écran seule, rien ne change. Avec Alt, la touche garde son usage (fenêtre active). Sans cette option, aucune touche ne change ; sur un autre bureau, les donner à `depoli-capture` dans les réglages du clavier.

Si un paquet du système manque, le script s'arrête et donne la commande pour l'installer.

Dossier : `~/.local/share/depoli-capture`, ou celui de la variable `DEPOLI_CAPTURE_APP`.

Essayé sur Linux Mint 22 (Cinnamon, X11). Sous Wayland, le programme affiche un message et s'arrête. Un menu ouvert empêche la capture.

### Mise à jour

`git pull`, puis `./installer.sh`. Les touches déjà données restent ; depuis la 0.1.0, `./installer.sh --touche` ajoute les combinaisons. Les versions précédentes restent sur le disque. Le script les liste.

### Retrait

`./installer.sh --retirer` rend les touches à leur usage d'avant et liste les fichiers et dossiers à effacer. Il ne les supprime pas.

## Touches

| Action | Touche |
|---|---|
| Capturer une zone (avec `--touche`) | Impr. écran, Maj+Impr. écran, Ctrl+Maj+Impr. écran |
| Capturer l'écran sous la souris (avec `--touche`) | Ctrl+Impr. écran |
| Écran sous la souris | Impr. écran ou Entrée, pendant la capture |
| Tous les écrans | Ctrl+A, pendant la capture |
| Retoucher sans copier | Maj tenue au relâchement |
| Annuler la capture | Échap, clic droit |
| Cadre, flèche, texte, dessin | C, F, T, D |
| Rogner | X |
| Tourner à droite, à gauche | R, Maj+R |
| Miroir horizontal, vertical | H, V |
| Zoom | molette, +, - |
| 1:1, image entière | 1, 0 |
| Déplacer la vue | bouton du milieu, Espace + glisser, Maj+flèches |
| Déplacer l'objet de 1 px, de 10 px | flèches, Ctrl+flèches |
| Retirer l'objet | Suppr |
| Gras, italique | Ctrl+B, Ctrl+I |
| Annuler, rétablir | Ctrl+Z, Ctrl+Maj+Z |
| Copier | Entrée, Ctrl+C |
| Enregistrer | Ctrl+S |
| Abandonner le geste, puis fermer | Échap |

## Contribuer

```
./depoli-capture
/usr/bin/python3 -B -m unittest discover -s tests -t .
```

Les essais de fenêtre se déroulent dans un écran en mémoire, jamais sur le bureau. Il leur faut Xvfb (dans le PATH, ou désigné par `DEPOLI_CAPTURE_XVFB`), python3-xlib, xclip, setxkbmap, xrandr, csd-clipboard et, pour un essai, muffin. Sans Xvfb, ils sont sautés.

Voir le [journal des modifications](CHANGELOG.md).

## Licence

GPL-3.0-or-later.

Voir aussi [Dépoli](https://github.com/murypaul/depoli), visionneuse d'images.
