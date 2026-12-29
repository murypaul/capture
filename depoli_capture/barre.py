"""Les deux barres de la retouche. Chaque commande a une place fixe : rien ne bouge d'un réglage à l'autre."""
import re

from gi.repository import Gdk, GLib, Gtk

from . import pictos, textes
from .reglages import COULEURS
from .style import classes

# Cases des réglages : couleur, curseur, intérieur ou style du texte, couleur ou grain.
CASES = (28, 152, 110, 152)
HAUTEUR = 36
UNE_LIGNE, DEUX_LIGNES = 47, 91     # sans le filet du bas


def _bouton(contenu, info=None, *noms):
    b = Gtk.Button(can_focus=False, valign=Gtk.Align.CENTER)
    b.add(contenu if isinstance(contenu, Gtk.Widget) else Gtk.Label(label=contenu))
    if info:
        b.set_tooltip_text(info)
    b.show_all()
    return classes(b, *noms)


def _picto(nom, info, action=None):
    b = _bouton(pictos.picto(nom), info, "picto")
    if action:
        b.connect("clicked", lambda _b: action())
    return b


def _marquer(widget, classe, oui):
    contexte = widget.get_style_context()
    (contexte.add_class if oui else contexte.remove_class)(classe)
    widget.queue_draw()


def _separateur():
    return classes(Gtk.Box(), "separateur")


def _panneau(ancre, contenu):
    panneau = classes(Gtk.Popover(relative_to=ancre, position=Gtk.PositionType.BOTTOM), "depoli")
    contenu.show_all()
    panneau.add(contenu)
    return panneau


