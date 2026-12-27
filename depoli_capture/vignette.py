"""La vignette après la copie. Fenêtre hors du gestionnaire de fenêtres : elle ne prend jamais le clavier.

Sa taille ne dépend pas de la capture.
"""
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango

from . import style, textes, trace

DUREE = 4000            # millisecondes
LARGEUR, HAUTEUR = 212, 72
APERCU = (92, 54)
EXTRAIT = 22            # côté minimal de l'aperçu d'un bandeau ou d'une colonne
MARGE = 16


def apercu(image, facteur):
    """L'image entière dans 92 x 54, jamais agrandie ; d'un bandeau, le début, sur 22 px au moins."""
    l, h = image.get_width(), image.get_height()
    large, haut = APERCU[0] * facteur, APERCU[1] * facteur
    k = min(1.0, max(min(large / l, haut / h), EXTRAIT * facteur / min(l, h)))
    pl, ph = min(large, max(1, round(l * k))), min(haut, max(1, round(h * k)))
    extrait = image.new_subpixbuf(0, 0, max(1, min(l, round(pl / k))), max(1, min(h, round(ph / k))))
    return extrait.scale_simple(pl, ph, GdkPixbuf.InterpType.BILINEAR)


class Vignette(Gtk.Window):
    def __init__(self, image, facteur, titre, detail, retoucher, fermee):
        """detail : message d'échec à la place des dimensions, ou None. fermee(retouche) : appelé une fois."""
        super().__init__(type=Gtk.WindowType.POPUP)
        style.poser()
        self.retoucher, self.fermee = retoucher, fermee
        self.minuterie = None
        self.close_ = False
        self._vue = False
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        self.set_size_request(LARGEUR, HAUTEUR)
        style.classes(self, "depoli", "vignette")
        ligne = Gtk.Box(spacing=11, margin=9)
        cadre_apercu = Gtk.Box()
        cadre_apercu.set_size_request(*APERCU)
        dessin = Gtk.Image.new_from_surface(Gdk.cairo_surface_create_from_pixbuf(apercu(image, facteur), facteur, None))
        cadre_apercu.set_center_widget(dessin)
        ligne.add(cadre_apercu)
        colonne = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, spacing=2)
        dimensions = textes.DIMENSIONS.format(image.get_width(), image.get_height())
        for texte, discret in ((titre, False), (detail or dimensions, True)):
            etiquette = Gtk.Label(label=texte, xalign=0, max_width_chars=11, width_chars=11)
            if discret:
                style.classes(etiquette, "discret")
                etiquette.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            else:
                etiquette.set_line_wrap(True)
                etiquette.set_lines(2)
                etiquette.set_ellipsize(Pango.EllipsizeMode.END)
            colonne.add(etiquette)
        ligne.add(colonne)
        cadre = Gtk.EventBox(visible_window=False)
        cadre.add(ligne)
        self.add(cadre)
        self.set_tooltip_text(detail or textes.RETOUCHER)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("button-release-event", self._clic)
        self.connect("enter-notify-event", self._entree)
        self.connect("leave-notify-event", self._sortie)
        self.connect_after("draw", self._dessinee)

    def ouvrir(self, zone_libre):
        """zone_libre : (x, y, l, h) logiques de l'écran de la capture, panneaux exclus."""
        x, y, l, h = zone_libre
        self.get_child().show_all()
        self.move(x + l - LARGEUR - MARGE, y + h - HAUTEUR - MARGE)
        self.show()
        self.get_window().set_cursor(Gdk.Cursor.new_from_name(self.get_display(), "pointer"))
        self._armer()

    def _dessinee(self, _w, cr):
        cr.set_source_rgb(0x46 / 255, 0x46 / 255, 0x46 / 255)
        cr.set_line_width(1)
        cr.rectangle(0.5, 0.5, self.get_allocated_width() - 1, self.get_allocated_height() - 1)
        cr.stroke()
        if not self._vue:
            self._vue = True
            x, y = self.get_position()
            trace("vignette", x, y, self.get_allocated_width(), self.get_allocated_height())
        return False

    def _armer(self):
        self._desarmer()
        self.minuterie = GLib.timeout_add(DUREE, self._echue)

    def _desarmer(self):
        if self.minuterie:
            GLib.source_remove(self.minuterie)
            self.minuterie = None

    def _echue(self):
        self.minuterie = None
        self.fermer()
        return False

    def _entree(self, _w, _e):
        self._desarmer()

    def _sortie(self, _w, e):
        if e.detail != Gdk.NotifyType.INFERIOR and not self.close_:
            self._armer()

    def _clic(self, _w, e):
        if e.button == 1:
            self.fermer(retouche=True, instant=e.time)
        elif e.button == 3:
            self.fermer()

    def fermer(self, retouche=False, instant=Gdk.CURRENT_TIME):
        if self.close_:
            return
        self.close_ = True
        self._desarmer()
        self.hide()
        self.get_display().sync()
        trace("vignette-retiree")
        if retouche:
            self.retoucher(instant)
        self.fermee(retouche)
