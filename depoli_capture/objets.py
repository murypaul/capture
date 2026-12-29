"""Les objets posés sur la capture : géométrie, rendu (écran et sortie), prise à la souris."""
import math
from dataclasses import dataclass, replace

import cairo
import gi

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo  # noqa: E402

from . import flou, geometrie  # noqa: E402
from .reglages import ROUGE  # noqa: E402

MARGE_X, MARGE_Y = 6, 2
BORD = 8            # pixels d'écran : la prise d'un objet rempli ou flouté
TRAIT_CACHE = 8     # pixels d'image : un trait de dessin aussi large masque ce qu'il couvre
FAMILLES = {"sans": "DejaVu Sans", "serif": "DejaVu Serif", "fixe": "DejaVu Sans Mono"}


@dataclass(frozen=True)
class Objet:
    """pts, en pixels de l'image : deux coins (cadre), deux bouts (flèche), le trait (dessin), l'origine (texte)."""

    genre: str
    pts: tuple
    ident: int = 0
    contour: object = None
    couleur: str = ROUGE
    epaisseur: int = 3
    interieur: str = "vide"
    remplissage: str = "#fdd835"
    grain: int = 10
    taille: int = 22
    fond: object = None
    gras: bool = False
    italique: bool = False
    police: str = "sans"
    texte: str = ""
    graine: int = 0

    def avec(self, **changes):
        return replace(self, **changes)


def teinte(cr, code):
    cr.set_source_rgb(*(int(code[i:i + 2], 16) / 255 for i in (1, 3, 5)))


_mesure = None


def disposition(o):
    """La mise en page d'un texte, en pixels de l'image, la même à tout zoom et à la sortie."""
    global _mesure
    if _mesure is None:
        _mesure = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 1, 1))
    contexte = PangoCairo.create_context(_mesure)
    options = cairo.FontOptions()
    options.set_antialias(cairo.ANTIALIAS_GRAY)
    options.set_hint_style(cairo.HINT_STYLE_NONE)
    options.set_hint_metrics(cairo.HINT_METRICS_OFF)
    PangoCairo.context_set_font_options(contexte, options)
    PangoCairo.context_set_resolution(contexte, 96)
    d = Pango.Layout(contexte)
    police = Pango.FontDescription(FAMILLES[o.police])
    police.set_weight(Pango.Weight.BOLD if o.gras else Pango.Weight.NORMAL)
    police.set_style(Pango.Style.ITALIC if o.italique else Pango.Style.NORMAL)
    police.set_absolute_size(o.taille * Pango.SCALE)
    d.set_font_description(police)
    d.set_text(o.texte, -1)
    return d


def boite(o):
    """Rectangle englobant (x, y, largeur, hauteur), en pixels entiers."""
    if o.genre == "texte":
        l, h = disposition(o).get_pixel_size()
        x, y = o.pts[0]
        return math.floor(x), math.floor(y), l + 2 * MARGE_X, h + 2 * MARGE_Y
    xs = [p[0] for p in o.pts]
    ys = [p[1] for p in o.pts]
    x, y = math.floor(min(xs)), math.floor(min(ys))
    return x, y, math.ceil(max(xs)) - x, math.ceil(max(ys)) - y


def _chemin(cr, points):
    """Le trait tel que tracé, jamais refermé."""
    cr.new_path()
    cr.move_to(*points[0])
    for p in points[1:]:
        cr.line_to(*p)


def masque_plein(points, x, y, l, h):
    """Masque (cairo A8) de tout pixel que la forme touche, fût-ce d'un rien : un pixel est pris en entier ou pas."""
    masque = cairo.ImageSurface(cairo.FORMAT_A8, l, h)
    cr = cairo.Context(masque)
    cr.translate(-x, -y)
    _chemin(cr, points)
    cr.close_path()
    cr.set_antialias(cairo.ANTIALIAS_NONE)
    cr.fill_preserve()
    # Un trait de 1,5 px le long du bord atteint les pixels dont le centre est hors de la forme.
    cr.set_line_width(1.5)
    cr.set_line_cap(cairo.LINE_CAP_SQUARE)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.stroke()
    return masque


def _atteint(o, zone):
    """L'objet peut-il peindre dans la zone ? Large : flèche, trait et lettres débordent de la boîte."""
    x, y, l, h = boite(o)
    m = 16 if o.genre == "texte" else 4 * o.epaisseur + 8
    zx, zy, zl, zh = zone
    return x - m < zx + zl and zx < x + l + m and y - m < zy + zh and zy < y + h + m


