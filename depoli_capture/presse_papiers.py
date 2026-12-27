"""L'image au presse-papiers, en PNG seul, puis remise au gestionnaire de presse-papiers.

GTK ne laisse pas choisir les formats de set_image, et set_with_data manque en Python :
la sélection CLIPBOARD est tenue par une fenêtre invisible.
"""
from gi.repository import Gdk, Gtk

from . import trace

PRESSE = Gdk.atom_intern("CLIPBOARD", False)
PNG = Gdk.atom_intern("image/png", False)
GESTIONNAIRE = Gdk.atom_intern("CLIPBOARD_MANAGER", False)
SAUVER = Gdk.atom_intern("SAVE_TARGETS", False)


class PressePapiers:
    def __init__(self, libere):
        """libere : appelé quand le programme n'a plus à rester pour l'image."""
        self.libere = libere
        self.possede = False        # le presse-papiers contient notre image, servie par nous
        self.garde = False          # le gestionnaire en a une copie
        self.perte = None           # appelé quand une autre copie remplace la nôtre
        self.fenetre = Gtk.Invisible()
        self.fenetre.realize()
        Gtk.selection_add_target(self.fenetre, PRESSE, PNG, 0)
        self.fenetre.connect("selection-get", self._servir)
        self.fenetre.connect("selection-clear-event", self._perdu)
        self.fenetre.connect("selection-received", self._reponse)
        self._fabrique = self._octets = None
        self._servi = False

    @property
    def occupe(self):
        """Vrai tant que quitter perdrait l'image."""
        return self.possede and not self.garde

    def offrir(self, fabrique, instant=Gdk.CURRENT_TIME):
        """fabrique : rend les octets du PNG, appelée au premier besoin."""
        self._fabrique, self._octets = fabrique, None
        self.garde = False
        self.possede = Gtk.selection_owner_set(self.fenetre, PRESSE, instant)
        trace("offert", int(self.possede))
        return self.possede

    def octets(self):
        if self._octets is None:
            self._octets = self._fabrique()
        return self._octets

    def remettre(self, instant=Gdk.CURRENT_TIME):
        """Demande au gestionnaire de garder l'image. Sans réponse favorable, le programme reste."""
        if not self.occupe:
            return
        self.octets()
        self._servi = False
        Gtk.selection_convert(self.fenetre, GESTIONNAIRE, SAUVER, instant)

    def _servir(self, _fenetre, selection, _info, _instant):
        selection.set(PNG, 8, self.octets())
        self._servi = True
        trace("servi")

    def _reponse(self, _fenetre, _selection, _instant):
        trace("reponse", int(self._servi))
        # Une réponse sans que l'image ait été lue est un refus, ou l'absence de gestionnaire : on reste.
        if self._servi and self.occupe:
            self.garde = True
            self.libere()

    def _perdu(self, _fenetre, _evenement):
        trace("remplace")
        occupait = self.occupe
        self.possede = False
        if self.perte:
            self.perte()
        if occupait:
            self.libere()
        return False
