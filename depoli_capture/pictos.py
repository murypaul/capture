"""Pictogrammes au trait (repère de 20 x 20), repris de la maquette et de Dépoli, dans la couleur du bouton."""
import math
import re

import cairo
from gi.repository import Gtk

TRACES = {
    "cadre": "M3 4h14v12H3z",
    "fleche": "M4 16 16 4M8 4h8v8",
    "texte": "M4 5V3h12v2M10 3v14M7 17h6",
    "dessin": "M3 15c3-9 5-9 6-4s3 5 8-6",
    "annuler": "M7 4 3 8l4 4M3 8h9a5 5 0 0 1 0 9H8",
    "retablir": "m13 4 4 4-4 4M17 8H8a5 5 0 0 0 0 9h4",
    "gauche": "M4 9a6.5 6.5 0 1 1 1 5M4 4v5h5",
    "droite": "M16 9a6.5 6.5 0 1 0-1 5M16 4v5h-5",
    "miroir_h": "M10 2v16M7 5 2 15h5zM13 5l5 10h-5z",
    "miroir_v": "M2 10h16M5 7 15 2v5zM5 13l10 5v-5z",
    "rogner": "M5 1v14h14M1 5h14v14",
    "entiere": "M2 7V2h5M13 2h5v5M18 13v5h-5M7 18H2v-5",
    "vide": "M4 4h12v12H4z",
    "couleur": "M4 4h12v12H4z",
}
# Mosaïque de l'intérieur flouté : (x, y, opacité)
BLOCS = [(3 + i * 14 / 3, 3 + j * 14 / 3, 1 if (i + j) % 2 == 0 else 0.45) for i in range(3) for j in range(3)]


def _arc(cr, x0, y0, r, grand, sens, x, y):
    """Arc de cercle donné par ses extrémités, comme en SVG."""
    mx, my = (x0 - x) / 2, (y0 - y) / 2
    d = mx * mx + my * my
    r = max(r, math.sqrt(d))
    k = math.sqrt(max(0, r * r - d) / d) * (1 if grand != sens else -1)
    cx, cy = k * my + (x0 + x) / 2, -k * mx + (y0 + y) / 2
    a, b = math.atan2(y0 - cy, x0 - cx), math.atan2(y - cy, x - cx)
    (cr.arc if sens else cr.arc_negative)(cx, cy, r, a, b)


def chemin(cr, d):
    """Sous-ensemble des chemins SVG : M L H V C S A Z, absolus et relatifs."""
    jetons = re.findall(r"[A-Za-z]|-?(?:\d*\.\d+|\d+)", d)
    i, x, y, commande, debut, controle = 0, 0.0, 0.0, "", (0.0, 0.0), None
    arite = {"m": 2, "l": 2, "h": 1, "v": 1, "c": 6, "s": 4, "a": 7, "z": 0}
    while i < len(jetons):
        if jetons[i].isalpha():
            commande = jetons[i]
            i += 1
        c, relatif = commande.lower(), commande.islower()
        v = [float(t) for t in jetons[i:i + arite[c]]]
        i += arite[c]
        ox, oy = (x, y) if relatif else (0, 0)
        if c == "z":
            cr.close_path()
            x, y = debut
        elif c == "m":
            x, y = ox + v[0], oy + v[1]
            cr.move_to(x, y)
            debut = (x, y)
            commande = "l" if relatif else "L"
        elif c in "lhv":
            if c == "l":
                x, y = ox + v[0], oy + v[1]
            elif c == "h":
                x = ox + v[0]
            else:
                y = oy + v[0]
            cr.line_to(x, y)
        elif c in "cs":
            if c == "s":
                premier = (2 * x - controle[0], 2 * y - controle[1]) if controle else (x, y)
                v = [premier[0] - ox, premier[1] - oy] + v
            controle = (ox + v[2], oy + v[3])
            cr.curve_to(ox + v[0], oy + v[1], *controle, ox + v[4], oy + v[5])
            x, y = ox + v[4], oy + v[5]
        else:
            fx, fy = ox + v[5], oy + v[6]
            _arc(cr, x, y, v[0], int(v[3]), int(v[4]), fx, fy)
            x, y = fx, fy
        if c not in "cs":
            controle = None


def picto(nom):
    zone = Gtk.DrawingArea()
    zone.set_size_request(19, 19)
    zone.set_halign(Gtk.Align.CENTER)
    zone.set_valign(Gtk.Align.CENTER)

    def dessiner(w, cr):
        c = w.get_style_context().get_color(w.get_state_flags())
        cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
        cr.scale(19 / 20, 19 / 20)
        if nom == "flou":
            for x, y, opacite in BLOCS:
                cr.set_source_rgba(c.red, c.green, c.blue, c.alpha * opacite)
                cr.rectangle(x, y, 14 / 3, 14 / 3)
                cr.fill()
            return
        cr.set_line_width(1.6)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        chemin(cr, TRACES[nom])
        if nom == "couleur":
            cr.fill_preserve()
        cr.stroke()

    zone.connect("draw", dessiner)
    return zone


def nuance(couleur, anneau=lambda: False):
    """Carré de couleur ; couleur() rend le code, ou None pour « aucun ». anneau() : couleur d'un contour."""
    zone = Gtk.DrawingArea()
    zone.set_size_request(22, 22)
    zone.set_halign(Gtk.Align.CENTER)
    zone.set_valign(Gtk.Align.CENTER)

    def dessiner(_w, cr):
        code = couleur()
        cr.set_source_rgb(0.149, 0.149, 0.149)
        cr.rectangle(0, 0, 22, 22)
        cr.fill()
        if code:
            cr.set_source_rgb(*(int(code[i:i + 2], 16) / 255 for i in (1, 3, 5)))
            cr.rectangle(1, 1, 20, 20)
            if anneau():
                cr.rectangle(6, 6, 10, 10)
                cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
            cr.fill()
        cr.set_source_rgb(0.43, 0.43, 0.43)
        cr.set_line_width(1)
        cr.rectangle(0.5, 0.5, 21, 21)
        cr.stroke()
        if not code:
            cr.set_source_rgb(0.93, 0.93, 0.93)
            cr.set_line_width(1.6)
            cr.move_to(3, 19)
            cr.line_to(19, 3)
            cr.stroke()

    zone.connect("draw", dessiner)
    return zone
