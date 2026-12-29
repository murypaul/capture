"""La fenêtre de retouche : affichage, zoom, clavier, souris, presse-papiers qui suit."""
import math
import os

import cairo
from gi.repository import Gdk, GLib, Gtk

from . import geometrie, objets as ob, reglages, sortie, style, textes, trace
from .barre import BarreBasse, BarreHaute
from .editeur import Editeur

MINIMUM = (470, 300)
LARGE = 830             # en dessous, les réglages passent sur une deuxième ligne
PART = 0.85             # part de l'écran au plus, à l'ouverture
MARGE = 12              # de chaque côté de l'image entière
RESTE = 40              # pixels d'image toujours visibles quand on la déplace
ZOOMS = (0.1, 16.0)
PAS = 1.25
FOND = (0x1e / 255,) * 3
CONFIRMATION = 1500
TOUCHES_SAISIE = ("BackSpace", "Delete", "Left", "Right", "Up", "Down", "Home", "End")
OUTILS = {Gdk.KEY_c: "cadre", Gdk.KEY_f: "fleche", Gdk.KEY_t: "texte", Gdk.KEY_d: "dessin", Gdk.KEY_x: "rogner"}
FLECHES = {Gdk.KEY_Left: (-1, 0), Gdk.KEY_Right: (1, 0), Gdk.KEY_Up: (0, -1), Gdk.KEY_Down: (0, 1)}
UN = (Gdk.KEY_1, Gdk.KEY_KP_1, Gdk.KEY_ampersand, Gdk.KEY_KP_End)
ZERO = (Gdk.KEY_0, Gdk.KEY_KP_0, Gdk.KEY_agrave, Gdk.KEY_KP_Insert)
PLUS = (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add)
MOINS = (Gdk.KEY_minus, Gdk.KEY_KP_Subtract)


