"""La retouche au clavier et à la souris simulés (XTEST) : cas classiques, barres, zoom, presse-papiers."""
import os
import shutil
import subprocess
import time
import unittest

from PIL import Image
from Xlib import XK, display

from tests.fenetre import Essai, fond
from tests.outils import PYTHON

ROUGE, BLEU, VERT = "#e53935", "#1e88e5", "#43a047"


class Saisie(Essai):
    def saisir(self, texte="abc", en=(300, 200)):
        self.touche("t")
        self.clic(*en)
        self.taper(texte)
        self.assertIsNotNone(self.etat()["saisie"])

    def test_c2_23_copier_pendant_la_saisie_garde_le_texte(self):
        self.ouvrir()
        self.saisir()
        image = self.copie()
        e = self.etat()
        self.assertEqual((e["saisie"], [o["texte"] for o in e["objets"]], e["copier"]), (None, ["abc"], "Copié"))
        self.autre_image(image, self.original(), "le texte n'est pas dans la sortie")

    def test_c2_23_tourner_pendant_la_saisie(self):
        self.ouvrir()
        self.saisir()
        self.cliquer("droite")
        e = self.etat()
        self.assertEqual((e["saisie"], len(e["objets"]), e["largeur"], e["hauteur"]), (None, 1, 480, 800))

    def test_c2_23_rogner_ou_changer_d_outil_valide_le_texte(self):
        for commande in ("rogner", "fleche"):
            with self.subTest(commande=commande):
                self.ouvrir()
                self.saisir()
                self.cliquer(commande)
                e = self.etat()
                self.assertEqual((e["saisie"], len(e["objets"]), e["outil"]), (None, 1, commande))

    def test_c2_23_annuler_pendant_la_saisie_abandonne(self):
        self.ouvrir()
        self.saisir()
        self.ctrl("z")
        e = self.etat()
        self.assertEqual((e["saisie"], e["objets"]), (None, []))

    def test_c2_07_reprendre_un_texte_puis_le_vider(self):
        self.ouvrir()
        self.saisir("abc", (300, 200))
        self.touche("Escape")
        self.clic(600, 400)         # ailleurs : une saisie vide, retirée par Échap
        self.touche("Escape")
        self.touche("c")
        self.banc.clic(*self.pt(310, 212))
        time.sleep(0.5)
        self.banc.clic(*self.pt(310, 212))
        self.banc.clic(*self.pt(310, 212))
        e = self.etat()
        self.assertIsNotNone(e["saisie"])
        self.assertEqual([o["texte"] for o in e["objets"]], ["abc"], "le texte repris n'est pas en double")
        self.touche("End")
        for _ in range(3):
            self.touche("BackSpace")
        self.touche("Escape")
        self.assertEqual(self.objets(), [])

    def test_c2_07_style_police_et_plusieurs_lignes(self):
        self.ouvrir()
        self.touche("t")
        self.ctrl("b")
        self.ctrl("i")
        self.police("fixe")
        self.clic(300, 200)
        self.taper("xy")
        self.touche("Return")
        self.taper("z")
        self.touche("Escape")
        o = self.objets()[0]
        self.assertEqual(o["texte"], "xy\nz")
        self.assertEqual(self.lire("[(o.gras, o.italique, o.police) for o in fenetre().editeur.objets]"),
                         [[True, True, "fixe"]])

    def test_c2_07_fond_et_couleur_du_texte(self):
        self.ouvrir()
        self.touche("t")
        self.couleur("trait", "bleu")
        self.couleur("remplissage", "blanc")
        self.clic(300, 200)
        self.taper("aa")
        self.touche("Escape")
        o = self.objets()[0]
        self.assertEqual((o["couleur"], o["fond"]), (BLEU, "#ffffff"))
        x, y, _, _ = o["boite"]
        self.assertEqual(self.copie().getpixel((x + 1, y + 1)), (255, 255, 255))

    def test_c2_23_ecrire_sur_un_cadre_colore(self):
        self.banc.regler(interieur_cadre="couleur")
        self.ouvrir()
        self.tirer((100, 100), (400, 200))
        self.touche("t")
        self.clic(200, 150)
        self.assertIsNotNone(self.etat()["saisie"])


