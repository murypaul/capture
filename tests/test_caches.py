"""Rempli ou flouté : tracer dedans, tirer par le bord (C2.33) ; ne jamais remontrer au presse-papiers (C2.34).

Sans fenêtre ni affichage. Les vrais méthodes de la retouche sont appelées sur une doublure.
"""
import types
import unittest

import gi
from PIL import Image

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")

from depoli_capture import objets as ob  # noqa: E402
from depoli_capture.retouche import Retouche  # noqa: E402
from tests.test_editeur import clic, neuf, tirer  # noqa: E402

TAILLE = (900, 480)


class Prise(unittest.TestCase):
    def cadre(self, **reglages):
        e = neuf(**reglages)
        tirer(e, (100, 100), (400, 300))
        self.assertIsNotNone(e.selection)
        return e

    def test_c2_33_trace_dans_un_cache_selectionne_cree(self):
        for interieur in ("flou", "couleur"):
            with self.subTest(interieur=interieur):
                e = self.cadre(interieur_cadre=interieur)
                premier = e.objets[0]
                tirer(e, (200, 150), (300, 250))
                self.assertEqual((len(e.objets), e.objets[0]), (2, premier))
                self.assertEqual(ob.boite(e.objets[1]), (200, 150, 100, 100))

    def test_c2_33_par_le_bord_de_8_px_d_ecran(self):
        for echelle in (0.5, 1.0, 4.0):
            with self.subTest(echelle=echelle):
                e = self.cadre()
                tirer(e, (250, 100 + 7 / echelle), (260, 130 + 7 / echelle), echelle=echelle)
                self.assertEqual((len(e.objets), ob.boite(e.objets[0])), (1, (110, 130, 300, 200)))
                e = self.cadre()
                tirer(e, (250, 100 + 10 / echelle), (260, 130 + 10 / echelle), echelle=echelle)
                self.assertEqual((len(e.objets), ob.boite(e.objets[0])), (2, (100, 100, 300, 200)))

    def test_c2_33_curseur_dedie(self):
        e = self.cadre()
        self.assertTrue(e.deplacable((100, 200), 1.0))
        self.assertFalse(e.deplacable((250, 200), 1.0))

    def test_c2_33_dessin_rempli_par_son_bord_corde_comprise(self):
        e = neuf(interieur_dessin="couleur")
        e.choisir_outil("dessin")
        tirer(e, (100, 100), (400, 100), (400, 300))
        tirer(e, (320, 150), (340, 180))
        self.assertEqual(len(e.objets), 2)
        e = neuf(interieur_dessin="couleur")
        e.choisir_outil("dessin")
        tirer(e, (100, 100), (400, 100), (400, 300))
        tirer(e, (250, 200), (260, 210))        # sur la corde
        self.assertEqual((len(e.objets), ob.boite(e.objets[0])[:2]), (1, (110, 110)))

    def test_c2_33_cadre_vide_et_texte_inchanges(self):
        e = self.cadre(interieur_cadre="vide")
        tirer(e, (200, 150), (300, 250))
        self.assertEqual(len(e.objets), 2)


class Doublure:
    """La retouche sans fenêtre : un presse-papiers qui note ce qu'on lui offre."""

    synchroniser = Retouche.synchroniser
    _devoile = Retouche._devoile
    en_presse = Retouche.en_presse

    def __init__(self, editeur):
        self.editeur = editeur
        self.original = Image.new("RGB", TAILLE)
        self.presse = types.SimpleNamespace(possede=True)
        self.offres = []
        self.offert = editeur.etat()
        self._jugement = None

    def _offrir(self, _instant):
        self.offert = self.editeur.etat()
        self.offres.append(self.offert)

    def copier(self):
        self._offrir(0)


