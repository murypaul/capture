"""Les cas classiques de la retouche sur son modèle, sans fenêtre."""
import unittest

from depoli_capture import objets as ob, reglages
from depoli_capture.editeur import Editeur

ROUGE, BLEU, VERT = "#e53935", "#1e88e5", "#43a047"


def neuf(**changes):
    return Editeur(900, 480, {**reglages.DEFAUTS, **changes})


def tirer(e, a, *points, maj=False, echelle=1.0):
    e.appuyer(a, echelle)
    for p in points:
        e.bouger(p, maj)
    e.relacher(points[-1] if points else a, maj)


def clic(e, p, echelle=1.0):
    tirer(e, p, echelle=echelle)


def ecrire(e, p, texte):
    e.choisir_outil("texte")
    clic(e, p)
    e.inserer(texte)


class Gestes(unittest.TestCase):
    def test_c2_08_une_boucle_refermee_reste_un_dessin(self):
        e = neuf()
        e.choisir_outil("dessin")
        tirer(e, (100, 100), (200, 100), (200, 200), (100, 200), (100, 100))
        self.assertEqual(len(e.objets), 1)
        self.assertEqual(e.objets[0].pts[0], e.objets[0].pts[-1])

    def test_c2_08_objet_ramene_a_sa_place(self):
        e = neuf()
        tirer(e, (100, 100), (200, 200))
        avant = e.objets
        tirer(e, (150, 100), (300, 300), (150, 100))
        self.assertEqual(e.objets, avant)

    def test_c2_08_clic_reconnu_au_chemin_et_en_pixels_d_ecran(self):
        e = neuf()
        tirer(e, (100, 100), (102, 101))
        self.assertEqual(e.objets, ())
        tirer(e, (100, 100), (102, 101), echelle=8.0)
        self.assertEqual(len(e.objets), 1)

    def test_c2_08_tracer_dans_un_cadre_vide(self):
        e = neuf(interieur_cadre="vide", contour_cadre=ROUGE, epaisseur_cadre=3)
        tirer(e, (100, 100), (500, 400))
        tirer(e, (200, 200), (300, 300))
        self.assertEqual(len(e.objets), 2)

    def test_c2_08_clic_loin_d_une_fleche(self):
        e = neuf()
        e.choisir_outil("fleche")
        tirer(e, (100, 100), (500, 400))
        e.selection = None
        clic(e, (450, 130))
        self.assertIsNone(e.selection)

    def test_c2_07_ecrire_sur_un_cadre_colore(self):
        e = neuf(interieur_cadre="couleur")
        tirer(e, (100, 100), (400, 200))
        e.choisir_outil("texte")
        clic(e, (200, 150))
        self.assertIsNotNone(e.saisie)

    def test_c2_21_clic_sur_une_poignee_rien_a_annuler(self):
        e = neuf()
        tirer(e, (100, 100), (200, 200))
        n = len(e._passe)
        clic(e, (200, 200))
        self.assertEqual(len(e._passe), n)

    def test_c2_21_objet_reduit_a_rien_garde_1_px(self):
        e = neuf()
        tirer(e, (100, 100), (200, 200))
        tirer(e, (200, 200), (100, 100))
        _, _, l, h = ob.boite(e.objets[0])
        self.assertTrue(l >= 1 and h >= 1, (l, h))

    def test_c2_23_objet_hors_de_l_image_refuse(self):
        e = neuf()
        tirer(e, (-40, -40), (-8, -8))
        self.assertEqual(e.objets, ())

    def test_c2_23_objet_deplace_reste_rattrapable(self):
        e = neuf()
        tirer(e, (100, 100), (200, 200))
        tirer(e, (150, 100), (4000, 4000))
        self.assertEqual(len(e.objets), 1)
        x, y, _, _ = ob.boite(e.objets[0])
        self.assertEqual((x, y), (896, 476))

    def test_c2_23_geste_interrompu(self):
        e = neuf()
        e.appuyer((100, 100))
        e.bouger((200, 200))
        e.interrompre()
        self.assertEqual((e.objets, e.geste), ((), None))
        tirer(e, (100, 100), (200, 200))
        avant = e.objets
        e.appuyer((150, 100))
        e.bouger((250, 250))
        self.assertNotEqual(e.objets, avant)
        self.assertTrue(e.abandonner())
        self.assertEqual(e.objets, avant)

    def test_c2_23_annuler_en_plein_trace_sans_effet(self):
        e = neuf()
        e.appuyer((100, 100))
        e.bouger((200, 200))
        e.annuler()
        e.supprimer()
        e.relacher((200, 200))
        self.assertEqual(len(e.objets), 1)

    def test_c2_09_maj_contraint(self):
        e = neuf()
        tirer(e, (100, 100), (200, 140), maj=True)
        self.assertEqual(ob.boite(e.objets[0])[2:], (100, 100))
        e.choisir_outil("fleche")
        tirer(e, (300, 300), (400, 305), maj=True)
        (_, ay), (_, by) = e.objets[1].pts
        self.assertEqual(ay, by)

    def test_c2_31_fleches_une_rafale_une_etape(self):
        e = neuf()
        tirer(e, (100, 100), (200, 200))
        n = len(e._passe)
        for _ in range(5):
            e.pousser(1, 0)
        e.pousser(0, 10)
        self.assertEqual(ob.boite(e.objets[0])[:2], (105, 110))
        self.assertEqual(len(e._passe), n + 1)
        e.annuler()
        self.assertEqual(ob.boite(e.objets[0])[:2], (100, 100))


