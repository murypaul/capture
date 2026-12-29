"""Le déroulement : figer, tracer, copier, puis vignette ou retouche. Le programme finit quand plus rien ne l'occupe."""
import sys
import time

from gi.repository import Gdk, Gtk

from . import capture, instance, reglages, textes, trace
from .presse_papiers import PressePapiers
from .selection import Selection

REPEINT = 0.06      # secondes laissées à l'écran pour se redessiner après le retrait d'une vignette


class Application:
    def __init__(self, mode, fichier):
        self.mode, self.fichier = mode, fichier
        self.code = 0
        self.instance = instance.Instance()
        self.presse = None
        self.selection = None
        self.fenetres = set()
        self.boucle = False

    def lancer(self):
        if not self.instance.selection.prendre():
            trace("deja-en-selection")
            return 0
        if self.instance.retirer_vignette_precedente():
            time.sleep(REPEINT)
        self.image, self.ecrans, self.facteur = capture.figer()
        trace("fige")
        self.presse = PressePapiers(self.verifier_fin)
        if self.mode == "zone":
            self.selection = Selection(self.image, self.ecrans, self.facteur, self._selectionne)
            self.fenetres.add(self.selection)
            self.selection.ouvrir()
        else:
            if self.mode == "tout":
                rect = (0, 0, self.image.get_width(), self.image.get_height())
            else:
                rect = capture.ecran_au_point(self.ecrans, capture.souris(self.facteur))
            self._livrer(rect, False, Gdk.CURRENT_TIME)
        if self._occupe():
            self.boucle = True
            Gtk.main()
        return self.code

    def _occupe(self):
        return bool(self.fenetres) or self.presse.occupe

    def verifier_fin(self):
        if self.boucle and not self._occupe():
            self.boucle = False
            Gtk.main_quit()

    def _selectionne(self, resultat, instant):
        self.fenetres.discard(self.selection)
        self.selection.destroy()
        self.selection = None
        if resultat == "refus":
            print(textes.PRISE_REFUSEE, file=sys.stderr)
            self.code = 1
        if resultat in (None, "refus"):
            self.image = None
            self.instance.selection.rendre()
            self.verifier_fin()
        else:
            self._livrer(resultat[0], resultat[1], instant)

    def _zone_libre(self, rect):
        """La zone de travail, en pixels logiques, de l'écran où la capture a été prise."""
        s = self.facteur
        centre = ((rect[0] + rect[2] // 2) // s, (rect[1] + rect[3] // 2) // s)
        libre = Gdk.Display.get_default().get_monitor_at_point(*centre).get_workarea()
        return libre.x, libre.y, libre.width, libre.height

    def _livrer(self, rect, maj, instant):
        zone = capture.decouper(self.image, rect)
        self.image = None
        libre = self._zone_libre(rect)
        if maj:
            self.instance.selection.rendre()
            self.retoucher(zone, libre, instant)
            return
        from .vignette import Vignette

        choix = reglages.lire()
        sortie = "fichier" if self.fichier else choix["sortie"]
        copie = sortie != "fichier" and self._offrir(zone, instant)
        brut, detail = None, None      # brut : (chemin, octets) du fichier écrit par ce lancement
        titre = textes.COPIE
        if sortie != "presse-papiers":
            try:
                brut = self._enregistrer(zone, choix)
                titre = textes.COPIE_ENREGISTRE if copie else textes.ENREGISTRE
            except OSError as erreur:
                from . import sortie as s_

                detail = textes.ECHEC_DETAIL.format(s_.dossier(choix["dossier"]), erreur.strerror or erreur)
                print(detail, file=sys.stderr)
                copie = copie or self._offrir(zone, instant)
                titre = textes.ECHEC_COPIE if copie else textes.ECHEC_ENREGISTREMENT
                self.code = 1
        vignette = Vignette(
            zone, self.facteur, titre, detail,
            lambda t: self.retoucher(zone, libre, t, copie, brut),
            lambda retouchee: self._vignette_fermee(vignette, retouchee))
        self.fenetres.add(vignette)
        self.instance.montrer_vignette(vignette.fermer)
        self.instance.selection.rendre()
        vignette.ouvrir(libre)
        trace("propose")

    def _offrir(self, zone, instant):
        def png():
            from . import sortie

            return sortie.png(sortie.image_de_pixbuf(zone))

        return self.presse.offrir(png, instant)

    def _enregistrer(self, zone, choix):
        from . import sortie

        octets, extension = sortie.encoder(sortie.image_de_pixbuf(zone), choix["format"], choix["qualite"])
        chemin = sortie.enregistrer(octets, sortie.dossier(choix["dossier"]), sortie.nom(), extension,
                                    not choix["dossier"])
        trace("enregistre")
        return chemin, octets

    def _vignette_fermee(self, vignette, retouchee):
        self.instance.vignette_retiree()
        self.fenetres.discard(vignette)
        vignette.destroy()
        # Sans retouche, l'image est confiée au gestionnaire ; avec, la retouche la garde et la tient à jour.
        if not retouchee:
            self.presse.remettre()
        self.verifier_fin()

    def retoucher(self, zone, libre, instant, copiee=False, brut=None):
        from . import retouche, sortie

        fenetre = retouche.Retouche(sortie.image_de_pixbuf(zone), self.facteur, self.presse,
                                    copiee and self.presse.possede, brut, self._retouche_fermee)
        self.fenetres.add(fenetre)
        fenetre.ouvrir(libre, instant)

    def _retouche_fermee(self, fenetre):
        self.fenetres.discard(fenetre)
        fenetre.destroy()
        self.verifier_fin()
        return False
