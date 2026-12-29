"""La touche Impr. écran sous Cinnamon : la prendre, la rendre. Ce qu'elle faisait est noté dans un fichier d'état.

    python3 -m depoli_capture.touche prendre <commande>
    python3 -m depoli_capture.touche rendre
"""
import json
import os
import sys

from depoli_capture import textes

TOUCHE = "Print"
RACINE = "org.cinnamon.desktop.keybindings"
SYSTEME = RACINE + ".media-keys"
PERSO = RACINE + ".custom-keybinding"
CHEMIN = "/org/cinnamon/desktop/keybindings/custom-keybindings/{}/"


class Refus(Exception):
    pass


def fichier():
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "depoli-capture", "touche.json")


def _lire():
    try:
        with open(fichier(), encoding="utf-8") as f:
            etat = json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise Refus(textes.TOUCHE_ETAT.format(fichier())) from e
    if not (isinstance(etat, dict) and isinstance(etat.get("raccourci"), str) and isinstance(etat.get("systeme"), dict)):
        raise Refus(textes.TOUCHE_ETAT.format(fichier()))
    return etat


def _ecrire(etat):
    os.makedirs(os.path.dirname(fichier()), exist_ok=True)
    brouillon = fichier() + ".neuf"
    with open(brouillon, "w", encoding="utf-8") as f:
        json.dump(etat, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(brouillon, fichier())


def _reglages():
    from gi.repository import Gio

    source = Gio.SettingsSchemaSource.get_default()
    if not source or any(source.lookup(nom, True) is None for nom in (RACINE, SYSTEME, PERSO)):
        raise Refus(textes.TOUCHE_BUREAU)
    return Gio, Gio.Settings.new(RACINE), Gio.Settings.new(SYSTEME), source.lookup(SYSTEME, True).list_keys()


def _perso(Gio, nom):
    return Gio.Settings.new_with_path(PERSO, CHEMIN.format(nom))


def prendre(commande):
    Gio, racine, systeme, cles = _reglages()
    etat = _lire()
    liste = list(racine.get_strv("custom-list"))
    if etat and etat["raccourci"] in liste and _perso(Gio, etat["raccourci"]).get_string("name") == textes.NOM:
        _perso(Gio, etat["raccourci"]).set_string("command", commande)
        Gio.Settings.sync()
        return
    for nom in liste:
        perso = _perso(Gio, nom)
        if TOUCHE in perso.get_strv("binding"):
            raise Refus(textes.TOUCHE_PRISE.format(perso.get_string("name") or nom))
    prises = dict(etat["systeme"]) if etat else {}      # raccourci effacé à la main : l'origine reste notée
    for cle in cles:
        valeur = systeme.get_value(cle)
        if valeur.get_type_string() == "as" and TOUCHE in valeur.unpack():
            prises[cle] = valeur.unpack()
    n = 0
    while f"custom{n}" in liste:
        n += 1
    nom = f"custom{n}"
    _ecrire({"raccourci": nom, "systeme": prises})      # avant tout changement
    for cle, valeur in prises.items():
        systeme.set_strv(cle, [v for v in valeur if v != TOUCHE])
    perso = _perso(Gio, nom)
    perso.set_string("name", textes.NOM)
    perso.set_string("command", commande)
    perso.set_strv("binding", [TOUCHE])
    Gio.Settings.sync()
    racine.set_strv("custom-list", [*liste, nom])       # en dernier : Cinnamon relit alors les raccourcis
    Gio.Settings.sync()


def rendre():
    """Vrai si la touche était prise. Un réglage changé depuis par l'opérateur reste tel quel."""
    etat = _lire()
    if etat is None:
        return False
    Gio, racine, systeme, cles = _reglages()
    nom = etat["raccourci"]
    liste = racine.get_strv("custom-list")
    if nom in liste and _perso(Gio, nom).get_string("name") == textes.NOM:
        racine.set_strv("custom-list", [n for n in liste if n != nom])
        for cle in ("name", "command", "binding"):
            _perso(Gio, nom).reset(cle)
    for cle, valeur in etat["systeme"].items():
        if cle in cles and systeme.get_strv(cle) == [v for v in valeur if v != TOUCHE]:
            systeme.set_strv(cle, valeur)
    Gio.Settings.sync()
    os.remove(fichier())
    return True


def main(arguments):
    try:
        if len(arguments) == 2 and arguments[0] == "prendre":
            prendre(arguments[1])
            print(textes.TOUCHE_DONNEE)
        elif arguments == ["rendre"]:
            if rendre():
                print(textes.TOUCHE_RENDUE)
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except Refus as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
