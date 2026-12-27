"""Réglages gardés dans $XDG_CONFIG_HOME/depoli-capture/reglages.json."""
import json
import os

COULEURS = ("#000000", "#ffffff", "#e53935", "#fb8c00", "#fdd835", "#43a047", "#1e88e5", "#8e24aa")
ROUGE = COULEURS[2]
EPAISSEUR = 3

DEFAUTS = {
    # Chaque outil garde sa couleur, son épaisseur et son intérieur. Contour absent : épaisseur 0.
    "contour_cadre": None,
    "contour_dessin": ROUGE,
    "couleur_fleche": ROUGE,
    "couleur_texte": ROUGE,
    "epaisseur_cadre": 0,
    "epaisseur_dessin": EPAISSEUR,
    "epaisseur_fleche": EPAISSEUR,
    # Dernières valeurs avant « aucun contour », reprises quand on le remet.
    "avant_contour_cadre": ROUGE,
    "avant_contour_dessin": ROUGE,
    "avant_epaisseur_cadre": EPAISSEUR,
    "avant_epaisseur_dessin": EPAISSEUR,
    "interieur_cadre": "flou",
    "interieur_dessin": "vide",
    "fond_texte": None,
    "remplissage": COULEURS[4],
    "grain": 10,
    "taille": 22,
    "gras": False,
    "italique": False,
    "police": "sans",
    "format": "png",
    "qualite": 80,
    "sortie": "presse-papiers",
    "dossier": "",
}
BORNES = {"epaisseur_cadre": (0, 20), "epaisseur_dessin": (0, 20), "epaisseur_fleche": (1, 20),
          "avant_epaisseur_cadre": (1, 20), "avant_epaisseur_dessin": (1, 20),
          "grain": (4, 64), "taille": (10, 72), "qualite": (50, 100)}
CHOIX = {
    "contour_cadre": (None,) + COULEURS,
    "contour_dessin": (None,) + COULEURS,
    "couleur_fleche": COULEURS,
    "couleur_texte": COULEURS,
    "avant_contour_cadre": COULEURS,
    "avant_contour_dessin": COULEURS,
    "interieur_cadre": ("vide", "couleur", "flou"),
    "interieur_dessin": ("vide", "couleur", "flou"),
    "fond_texte": (None,) + COULEURS,
    "remplissage": COULEURS,
    "police": ("sans", "serif", "fixe"),
    "format": ("png", "jpeg"),
    "sortie": ("presse-papiers", "fichier", "les-deux"),
}


def chemin():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "depoli-capture", "reglages.json")


def _valide(cle, valeur):
    if cle in BORNES:
        bas, haut = BORNES[cle]
        return type(valeur) is int and bas <= valeur <= haut
    if cle in CHOIX:
        return valeur in CHOIX[cle]
    return type(valeur) is type(DEFAUTS[cle])


def lire():
    """Les valeurs absentes, abîmées ou hors bornes reprennent leur défaut."""
    reglages = dict(DEFAUTS)
    try:
        with open(chemin(), encoding="utf-8") as f:
            lu = json.loads(f.read(100_000))
        for cle, valeur in lu.items():
            if cle in DEFAUTS and _valide(cle, valeur):
                reglages[cle] = valeur
    except (OSError, ValueError, AttributeError, TypeError, RecursionError):
        pass
    return reglages


def ecrire(changes):
    """Reporte les seules valeurs changées sur ce que le fichier contient."""
    if not changes:
        return
    cible = chemin()
    brouillon = f"{cible}.{os.getpid()}"
    try:
        os.makedirs(os.path.dirname(cible), exist_ok=True)
        with open(brouillon, "w", encoding="utf-8") as f:
            json.dump({**lire(), **changes}, f, ensure_ascii=False, indent=2)
        os.replace(brouillon, cible)
    except OSError:
        pass