class Palette:
    """Bouton de couleur et son nuancier."""

    def __init__(self, choisir):
        self.couleur = None
        self.anneau = False
        self.apercu = pictos.nuance(lambda: self.couleur, lambda: self.anneau)
        self.bouton = _bouton(self.apercu, None, "nuance")
        grille = Gtk.Grid(row_spacing=8, column_spacing=8)
        self.choix = []
        for i, (code, nom) in enumerate(zip((None,) + COULEURS, (textes.AUCUN,) + textes.COULEURS)):
            b = _bouton(pictos.nuance(lambda c=code: c), nom, "nuance")
            b.connect("clicked", lambda _b, c=code: (self.nuancier.popdown(), choisir(c)))
            grille.attach(b, i % 5, i // 5, 1, 1)
            self.choix.append(b)
        self.nuancier = _panneau(self.bouton, grille)
        self.choix[0].set_no_show_all(True)
        self.bouton.connect("clicked", lambda _b: self.nuancier.popup())

    def montrer(self, couleur, sans, titre, anneau=False):
        """sans : « aucun » est proposé. anneau : couleur d'un contour."""
        self.couleur, self.anneau = couleur, anneau
        self.bouton.set_tooltip_text(titre)
        self.choix[0].set_visible(sans)
        self.apercu.queue_draw()


def crans(nom, bas, haut):
    """Valeurs du curseur, à écart égal : de 1 en 1 d'abord, plus larges ensuite."""
    seuils = {"grain": (16, 32), "taille": (30, 40)}.get(nom)
    valeurs, v = [], bas
    while v <= haut:
        valeurs.append(v)
        v += 1 if not seuils or v < seuils[0] else 2 if v < seuils[1] else 4
    if valeurs[-1] != haut:
        valeurs.append(haut)
    return valeurs


class Curseur:
    """Curseur à crans, puis le nombre écrit et « px ». Molette et flèches : 1 en 1."""

    def __init__(self, nom, changer, lacher, rendre):
        """changer(v) pendant un geste ; lacher() à sa fin ; rendre() rend le clavier à l'image."""
        self.nom, self.changer, self.lacher, self.rendre = nom, changer, lacher, rendre
        self.crans, self.v, self.bas, self.haut = [0], 0, 0, 0
        self.muet = False
        self.attente = None
        self.boite = Gtk.EventBox(visible_window=False, valign=Gtk.Align.CENTER)
        ligne = Gtk.Box(spacing=3)
        self.echelle = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.echelle.set_draw_value(False)
        self.echelle.set_can_focus(False)
        self.echelle.set_size_request(96, -1)
        self.champ = Gtk.Entry(width_chars=3, max_width_chars=3, max_length=8, xalign=1, valign=Gtk.Align.CENTER)
        unite = classes(Gtk.Label(label=textes.UNITE), "discret")
        for w in (self.echelle, self.champ, unite):
            ligne.add(w)
        self.boite.add(ligne)
        ligne.show_all()
        self.boite.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)
        self.echelle.connect("value-changed", self._glisse)
        self.echelle.connect("button-release-event", self._lache_souris)
        for w in (self.boite, self.echelle, self.champ):
            w.connect("scroll-event", self._molette)
        self.champ.connect("key-press-event", self._touche)
        self.champ.connect("focus-out-event", self._quitte)

    def montrer(self, valeur, bas, haut, titre):
        self.muet = True
        if (bas, haut) != (self.bas, self.haut):
            self.bas, self.haut = bas, haut
            self.crans = crans(self.nom, bas, haut)
            self.echelle.set_range(0, len(self.crans) - 1)
        if valeur != self.v or not self.champ.has_focus():
            self.champ.set_text(str(valeur))
        self.v = valeur
        position = min(range(len(self.crans)), key=lambda i: abs(self.crans[i] - valeur))
        if self.crans[int(round(self.echelle.get_value()))] != valeur:
            self.echelle.set_value(position)
        self.muet = False
        self.echelle.set_tooltip_text(titre)
        self.champ.set_tooltip_text(titre)

    def _mettre(self, v):
        v = max(self.bas, min(self.haut, int(round(v))))
        if v != self.v:
            self.changer(v)

    def _glisse(self, echelle):
        if not self.muet:
            self._mettre(self.crans[int(round(echelle.get_value()))])

    def _lache_souris(self, *_):
        GLib.idle_add(self._fin)
        return False                # GTK doit voir le relâchement, sinon le curseur reste saisi

    def _fin(self):
        if self.attente:
            GLib.source_remove(self.attente)
            self.attente = None
        self.lacher()
        return False

    def _pas(self, d):
        self._mettre(self.v + d)
        if self.attente:
            GLib.source_remove(self.attente)
        self.attente = GLib.timeout_add(600, self._repos)

    def _repos(self):
        self.attente = None
        self.lacher()
        return False

    def _molette(self, _w, ev):
        if ev.direction == Gdk.ScrollDirection.SMOOTH:
            d = -ev.get_scroll_deltas()[2]
        else:
            d = {Gdk.ScrollDirection.UP: 1, Gdk.ScrollDirection.DOWN: -1}.get(ev.direction, 0)
        if d:
            self._pas(1 if d > 0 else -1)
        return True

    def _lire(self):
        """Autre chose qu'un nombre est ignoré ; hors bornes, la borne."""
        m = re.match(r"\s*(-?\d+(?:[.,]\d*)?)", self.champ.get_text())
        if m:
            self._mettre(float(m.group(1).replace(",", ".")))
            self.lacher()
        self.champ.set_text(str(self.v))

    def _touche(self, _w, ev):
        d = {Gdk.KEY_Up: 1, Gdk.KEY_Right: 1, Gdk.KEY_Down: -1, Gdk.KEY_Left: -1,
             Gdk.KEY_Page_Up: 10, Gdk.KEY_Page_Down: -10}.get(ev.keyval)
        if d and ev.keyval not in (Gdk.KEY_Left, Gdk.KEY_Right):
            self._pas(d)
            self.champ.select_region(0, -1)
        elif ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._lire()
            self.rendre()
        elif ev.keyval == Gdk.KEY_Escape:
            self.champ.set_text(str(self.v))
            self.rendre()
        else:
            return False
        return True

    def _quitte(self, *_):
        if self.champ.get_text() != str(self.v):
            self._lire()
        return False


