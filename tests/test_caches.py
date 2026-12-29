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

    def test_c2_33_choisi_d_un_clic_il_se_tire_de_partout(self):
        for appui in ((250, 200), (100, 200)):       # à l'intérieur, sur le bord
            with self.subTest(appui=appui):
                e = self.cadre()
                tirer(e, appui, appui)
                self.assertTrue(e.deplacable((250, 200), 1.0))
                tirer(e, (250, 200), (260, 230))
                self.assertEqual((len(e.objets), ob.boite(e.objets[0])), (1, (110, 130, 300, 200)))
        # un nouveau tracé, lui, ne se tire que par son bord
        tirer(e, (500, 400), (600, 460))
        tirer(e, (550, 430), (570, 450))
        self.assertEqual(len(e.objets), 3)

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


    def rognage(self):
        e = neuf()
        r = Doublure(e)
        e.rogner((100, 100, 500, 300))
        self.suivi(r)
        return e, r

    def test_c2_36_annuler_un_rognage(self):
        e, r = self.rognage()
        e.annuler()
        self.retenu(r)
        r.copier()
        self.assertTrue(r.en_presse())

    def test_c2_36_partie_otee_apres_rotation_et_second_rognage(self):
        e, r = self.rognage()
        e.transformer("droite")
        self.suivi(r)
        e.rogner((0, 0, 200, 200))
        self.suivi(r)
        e.annuler()
        self.retenu(r)

    def trait(self, epaisseur, interieur="vide"):
        e = neuf(interieur_dessin=interieur, epaisseur_dessin=epaisseur, contour_dessin="#000000")
        r = Doublure(e)
        e.choisir_outil("dessin")
        tirer(e, (100, 100), (400, 130))
        r.synchroniser()
        return e, r

    def test_c2_36_trait_de_8_px_retenu(self):
        for operation in ("annuler", "supprimer", "pousser", "amincir"):
            with self.subTest(operation=operation):
                e, r = self.trait(8)
                if operation == "pousser":
                    e.pousser(0, 1)
                elif operation == "amincir":
                    e.regler("epaisseur", 7)
                else:
                    getattr(e, operation)()
                self.retenu(r)

    def test_c2_36_trait_epaissi_ou_tourne_suivi(self):
        e, r = self.trait(8)
        e.regler("epaisseur", 12)
        self.suivi(r)
        for operation in ("droite", "miroir_h", "gauche", "miroir_v"):
            with self.subTest(operation=operation):
                e.transformer(operation)
                self.suivi(r)

    def test_c2_36_trait_de_7_px_suivi(self):
        e, r = self.trait(7)
        e.supprimer()
        self.suivi(r)


class FlouSurAplat(unittest.TestCase):
    """Le flou se calcule sur ce qu'on voit sous lui, jamais sur ce qu'un aplat cache."""

    def rendu(self, couleur):
        image = Image.new("RGB", TAILLE, (255, 255, 255))
        image.paste(couleur, (200, 150, 300, 250))     # le secret : une grande surface colorée
        return ob.Rendu(image)

    def sorties(self, aplat, flou):
        """La sortie avec deux secrets différents, avec la même pile d'objets."""
        return [self.rendu(c).aplatir((aplat, flou)).tobytes() for c in ((220, 20, 20), (20, 20, 220))]

    def flou(self):
        return ob.Objet("cadre", ((100, 100), (400, 300)), 2, interieur="flou", epaisseur=0, graine=12345)

    def test_c2_36_flou_sur_aplat_ignore_ce_qui_est_cache(self):
        aplats = {
            "couleur": ob.Objet("cadre", ((150, 120), (350, 280)), 1, interieur="couleur", epaisseur=0,
                                remplissage="#000000"),
            "contour plein": ob.Objet("cadre", ((190, 140), (310, 260)), 1, contour="#000000", epaisseur=100),
            "trait": ob.Objet("dessin", ((190, 200), (310, 200)), 1, contour="#000000", epaisseur=140),
            "fond de texte": ob.Objet("texte", ((180, 130),), 1, fond="#000000", taille=72,
                                      texte="        \n        "),
        }
        for nom, aplat in aplats.items():
            with self.subTest(aplat=nom):
                if nom == "fond de texte":
                    x, y, l, h = ob.boite(aplat)
                    self.assertTrue(x <= 200 and y <= 150 and x + l >= 300 and y + h >= 250, (x, y, l, h))
                a, b = self.sorties(aplat, self.flou())
                self.assertTrue(a == b, "le flou dépend de ce que l'aplat cache")

    def test_c2_36_sans_aplat_le_secret_change_le_flou(self):
        """Témoin : sans rien dessous, les deux secrets donnent bien deux flous."""
        a, b = self.sorties(ob.Objet("cadre", ((600, 100), (700, 200)), 1, interieur="couleur"), self.flou())
        self.assertTrue(a != b)

    def test_c2_36_l_aplat_retire_ou_deplace_change_le_cache_du_flou(self):
        rendu = self.rendu((220, 20, 20))
        aplat = ob.Objet("cadre", ((150, 120), (350, 280)), 1, interieur="couleur", epaisseur=0,
                         remplissage="#000000")
        dessous = rendu.aplatir((aplat, self.flou())).tobytes()
        seul = rendu.aplatir((self.flou(),)).tobytes()
        self.assertTrue(dessous != seul)
        self.assertTrue(rendu.aplatir((aplat, self.flou())).tobytes() == dessous)
        ailleurs = aplat.avec(pts=((600, 120), (800, 280)))
        zone = (100, 100, 400, 300)
        self.assertTrue(rendu.aplatir((ailleurs, self.flou())).crop(zone).tobytes()
                        == rendu.aplatir((self.flou(),)).crop(zone).tobytes())

    def test_c2_19_jamais_sur_des_pixels_floutes(self):
        rendu = self.rendu((220, 20, 20))
        premier = self.flou().avec(ident=1, graine=999)
        ensemble = rendu.aplatir((premier, self.flou()))
        self.assertTrue(ensemble.tobytes() == rendu.aplatir((self.flou(),)).tobytes())


if __name__ == "__main__":
    unittest.main()