class Gestes(Essai):
    def clavier_ailleurs(self):
        """Une autre fenêtre prend le clavier."""
        from Xlib import X

        autre = self.banc.racine.create_window(0, 0, 4, 4, 0, self.banc.d.screen().root_depth, override_redirect=True)
        autre.map()
        self.addCleanup(self.banc.d.set_input_focus, X.PointerRoot, X.RevertToPointerRoot, X.CurrentTime)
        self.addCleanup(autre.destroy)
        autre.set_input_focus(X.RevertToPointerRoot, X.CurrentTime)
        self.banc.d.sync()
        time.sleep(0.15)

    def clavier_revenu(self):
        from Xlib import X

        fenetre = self.banc.d.create_resource_object("window", self.lire("fenetre().get_window().get_xid()"))
        fenetre.set_input_focus(X.RevertToPointerRoot, X.CurrentTime)
        self.banc.d.sync()
        time.sleep(0.15)

    def test_c2_23_espace_lache_hors_de_la_fenetre(self):
        self.ouvrir()
        self.banc.aller(*self.pt(400, 200))
        self.banc.enfoncer("space")
        self.clavier_ailleurs()
        self.banc.lacher("space")               # la retouche ne le voit pas
        self.clavier_revenu()
        avant = self.etat()["image"]
        self.tirer((100, 100), (200, 200))
        e = self.etat()
        self.assertEqual((len(e["objets"]), e["image"]), (1, avant))

    def test_c2_23_geste_interrompu_par_une_perte_du_clavier(self):
        self.ouvrir()
        self.banc.aller(*self.pt(100, 100))
        self.banc.appuyer()
        self.banc.aller(*self.pt(200, 200))
        self.assertTrue(self.etat()["geste"])
        self.clavier_ailleurs()
        self.attendre(lambda e: not e["geste"], "geste abandonné")
        self.banc.relacher()
        self.assertEqual(self.objets(), [])

    def test_c2_11_echap_annule_un_deplacement(self):
        self.ouvrir()
        self.tirer((100, 100), (200, 200))
        avant = self.objets()[0]["boite"]
        self.banc.aller(*self.pt(150, 100))
        self.banc.appuyer()
        self.banc.aller(*self.pt(250, 200))
        self.assertNotEqual(self.objets()[0]["boite"], avant)
        self.touche("Escape")
        self.banc.relacher()
        e = self.etat()
        self.assertEqual((e["objets"][0]["boite"], e["ferme"], e["dialogue"]), (avant, False, False))

    def test_c2_23_clic_sur_une_poignee_rien_a_annuler(self):
        self.ouvrir()
        self.tirer((100, 100), (200, 200))
        self.clic(200, 200)
        self.ctrl("z")
        self.assertEqual(self.objets(), [], "une seule étape : le tracé")

    def test_c2_23_commandes_sans_effet_pendant_un_trace(self):
        self.ouvrir()
        self.banc.aller(*self.pt(100, 100))
        self.banc.appuyer()
        self.banc.aller(*self.pt(200, 200))
        self.ctrl("z")
        self.touche("Delete")
        self.touche("r")
        self.touche("f")
        self.banc.relacher()
        e = self.etat()
        self.assertEqual((len(e["objets"]), e["largeur"], e["outil"]), (1, 800, "cadre"))

    def test_c2_23_objet_hors_de_l_image_refuse(self):
        self.ouvrir()
        x, y = self.pt(0, 0)
        self.banc.tirer((x - 10, y - 10), (x - 2, y - 2))
        self.assertEqual(self.objets(), [])

    def test_c2_23_objet_deplace_reste_rattrapable(self):
        self.ouvrir()
        self.tirer((100, 100), (200, 200))
        self.banc.tirer(self.pt(150, 100), (1590, 890))
        x, y, _, _ = self.objets()[0]["boite"]
        self.assertEqual((x, y), (796, 476))

    def test_c2_08_tracer_dans_un_cadre_vide_tout_juste_trace(self):
        self.banc.regler(interieur_cadre="vide", contour_cadre=ROUGE, epaisseur_cadre=3)
        self.ouvrir()
        self.tirer((100, 100), (500, 400))
        self.tirer((200, 200), (300, 300))
        self.assertEqual(len(self.objets()), 2)

    def test_c2_08_clic_loin_d_une_fleche(self):
        self.ouvrir()
        self.touche("f")
        self.tirer((100, 100), (500, 400))
        self.touche("Escape")
        self.clic(450, 130)
        self.assertIsNone(self.etat()["selection"])
        self.clic(300, 250)
        self.assertEqual(self.etat()["selection"], 1)

    def test_c2_08_boucle_refermee_et_selection_d_un_clic(self):
        self.ouvrir()
        self.touche("d")
        self.tirer((100, 100), (250, 100), (250, 250), (100, 250), (100, 100))
        o = self.objets()
        self.assertEqual((len(o), o[0]["genre"]), (1, "dessin"))
        self.assertEqual(o[0]["pts"][0], o[0]["pts"][-1])
        self.touche("c")
        self.clic(250, 175)
        e = self.etat()
        self.assertEqual((e["selection"], e["outil"], len(e["objets"])), (1, "dessin", 1))

    def test_c2_09_supprimer_annuler_retablir_et_maj(self):
        self.ouvrir()
        for touche in ("Delete", "BackSpace"):
            with self.subTest(touche=touche):
                self.tirer((100, 100), (200, 200))
                self.touche(touche)
                self.assertEqual(self.objets(), [])
                self.ctrl("z")
                self.assertEqual(len(self.objets()), 1)
                self.banc.touche("Control_L", "Shift_L", "z")
                self.assertEqual(self.objets(), [])
        self.banc.enfoncer("Shift_L")
        self.tirer((300, 100), (420, 160))
        self.banc.lacher("Shift_L")
        self.assertEqual(self.objets()[0]["boite"], [300, 100, 120, 120])
        self.touche("f")
        self.banc.enfoncer("Shift_L")
        self.tirer((100, 300), (300, 320))
        self.banc.lacher("Shift_L")
        (_, ay), (_, by) = self.objets()[1]["pts"]
        self.assertEqual(ay, by)

    def test_c2_21_objet_reduit_garde_1_px(self):
        self.ouvrir()
        self.tirer((100, 100), (200, 200))
        self.tirer((200, 200), (100, 100))
        x, y, l, h = self.objets()[0]["boite"]
        self.assertEqual((l, h), (1, 1))

    def test_c2_21_poignees_ecartees_d_un_petit_objet(self):
        self.ouvrir()
        self.tirer((100, 100), (110, 110))
        x, y = self.pt(110, 110)
        self.banc.tirer((x + 9, y + 9), (x + 49, y + 39))       # la poignée est à 9 px du coin
        self.assertEqual(self.objets()[0]["boite"], [100, 100, 50, 40])

    def test_c2_33_tracer_dans_un_cache_et_le_tirer_par_son_bord(self):
        self.ouvrir()
        self.tirer((100, 100), (500, 400))
        self.tirer((200, 200), (300, 300))
        self.assertEqual([o["boite"] for o in self.objets()], [[100, 100, 400, 300], [200, 200, 100, 100]])
        self.banc.aller(*self.pt(250, 250))     # juste tracé : par son bord seulement
        self.assertEqual(self.etat()["curseur"], "crosshair")
        self.banc.aller(*self.pt(203, 250))
        self.assertEqual(self.etat()["curseur"], "move")
        self.clic(150, 350)                     # choisi d'un clic : de partout
        self.banc.aller(*self.pt(155, 350))
        self.assertEqual(self.etat()["curseur"], "move")
        self.tirer((155, 350), (185, 350))
        self.assertEqual([o["boite"] for o in self.objets()], [[130, 100, 400, 300], [200, 200, 100, 100]])

    def test_c2_10_le_dessin_garde_tous_les_points_de_la_souris(self):
        self.ouvrir()
        self.assertFalse(self.lire("fenetre().toile.get_window().get_event_compression()"))

    def test_c2_02_outils_et_c2_03_reglages_propres(self):
        self.ouvrir()
        self.assertEqual(self.etat()["outil"], "cadre")
        for touche, outil in (("f", "fleche"), ("t", "texte"), ("d", "dessin"), ("c", "cadre"), ("x", "rogner")):
            self.touche(touche)
            self.assertEqual(self.etat()["outil"], outil)
        self.touche("c")
        self.couleur("trait", "vert")
        self.touche("d")
        self.assertEqual(self.lire("fenetre().editeur.valeur('interieur')"), "vide")
        self.couleur("trait", "bleu")
        self.tirer((100, 300), (200, 350), (150, 420))
        self.touche("Escape")
        self.touche("c")
        self.tirer((300, 100), (500, 300))
        dessin, cadre = self.objets()
        self.assertEqual((dessin["contour"], dessin["interieur"]), (BLEU, "vide"))
        self.assertEqual((cadre["contour"], cadre["interieur"]), (VERT, "flou"))

    def test_c2_23_la_couleur_montree_est_celle_de_l_outil(self):
        self.banc.regler(couleur_texte=BLEU, couleur_fleche=VERT)
        self.ouvrir()
        for touche, attendu in (("t", BLEU), ("f", VERT)):
            self.touche(touche)
            self.assertEqual(self.lire("fenetre().haute.trait.couleur"), attendu)

    def test_c2_04_grain_avant_et_apres_le_trace(self):
        self.ouvrir()
        self.nombre("grain", "24")
        self.tirer((100, 100), (500, 400))
        self.assertEqual(self.objets()[0]["grain"], 24)
        avant = self.copie()
        self.nombre("grain", "48")
        self.assertEqual(self.objets()[0]["grain"], 48)
        apres = self.presse()
        self.autre_image(avant, apres)
        self.meme_image(apres.crop((0, 0, 90, 90)), self.original().crop((0, 0, 90, 90)))

    def test_c2_23_cadre_vide_sans_contour_impossible(self):
        self.ouvrir()
        self.assertEqual(self.lire("fenetre().editeur.valeur('contour')"), None)
        self.cliquer("vide")
        self.assertIsNotNone(self.lire("fenetre().editeur.valeur('contour')"))
        self.assertGreaterEqual(self.lire("fenetre().editeur.valeur('epaisseur')"), 1)