class BarreHaute(Gtk.Box):
    """Outils, réglages, Enregistrer, Copier : sur une ligne, ou les réglages sous les outils."""

    def __init__(self, actions):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        classes(self, "barre", "haut")
        self.actions = actions
        self.commandes = {}
        self.etroit = False
        self.ligne = Gtk.Box(spacing=1)
        self.seconde = Gtk.Box()
        self.pack_start(self.ligne, True, True, 0)
        self.pack_start(self.seconde, True, True, 0)

        self.outils = {}
        for nom, info in (("cadre", textes.CADRE), ("fleche", textes.FLECHE),
                          ("texte", textes.TEXTE), ("dessin", textes.DESSIN)):
            b = _picto(nom, info, lambda n=nom: actions.outil(n))
            self.ligne.pack_start(b, False, False, 0)
            self.outils[nom] = self.commandes[nom] = b
        self.separateur = _separateur()
        self.ligne.pack_start(self.separateur, False, False, 0)

        self.reglages = Gtk.Box(spacing=3, valign=Gtk.Align.CENTER)
        self.ligne.pack_start(self.reglages, False, False, 0)
        cases = []
        for largeur in CASES:
            case = Gtk.Box(valign=Gtk.Align.CENTER, spacing=1)
            case.set_size_request(largeur, HAUTEUR)
            self.reglages.pack_start(case, False, False, 0)
            cases.append(case)

        def dans(case, widget, nom):
            widget.set_valign(Gtk.Align.CENTER)
            cases[case].add(widget)
            self.commandes[nom] = widget

        self.trait = Palette(lambda c: actions.regler(self.cle_trait, c))
        dans(0, self.trait.bouton, "trait")
        self.epaisseur = Curseur("epaisseur", lambda v: actions.regler("epaisseur", v, True), actions.lacher,
                                 actions.rendre_clavier)
        dans(1, self.epaisseur.boite, "epaisseur")
        self.taille = Curseur("taille", lambda v: actions.regler("taille", v, True), actions.lacher,
                                 actions.rendre_clavier)
        dans(1, self.taille.boite, "taille")

        self.segments = classes(Gtk.Box(), "segments")
        self.interieurs = {}
        for code in ("vide", "couleur", "flou"):
            b = _picto(code, textes.INTERIEURS[code], lambda c=code: actions.regler("interieur", c))
            self.segments.add(b)
            self.interieurs[code] = self.commandes[code] = b
        dans(2, self.segments, "segments")

        self.gras = _bouton(textes.GRAS, textes.GRAS_INFO, "picto", "gras")
        self.italique = _bouton(textes.ITALIQUE, textes.ITALIQUE_INFO, "picto", "italique")
        self.police = _bouton(textes.POLICE, textes.POLICE_INFO)
        self.police.set_size_request(38, -1)
        self.gras.connect("clicked", lambda _b: actions.basculer("gras"))
        self.italique.connect("clicked", lambda _b: actions.basculer("italique"))
        liste = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.polices = {}
        for code, nom in textes.POLICES.items():
            b = _bouton(nom, None, f"police-{code}")
            b.connect("clicked", lambda _b, c=code: (self.menu_police.popdown(), actions.regler("police", c)))
            liste.add(b)
            self.polices[code] = b
        self.menu_police = _panneau(self.police, liste)
        self.police.connect("clicked", lambda _b: self.menu_police.popup())
        for nom, b in (("gras", self.gras), ("italique", self.italique), ("police", self.police)):
            dans(2, b, nom)

        self.remplissage = Palette(self._choisir_remplissage)
        dans(3, self.remplissage.bouton, "remplissage")
        self.grain = Curseur("grain", lambda v: actions.regler("grain", v, True), actions.lacher,
                                 actions.rendre_clavier)
        dans(3, self.grain.boite, "grain")

        self.copier = _bouton(textes.COPIER, textes.COPIER_RACCOURCI, "actif")
        self.copier.set_size_request(70, -1)
        self.enregistrer = _bouton(textes.ENREGISTRER, textes.ENREGISTRER_RACCOURCI, "plein")
        self.enregistrer.set_size_request(98, -1)
        self.copier.connect("clicked", lambda _b: actions.copier())
        self.enregistrer.connect("clicked", lambda _b: actions.enregistrer())
        self.ligne.pack_end(self.copier, False, False, 0)
        self.ligne.pack_end(self.enregistrer, False, False, 4)
        self.commandes.update(copier=self.copier, enregistrer=self.enregistrer)

        self.cle_trait = self.cle_remplissage = "contour"
        self.show_all()
        self.separateur.set_no_show_all(True)
        self.seconde.set_no_show_all(True)
        self.disposer(False)

    def disposer(self, etroit):
        """etroit : les réglages passent sur une deuxième ligne, sous les outils."""
        self.etroit = etroit
        ancien = self.reglages.get_parent()
        nouveau = self.seconde if etroit else self.ligne
        if ancien is not nouveau:
            ancien.remove(self.reglages)
            nouveau.pack_start(self.reglages, False, False, 0)
            if not etroit:      # juste après le séparateur des outils
                self.ligne.reorder_child(self.reglages, len(self.outils) + 1)
        self.separateur.set_visible(not etroit)
        self.seconde.set_visible(etroit)
        self.set_size_request(-1, DEUX_LIGNES if etroit else UNE_LIGNE)

    def _choisir_remplissage(self, couleur):
        self.actions.regler(self.cle_remplissage, couleur)

    def panneaux(self):
        return [self.trait.nuancier, self.remplissage.nuancier, self.menu_police]

    def actualiser(self, editeur):
        outil = editeur.outil
        for nom, b in self.outils.items():
            _marquer(b, "actif", nom == outil)
        forme, texte, rogne = outil in ("cadre", "dessin"), outil == "texte", outil == "rogner"
        interieur = editeur.valeur("interieur") if forme else None

        self.trait.bouton.set_visible(not rogne)
        self.cle_trait = "contour" if forme else "couleur"
        if not rogne:
            self.trait.montrer(editeur.valeur(self.cle_trait), forme and interieur != "vide",
                               textes.CONTOUR if forme else textes.COULEUR, forme)

        self.taille.boite.set_visible(texte)
        if texte:
            self.taille.montrer(editeur.valeur("taille"), 10, 72, textes.TAILLE)
        self.epaisseur.boite.set_visible(not texte and not rogne)
        if not texte and not rogne:
            self.epaisseur.montrer(editeur.valeur("epaisseur"), editeur.epaisseur_minimale(), 20, textes.EPAISSEUR)

        self.segments.set_visible(forme)
        for code, b in self.interieurs.items():
            _marquer(b, "actif", code == interieur)

        for b in (self.gras, self.italique, self.police):
            b.set_visible(texte)
        if texte:
            _marquer(self.gras, "actif", bool(editeur.valeur("gras")))
            _marquer(self.italique, "actif", bool(editeur.valeur("italique")))
            police = editeur.valeur("police")
            for code, b in self.polices.items():
                _marquer(self.police, f"police-{code}", code == police)
                _marquer(b, "actif", code == police)

        couleur = forme and interieur == "couleur"
        self.remplissage.bouton.set_visible(couleur or texte)
        if couleur:
            self.cle_remplissage = "remplissage"
            self.remplissage.montrer(editeur.valeur("remplissage"), False, textes.INTERIEUR)
        elif texte:
            self.cle_remplissage = "fond"
            self.remplissage.montrer(editeur.valeur("fond"), True, textes.FOND)
        self.grain.boite.set_visible(forme and interieur == "flou")
        if forme and interieur == "flou":
            self.grain.montrer(editeur.valeur("grain"), 4, 64, textes.GRAIN)