class Retouche(Gtk.Window):
    def __init__(self, image, facteur, presse, suit, brut, fermee):
        """image : capture d'origine (Pillow RGB).

        suit : le presse-papiers contient cette capture et doit suivre ses modifications.
        brut : (chemin, octets) du fichier où la capture brute a été écrite, ou None.
        fermee(fenetre) : appelé une fois.
        """
        super().__init__(title=textes.NOM)
        style.poser()
        style.classes(self, "depoli")
        self.original, self.s, self.presse, self.fermee = image, facteur, presse, fermee
        self.lus = reglages.lire()
        self.editeur = Editeur(image.width, image.height, dict(self.lus))
        self._rendus = {}
        self.offert = self.editeur.etat() if suit else None
        self.enregistre = self.editeur.etat() if brut else None
        self.brut = brut
        self._jugement = None
        self._curseur = "crosshair"
        presse.perte = self._presse_perdue
        self.dialogue = None
        self.close_ = False
        self.auto, self.zo, self.ox, self.oy = True, 1.0, 0.0, 0.0
        self._vue_affichee = self.editeur.vue
        self._reduit = None
        self._taille = None
        self.pan = self.souris = None
        self.espace = False
        self._attente = self._retour = None

        self.haute, self.basse = BarreHaute(self), BarreBasse(self)
        self.toile = Gtk.DrawingArea(can_focus=True)
        self.toile.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                              | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK
                              | Gdk.EventMask.SMOOTH_SCROLL_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        boite = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        # La fenêtre descend sous la largeur d'une seule ligne : la barre passe alors à deux lignes.
        cadre = Gtk.ScrolledWindow(can_focus=False)
        cadre.set_policy(Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.NEVER)
        cadre.add(self.haute)
        boite.pack_start(cadre, False, False, 0)
        boite.pack_start(self.toile, True, True, 0)
        boite.pack_start(self.basse, False, False, 0)
        self.add(boite)
        for signal, fonction in (("draw", self._dessiner), ("button-press-event", self._appui),
                                 ("motion-notify-event", self._mouvement), ("button-release-event", self._relache),
                                 ("scroll-event", self._molette), ("size-allocate", self._redimensionnee),
                                 ("grab-broken-event", self._interrompu), ("leave-notify-event", self._sortie)):
            self.toile.connect(signal, fonction)
        self.connect("key-press-event", self._clavier)
        self.connect("key-release-event", self._touche_lachee)
        self.connect("focus-out-event", self._interrompu)
        self.connect("delete-event", lambda *_: self.demander_fermeture() or True)
        self.saisisseur = Gtk.IMMulticontext()
        self.saisisseur.connect("commit", self._saisi)
        self.toile.connect("realize", self._realisee)

    def _realisee(self, toile):
        self.saisisseur.set_client_window(toile.get_window())
        toile.get_window().set_cursor(Gdk.Cursor.new_from_name(self.get_display(), "crosshair"))
        toile.get_window().set_event_compression(False)     # tous les points de la souris, sinon le dessin est anguleux

    def ouvrir(self, libre, instant=Gdk.CURRENT_TIME):
        """libre : zone de travail de l'écran de la capture. La fenêtre n'est ni agrandie ni en plein écran."""
        x, y, el, eh = libre
        l = math.ceil(self.editeur.largeur / self.s) + 2 * MARGE
        largeur = max(MINIMUM[0], min(l, int(el * PART)))
        # Les barres prennent leur forme avant que la fenêtre ne se mesure : un réglage caché ne l'élargit pas.
        self.get_child().show_all()
        self.haute.disposer(largeur < LARGE)
        self.haute.actualiser(self.editeur)
        self.basse.actualiser(self.editeur)
        barres = self.haute.get_preferred_height()[0] + self.basse.get_preferred_height()[0]
        h = math.ceil(self.editeur.hauteur / self.s) + 2 * MARGE + barres
        hauteur = max(MINIMUM[1], min(h, int(eh * PART)))
        self.set_size_request(*MINIMUM)
        self.set_default_size(largeur, hauteur)
        self.move(x + max(0, (el - largeur) // 2), y + max(0, (eh - hauteur) // 2))
        self.toile.grab_focus()         # avant l'affichage : sinon GTK le donne à un nombre
        self.show()
        self.toile.grab_focus()
        self.rafraichir()
        self.present_with_time(instant)
        self.saisisseur.focus_in()
        trace("retouche", largeur, hauteur)

    def rendre_clavier(self):
        self.toile.grab_focus()

    # Rendu et vue

    @property
    def rendu(self):
        return self._rendu_de(self.editeur.vue)

    def _rendu_de(self, vue):
        if vue not in self._rendus:
            if len(self._rendus) > 2:
                self._rendus.clear()
            self._rendus[vue] = ob.Rendu(geometrie.image(self.original, vue))
        return self._rendus[vue]

    def _toile(self):
        return max(1, self.toile.get_allocated_width()), max(1, self.toile.get_allocated_height())

    def _ajuste(self):
        """Le zoom de l'image entière ; une petite capture est agrandie d'un facteur entier."""
        al, ah = self._toile()
        L, H, s = self.editeur.largeur, self.editeur.hauteur, self.s
        k = min(max(1, al - 2 * MARGE) * s / L, max(1, ah - 2 * MARGE) * s / H)
        if k < 1:
            return k
        if L >= 400 or H >= 300:
            return 1.0
        return max(1, min(8, math.floor(k * 0.6)))

    def placer(self):
        """(x, y de l'image dans la toile ; pixels logiques par pixel d'image)."""
        al, ah = self._toile()
        if self.auto:
            self.zo = self._ajuste()
            z = self.zo / self.s
            self.ox = int((al - self.editeur.largeur * z) / 2 * self.s) / self.s
            self.oy = int((ah - self.editeur.hauteur * z) / 2 * self.s) / self.s
        return self.ox, self.oy, self.zo / self.s

    def _borner(self):
        al, ah = self._toile()
        z = self.zo / self.s
        l, h = self.editeur.largeur * z, self.editeur.hauteur * z
        ml, mh = min(RESTE, l), min(RESTE, h)
        self.ox = int(min(al - ml, max(ml - l, self.ox)) * self.s) / self.s
        self.oy = int(min(ah - mh, max(mh - h, self.oy)) * self.s) / self.s

    def _afficher_zoom(self):
        self.placer()
        self.basse.zoom.set_text(textes.POUR_CENT.format(round(self.zo * 100)))
        self.toile.queue_draw()
        return False

    def zoomer(self, facteur, point=None):
        """Autour du point visé (pixels de la toile), sinon du centre."""
        self.placer()
        al, ah = self._toile()
        px, py = point or (al / 2, ah / 2)
        z = self.zo / self.s
        ix, iy = (px - self.ox) / z, (py - self.oy) / z
        nouveau = min(ZOOMS[1], max(min(ZOOMS[0], self._ajuste()), self.zo * facteur))
        if (self.zo - 1) * (nouveau - 1) < -1e-9:
            nouveau = 1.0
        self.auto, self.zo = False, nouveau
        self.ox, self.oy = px - ix * nouveau / self.s, py - iy * nouveau / self.s
        self._borner()
        self._afficher_zoom()

    def taille_reelle(self, point=None):
        self.placer()
        self.zoomer(1 / self.zo, point)

    def image_entiere(self):
        self.auto = True
        self._afficher_zoom()

    def deplacer(self, dx, dy):
        self.placer()
        self.auto = False
        self.ox += dx
        self.oy += dy
        self._borner()
        self._afficher_zoom()

    def _redimensionnee(self, _w, allocation):
        ancienne, self._taille = self._taille, (allocation.width, allocation.height)
        if ancienne and not self.auto:          # le point au centre reste au centre
            self.ox += (allocation.width - ancienne[0]) / 2
            self.oy += (allocation.height - ancienne[1]) / 2
            self._borner()
        GLib.idle_add(self._disposer)

    def _disposer(self):
        if not self.close_:
            etroit = self._taille[0] < LARGE
            if etroit != self.haute.etroit:
                self.haute.disposer(etroit)
            self._afficher_zoom()
        return False

    def rafraichir(self, plus_tard=False):
        if self.editeur.vue != self._vue_affichee:
            self._vue_affichee = self.editeur.vue
            self.auto = True
        if plus_tard:       # curseur qu'on tire : le presse-papiers attend l'arrêt
            if self._attente:
                GLib.source_remove(self._attente)
            self._attente = GLib.timeout_add(150, self._suivre_apres)
        else:
            self.synchroniser()
        self.haute.actualiser(self.editeur)
        self.basse.actualiser(self.editeur)
        self.set_title(textes.TITRE_RETOUCHE.format(self.editeur.largeur, self.editeur.hauteur))
        self._bouton_copier()
        self._afficher_zoom()

    def _fond(self, cr, z):
        """La capture réduite à l'échelle de l'écran, gardée tant qu'elle convient."""
        k = z * self.s
        taille = (max(1, round(self.editeur.largeur * k)), max(1, round(self.editeur.hauteur * k)))
        if self._reduit is None or self._reduit[0] != (taille, self.editeur.vue):
            surface = cairo.ImageSurface(cairo.FORMAT_RGB24, *taille)
            c = cairo.Context(surface)
            c.scale(taille[0] / self.editeur.largeur, taille[1] / self.editeur.hauteur)
            c.set_source_surface(self.rendu.fond, 0, 0)
            c.get_source().set_filter(cairo.FILTER_GOOD)
            c.get_source().set_extend(cairo.EXTEND_PAD)
            c.paint()
            self._reduit = ((taille, self.editeur.vue), surface)
        cr.save()
        cr.scale(self.editeur.largeur / taille[0], self.editeur.hauteur / taille[1])
        cr.set_source_surface(self._reduit[1], 0, 0)
        cr.paint()
        cr.restore()

    def _dessiner(self, _w, cr):
        cr.set_source_rgb(*FOND)
        cr.paint()
        ox, oy, z = self.placer()
        e = self.editeur
        al, ah = self._toile()
        cr.save()
        cr.translate(ox, oy)
        cr.scale(z, z)
        cr.rectangle(0, 0, e.largeur, e.hauteur)
        cr.clip()
        if self.zo >= 1:        # les pixels de la sortie, au plus proche voisin
            x0, y0 = max(0, math.floor(-ox / z)), max(0, math.floor(-oy / z))
            x1, y1 = min(e.largeur, math.ceil((al - ox) / z)), min(e.hauteur, math.ceil((ah - oy) / z))
            if x1 > x0 and y1 > y0:
                cr.set_source_surface(self.rendu.composer(e.visibles(), (x0, y0, x1 - x0, y1 - y0)), x0, y0)
                cr.get_source().set_filter(cairo.FILTER_NEAREST)
                cr.paint()
        else:
            self._fond(cr, z)
            self.rendu.rendre(cr, e.visibles())
        cr.restore()
        self._reperes(cr, ox, oy, z)
        return True

    def _reperes(self, cr, ox, oy, z):
        """Rognage, sélection, poignées et curseur de saisie : à l'écran seulement."""
        e = self.editeur
        rect = e.rognage()
        if rect:
            x, y, l, h = (ox + rect[0] * z, oy + rect[1] * z, rect[2] * z, rect[3] * z)
            al, ah = self._toile()
            cr.set_source_rgba(0, 0, 0, 0.65)
            cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
            cr.rectangle(0, 0, al, ah)
            cr.rectangle(x, y, l, h)
            cr.fill()
            cr.set_source_rgb(0.93, 0.93, 0.93)
            cr.set_line_width(1)
            cr.rectangle(x - 0.5, y - 0.5, l + 1, h + 1)
            cr.stroke()
            texte = textes.DIMENSIONS.format(rect[2], rect[3])
            cr.select_font_face("DejaVu Sans")
            cr.set_font_size(12)
            large = cr.text_extents(texte).x_advance + 12
            cr.set_source_rgb(0.149, 0.149, 0.149)
            cr.rectangle(x, max(0, y - 24), large, 20)
            cr.fill()
            cr.set_source_rgb(0.93, 0.93, 0.93)
            cr.move_to(x + 6, max(0, y - 24) + 14)
            cr.show_text(texte)
        o = e.choisi
        if o is None:
            return
        x, y, l, h = ob.boite(o)
        cr.set_line_width(1)
        for couleur, decalage in ((0.15, 0), (0.62, 4)):
            cr.set_source_rgb(couleur, couleur, couleur)
            cr.set_dash([4, 4], decalage)
            cr.rectangle(int(ox + x * z) - 3.5, int(oy + y * z) - 3.5, round(l * z) + 7, round(h * z) + 7)
            cr.stroke()
        cr.set_dash([])
        if e.saisie is None:
            for px, py in ob.poignees(o, z):
                cr.rectangle(int(ox + px) - 3.5, int(oy + py) - 3.5, 7, 7)
                cr.set_source_rgb(0.93, 0.93, 0.93)
                cr.fill_preserve()
                cr.set_source_rgb(0.15, 0.15, 0.15)
                cr.stroke()
        else:
            d = ob.disposition(o)
            fort, _ = d.get_cursor_pos(len(o.texte[:e.curseur].encode()))
            px = ox + (x + ob.MARGE_X + fort.x / 1024) * z
            py = oy + (y + ob.MARGE_Y + fort.y / 1024) * z
            for couleur, dx in ((0.1, 0.5), (0.95, 1.5)):
                cr.set_source_rgb(couleur, couleur, couleur)
                cr.move_to(int(px) + dx, py)
                cr.line_to(int(px) + dx, py + fort.height / 1024 * z)
                cr.stroke()

    # Souris

    def _image(self, ev):
        ox, oy, z = self.placer()
        return ((ev.x - ox) / z, (ev.y - oy) / z), z

    def _appui(self, _w, ev):
        e = self.editeur
        self.toile.grab_focus()
        if ev.type == Gdk.EventType.BUTTON_PRESS and (ev.button == 2 or (ev.button == 1 and self.espace)):
            if not e.geste:
                self.placer()
                self.pan = (ev.x, ev.y)
            return True
        if ev.button != 1 or self.pan or ev.type not in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType._2BUTTON_PRESS):
            return True
        p, echelle = self._image(ev)
        double = ev.type == Gdk.EventType._2BUTTON_PRESS
        e.appuyer(p, echelle, double)
        if e.saisie is not None:
            o = e.choisi
            x, y, l, h = ob.boite(o)
            if not double and x <= p[0] <= x + l and y <= p[1] <= y + h:
                _, index, reste = ob.disposition(o).xy_to_index(int((p[0] - x - ob.MARGE_X) * 1024),
                                                               int((p[1] - y - ob.MARGE_Y) * 1024))
                e.curseur = len(o.texte.encode()[:index].decode()) + reste
            self.saisisseur.reset()
        self.rafraichir()
        return True

    def _mouvement(self, _w, ev):
        self.souris = (ev.x, ev.y)
        if self.pan:
            dx, dy = ev.x - self.pan[0], ev.y - self.pan[1]
            self.pan = (ev.x, ev.y)
            self.deplacer(dx, dy)
        elif self.editeur.geste:
            p, _ = self._image(ev)
            self.editeur.bouger(p, bool(ev.state & Gdk.ModifierType.SHIFT_MASK))
            self.toile.queue_draw()
        else:
            p, echelle = self._image(ev)
            self._montrer_curseur("move" if self.editeur.deplacable(p, echelle) else "crosshair")
        return True

    def _montrer_curseur(self, nom):
        if nom != self._curseur:
            self._curseur = nom
            self.toile.get_window().set_cursor(Gdk.Cursor.new_from_name(self.get_display(), nom))

    def _relache(self, _w, ev):
        if self.pan and ev.button in (1, 2):
            self.pan = None
        elif ev.button == 1 and self.editeur.geste:
            p, _ = self._image(ev)
            self.editeur.relacher(p, bool(ev.state & Gdk.ModifierType.SHIFT_MASK))
            self.rafraichir()
        return True

    def _sortie(self, *_):
        self.souris = None

    def _molette(self, _w, ev):
        if ev.direction == Gdk.ScrollDirection.SMOOTH:
            cran = max(-1.0, min(1.0, -ev.get_scroll_deltas()[2]))
        else:
            cran = {Gdk.ScrollDirection.UP: 1, Gdk.ScrollDirection.DOWN: -1}.get(ev.direction, 0)
        if cran:
            self.zoomer(PAS ** cran, (ev.x, ev.y))
        return True

    def _interrompu(self, *_):
        """Clavier ou souris perdus : le geste en cours est abandonné, Espace n'est plus tenu."""
        self.espace, self.pan = False, None
        if self.editeur.interrompre():
            self.rafraichir()
        return False

    # Clavier

    def _saisi(self, _contexte, texte):
        if self.editeur.saisie is not None:
            self.editeur.inserer(texte)
            self.rafraichir()

    def _touche_lachee(self, _w, ev):
        if ev.keyval == Gdk.KEY_space:
            self.espace = False
        if isinstance(self.get_focus(), Gtk.Entry):
            return False
        return self.editeur.saisie is not None and self.saisisseur.filter_keypress(ev)

    def _clavier(self, _w, ev):
        if isinstance(self.get_focus(), Gtk.Entry):
            return False                                # le nombre qu'on écrit ne déclenche rien
        e = self.editeur
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        maj = bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
        touche = Gdk.keyval_to_lower(ev.keyval)       # Verr. Maj sans effet
        entree = ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter)
        echap = ev.keyval == Gdk.KEY_Escape
        if echap:
            ouverts = [p for p in self.haute.panneaux() + self.basse.panneaux() if p.get_visible()]
            if ouverts:
                for p in ouverts:
                    p.popdown()
                return True
        if e.geste or self.pan:                       # les autres commandes attendent la fin du geste
            if echap:
                self._interrompu()
            return True
        if ctrl and touche == Gdk.KEY_z:
            self.retablir() if maj else self.annuler()
        elif ctrl and touche == Gdk.KEY_s:
            self.enregistrer()
        elif ctrl and touche == Gdk.KEY_c:
            self.copier()
        elif ctrl and ev.keyval in ZERO:
            self.image_entiere()
        elif ctrl and touche in (Gdk.KEY_b, Gdk.KEY_i):
            if e.outil == "texte":
                self.basculer("gras" if touche == Gdk.KEY_b else "italique")
        elif e.saisie is not None:
            nom = Gdk.keyval_name(ev.keyval).replace("KP_", "")
            if echap:
                e.terminer_saisie()
            elif ctrl and touche == Gdk.KEY_v:
                colle = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text()
                if colle and e.saisie is not None:
                    e.inserer(colle.replace("\r\n", "\n").replace("\r", "\n"))
            elif self.saisisseur.filter_keypress(ev):
                pass
            elif entree:
                e.inserer("\n")
            elif nom in TOUCHES_SAISIE:
                e.touche_saisie(nom)
            self.rafraichir()
        elif ev.keyval in FLECHES:
            dx, dy = FLECHES[ev.keyval]
            if maj:
                self.deplacer(-80 * dx, -80 * dy)
            elif e.selection is not None:
                pas = 10 if ctrl else 1
                e.pousser(dx * pas, dy * pas)
                self.rafraichir(plus_tard=True)
        elif echap:
            if e.abandonner():
                self.rafraichir()
            else:
                self.demander_fermeture()
        elif entree:
            self.copier()
        elif ctrl:
            return False
        elif ev.keyval == Gdk.KEY_space:
            self.espace = True
        elif ev.keyval in (Gdk.KEY_Delete, Gdk.KEY_KP_Delete, Gdk.KEY_BackSpace):
            e.supprimer()
            self.rafraichir()
        elif touche in OUTILS:
            self.outil(OUTILS[touche])
        elif touche == Gdk.KEY_r:
            self.transformer("gauche" if maj else "droite")
        elif touche in (Gdk.KEY_h, Gdk.KEY_v):
            self.transformer("miroir_h" if touche == Gdk.KEY_h else "miroir_v")
        elif ev.keyval in UN:
            self.taille_reelle(self.souris)
        elif ev.keyval in ZERO:
            self.image_entiere()
        elif ev.keyval in PLUS:
            self.zoomer(PAS)
        elif ev.keyval in MOINS:
            self.zoomer(1 / PAS)
        else:
            return False
        return True

    # Actions des barres

    def outil(self, nom):
        self.editeur.choisir_outil(nom)
        self.rafraichir()

    def transformer(self, operation):
        self.editeur.transformer(operation)
        self.rafraichir()

    def regler(self, nom, valeur, continu=False):
        self.editeur.regler(nom, valeur, continu)
        self.rafraichir(plus_tard=continu)

    def basculer(self, nom):
        self.regler(nom, not self.editeur.valeur(nom))

    def lacher(self):
        self.editeur.fin_reglage()

    def annuler(self):
        self.editeur.annuler()
        self.rafraichir()

    def retablir(self):
        self.editeur.retablir()
        self.rafraichir()

    def format(self, code):
        self.editeur.reglages["format"] = code
        self.rafraichir()

    def qualite(self, valeur):
        if valeur != self.editeur.reglages["qualite"]:
            self.editeur.reglages["qualite"] = valeur
            self.rafraichir()

    # Presse-papiers et fichier

    def en_presse(self):
        """Le presse-papiers contient l'image affichée."""
        return self.presse.possede and self.offert == self.editeur.etat()

    def _offrir(self, instant):
        vue, objets = etat = self.editeur.etat()
        rendu = self._rendu_de(vue)
        if self.presse.offrir(lambda: sortie.png(rendu.aplatir(objets)), instant):
            self.offert = etat

    def synchroniser(self):
        """Le presse-papiers suit la retouche, tant qu'il contient encore l'image de cette fenêtre.

        Jamais pour y remontrer ce qu'un cache y masque : il faut alors un « Copier » explicite.
        """
        e = self.editeur
        if (self.offert is not None and self.presse.possede and not e.geste and e.saisie is None
                and self.offert != e.etat() and not self._devoile()):
            self._offrir(Gdk.CURRENT_TIME)

    def _devoile(self):
        etats = (self.offert, self.editeur.etat())
        if self._jugement is None or self._jugement[0] != etats:
            self._jugement = etats, ob.devoile(*etats, self.original.size)
        return self._jugement[1]

    def _suivre_apres(self):
        self._attente = None
        self.synchroniser()
        self._bouton_copier()
        return False

    def _presse_perdue(self):
        self.offert = None      # une autre copie : elle n'est jamais écrasée
        if not self.close_:
            self._bouton_copier()

    def _bouton_copier(self):
        self.haute.copier.get_child().set_text(textes.COPIE if self.en_presse() else textes.COPIER)

    def copier(self):
        self.editeur.terminer_saisie()
        self._offrir(Gtk.get_current_event_time())
        self.rafraichir()

    def enregistrer(self):
        self.editeur.terminer_saisie()
        self.rafraichir()
        r = self.editeur.reglages
        vue, objets = etat = self.editeur.etat()
        octets, extension = sortie.encoder(self._rendu_de(vue).aplatir(objets), r["format"], r["qualite"])
        dossier = sortie.dossier(r["dossier"])
        reste = None
        if self.brut and sortie.intact(*self.brut):
            dossier = os.path.dirname(self.brut[0])
        try:
            # Le premier enregistrement prend la place du fichier brut de ce lancement, s'il est intact.
            if not (self.brut and sortie.remplacer(octets, *self.brut, extension)):
                sortie.enregistrer(octets, dossier, sortie.nom(), extension, not r["dossier"])
        except sortie.OrigineRestee as erreur:
            reste = textes.ORIGINE_RESTEE.format(erreur.nouveau, erreur.ancien, erreur.strerror)
        except OSError as erreur:
            self._avertir(textes.ECHEC_DETAIL.format(dossier, erreur.strerror or erreur))
            return
        self.brut = None
        if reste:
            self._avertir(reste)
        self.enregistre = etat
        trace("enregistre")
        if self._retour:
            GLib.source_remove(self._retour)
        self.haute.enregistrer.get_child().set_text(textes.ENREGISTRE)
        self._retour = GLib.timeout_add(CONFIRMATION, self._fin_confirmation)

    def _fin_confirmation(self):
        self._retour = None
        self.haute.enregistrer.get_child().set_text(textes.ENREGISTRER)
        return False

    # Fermeture

    def demander_fermeture(self):
        self.editeur.interrompre()
        self.editeur.terminer_saisie()
        self.synchroniser()
        if self.en_presse() or self.enregistre == self.editeur.etat():
            self._fermer()
            return
        if self.dialogue:
            return
        d = self._boite(textes.ABANDON_TITRE)
        d.add_button(textes.CONTINUER, Gtk.ResponseType.CANCEL)
        style.classes(d.add_button(textes.ABANDONNER, Gtk.ResponseType.ACCEPT), "plein")
        d.set_default_response(Gtk.ResponseType.CANCEL)

        def repondre(_d, reponse):
            d.destroy()
            self.dialogue = None
            if reponse == Gtk.ResponseType.ACCEPT:
                self._fermer()

        d.connect("response", repondre)
        d.show_all()
        trace("abandon-demande")

    def _boite(self, texte):
        d = style.classes(Gtk.Dialog(title=textes.NOM, transient_for=self, modal=True, resizable=False), "depoli")
        d.get_content_area().add(Gtk.Label(label=texte, margin=18, wrap=True, max_width_chars=50))
        self.dialogue = d
        return d

    def _avertir(self, texte):
        d = self._boite(texte)
        d.add_button(textes.FERMER, Gtk.ResponseType.CLOSE)

        def repondre(*_):
            d.destroy()
            self.dialogue = None

        d.connect("response", repondre)
        d.show_all()
        trace("echec-signale")

    def _fermer(self):
        if self.close_:
            return
        self.close_ = True
        for minuterie in (self._attente, self._retour):
            if minuterie:
                GLib.source_remove(minuterie)
        self.presse.perte = None
        reglages.ecrire({k: v for k, v in self.editeur.reglages.items() if v != self.lus[k]})
        self.hide()
        self.get_display().sync()
        self.presse.remettre()
        trace("retouche-fermee")
        GLib.idle_add(self.fermee, self)