class PressePapiers(unittest.TestCase):
    def cache(self, **reglages):
        e = neuf(**reglages)
        r = Doublure(e)
        tirer(e, (100, 100), (400, 300))
        r.synchroniser()
        self.assertTrue(r.en_presse())
        return e, r

    def retenu(self, r):
        n = len(r.offres)
        r.synchroniser()
        self.assertEqual(len(r.offres), n, "le presse-papiers a été remplacé")
        self.assertFalse(r.en_presse())

    def suivi(self, r):
        n = len(r.offres)
        r.synchroniser()
        self.assertEqual(len(r.offres), n + 1)
        self.assertTrue(r.en_presse())

    def test_c2_34_annuler_un_cache(self):
        for interieur in ("flou", "couleur"):
            with self.subTest(interieur=interieur):
                e, r = self.cache(interieur_cadre=interieur)
                e.annuler()
                self.retenu(r)
                r.copier()                      # « Copier » explicite
                self.assertTrue(r.en_presse())

    def test_c2_34_retablir_rend_copie_sans_rien_offrir(self):
        e, r = self.cache()
        e.annuler()
        self.retenu(r)
        e.retablir()
        n = len(r.offres)
        r.synchroniser()
        self.assertTrue(r.en_presse())
        self.assertEqual(len(r.offres), n)

    def test_c2_34_supprimer(self):
        e, r = self.cache()
        e.supprimer()
        self.retenu(r)

    def test_c2_34_deplacer_souris_et_fleches(self):
        e, r = self.cache()
        tirer(e, (100, 200), (130, 200))
        self.retenu(r)
        e, r = self.cache()
        e.pousser(1, 0)
        self.retenu(r)

    def test_c2_34_reduire_retenu_agrandir_suivi(self):
        e, r = self.cache()
        tirer(e, (400, 300), (390, 300))
        self.retenu(r)
        e, r = self.cache()
        tirer(e, (400, 300), (420, 320))
        self.suivi(r)

    def test_c2_34_rendre_vide(self):
        e, r = self.cache()
        e.regler("interieur", "vide")
        self.retenu(r)

    def test_c2_34_fond_de_texte(self):
        e = neuf(fond_texte="#000000")
        r = Doublure(e)
        e.choisir_outil("texte")
        clic(e, (200, 200))
        e.inserer("masque")
        e.terminer_saisie()
        r.synchroniser()
        e.supprimer()
        self.retenu(r)

    def test_c2_34_un_autre_objet_suit(self):
        e, r = self.cache()
        e.choisir_outil("fleche")
        tirer(e, (500, 300), (600, 400))
        self.suivi(r)
        e.supprimer()
        self.suivi(r)

    def test_c2_34_rotation_miroir_rognage_dans_le_repere_de_la_capture(self):
        for interieur in ("flou", "couleur"):
            e, r = self.cache(interieur_cadre=interieur)
            for operation in ("droite", "miroir_h", "gauche", "miroir_v", "droite", "droite"):
                with self.subTest(operation=operation, interieur=interieur):
                    e.transformer(operation)
                    self.suivi(r)
        e, r = self.cache()
        e.rogner((50, 50, 200, 200))        # le cache sort en partie de l'image : rien n'est montré
        self.suivi(r)

    def test_c2_34_dessin_rempli_tourne_et_deplace(self):
        e = neuf(interieur_dessin="flou")
        r = Doublure(e)
        e.choisir_outil("dessin")
        tirer(e, (100.25, 100.75), (400.5, 130.25), (250.75, 320.5))
        r.synchroniser()
        for operation in ("droite", "miroir_h", "gauche"):
            e.transformer(operation)
            self.suivi(r)
        e.objets = tuple(o.avec(pts=tuple((x + 3, y) for x, y in o.pts)) for o in e.objets)
        self.retenu(r)

    def test_c2_34_rien_offert_rien_suivi(self):
        e = neuf()
        r = Doublure(e)
        r.offert = None
        tirer(e, (100, 100), (400, 300))
        r.synchroniser()
        self.assertEqual(r.offres, [])


if __name__ == "__main__":
    unittest.main()
