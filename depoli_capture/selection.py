"""L'écran figé, par-dessus tout, où l'on trace la zone. Seules les parties changées sont redessinées."""
import os
import time

import cairo
from gi.repository import Gdk, GLib, Gtk

from . import capture, textes, trace

VOILE = 0.45
ATTENTE_PRISE = 1.0     # secondes


class Selection(Gtk.Window):
    def __init__(self, image, ecrans, facteur, fini):
        """fini(resultat, instant) : resultat vaut (rect, maj), None (abandon) ou "refus" (prise impossible)."""
        super().__init__(type=Gtk.WindowType.POPUP)
        self.ecrans, self.s, self.fini = ecrans, facteur, fini
        self.L, self.H = image.get_width(), image.get_height()
        self.nette = Gdk.cairo_surface_create_from_pixbuf(image, 1, None)
        self.voilee = cairo.ImageSurface(cairo.FORMAT_RGB24, self.L, self.H)
        cr = cairo.Context(self.voilee)
        cr.set_source_surface(self.nette, 0, 0)
        cr.paint()
        cr.set_source_rgba(0, 0, 0, VOILE)
        cr.paint()
        self.a = self.b = None
        self.clos = False
        self.dessins, self.duree, self.pire = 0, 0.0, 0.0
        self.set_app_paintable(True)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.KEY_PRESS_MASK
                        | Gdk.EventMask.KEY_RELEASE_MASK)
        self.move(0, 0)
        self.resize(self.L // facteur, self.H // facteur)
        self.connect("draw", self._dessiner)
        self.connect("button-press-event", self._appui)
        self.connect("motion-notify-event", self._mouvement)
        self.connect("button-release-event", self._relache)
        self.connect("key-press-event", self._clavier)
        self.connect("key-release-event", self._lachee)
        # Impr. écran ou Entrée encore tenue : ses répétitions ne prennent rien.
        self.tenues = capture.touches_enfoncees()
        ecran = self.get_screen()
        self._taille_ecran = ecran.get_width(), ecran.get_height()
        self._veille = [ecran.connect(nom, self._ecrans_changes) for nom in ("monitors-changed", "size-changed")]

    def _ecrans_changes(self, ecran):
        """Le signal peut venir sans que rien n'ait bougé : seule une vraie différence fait abandonner."""
        if (ecran.get_width(), ecran.get_height()) != self._taille_ecran or capture.moniteurs(self.s) != self.ecrans:
            self._finir(None, Gdk.CURRENT_TIME)

    def ouvrir(self):
        self.show()
        self.curseur = Gdk.Cursor.new_from_name(self.get_display(), "crosshair")
        self.get_window().set_cursor(self.curseur)
        self._echeance = time.monotonic() + ATTENTE_PRISE
        if self._prendre():
            GLib.timeout_add(20, self._prendre)

    def _prendre(self):
        """Vrai tant qu'il faut réessayer."""
        if self.clos:
            return False
        if not self.get_visible() or not self.get_window().is_visible():
            self.hide()
            self.show()
        siege = self.get_display().get_default_seat()
        etat = siege.grab(self.get_window(), Gdk.SeatCapabilities.ALL, True, self.curseur, None, None)
        if etat == Gdk.GrabStatus.SUCCESS:
            self.tenues &= capture.touches_enfoncees()     # relâchées avant la prise : oubliées
            trace("prise")
            return False
        if time.monotonic() >= self._echeance:
            self._finir("refus", Gdk.CURRENT_TIME)
            return False
        return True

    def _finir(self, resultat, instant):
        if self.clos:
            return
        self.clos = True
        for veille in self._veille:
            self.get_screen().disconnect(veille)
        self.get_display().get_default_seat().ungrab()
        self.hide()
        self.get_display().sync()
        if os.environ.get("DEPOLI_CAPTURE_TRACE"):
            trace("dessins", self.dessins, round(1000 * self.duree / max(1, self.dessins), 2),
                  round(1000 * self.pire, 2))
        self.fini(resultat, instant)

    # Géométrie, en pixels physiques

    def rect(self):
        """Zone tracée, pixels de départ et d'arrivée compris."""
        (x, y), (u, v) = self.a, self.b
        return min(x, u), min(y, v), abs(x - u) + 1, abs(y - v) + 1

    def _point(self, e):
        return (min(max(int(e.x * self.s + 1e-6), 0), self.L - 1),
                min(max(int(e.y * self.s + 1e-6), 0), self.H - 1))

    def etiquette(self):
        """(texte, rectangle), tenu dans l'écran du pointeur."""
        x, y, l, h = self.rect()
        texte = textes.DIMENSIONS.format(l, h)
        s = self.s
        large, haut = (len(texte) * 8 + 12) * s, 20 * s
        ex, ey, el, eh = capture.ecran_au_point(self.ecrans, self.b)
        px = min(max(x, ex), ex + el - large)
        py = y - haut - 4 * s if y - haut - 4 * s >= ey else y + 4 * s
        py = min(max(py, ey), ey + eh - haut)
        return texte, (px, py, large, haut)

    def _zones(self):
        """Rectangles logiques que le tracé courant occupe : intérieur, puis bords et étiquette."""
        if not self.a:
            return None, []
        x, y, l, h = self.rect()
        s = self.s

        def logique(x0, y0, x1, y1):
            return cairo.RectangleInt(x0 // s, y0 // s, -(-x1 // s) - x0 // s, -(-y1 // s) - y0 // s)

        dedans = logique(x, y, x + l, y + h)
        e = 2 * s
        autres = [logique(x - e, y - e, x + l + e, y + s), logique(x - e, y + h - s, x + l + e, y + h + e),
                  logique(x - e, y, x + s, y + h), logique(x + l - s, y, x + l + e, y + h)]
        _, (px, py, large, haut) = self.etiquette()
        autres.append(logique(px - s, py - s, px + large + s, py + haut + s))
        return dedans, autres

    def _tracer(self, b, a=None):
        dedans0, autres0 = self._zones()
        if a:
            self.a = a
        self.b = b
        dedans1, autres1 = self._zones()
        region = cairo.Region(dedans1)
        if dedans0:
            region.xor(cairo.Region(dedans0))
        for r in autres0 + autres1:
            region.union(r)
        self.queue_draw_region(region)

    # Événements

    def _appui(self, _w, e):
        if e.button == 3:
            self._finir(None, e.time)
        elif e.button == 1 and e.type == Gdk.EventType.BUTTON_PRESS:
            p = self._point(e)
            self._tracer(p, p)
        return True

    def _mouvement(self, _w, e):
        if self.a:
            self._tracer(self._point(e))
        return True

    def _relache(self, _w, e):
        if e.button != 1 or not self.a:
            return True
        trace("relache")
        self.b = self._point(e)
        rect = self.rect()
        if rect[2] < 3 or rect[3] < 3:
            self.a = self.b = None
            self.queue_draw()
        else:
            self._finir((rect, bool(e.state & Gdk.ModifierType.SHIFT_MASK)), e.time)
        return True

    def _lachee(self, _w, e):
        # Une répétition peut envoyer un faux relâchement : la touche est alors toujours enfoncée.
        if e.hardware_keycode in self.tenues and e.hardware_keycode not in capture.touches_enfoncees():
            self.tenues.discard(e.hardware_keycode)
        return True

    def _clavier(self, _w, e):
        if e.hardware_keycode in self.tenues:
            return True
        maj = bool(e.state & Gdk.ModifierType.SHIFT_MASK)
        if e.keyval == Gdk.KEY_Escape:
            self._finir(None, e.time)
        elif e.keyval in (Gdk.KEY_Print, Gdk.KEY_Sys_Req, Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            rect = capture.ecran_au_point(self.ecrans, capture.souris(self.s))
            self._finir((rect, maj), e.time)
        elif e.state & Gdk.ModifierType.CONTROL_MASK and Gdk.keyval_to_lower(e.keyval) == Gdk.KEY_a:
            self._finir(((0, 0, self.L, self.H), maj), e.time)
        return True

    def _dessiner(self, _w, cr):
        t = time.perf_counter()
        cr.save()
        cr.scale(1 / self.s, 1 / self.s)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(self.voilee, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_NEAREST)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self.a:
            x, y, l, h = self.rect()
            cr.set_source_surface(self.nette, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_NEAREST)
            cr.rectangle(x, y, l, h)
            cr.fill()
            s = self.s
            cr.set_source_rgb(0xed / 255, 0xed / 255, 0xed / 255)
            cr.set_line_width(s)
            cr.rectangle(x - s / 2, y - s / 2, l + s, h + s)
            cr.stroke()
            texte, (px, py, large, haut) = self.etiquette()
            cr.set_source_rgb(0x26 / 255, 0x26 / 255, 0x26 / 255)
            cr.rectangle(px, py, large, haut)
            cr.fill()
            cr.set_source_rgb(0xed / 255, 0xed / 255, 0xed / 255)
            cr.select_font_face("DejaVu Sans")
            cr.set_font_size(12 * s)
            cr.move_to(px + 6 * s, py + 14 * s)
            cr.show_text(texte)
        cr.restore()
        d = time.perf_counter() - t
        self.dessins += 1
        self.duree += d
        if self.dessins == 1:
            trace("premier-dessin", round(d * 1000, 1))
        else:
            self.pire = max(self.pire, d)
        return True