def _sous_le_flou(dessous, zone):
    """Ce qui, parmi les objets posés avant, se voit sur la capture sous un flou : tout, sauf les autres flous."""
    nets = []
    for o in dessous:
        if o.genre in ("cadre", "dessin") and o.interieur == "flou":
            if not (o.contour and o.epaisseur):
                continue
            o = o.avec(interieur="vide")
        if _atteint(o, zone):
            nets.append(o)
    return tuple(nets)


class Rendu:
    """Dessine les objets sur une capture.

    L'état d'un flou se lit dans la capture couverte des objets posés avant lui, sans leurs flous :
    jamais ce qu'un aplat cache, jamais des pixels déjà floutés.
    """

    def __init__(self, image):
        """image : la capture dans la vue courante, sans aucun objet (Pillow RGB)."""
        self.image = image
        self.largeur, self.hauteur = image.size
        self.fond = surface_de(image)
        self._etats = {}
        self._tuiles = {}

    def zone(self, o):
        x, y, l, h = boite(o)
        if o.genre == "dessin":     # un pixel de plus : le bord touché est pris
            x, y, l, h = x - 1, y - 1, l + 2, h + 2
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.largeur, x + l), min(self.hauteur, y + h)
        return (x0, y0, x1 - x0, y1 - y0) if x1 > x0 and y1 > y0 else None

    def _etat(self, zone, sous):
        cle = (zone, sous)
        if cle not in self._etats:
            if len(self._etats) > 64:
                self._etats.clear()
            x, y, l, h = zone
            vu = image_de(self.composer(sous, zone)) if sous else self.image.crop((x, y, x + l, y + h))
            self._etats[cle] = flou.etat(vu)
        return self._etats[cle]

    def tuile(self, o, dessous=()):
        """dessous : les objets posés avant celui-ci."""
        zone = self.zone(o)
        if zone is None:
            return None, None
        sous = _sous_le_flou(dessous, zone)
        cle = (zone, o.grain, o.graine, sous)
        connue = self._tuiles.get(o.ident)
        if connue is None or connue[0] != cle:
            connue = (cle, surface_de(flou.blocs(self._etat(zone, sous), zone[2], zone[3], o.grain, o.graine)))
            self._tuiles[o.ident] = connue
        return zone, connue[1]

    def rendre(self, cr, objets):
        """Les objets dans l'ordre du tracé ; le contour après l'intérieur."""
        for i, o in enumerate(objets):
            cr.save()
            getattr(self, "_" + o.genre)(cr, o, objets[:i])
            cr.restore()

    def _cadre(self, cr, o, dessous):
        x, y, l, h = boite(o)
        if l < 1 or h < 1:
            return
        if o.interieur == "couleur":
            teinte(cr, o.remplissage)
            cr.set_antialias(cairo.ANTIALIAS_NONE)
            cr.rectangle(x, y, l, h)
            cr.fill()
        elif o.interieur == "flou":
            zone, tuile = self.tuile(o, dessous)
            if tuile is not None:
                cr.set_antialias(cairo.ANTIALIAS_NONE)
                cr.set_source_surface(tuile, zone[0], zone[1])
                cr.get_source().set_filter(cairo.FILTER_NEAREST)
                cr.rectangle(*zone)
                cr.fill()
        cr.set_antialias(cairo.ANTIALIAS_DEFAULT)
        if o.contour and o.epaisseur:
            teinte(cr, o.contour)
            e = o.epaisseur
            if 2 * e >= min(l, h):
                cr.rectangle(x, y, l, h)
                cr.fill()
            else:
                cr.set_line_width(e)
                cr.rectangle(x + e / 2, y + e / 2, l - e, h - e)
                cr.stroke()

    def _dessin(self, cr, o, dessous):
        if len(o.pts) < 2:
            return
        if o.interieur != "vide":
            # Le remplissage va jusqu'à la corde ; le contour, plus bas, ne la suit pas.
            zone = self.zone(o)
            if zone is not None:
                if o.interieur == "couleur":
                    teinte(cr, o.remplissage)
                else:
                    zone, tuile = self.tuile(o, dessous)
                    cr.set_source_surface(tuile, zone[0], zone[1])
                    cr.get_source().set_filter(cairo.FILTER_NEAREST)
                cr.save()
                cr.set_antialias(cairo.ANTIALIAS_NONE)
                cr.rectangle(*zone)
                cr.clip()
                masque = cairo.SurfacePattern(masque_plein(o.pts, *zone))
                masque.set_filter(cairo.FILTER_NEAREST)
                matrice = cairo.Matrix(x0=-zone[0], y0=-zone[1])
                masque.set_matrix(matrice)
                cr.mask(masque)
                cr.restore()
        if o.contour and o.epaisseur:
            teinte(cr, o.contour)
            cr.set_line_width(o.epaisseur)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.set_line_join(cairo.LINE_JOIN_ROUND)
            _chemin(cr, o.pts)
            cr.stroke()

    def _fleche(self, cr, o, _dessous):
        (ax, ay), (bx, by) = o.pts
        longueur = math.hypot(bx - ax, by - ay)
        if not longueur:
            return
        angle = math.atan2(by - ay, bx - ax)
        tete = min(o.epaisseur * 3 + 6, longueur * 0.6)
        teinte(cr, o.couleur)
        cr.set_line_width(o.epaisseur)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.move_to(ax, ay)
        cr.line_to(bx - math.cos(angle) * tete * 0.8, by - math.sin(angle) * tete * 0.8)
        cr.stroke()
        cr.move_to(bx, by)
        for ecart in (2.7, -2.7):
            cr.line_to(bx + math.cos(angle + ecart) * tete, by + math.sin(angle + ecart) * tete)
        cr.close_path()
        cr.fill()

    def _texte(self, cr, o, _dessous):
        if not o.texte:
            return
        x, y, l, h = boite(o)
        if o.fond:
            teinte(cr, o.fond)
            cr.rectangle(x, y, l, h)
            cr.fill()
        teinte(cr, o.couleur)
        # Tracé en courbes : mêmes places et même corps à tout zoom.
        cr.move_to(x + MARGE_X, y + MARGE_Y)
        PangoCairo.layout_path(cr, disposition(o))
        cr.fill()

    def composer(self, objets, region=None):
        """L'image aplatie (surface cairo), en entier ou pour la région (x, y, l, h)."""
        x, y, l, h = region or (0, 0, self.largeur, self.hauteur)
        surface = cairo.ImageSurface(cairo.FORMAT_RGB24, l, h)
        cr = cairo.Context(surface)
        cr.translate(-x, -y)
        cr.set_source_surface(self.fond, 0, 0)
        cr.paint()
        self.rendre(cr, objets)
        surface.flush()
        return surface

    def aplatir(self, objets):
        """L'image de sortie, à la taille de la vue (Pillow RGB)."""
        return image_de(self.composer(objets))