class Saisie(unittest.TestCase):
    def test_c2_23_annuler_pendant_la_saisie(self):
        e = neuf()
        ecrire(e, (300, 200), "abc")
        e.annuler()
        self.assertEqual((e.saisie, e.objets), (None, ()))

    def test_c2_23_tourner_pendant_la_saisie(self):
        e = neuf()
        ecrire(e, (300, 200), "abc")
        e.transformer("droite")
        self.assertEqual((e.saisie, len(e.objets), e.largeur, e.objets[0].texte), (None, 1, 480, "abc"))

    def test_c2_07_texte_vide_retire(self):
        e = neuf()
        ecrire(e, (300, 200), "abc")
        e.terminer_saisie()
        e.commencer_saisie(e.objets[0].ident)
        for _ in range(3):
            e.touche_saisie("BackSpace")
        e.terminer_saisie()
        self.assertEqual(e.objets, ())

    def test_c2_07_graisse_italique_police_gardees(self):
        e = neuf(gras=True, italique=True, police="fixe")
        ecrire(e, (300, 200), "xyz")
        e.terminer_saisie()
        o = e.objets[0]
        self.assertEqual((o.gras, o.italique, o.police), (True, True, "fixe"))
        self.assertIn("Mono", ob.disposition(o).get_font_description().get_family())

    def test_c2_16_saisie_dans_le_repere_de_l_image(self):
        e = neuf()
        e.choisir_outil("texte")
        clic(e, (300, 200), echelle=4.0)
        e.inserer("abc")
        boite = ob.boite(e.choisi)
        e.terminer_saisie()
        self.assertEqual(ob.boite(e.objets[0]), boite)


class Reglages(unittest.TestCase):
    def test_c2_03_dessin_vide_au_depart_et_chacun_son_interieur(self):
        e = neuf()
        self.assertEqual(e.valeur("interieur"), "flou")
        e.choisir_outil("dessin")
        self.assertEqual(e.valeur("interieur"), "vide")

    def test_c2_03_couleur_montree(self):
        e = neuf()
        for outil in ("texte", "fleche"):
            e.choisir_outil(outil)
            self.assertTrue(e.valeur("couleur"))

    def test_c2_06_de_0_a_1_sans_couleur_connue(self):
        e = neuf()
        e.regler("epaisseur", 1)
        self.assertEqual((e.valeur("contour"), e.valeur("epaisseur")), (ROUGE, 1))

    def test_c2_06_zero_et_aucun_sont_un_meme_etat(self):
        e = neuf()
        e.regler("epaisseur", 1)
        e.regler("contour", BLEU)
        e.regler("epaisseur", 0)
        self.assertEqual((e.valeur("contour"), e.valeur("epaisseur")), (None, 0))
        e.regler("epaisseur", 4)
        self.assertEqual((e.valeur("contour"), e.valeur("epaisseur")), (BLEU, 4))
        e.regler("contour", None)
        self.assertEqual(e.valeur("epaisseur"), 0)
        e.regler("contour", VERT)
        self.assertEqual((e.valeur("contour"), e.valeur("epaisseur")), (VERT, 4))
        e.regler("epaisseur", 0)
        e.regler("interieur", "vide")
        self.assertEqual((e.valeur("contour"), e.valeur("epaisseur"), e.epaisseur_minimale()), (VERT, 4, 1))

    def test_c2_06_sur_l_objet_choisi_un_glissement_une_etape(self):
        e = neuf()
        tirer(e, (100, 100), (200, 200))
        nu = e.objets
        n = len(e._passe)
        for v in (1, 3, 6):
            e.regler("epaisseur", v, continu=True)
        e.fin_reglage()
        self.assertEqual((e.objets[0].epaisseur, e.objets[0].contour), (6, ROUGE))
        self.assertEqual(len(e._passe), n + 1)
        e.annuler()
        self.assertEqual(e.objets, nu)

    def test_c2_06_la_fleche_garde_son_epaisseur(self):
        e = neuf()
        e.regler("epaisseur", 0)
        e.choisir_outil("fleche")
        self.assertEqual((e.valeur("epaisseur"), e.epaisseur_minimale()), (3, 1))

    def test_c2_06_cadre_vide_jamais_invisible(self):
        e = neuf()
        e.regler("interieur", "vide")
        self.assertTrue(e.valeur("contour") and e.valeur("epaisseur"))


class Vue(unittest.TestCase):
    def test_c2_17_les_objets_suivent_et_reviennent(self):
        e = neuf()
        tirer(e, (100, 50), (300, 90))
        ecrire(e, (500, 200), "haut")
        e.terminer_saisie()
        avant = e.etat()
        for _ in range(4):
            e.transformer("droite")
        self.assertEqual(e.vue, avant[0])
        self.assertEqual([o.pts for o in e.objets], [o.pts for o in avant[1]])

    def test_c2_18_rogner_annulable(self):
        e = neuf()
        tirer(e, (100, 100), (200, 200))
        e.choisir_outil("rogner")
        tirer(e, (50, 60), (450, 260))
        self.assertEqual((e.largeur, e.hauteur, e.outil), (400, 200, "cadre"))
        self.assertEqual(ob.boite(e.objets[0])[:2], (50, 40))
        e.annuler()
        self.assertEqual((e.largeur, e.hauteur), (900, 480))


if __name__ == "__main__":
    unittest.main()
