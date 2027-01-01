"""Impr. écran et ses combinaisons sous Cinnamon : les prendre, les rendre. Ce qu'elles faisaient est noté dans un
fichier d'état.

    python3 -m depoli_capture.touche prendre <commande>
    python3 -m depoli_capture.touche rendre
"""
import json
import os
import re
import sys

from depoli_capture import textes

TOUCHE = "Print"
# rôle : (nom du raccourci, option de la commande, touches). Alt reste à Cinnamon : la fenêtre active.
ROLES = {
    "zone": (textes.NOM, "", (TOUCHE, "<Shift>Print", "<Primary><Shift>Print")),
    "ecran": (textes.NOM_ECRAN, " --ecran", ("<Primary>Print",)),
}
FACTICE = "__dummy__"      # entrée que Cinnamon ignore : la poser ou l'ôter lui fait relire les raccourcis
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
    """{raccourcis: {rôle: nom}, touches: prises, systeme: {clé: valeur d'origine}}, ou None."""
    try:
        with open(fichier(), encoding="utf-8") as f:
            etat = json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise Refus(textes.TOUCHE_ETAT.format(fichier())) from e
    if isinstance(etat, dict) and isinstance(etat.get("raccourci"), str):      # 0.1.0 : Impr. écran seule
        etat = {"raccourcis": {"zone": etat["raccourci"]}, "touches": [TOUCHE], "systeme": etat.get("systeme")}
    if not (isinstance(etat, dict) and isinstance(etat.get("raccourcis"), dict)
            and isinstance(etat.get("touches"), list) and isinstance(etat.get("systeme"), dict)):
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


def _forme(touche):
    """Une même touche s'écrit de plusieurs façons : <Control>, <Ctrl> ou <Primary>, dans n'importe quel ordre."""
    tenues = {m.lower() for m in re.findall(r"<([^>]+)>", touche)}
    return (frozenset("ctrl" if m in ("control", "primary") else m for m in tenues),
            re.sub(r"<[^>]+>", "", touche).lower())


def _sans(valeur, touches):
    otees = {_forme(t) for t in touches}
    return [v for v in valeur if _forme(v) not in otees]


def _perso(Gio, nom):
    return Gio.Settings.new_with_path(PERSO, CHEMIN.format(nom))


def _poses(Gio, etat, liste):
    """{rôle: nom} des raccourcis notés, encore en place et encore à nous."""
    return {role: nom for role, nom in etat["raccourcis"].items()
            if role in ROLES and nom in liste and _perso(Gio, nom).get_string("name") == ROLES[role][0]}


def prendre(commande):
    """Rend les touches laissées à un autre raccourci. Un raccourci déjà posé garde ses touches, même changées."""
    Gio, racine, systeme, cles = _reglages()
    etat = _lire() or {"raccourcis": {}, "touches": [], "systeme": {}}
    liste = list(racine.get_strv("custom-list"))
    poses = _poses(Gio, etat, liste)
    ailleurs = {}
    for nom in liste:
        if nom not in poses.values() and nom != FACTICE:
            perso = _perso(Gio, nom)
            for t in perso.get_strv("binding"):
                ailleurs[_forme(t)] = perso.get_string("name") or nom

    voulus, laissees = {}, []
    for role, (_nom, _option, touches) in ROLES.items():
        if role in poses:
            actuelles = _perso(Gio, poses[role]).get_strv("binding")
            if etat["touches"] != [TOUCHE] or actuelles != [TOUCHE]:
                continue
        if _forme(TOUCHE) in ailleurs and TOUCHE in touches:
            raise Refus(textes.TOUCHE_PRISE.format(ailleurs[_forme(TOUCHE)]))
        laissees += [t for t in touches if _forme(t) in ailleurs]
        libres = [t for t in touches if _forme(t) not in ailleurs]
        if libres:
            voulus[role] = libres

    neuves = [t for touches in voulus.values() for t in touches]
    origine, changes = dict(etat["systeme"]), {}
    for cle in cles:
        valeur = systeme.get_value(cle)
        if valeur.get_type_string() != "as":
            continue
        valeur = valeur.unpack()
        reste = _sans(valeur, neuves)
        if reste != valeur:
            changes[cle] = reste
            # déjà entamée par nous : l'origine reste celle qui est notée
            if cle not in origine or valeur != _sans(origine[cle], etat["touches"]):
                origine[cle] = valeur

    noms, suite = dict(poses), list(liste)
    for role in voulus:
        if role not in noms:
            n = 0
            while f"custom{n}" in suite:
                n += 1
            noms[role] = f"custom{n}"
            suite.append(noms[role])
    touches = etat["touches"] + [t for t in neuves if t not in etat["touches"]]
    _ecrire({"raccourcis": noms, "touches": touches, "systeme": origine})      # avant tout changement
    for cle, reste in changes.items():
        systeme.set_strv(cle, reste)
    relire = False
    for role, nom in noms.items():
        perso, (titre, option, _touches) = _perso(Gio, nom), ROLES[role]
        relire |= role in voulus or perso.get_string("command") != commande + option
        perso.set_string("name", titre)
        perso.set_string("command", commande + option)
        if role in voulus:
            perso.set_strv("binding", voulus[role])
    Gio.Settings.sync()
    if relire and suite == liste:
        suite = [n for n in liste if n != FACTICE] if FACTICE in liste else [*liste, FACTICE]
    if suite != liste:
        racine.set_strv("custom-list", suite)      # en dernier : Cinnamon relit alors les raccourcis
        Gio.Settings.sync()
    return laissees


def rendre():
    """Vrai si les touches étaient prises. Un réglage changé depuis par l'opérateur reste tel quel."""
    etat = _lire()
    if etat is None:
        return False
    Gio, racine, systeme, cles = _reglages()
    liste = racine.get_strv("custom-list")
    poses = _poses(Gio, etat, liste)
    if poses:
        racine.set_strv("custom-list", [n for n in liste if n not in poses.values() and n != FACTICE])
    for nom in poses.values():
        for cle in ("name", "command", "binding"):
            _perso(Gio, nom).reset(cle)
    for cle, valeur in etat["systeme"].items():
        if cle in cles and systeme.get_strv(cle) == _sans(valeur, etat["touches"]):
            systeme.set_strv(cle, valeur)
    Gio.Settings.sync()
    os.remove(fichier())
    return True


def main(arguments):
    try:
        if len(arguments) == 2 and arguments[0] == "prendre":
            laissees = prendre(arguments[1])
            print(textes.TOUCHE_DONNEE)
            for touche in laissees:
                print(textes.TOUCHE_LAISSEE.format(touche))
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