def surface_de(image):
    """Pillow RGB vers surface cairo, sans transformation de valeur."""
    donnees = bytearray(image.tobytes("raw", "BGRX"))
    return cairo.ImageSurface.create_for_data(donnees, cairo.FORMAT_RGB24, image.width, image.height, image.width * 4)


def image_de(surface):
    from PIL import Image

    surface.flush()
    taille = (surface.get_width(), surface.get_height())
    return Image.frombytes("RGB", taille, bytes(surface.get_data()), "raw", "BGRX", surface.get_stride())


# Prise à la souris

def _distance_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n)) if n else 0
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _dans_polygone(p, points):
    tours = 0
    for a, b in zip(points, points[1:] + points[:1]):
        cote = (b[0] - a[0]) * (p[1] - a[1]) - (p[0] - a[0]) * (b[1] - a[1])
        if a[1] <= p[1] < b[1] and cote > 0:
            tours += 1
        elif b[1] <= p[1] < a[1] and cote < 0:
            tours -= 1
    return tours != 0


def touche(o, p, tolerance):
    """Le point p prend-il l'objet ? Un cadre vide, une flèche, un trait : sur le trait seulement."""
    x, y, l, h = boite(o)
    marge = tolerance + (o.epaisseur / 2 if o.genre != "texte" else 0)
    if not (x - marge <= p[0] <= x + l + marge and y - marge <= p[1] <= y + h + marge):
        return False
    if o.genre == "texte":
        return True
    if o.genre == "cadre":
        if o.interieur != "vide":
            return True
        bord = o.epaisseur + tolerance
        return not (x + bord < p[0] < x + l - bord and y + bord < p[1] < y + h - bord)
    if any(_distance_segment(p, a, b) <= marge for a, b in zip(o.pts, o.pts[1:])):
        return True
    return o.genre == "dessin" and o.interieur != "vide" and _dans_polygone(p, o.pts)


def rempli(o):
    return o.genre in ("cadre", "dessin") and o.interieur != "vide"


