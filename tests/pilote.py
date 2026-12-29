"""Le programme tel quel, avec un guichet d'observation pour les essais.

Chaque ligne reçue sur l'entrée standard est une expression ; sa valeur revient en JSON. Les essais
n'agissent qu'avec la souris et le clavier simulés : ce guichet ne sert qu'à lire.
"""
import json
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from depoli_capture import app, objets  # noqa: E402
from depoli_capture.__main__ import main  # noqa: E402

ouvertes = []
_retoucher = app.Application.retoucher


def retoucher(self, *arguments, **options):
    _retoucher(self, *arguments, **options)
    ouvertes.extend(f for f in self.fenetres if type(f).__name__ == "Retouche" and f not in ouvertes)


app.Application.retoucher = retoucher


def fenetre():
    return ouvertes[-1]


def rect(widget):
    """Rectangle du widget, en pixels physiques de l'écran."""
    haut = widget.get_toplevel()
    _, x, y = haut.get_window().get_origin()
    px, py = widget.translate_coordinates(haut, 0, 0)
    a, s = widget.get_allocation(), haut.get_scale_factor()
    return [(x + px) * s, (y + py) * s, a.width * s, a.height * s]


def commandes():
    """Les commandes visibles des deux barres."""
    f = fenetre()
    return {nom: rect(w) for barre in (f.haute, f.basse) for nom, w in barre.commandes.items() if w.get_visible()}


def etat():
    f = fenetre()
    e = f.editeur
    ox, oy, z = f.placer()
    t = rect(f.toile)
    s = f.s
    return dict(
        outil=e.outil, selection=e.selection, saisie=e.saisie, largeur=e.largeur, hauteur=e.hauteur,
        vue=list(e.vue), zoom=f.zo, image=[t[0] + ox * s, t[1] + oy * s, z * s], toile=t,
        objets=[dict(genre=o.genre, pts=o.pts, boite=objets.boite(o), contour=o.contour, couleur=o.couleur,
                     epaisseur=o.epaisseur, interieur=o.interieur, grain=o.grain, taille=o.taille,
                     texte=o.texte, fond=o.fond, ident=o.ident) for o in e.objets],
        copier=f.haute.copier.get_child().get_text(), enregistrer=f.haute.enregistrer.get_child().get_text(),
        titre=f.get_title(), ferme=f.close_, dialogue=f.dialogue is not None, etroit=f.haute.etroit,
        taille=list(f.get_size()), position=list(f.get_window().get_origin()[1:]),
        curseur=f._curseur, annuler=f.basse.annuler.get_sensitive(), geste=e.geste is not None)


def _lire(source, _condition):
    ligne = sys.stdin.readline()
    if not ligne:
        return False
    try:
        reponse = {"ok": eval(ligne, globals())}
    except Exception:
        reponse = {"erreur": traceback.format_exc()}
    print(json.dumps(reponse), flush=True)
    return True


GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, _lire)
sys.exit(main(sys.argv[1:]))
