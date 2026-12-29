# Dépoli Capture

Capture d'écran pour Linux : tracer une zone, relâcher, l'image est dans le presse-papiers. La retouche ne s'ouvre que sur demande. L'image qui sort est toujours aplatie.

Version 0.1.0, en développement. X11 seulement : sous Wayland, le programme affiche un message et s'arrête. Il n'envoie aucune donnée.

## Lancer

```
./depoli-capture
```

Il faut le Python du système avec PyGObject, GTK 3, cairo et Pillow. Aucun programme ne reste en mémoire et rien n'est installé : la touche Impr. écran du système ne change pas.

| Option | Effet |
|---|---|
| `--zone` | tracer une zone (par défaut) |
| `--ecran` | prendre l'écran sous la souris |
| `--tout` | prendre tous les écrans |
| `--fichier` | enregistrer un fichier au lieu de copier |
| `--version` | afficher la version |

## Capturer

L'écran se fige. Tracer la zone et relâcher : elle est copiée. Échap ou clic droit annule, et le presse-papiers reste tel quel. Impr. écran ou Entrée prend l'écran sous la souris, Ctrl+A tous les écrans.

Une vignette apparaît 4 secondes. Un clic l'ouvre dans la retouche. Maj tenue au relâchement ouvre directement la retouche, sans rien copier.

## Retoucher

Quatre outils : Cadre (C), Flèche (F), Texte (T), Dessin (D). L'intérieur d'un cadre ou d'un dessin est vide, coloré ou flouté. Un objet se sélectionne d'un clic. Un objet vide se tire par son trait ; un objet coloré ou flouté par son bord, ce qui permet de tracer à l'intérieur.

Aussi : Rogner (X), tourner (R, Maj+R), miroirs (H, V), zoom (molette, +, -, 1, 0), déplacement de la vue (bouton du milieu, Espace ou Maj + flèches), Annuler (Ctrl+Z), Rétablir (Ctrl+Maj+Z), Suppr.

« Copier » (Entrée ou Ctrl+C) et « Enregistrer » (Ctrl+S) laissent la fenêtre ouverte. Échap ou la croix la ferme.

### Le presse-papiers

Ouverte par la vignette, la retouche tient le presse-papiers à jour après chaque modification, tant qu'aucune autre copie ne l'a remplacé. Le bouton affiche « Copié » quand le presse-papiers contient l'image affichée.

Exception : si une modification remontrait ce qu'un flou, un aplat de couleur ou le fond d'un texte masquait (annuler, supprimer, déplacer, réduire ou vider le cache), le presse-papiers n'est pas touché. Le bouton redevient « Copier », et il faut le demander.

Cette protection ne porte pas sur les traits, les flèches, ni le rognage : annuler un rognage remet dans le presse-papiers la partie qui avait été ôtée. Un gestionnaire qui garde un historique des copies conserve aussi l'image d'origine. Pour un secret, tenir Maj au relâchement : rien n'est copié avant « Copier ».

### Ce que le flou ne cache pas

Le flou est une mosaïque calculée à partir d'un résumé de la zone : quelques couleurs et leur répartition par grands carreaux. Les caractères n'y sont pas, mais il reste lisible :

- la couleur du fond, et une teinte approchée de ce qui est écrit dessus ;
- un surlignage, une pastille ou toute autre grande surface colorée ;
- souvent, qu'une case est cochée ou qu'une zone est pleine ;
- la longueur : un flou tracé au ras d'un mot de passe en donne la largeur.

Pour un secret, préférer le cadre plein (intérieur « Couleur »), tracé plus large que le texte.

## Fichiers

PNG, ou JPEG de qualité réglable (80 au départ, sans sous-échantillonnage de la couleur). L'image est encodée à neuf, sans métadonnée. Le nom est `Capture AAAA-MM-JJ HH.MM.SS`, dans le dossier `Captures` du dossier Images. Un nom déjà pris reçoit « (2) ».

Quand la capture brute a été enregistrée au lancement, le premier enregistrement depuis la retouche la remplace, sauf si le fichier a changé entre-temps.

## Réglages

`~/.config/depoli-capture/reglages.json`. Les derniers réglages de la retouche y sont gardés. Deux clés se changent à la main :

- `sortie` : `presse-papiers` (défaut), `fichier` ou `les-deux` ;
- `dossier` : dossier d'enregistrement. Vide : `Captures` du dossier Images.

## Essais

```
/usr/bin/python3 -B -m unittest discover -s tests -t .
```

Licence : GNU GPL, version 3 (fichier `LICENSE`).