class BarreBasse(Gtk.Box):
    """Zoom, rotations, miroirs, rognage, annulation ; format à droite."""

    def __init__(self, actions):
        super().__init__(spacing=2)
        classes(self, "barre", "bas")
        self.actions = actions
        self.commandes = {}

        def ajouter(nom, widget):
            self.pack_start(widget, False, False, 0)
            self.commandes[nom] = widget

        un = _bouton(textes.UN_POUR_UN, textes.UN_POUR_UN_INFO, "picto")
        un.connect("clicked", lambda _b: actions.taille_reelle())
        ajouter("un", un)
        ajouter("entiere", _picto("entiere", textes.ENTIERE, actions.image_entiere))
        self.zoom = classes(Gtk.Label(xalign=1), "discret")
        self.zoom.set_size_request(46, -1)
        ajouter("zoom", self.zoom)
        self.pack_start(_separateur(), False, False, 0)
        for nom, info in (("gauche", textes.GAUCHE), ("droite", textes.DROITE),
                          ("miroir_h", textes.MIROIR_H), ("miroir_v", textes.MIROIR_V)):
            ajouter(nom, _picto(nom, info, lambda n=nom: actions.transformer(n)))
        self.rogner = _picto("rogner", textes.ROGNER, lambda: actions.outil("rogner"))
        ajouter("rogner", self.rogner)
        self.pack_start(_separateur(), False, False, 0)
        self.annuler = _picto("annuler", textes.ANNULER, actions.annuler)
        self.retablir = _picto("retablir", textes.RETABLIR, actions.retablir)
        ajouter("annuler", self.annuler)
        ajouter("retablir", self.retablir)

        self.format = _bouton(textes.PNG, textes.FORMAT)
        self.format.set_size_request(70, -1)
        self.pack_end(self.format, False, False, 0)
        self.commandes["format"] = self.format
        self._menu_format()
        self.show_all()

    def _menu_format(self):
        boite = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        segments = classes(Gtk.Box(halign=Gtk.Align.CENTER), "segments")
        self.formats = {}
        for code, nom in (("png", textes.PNG), ("jpeg", textes.JPEG)):
            b = _bouton(nom)
            b.connect("clicked", lambda _b, c=code: self.actions.format(c))
            segments.add(b)
            self.formats[code] = b
        boite.add(segments)
        self.ligne_qualite = Gtk.Box(spacing=6)
        self.ligne_qualite.add(classes(Gtk.Label(label=textes.QUALITE), "discret"))
        self.qualite = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 50, 100, 1)
        self.qualite.set_draw_value(False)
        self.qualite.set_can_focus(False)
        self.qualite.set_size_request(100, -1)
        self.valeur_qualite = Gtk.Label(width_chars=3)
        self.qualite.connect("value-changed", lambda e: self.actions.qualite(int(round(e.get_value()))))
        self.ligne_qualite.add(self.qualite)
        self.ligne_qualite.add(self.valeur_qualite)
        boite.add(self.ligne_qualite)
        self.menu_format = _panneau(self.format, boite)
        self.menu_format.set_position(Gtk.PositionType.TOP)
        self.format.connect("clicked", lambda _b: self.menu_format.popup())

    def panneaux(self):
        return [self.menu_format]

    def actualiser(self, editeur):
        _marquer(self.rogner, "actif", editeur.outil == "rogner")
        self.annuler.set_sensitive(editeur.peut_annuler)
        self.retablir.set_sensitive(editeur.peut_retablir)
        format_, qualite = editeur.reglages["format"], editeur.reglages["qualite"]
        texte = textes.PNG if format_ == "png" else textes.JPEG_QUALITE.format(qualite)
        self.format.get_child().set_text(texte)
        for code, b in self.formats.items():
            _marquer(b, "actif", code == format_)
        self.ligne_qualite.set_sensitive(format_ == "jpeg")
        self.valeur_qualite.set_text(str(qualite))
        if int(round(self.qualite.get_value())) != qualite:
            self.qualite.set_value(qualite)