def prise(o, p, echelle):
    """Le point p (image) permet-il de tirer l'objet ? Rempli ou flouté : par son bord seulement."""
    tolerance = 6 / echelle
    if not rempli(o):
        return touche(o, p, tolerance)
    trait = o.epaisseur if o.contour else 0
    bord = max(BORD / echelle, trait)
    if o.genre == "cadre":
        x, y, l, h = boite(o)
        if not (x - tolerance <= p[0] <= x + l + tolerance and y - tolerance <= p[1] <= y + h + tolerance):
            return False
        return not (x + bord < p[0] < x + l - bord and y + bord < p[1] < y + h - bord)
    return any(_distance_segment(p, a, b) <= bord for a, b in zip(o.pts, o.pts[1:] + o.pts[:1]))


def poignees(o, echelle):
    """Les poignées, en pixels d'écran depuis l'origine de l'image.

    Coins d'un cadre, écartés quand il fait moins de 34 px à l'écran ; bouts d'une flèche.
    """
    if o.genre == "fleche":
        return [(x * echelle, y * echelle) for x, y in o.pts]
    if o.genre != "cadre":
        return []
    x, y, l, h = (v * echelle for v in boite(o))
    m = 9 if min(l, h) < 34 else 0
    return [(x - m, y - m), (x + l + m, y - m), (x - m, y + h + m), (x + l + m, y + h + m)]


# Ce que les caches ôtent à la vue, dans le repère de la capture d'origine

def _trait_plein(points, epaisseur, x, y, l, h):
    """Masque (Pillow L) des pixels qu'un trait de cette épaisseur couvre entièrement."""
    from PIL import Image

    a8 = cairo.ImageSurface(cairo.FORMAT_A8, l, h)
    cr = cairo.Context(a8)
    cr.translate(-x, -y)
    cr.set_line_width(epaisseur)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    _chemin(cr, points)
    cr.stroke()
    a8.flush()
    forme = Image.frombytes("L", (l, h), bytes(a8.get_data()), "raw", "L", a8.get_stride())
    return forme.point([0] * 255 + [255])


def _masque_des_caches(etat, taille):
    """Masque (Pillow L) de ce qui est caché : flou, aplat de couleur, fond d'un texte, trait de dessin épais."""
    from PIL import Image

    vue, objets = etat
    masque = Image.new("L", taille, 0)
    for o in objets:
        if o.genre == "dessin":
            forme_pleine = o.interieur != "vide"
            epais = o.epaisseur if o.contour and o.epaisseur >= TRAIT_CACHE else 0
            if not (forme_pleine or epais) or len(o.pts) < 2:
                continue
            points = tuple(geometrie.vers_origine(vue, p) for p in o.pts)
            xs, ys = [p[0] for p in points], [p[1] for p in points]
            marge = epais // 2 + 1
            x, y = max(0, math.floor(min(xs)) - marge), max(0, math.floor(min(ys)) - marge)
            l = min(taille[0], math.ceil(max(xs)) + marge) - x
            h = min(taille[1], math.ceil(max(ys)) + marge) - y
            if l <= 0 or h <= 0:
                continue
            if forme_pleine:
                a8 = masque_plein(points, x, y, l, h)
                a8.flush()
                forme = Image.frombytes("L", (l, h), bytes(a8.get_data()), "raw", "L", a8.get_stride())
                masque.paste(255, (x, y), forme)
            if epais:
                masque.paste(255, (x, y), _trait_plein(points, epais, x, y, l, h))
            continue
        if o.genre == "cadre":
            x, y, l, h = boite(o)
            aplat = o.contour and o.epaisseur and 2 * o.epaisseur >= min(l, h)
            if o.interieur == "vide" and not aplat:
                continue
        elif o.genre == "texte" and o.fond and o.texte:
            x, y, l, h = boite(o)
        else:
            continue
        coins = geometrie.vers_origine(vue, (x, y)), geometrie.vers_origine(vue, (x + l, y + h))
        x0, x1 = sorted(math.floor(c[0]) for c in coins)
        y0, y1 = sorted(math.floor(c[1]) for c in coins)
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(taille[0], x1), min(taille[1], y1)
        if x1 > x0 and y1 > y0:
            masque.paste(255, (x0, y0, x1, y1))
    return masque


def devoile(ancien, nouveau, taille):
    """L'état nouveau montre-t-il un pixel que l'état ancien cachait ? taille : celle de la capture d'origine.

    Est caché ce que couvre un cache, et tout ce qu'un rognage a ôté.
    """
    from PIL import Image, ImageChops

    x, y, l, h = ancien[0][:4]
    cache = Image.new("L", taille, 255)
    cache.paste(_masque_des_caches(ancien, taille).crop((x, y, x + l, y + h)), (x, y))
    reste = ImageChops.subtract(cache, _masque_des_caches(nouveau, taille))
    x, y, l, h = nouveau[0][:4]
    return reste.crop((x, y, x + l, y + h)).getbbox() is not None