class Reglages(Essai):
    def valeur(self, nom):
        return self.lire(f"fenetre().editeur.valeur('{nom}')")

    def test_c2_06_epaisseur_et_couleur_vont_ensemble(self):
        self.ouvrir()
        self.nombre("epaisseur", "1")
        self.assertEqual((self.valeur("contour"), self.valeur("epaisseur")), (ROUGE, 1))
        self.couleur("trait", "bleu")
        self.nombre("epaisseur", "0")
        self.assertEqual((self.valeur("contour"), self.valeur("epaisseur")), (None, 0))
        self.nombre("epaisseur", "4")
        self.assertEqual((self.valeur("contour"), self.valeur("epaisseur")), (BLEU, 4))
        self.couleur("trait", "aucun")
        self.assertEqual((self.valeur("epaisseur"), self.lire("fenetre().haute.epaisseur.champ.get_text()")),
                         (0, "0"))
        self.couleur("trait", "vert")
        self.assertEqual((self.valeur("contour"), self.valeur("epaisseur")), (VERT, 4))
        self.nombre("epaisseur", "0")
        self.cliquer("vide")
        self.assertEqual((self.valeur("contour"), self.valeur("epaisseur")), (VERT, 4))
        self.nombre("epaisseur", "0")
        self.assertEqual(self.valeur("epaisseur"), 1, "intérieur vide : 1 px au moins")

    def test_c2_07_la_fleche_garde_son_epaisseur(self):
        self.ouvrir()
        self.nombre("epaisseur", "0")
        self.touche("f")
        self.assertEqual(self.valeur("epaisseur"), 3)
        self.nombre("epaisseur", "0")
        self.assertEqual(self.valeur("epaisseur"), 1)

    def test_c2_32_ecrire_la_valeur(self):
        self.ouvrir()
        for texte, attendu in (("17", 17), ("900", 64), ("1", 4), ("abc", 4), ("12 px", 12)):
            with self.subTest(texte=texte):
                self.nombre("grain", texte)
                self.assertEqual(self.valeur("grain"), attendu)
                self.assertEqual(self.lire("fenetre().haute.grain.champ.get_text()"), str(attendu))
        self.nombre("grain", "40", fin="Escape")
        e = self.etat()
        self.assertEqual((self.valeur("grain"), e["ferme"], e["dialogue"]), (12, False, False))
        self.tirer((100, 100), (300, 300))
        self.nombre("grain", "20", fin=None)
        self.touche("BackSpace")
        self.assertEqual(len(self.objets()), 1, "Retour arrière dans le nombre ne supprime rien")
        self.touche("Escape")

    def test_c2_32_fleches_et_molette_de_1_en_1(self):
        self.ouvrir()
        self.nombre("grain", "40")
        self.banc.clic(*self.milieu("fenetre().haute.grain.champ"))
        self.touche("Up")
        self.assertEqual(self.valeur("grain"), 41)
        self.touche("Down")
        self.touche("Down")
        self.assertEqual(self.valeur("grain"), 39)
        self.touche("Escape")
        self.banc.aller(*self.milieu("fenetre().haute.grain.echelle"))
        self.banc.clic(*self.milieu("fenetre().haute.grain.echelle"), bouton=4)
        v = self.valeur("grain")
        self.banc.clic(*self.milieu("fenetre().haute.grain.echelle"), bouton=4)
        self.assertEqual(self.valeur("grain"), v + 1)
        self.banc.clic(*self.milieu("fenetre().haute.grain.echelle"), bouton=5)
        self.assertEqual(self.valeur("grain"), v)

    def test_c2_32_chaque_clic_sur_la_glissiere_agit(self):
        self.ouvrir()
        x, y, l, h = self.lire("rect(fenetre().haute.grain.echelle)")
        lues = []
        for dx in (60, 30, 80, 20):
            self.banc.clic(x + dx, y + h // 2)
            time.sleep(0.15)
            lues.append(self.valeur("grain"))
        self.assertTrue(lues[1] < lues[0] < lues[2] and lues[3] < lues[1], lues)

    def parcourir(self, nom, bas):
        """Valeurs lues en tirant le curseur d'un bout à l'autre, pixel par pixel."""
        if self.lire(f"fenetre().haute.{nom}.v") != bas:
            self.nombre(nom, str(bas))
        x, y, l, h = self.lire(f"rect(fenetre().haute.{nom}.echelle)")
        y += h // 2
        self.banc.aller(x + 2, y)          # sur le bouton du curseur, à gauche
        self.banc.appuyer()
        lues = []
        for dx in range(x + 2, x + l + 2):
            self.banc.aller(dx, y)
            time.sleep(0.03)            # GTK ne traite qu'un mouvement par image affichée
            lues.append(self.lire(f"fenetre().haute.{nom}.v"))
        self.banc.relacher()
        return lues

    def test_c2_32_crans_d_au_moins_2_4_px(self):
        self.ouvrir()
        for outil, nom, bas, haut in (("c", "grain", 4, 64), ("c", "epaisseur", 0, 20), ("t", "taille", 10, 72)):
            with self.subTest(reglage=nom):
                self.touche(outil)
                lues = self.parcourir(nom, bas)
                crans = sorted(set(lues))
                attendus = self.lire(f"fenetre().haute.{nom}.crans")
                self.assertEqual((crans, crans[0], crans[-1]), (attendus, bas, haut), "tous les crans atteints")
                debut, fin = lues.index(crans[1]), lues.index(crans[-1])
                ecart = (fin - debut) / (len(crans) - 2)
                self.assertGreaterEqual(ecart, 2.4, f"{nom} : {ecart:.2f} px par cran")
                plages = [lues.count(v) for v in crans[1:-1]]
                self.assertLessEqual(max(plages) - min(plages), 1, f"{nom} : écarts inégaux {plages}")

    def test_c2_32_un_glissement_une_etape_sur_l_objet_choisi(self):
        self.ouvrir()
        self.tirer((100, 100), (300, 300))
        nu = self.copie()
        self.parcourir("epaisseur", 0)
        o = self.objets()[0]
        self.assertEqual((o["epaisseur"], o["contour"]), (20, ROUGE))
        self.ctrl("z")
        self.assertEqual(self.objets()[0]["epaisseur"], 0)
        self.meme_image(self.copie(), nu)

    def test_c2_12_reglages_retrouves(self):
        self.ouvrir()
        self.assertEqual((self.valeur("interieur"), self.valeur("contour")), ("flou", None))
        self.touche("d")
        self.assertEqual(self.valeur("interieur"), "vide")
        self.touche("t")
        self.assertEqual(self.valeur("fond"), None)
        self.touche("c")
        self.cliquer("couleur")
        self.couleur("remplissage", "noir")
        self.touche("Escape")
        self.cliquer_abandon()
        self.ouvrir()
        self.assertEqual((self.valeur("interieur"), self.valeur("remplissage")), ("couleur", "#000000"))

    def cliquer_abandon(self):
        self.banc.trace(self.p, "abandon-demande")
        time.sleep(0.2)
        self.banc.clic(*self.milieu("fenetre().dialogue.get_widget_for_response(-3)"))
        self.banc.trace(self.p, "retouche-fermee")


class Places(Essai):
    ROGNAGE = ("x",)

    def positions(self):
        e = self.etat()
        x0, y0 = e["position"]
        positions = {nom: (x - x0, y - y0, l, h) for nom, (x, y, l, h) in self.lire("commandes()").items()}
        tx, ty, tl, th = e["toile"]
        positions["toile"] = (tx - x0, ty - y0, tl, th)
        positions["image"] = (e["image"][0] - x0, e["image"][1] - y0, e["image"][2])
        return positions

    def essayer(self):
        """Parcourt outils, intérieurs et valeurs : chaque nom ne doit avoir qu'une position."""
        vues = {}

        def noter():
            places = self.positions()
            boutons = [(n, v) for n, v in places.items() if n not in ("toile", "image", "segments")]
            for i, (nom, (x, y, l, h)) in enumerate(boutons):
                for autre, (u, v, m, k) in boutons[i + 1:]:
                    self.assertFalse(x < u + m and u < x + l and y < v + k and v < y + h, f"{nom} recouvre {autre}")
            for nom, place in places.items():
                vues.setdefault(nom, set()).add(tuple(place))

        for outil in ("c", "d"):
            self.touche(outil)
            for interieur in ("vide", "couleur", "flou"):
                self.cliquer(interieur)
                for epaisseur, grain in (("1", "4"), ("20", "64")):
                    self.nombre("epaisseur", epaisseur)
                    if interieur == "flou":
                        self.nombre("grain", grain)
                    noter()
        self.touche("f")
        noter()
        self.nombre("epaisseur", "20")
        noter()
        self.touche("t")
        noter()
        self.ctrl("b")
        self.ctrl("i")
        self.nombre("taille", "72")
        self.police("fixe")
        self.couleur("remplissage", "jaune")
        noter()
        self.touche("x")
        noter()
        self.touche("c")
        noter()
        return vues

    def test_c2_14_rien_ne_bouge_a_470_829_830_et_1200_px(self):
        self.ouvrir()
        for largeur, deux_lignes in ((470, True), (829, True), (830, False), (1200, False)):
            with self.subTest(largeur=largeur):
                self.redimensionner(largeur, 600)
                self.assertEqual(self.etat()["etroit"], deux_lignes)
                vues = self.essayer()
                bougees = {nom: places for nom, places in vues.items() if len(places) > 1}
                self.assertEqual(bougees, {})
                for nom, ((x, y, l, *_),) in vues.items():
                    if nom not in ("toile", "image"):
                        self.assertTrue(x >= 0 and x + l <= largeur, f"{nom} dépasse : {x} + {l} > {largeur}")


class Extremes(Essai):
    def verifier(self, l, h, origine=(10, 10)):
        ecran_l, ecran_h = self.ECRAN
        self.ouvrir(l, h, origine)
        e = self.etat()
        barres = self.lire("sum(b.get_preferred_height()[0] for b in (fenetre().haute, fenetre().basse))")
        largeur = max(470, min(l + 24, int(ecran_l * 0.85)))
        hauteur = max(300, min(h + 24 + barres, int(ecran_h * 0.85)))
        self.assertEqual(e["taille"], [largeur, hauteur])
        self.assertEqual(e["position"], [(ecran_l - largeur) // 2, (ecran_h - hauteur) // 2])
        self.assertNotIn(True, [n in self.lire("fenetre().get_window().get_state().value_nicks")
                                for n in ("maximized", "fullscreen")])
        self.assertIn(f"{l} × {h}", e["titre"])
        self.assertEqual((e["largeur"], e["hauteur"]), (l, h))
        (x, y, z), (tx, ty, tl, th) = e["image"], e["toile"]
        self.assertAlmostEqual(z, e["zoom"])
        self.assertTrue(x >= tx and y >= ty and x + l * z <= tx + tl and y + h * z <= ty + th, "image entière")
        self.assertAlmostEqual(x - tx, (tl - l * z) / 2, delta=1)
        self.assertAlmostEqual(y - ty, (th - h * z) / 2, delta=1)
        if l < 400 and h < 300:
            self.assertEqual(z, int(z))
            self.assertTrue(1 <= z <= 8)
            self.assertTrue(z == 1 or (l * z <= 0.6 * tl and h * z <= 0.6 * th), f"zoom {z}")
        else:
            self.assertLessEqual(z, 1)
        self.assertEqual(self.lire("fenetre().basse.zoom.get_text()"), f"{round(z * 100)} %")
        return e

    def test_c2_15_c2_20_de_48_x_28_a_1500_x_850(self):
        for l, h in ((48, 28), (3, 3), (399, 299), (800, 480), (1500, 60), (60, 800), (1500, 850)):
            with self.subTest(taille=(l, h)):
                self.verifier(l, h)

    def test_c2_21_un_cadre_de_1_px(self):
        self.ouvrir(48, 28)
        x, y = self.pt(10, 10)
        z = self.etat()["zoom"]
        self.banc.tirer((x, y), (x + max(z, 4), y + max(z, 4)))
        o = self.objets()
        self.assertEqual(len(o), 1)

    def test_c2_22_redimensionner_reajuste_tant_qu_on_n_a_pas_zoome(self):
        self.ouvrir(800, 480)
        self.redimensionner(470, 400)
        e = self.etat()
        self.assertLess(e["zoom"], 1)
        self.assertLessEqual(e["image"][0] + 800 * e["image"][2], e["toile"][0] + e["toile"][2])


class Geant(Essai):
    ECRAN = (3840, 1080)

    verifier = Extremes.verifier

    def test_c2_13_c2_15_3840_x_1080_reduite_a_l_ecran_jamais_a_la_sortie(self):
        e = self.verifier(3840, 1080, (0, 0))
        self.assertLess(e["zoom"], 1)
        self.meme_image(self.copie(), self.original())


class Zoom(Essai):
    def sous(self, x, y):
        """Le point de l'image sous un point de l'écran."""
        ox, oy, z = self.etat()["image"]
        return (x - ox) / z, (y - oy) / z

    def molette(self, x, y, crans):
        for _ in range(abs(crans)):
            self.banc.clic(x, y, bouton=4 if crans > 0 else 5)

    def test_c2_16_molette_au_point_vise_et_bornes(self):
        self.ouvrir()
        x, y = self.pt(600, 120)
        avant = self.sous(x, y)
        self.molette(x, y, 3)
        self.assertAlmostEqual(self.etat()["zoom"], 1.25 ** 3, places=3)
        apres = self.sous(x, y)
        self.assertLess(max(abs(a - b) for a, b in zip(avant, apres)), 1.5)
        self.molette(x, y, 20)
        self.assertEqual(self.etat()["zoom"], 16)
        self.molette(x, y, -40)
        self.assertGreaterEqual(self.etat()["zoom"], 0.1)
        self.assertLess(self.etat()["zoom"], 0.2)

    def test_c2_16_touches_et_boutons(self):
        self.ouvrir()
        taille = self.etat()["taille"]
        self.touche("equal")
        self.assertEqual(self.etat()["zoom"], 1.25)
        self.touche("minus")
        self.assertEqual(self.etat()["zoom"], 1)
        self.banc.aller(*self.pt(400, 240))
        self.touche("equal")
        self.touche("equal")
        self.touche("1")
        self.assertEqual(self.etat()["zoom"], 1)
        self.touche("0")
        self.redimensionner(600, 500)
        ajuste = self.etat()["zoom"]
        self.assertLess(ajuste, 1)
        for touches in (("0",), ("Control_L", "0")):
            self.touche("1")
            self.assertEqual(self.etat()["zoom"], 1)
            self.banc.touche(*touches)
            self.assertEqual(self.etat()["zoom"], ajuste)
        self.cliquer("un")
        self.assertEqual(self.etat()["zoom"], 1)
        self.cliquer("entiere")
        self.assertEqual(self.etat()["zoom"], ajuste)
        self.assertEqual(taille, [824, taille[1]], "le zoom n'avait pas touché à la fenêtre")
        self.assertEqual(self.etat()["taille"], [600, 500])

    def test_c2_16_plus_proche_voisin_au_dessus_de_100(self):
        self.ouvrir()
        self.molette(*self.pt(400, 240), 7)
        time.sleep(0.3)
        e = self.etat()
        ox, oy, z = e["image"]
        tx, ty, tl, th = e["toile"]
        ecran = self.banc.ecran()
        source = self.original()
        justes = 0
        for ix in range(380, 420, 3):
            for iy in range(225, 255, 3):
                x, y = int(ox + (ix + 0.5) * z), int(oy + (iy + 0.5) * z)
                if tx <= x < tx + tl and ty <= y < ty + th:
                    self.assertEqual(ecran.getpixel((x, y)), source.getpixel((ix, iy)), (ix, iy))
                    justes += 1
        self.assertGreater(justes, 20)

    def test_c2_16_deplacer_la_vue(self):
        self.ouvrir()
        self.molette(*self.pt(400, 240), 4)
        x, y = self.pt(400, 240)
        depart = self.etat()["image"]
        self.banc.tirer((x, y), (x + 60, y + 40), bouton=2)
        e = self.etat()["image"]
        self.assertEqual([round(e[0] - depart[0]), round(e[1] - depart[1])], [60, 40])
        self.banc.enfoncer("space")
        self.banc.tirer((x, y), (x - 30, y - 20))
        self.banc.lacher("space")
        f = self.etat()["image"]
        self.assertEqual([round(f[0] - e[0]), round(f[1] - e[1])], [-30, -20])
        self.banc.touche("Shift_L", "Right")
        g = self.etat()["image"]
        self.assertEqual([round(g[0] - f[0]), round(g[1] - f[1])], [-80, 0])
        self.banc.tirer((x, y), (1599, 899), bouton=2)
        for _ in range(3):
            self.banc.tirer((600, 450), (1599, 899), bouton=2)
        h, t = self.etat()["image"], self.etat()["toile"]
        self.assertLessEqual(h[0], t[0] + t[2] - 20)
        self.assertLessEqual(h[1], t[1] + t[3] - 20)

    def test_c2_16_les_objets_suivent_et_le_zoom_ne_change_pas_la_sortie(self):
        self.ouvrir()
        self.tirer((100, 100), (300, 250))
        boite = self.objets()[0]["boite"]
        avant = self.copie()
        self.molette(*self.pt(200, 200), 4)
        self.assertEqual(self.objets()[0]["boite"], boite)
        self.tirer((350, 150), (420, 200))
        for lu, voulu in zip(self.objets()[1]["boite"], (350, 150, 70, 50)):
            self.assertAlmostEqual(lu, voulu, delta=1)   # un pixel d'écran au plus, à ce zoom
        self.ctrl("z")
        self.meme_image(self.copie(), avant)

    def test_c2_23_annuler_garde_le_zoom_et_redimensionner_le_centre(self):
        self.ouvrir()
        self.molette(*self.pt(200, 200), 5)
        self.tirer((180, 180), (230, 220))
        z = self.etat()["zoom"]
        self.ctrl("z")
        self.assertEqual(self.etat()["zoom"], z)

        def centre():
            tx, ty, tl, th = self.etat()["toile"]
            return self.sous(tx + tl / 2, ty + th / 2)

        avant = centre()
        l, h = self.etat()["taille"]
        self.redimensionner(l - 60, h - 80)
        apres = centre()
        self.assertEqual(self.etat()["zoom"], z)
        self.assertLess(max(abs(a - b) for a, b in zip(avant, apres)), 2)


class Vues(Essai):
    def test_c2_17_rotations_et_miroirs(self):
        self.ouvrir(300, 200)
        source = self.original()
        t = Image.Transpose
        for touches, attendu in ((("r",), source.transpose(t.ROTATE_270)),
                                 (("r",), source.transpose(t.ROTATE_180)),
                                 (("Shift_L", "r"), source.transpose(t.ROTATE_270)),
                                 (("Shift_L", "r"), source),
                                 (("h",), source.transpose(t.FLIP_LEFT_RIGHT)),
                                 (("h",), source),
                                 (("v",), source.transpose(t.FLIP_TOP_BOTTOM)),
                                 (("v",), source)):
            with self.subTest(touches=touches):
                self.banc.touche(*touches)
                self.meme_image(self.copie(), attendu)
        self.ctrl("z")
        self.meme_image(self.copie(), source.transpose(t.FLIP_TOP_BOTTOM))

    def test_c2_17_un_texte_reste_droit_et_c2_19_le_flou_tient(self):
        self.ouvrir()
        self.tirer((100, 100), (300, 250))
        self.touche("t")
        self.clic(500, 300)
        self.taper("aaaa")
        self.touche("Escape")
        boite = self.objets()[1]["boite"]
        self.cliquer("droite")
        o = self.objets()
        self.assertEqual(o[1]["boite"][2:], boite[2:])
        x, y, l, h = o[0]["boite"]
        self.assertEqual((l, h), (150, 200))
        sortie = self.copie()
        tourne = self.original().transpose(Image.Transpose.ROTATE_270)
        cache = (x, y, x + l, y + h)
        self.autre_image(sortie.crop(cache), tourne.crop(cache))
        grain = sortie.crop((x, y, x + 10, y + 10)).getcolors()
        self.assertEqual(len(grain), 1, "le flou reste en blocs nets, sans agrandissement ni mélange")

    def test_c2_18_rogner_au_relachement_et_annuler(self):
        self.ouvrir()
        self.touche("x")
        self.tirer((100, 50), (500, 350))
        e = self.etat()
        self.assertEqual((e["largeur"], e["hauteur"], e["outil"]), (400, 300, "cadre"))
        self.meme_image(self.copie(), self.original().crop((100, 50, 500, 350)))
        self.ctrl("z")
        self.assertEqual(self.etat()["largeur"], 800)


class Exports(Essai):
    def fichiers(self):
        return sorted(os.listdir(self.dossier))

    def ouvrir_avec_dossier(self, **reglages):
        self.dossier = os.path.join(self.banc.dossier, "images", "sortie")
        shutil.rmtree(self.dossier, ignore_errors=True)
        os.makedirs(self.dossier)
        self.banc.regler(dossier=self.dossier, **reglages)
        self.ouvrir()

    def test_c2_10_copier_et_enregistrer_laissent_la_fenetre(self):
        self.ouvrir_avec_dossier()
        self.tirer((100, 100), (300, 250))
        place = self.lire("commandes()")
        self.ctrl("s")
        e = self.attendre(lambda e: e["enregistrer"] == "Enregistré", "confirmation")
        self.assertEqual(self.lire("commandes()"), place, "aucun bouton ne change de taille")
        self.assertFalse(e["ferme"])
        self.attendre(lambda e: e["enregistrer"] == "Enregistrer", "retour après 1,5 s", 3)
        self.touche("Return")
        self.assertEqual(self.etat()["copier"], "Copié")
        self.assertEqual(self.lire("commandes()"), place)
        self.tirer((400, 100), (500, 200))
        self.ctrl("s")
        time.sleep(0.3)
        self.ctrl("c")
        self.assertEqual(len(self.fichiers()), 2)
        self.assertFalse(self.etat()["ferme"])

    def test_c2_11_fermeture_a_la_main_et_question(self):
        self.ouvrir()
        self.tirer((100, 100), (300, 250))
        self.touche("Escape")           # la sélection d'abord
        e = self.etat()
        self.assertEqual((e["selection"], e["ferme"], e["dialogue"]), (None, False, False))
        self.touche("Escape")           # rien n'a été copié : une question
        self.banc.trace(self.p, "abandon-demande")
        time.sleep(0.2)
        self.banc.clic(*self.milieu("fenetre().dialogue.get_widget_for_response(-6)"))
        self.assertEqual((self.etat()["dialogue"], len(self.objets())), (False, 1))
        self.cliquer("copier")
        self.touche("Escape")
        self.banc.trace(self.p, "retouche-fermee")

    def test_c2_11_echap_ferme_d_abord_la_palette(self):
        self.ouvrir()
        self.banc.clic(*self.milieu("fenetre().haute.trait.bouton"))
        time.sleep(0.2)
        self.assertTrue(self.lire("fenetre().haute.trait.nuancier.get_visible()"))
        self.touche("Escape")
        time.sleep(0.2)
        e = self.etat()
        self.assertEqual((self.lire("fenetre().haute.trait.nuancier.get_visible()"), e["dialogue"], e["ferme"]),
                         (False, False, False))

    def test_c2_26_sans_question_apres_enregistrement_avec_apres_annulation(self):
        self.ouvrir_avec_dossier()
        self.tirer((100, 100), (300, 250))
        self.ctrl("s")
        self.touche("Escape")           # désélectionne
        self.ctrl("z")
        self.touche("Escape")           # annulé après l'export : non exporté
        self.banc.trace(self.p, "abandon-demande")
        time.sleep(0.2)
        self.banc.clic(*self.milieu("fenetre().dialogue.get_widget_for_response(-6)"))
        self.banc.touche("Control_L", "Shift_L", "z")
        self.touche("Escape")
        self.banc.trace(self.p, "retouche-fermee")

    def test_c2_03_jpeg_qualite_choisie_dans_la_retouche(self):
        self.ouvrir_avec_dossier()
        self.cliquer("format")
        time.sleep(0.2)
        self.banc.clic(*self.milieu("fenetre().basse.formats['jpeg']"))
        self.ctrl("s")
        self.attendre(lambda e: e["enregistrer"] == "Enregistré", "confirmation")
        (nom,) = self.fichiers()
        self.assertTrue(nom.endswith(".jpg"), nom)
        self.assertEqual(Image.open(os.path.join(self.dossier, nom)).size, (800, 480))

    def test_c3_07_dossier_absent_message_et_fenetre_ouverte(self):
        absent = self.banc.dossier + "/absent/la-bas"
        self.banc.regler(dossier=absent)
        self.ouvrir()
        self.ctrl("s")
        self.banc.trace(self.p, "echec-signale")
        self.assertIn(absent, self.lire("fenetre().dialogue.get_content_area().get_children()[0].get_text()"))
        e = self.etat()
        self.assertEqual((e["ferme"], e["dialogue"]), (False, True))
        self.banc.clic(*self.milieu("fenetre().dialogue.get_widget_for_response(-7)"))
        self.assertFalse(self.etat()["dialogue"])


class Suivi(Essai):
    """Le presse-papiers réel pendant la retouche, relu par un autre client."""

    def ouvrir_par_la_vignette(self):
        self.arreter()
        self.zone = (100, 100, 800, 480)
        self.lancer()
        self.tracer_ecran(*self.zone, False)
        x, y, l, h = (int(v) for v in self.banc.trace(self.p, "vignette")[2:])
        self.banc.clic(x + l // 2, y + h // 2)
        self.banc.trace(self.p, "retouche")
        time.sleep(0.3)

    def test_c2_01_vignette_puis_retouche_c2_24_le_presse_papiers_suit(self):
        self.ouvrir_par_la_vignette()
        self.meme_image(self.presse(), self.original())
        self.assertEqual(self.etat()["copier"], "Copié")
        self.tirer((100, 100), (400, 300))
        floutee = self.presse()
        self.autre_image(floutee, self.original())
        self.assertEqual(self.etat()["copier"], "Copié")
        self.touche("Escape")
        self.touche("Escape")           # image au presse-papiers : aucune question
        self.banc.trace(self.p, "retouche-fermee")

    def test_c2_24_une_autre_copie_n_est_jamais_ecrasee(self):
        self.ouvrir_par_la_vignette()
        autre = self.banc.copier_texte("autre chose")
        self.attendre(lambda e: e["copier"] == "Copier", "bouton")
        self.tirer((100, 100), (400, 300))
        self.assertIsNone(self.presse(), "l'autre copie a été écrasée")
        self.assertEqual(self.etat()["copier"], "Copier")
        self.banc.arreter(autre)

    def test_c2_01_c2_25_par_maj_rien_avant_copier(self):
        self.banc.copier_texte("avant")
        self.lances.clear()
        self.ouvrir()
        self.tirer((100, 100), (400, 300))
        self.assertIsNone(self.presse())
        self.assertEqual(self.etat()["copier"], "Copier")
        self.cliquer("copier")
        premiere = self.presse()
        self.tirer((500, 100), (700, 300))
        self.autre_image(self.presse(), premiere)

    def cache(self):
        self.ouvrir_par_la_vignette()
        self.tirer((100, 100), (400, 300))
        floutee = self.presse()
        self.autre_image(floutee, self.original())
        return floutee

    def retenu(self, attendu):
        self.meme_image(self.presse(), attendu, "le presse-papiers a été remplacé")
        self.assertEqual(self.etat()["copier"], "Copier")

    def test_c2_34_annuler_supprimer_deplacer_reduire(self):
        gestes = {"annuler": lambda: self.ctrl("z"), "supprimer": lambda: self.touche("Delete"),
                  "déplacer": lambda: self.tirer((100, 200), (160, 200)),
                  "réduire": lambda: self.tirer((400, 300), (300, 250)),
                  "flèche du clavier": lambda: self.touche("Right"),
                  "vider": lambda: (self.cliquer("vide"))}
        for nom, geste in gestes.items():
            with self.subTest(geste=nom):
                floutee = self.cache()
                geste()
                self.retenu(floutee)
                self.cliquer("copier")          # explicite : l'image affichée passe
                self.autre_image(self.presse(), floutee)
                self.assertEqual(self.etat()["copier"], "Copié")

    def test_c2_36_annuler_un_rognage(self):
        self.ouvrir_par_la_vignette()
        self.touche("x")
        self.tirer((100, 50), (500, 350))
        rognee = self.presse()
        self.meme_image(rognee, self.original().crop((100, 50, 500, 350)))
        self.ctrl("z")
        self.retenu(rognee)

    def test_c2_36_trait_de_dessin_epais(self):
        self.ouvrir_par_la_vignette()
        self.touche("d")
        self.nombre("epaisseur", "12")
        self.tirer((100, 200), (300, 210), (500, 200))
        biffee = self.presse()
        self.autre_image(biffee, self.original())
        self.ctrl("z")
        self.retenu(biffee)

    def test_c2_36_flou_sur_un_aplat_a_l_ecran_et_au_presse_papiers(self):
        secret = fond(1600, 900)
        sorties = []
        for couleur in ((220, 20, 20), (20, 20, 220)):
            secret.paste(couleur, (300, 250, 450, 350))     # 200 à 350 sur 150 à 250 de la capture
            self.banc.peindre(secret)
            self.ouvrir_par_la_vignette()
            self.cliquer("couleur")
            self.couleur("remplissage", "noir")
            self.tirer((180, 130), (370, 270))
            self.touche("Escape")
            self.cliquer("flou")
            self.tirer((60, 60), (500, 400))
            self.assertEqual(len(self.objets()), 2)
            sorties.append((self.presse(), self.lire("fenetre().editeur.objets[1].graine")))
        self.banc.peindre(self.image)
        # Tirages différents : même tirage imposé, puis rendu comparé hors de la fenêtre.
        from depoli_capture import objets as ob

        rendus = []
        for couleur in ((220, 20, 20), (20, 20, 220)):
            image = fond(1600, 900)
            image.paste(couleur, (300, 250, 450, 350))
            rendu = ob.Rendu(image.crop((100, 100, 900, 580)))
            aplat = ob.Objet("cadre", ((180, 130), (370, 270)), 1, interieur="couleur", epaisseur=0,
                             remplissage="#000000")
            flou = ob.Objet("cadre", ((60, 60), (500, 400)), 2, interieur="flou", epaisseur=0, graine=sorties[0][1])
            rendus.append(rendu.aplatir((aplat, flou)))
        self.meme_image(*rendus)
        self.meme_image(sorties[0][0], rendus[0], "la fenêtre ne rend pas comme le modèle")


class Clavier(Essai):
    """Disposition française : AZERTY, touches mortes, touche Compose sur AltGr."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        subprocess.run(["setxkbmap", "-option", "compose:ralt", "fr"], env=cls.banc.env, check=True)
        XK.load_keysym_group("xkb")
        cls.banc.d.close()
        cls.banc.d = display.Display(cls.banc.nom)      # relit la disposition
        cls.banc.racine = cls.banc.d.screen().root

    def test_c2_29_verr_maj_sans_effet(self):
        self.ouvrir(300, 200)
        self.touche("Caps_Lock")
        self.addCleanup(self.banc.touche, "Caps_Lock")
        self.touche("r")
        self.assertEqual((self.etat()["largeur"], self.lire("fenetre().editeur.vue[4]")), (200, 1))
        self.banc.touche("Shift_L", "r")
        self.assertEqual(self.lire("fenetre().editeur.vue[4]"), 0)
        self.touche("f")
        self.assertEqual(self.etat()["outil"], "fleche")

    def test_c2_29_touches_1_et_0_en_azerty_et_au_pave(self):
        self.ouvrir()
        for un, zero in (("ampersand", "agrave"), ("KP_End", "KP_Insert")):
            with self.subTest(un=un):
                self.touche("equal")
                self.assertEqual(self.etat()["zoom"], 1.25)
                self.touche(un)
                self.assertEqual(self.etat()["zoom"], 1)
                self.redimensionner(600, 500)
                self.assertEqual(self.etat()["zoom"], 1)
                self.touche(zero)
                self.assertLess(self.etat()["zoom"], 1)
                self.redimensionner(824, 643)

    def saisir(self, *suite):
        self.ouvrir()
        self.touche("t")
        self.clic(300, 200)
        for touches in suite:
            self.banc.touche(*((touches,) if isinstance(touches, str) else touches))
        time.sleep(0.2)
        return self.objets()[0]["texte"]

    def test_c2_30_touches_mortes_accents_et_compose(self):
        self.assertEqual(self.saisir("dead_circumflex", "e", "eacute", "agrave", "Multi_key", "o", "c"), "êéà©")

    def test_c2_30_coller_un_texte_brut(self):
        self.banc.copier_texte("un\r\ndeux é")
        self.lances.clear()
        self.assertEqual(self.saisir(("Control_L", "v")), "un\ndeux é")


class Fleches(Essai):
    def test_c2_31_1_px_10_avec_ctrl_une_rafale_une_etape(self):
        self.ouvrir()
        self.tirer((100, 100), (200, 200))
        for _ in range(3):
            self.touche("Right")
        self.ctrl("Down")
        self.assertEqual(self.objets()[0]["boite"], [103, 110, 100, 100])
        self.ctrl("z")
        self.assertEqual(self.objets()[0]["boite"], [100, 100, 100, 100])
        self.ctrl("z")
        self.assertEqual(self.objets(), [])


class Gestionnaire(Essai):
    """Sous le gestionnaire de fenêtres de Cinnamon, sur l'écran d'essai, avec son propre bus."""

    @classmethod
    def setUpClass(cls):
        if not shutil.which("muffin"):
            raise unittest.SkipTest("muffin absent")
        super().setUpClass()
        cls.banc._lancer(["dbus-run-session", "--", "muffin", "--sm-disable"])
        temoin = cls.banc.d.intern_atom("_NET_SUPPORTING_WM_CHECK")
        cls.banc.attendre(lambda: cls.banc.racine.get_full_property(temoin, 0), "muffin", 20)
        time.sleep(1)

    def test_c2_27_devant_les_autres_avec_le_clavier(self):
        self.zone = (100, 100, 800, 480)
        self.lancer()
        self.tracer_ecran(*self.zone, False)
        x, y, l, h = (int(v) for v in self.banc.trace(self.p, "vignette")[2:])
        autre = self.banc._lancer([PYTHON, "-c", "import gi; gi.require_version('Gtk', '3.0'); "
                                   "from gi.repository import Gtk; w = Gtk.Window(); w.maximize(); "
                                   "w.show_all(); Gtk.main()"])
        self.lances.append(autre)
        time.sleep(1.5)                 # une autre application a pris la main depuis la capture
        self.banc.clic(x + l // 2, y + h // 2)
        self.banc.trace(self.p, "retouche")
        time.sleep(1)
        active = self.banc.racine.get_full_property(self.banc.d.intern_atom("_NET_ACTIVE_WINDOW"), 0).value[0]
        self.assertEqual(active, self.lire("fenetre().get_window().get_xid()"))
        self.assertTrue(self.lire("fenetre().has_toplevel_focus()"))
        self.touche("t")
        self.assertEqual(self.etat()["outil"], "texte")


if __name__ == "__main__":
    unittest.main()
