"""L'image au presse-papiers, en PNG seul, puis remise au gestionnaire de presse-papiers.

GTK ne laisse pas choisir les formats de set_image, et set_with_data manque en Python :
la sélection CLIPBOARD est tenue par une fenêtre invisible.
"""
from gi.repository import Gdk, GLib, Gtk

from . import trace

PRESSE = Gdk.atom_intern("CLIPBOARD", False)
PNG = Gdk.atom_intern("image/png", False)
GESTIONNAIRE = Gdk.atom_intern("CLIPBOARD_MANAGER", False)
SAUVER = Gdk.atom_intern("SAVE_TARGETS", False)
ATTENTE_SAUVEGARDE = 30     # secondes au plus laissées au gestionnaire pour finir de lire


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
        self._sauvegarde = None     # minuterie posée tant que le gestionnaire n'a pas répondu

    @property
    def occupe(self):
        """Vrai tant que quitter perdrait l'image.

        Le gestionnaire prend le presse-papiers avant d'avoir fini de lire une grande image : quitter
        à ce moment couperait le transfert. Seule sa réponse dit qu'il a tout.
        """
        return self._sauvegarde is not None or (self.possede and not self.garde)

    def offrir(self, fabrique, instant=Gdk.CURRENT_TIME):
        """fabrique : rend les octets du PNG, appelée au premier besoin."""
        self._fabrique, self._octets = fabrique, None
        self.garde = False
        self._servi = False
        if self._sauvegarde is not None:        # la réponse attendue portait sur l'image précédente
            GLib.source_remove(self._sauvegarde)
            self._sauvegarde = None
        self.possede = Gtk.selection_owner_set(self.fenetre, PRESSE, instant)
        trace("offert", int(self.possede))
        return self.possede

    def octets(self):
        if self._octets is None:
            self._octets = self._fabrique()
        return self._octets

    def remettre(self, instant=Gdk.CURRENT_TIME):
        """Demande au gestionnaire de garder l'image. Sans réponse favorable, le programme reste."""
        if not self.possede or self.garde or self._sauvegarde is not None:
            return
        self.octets()
        self._servi = False
        self._sauvegarde = GLib.timeout_add_seconds(ATTENTE_SAUVEGARDE, self._abandon)
        Gtk.selection_convert(self.fenetre, GESTIONNAIRE, SAUVER, instant)

    def _servir(self, _fenetre, selection, _info, _instant):
        selection.set(PNG, 8, self.octets())
        self._servi = True
        trace("servi")

    def _reponse(self, _fenetre, _selection, _instant):
        trace("reponse", int(self._servi))
        if self._sauvegarde is None:
            return
        GLib.source_remove(self._sauvegarde)
        self._sauvegarde = None
        # Une réponse sans que l'image ait été lue est un refus, ou l'absence de gestionnaire : on reste.
        if self._servi:
            self.garde = True
        if not self.occupe:
            self.libere()

    def _abandon(self):
        """Pas de réponse : on ne retient le programme que si le presse-papiers est encore le sien."""
        self._sauvegarde = None
        if not self.occupe:
            self.libere()
        return False

    def _perdu(self, _fenetre, _evenement):
        trace("remplace")
        occupait = self.occupe
        self.possede = False
        if self.perte:
            self.perte()
        if occupait and not self.occupe:
            self.libere()
        return False
