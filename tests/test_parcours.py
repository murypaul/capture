"""Le geste entier, le programme tel quel : tracer, coller ailleurs, finir. Sélection, options, durées."""
import os
import random
import subprocess
import time
import unittest

from PIL import Image
from Xlib import X

from tests.fenetre import fond, identiques
from tests.outils import LANCEUR, PYTHON, Banc


class Parcours(unittest.TestCase):
    ECRAN = (1600, 900)
    PRESSE = True
    ECHELLE = 1

    @classmethod
    def setUpClass(cls):
        cls.banc = Banc(*cls.ECRAN, depart=100, presse=cls.PRESSE, echelle=cls.ECHELLE)
        cls.addClassCleanup(cls.banc.fermer)
        cls.image = cls.fabriquer()
        cls.banc.peindre(cls.image)

    @classmethod
    def fabriquer(cls):
        return fond(*cls.ECRAN)

    def setUp(self):
        self.lances = []
        self.banc.regler()
        self.addCleanup(lambda: [self.banc.arreter(p) for p in self.lances])
        self.banc.copier_texte("avant")
        self.autre = self.banc.processus[-1]
        self.lances.append(self.autre)

    def lancer(self, *options, env=None):
        p = self.banc.programme(*options, env=env)
        self.lances.append(p)
        return p

    def selectionner(self, *options):
        p = self.lancer(*options)
        self.banc.trace(p, "prise")
        return p

    def fin(self, p, delai=15):
        try:
            return p.wait(delai)
        except subprocess.TimeoutExpired:
            self.fail(f"le programme ne finit pas :\n{self.banc.journal(p)}")

    def zone(self, x, y, l, h):
        return self.image.crop((x, y, x + l, y + h))

    def meme(self, a, b, message=""):
        self.assertIsNotNone(a, message or "presse-papiers sans image")
        self.assertEqual(a.size, b.size, message)
        self.assertTrue(identiques(a, b), message or "images différentes")

    def presse_intacte(self):
        r = subprocess.run(["xclip", "-selection", "clipboard", "-o"], env=self.banc.env, capture_output=True,
                           timeout=10)
        self.assertEqual(r.stdout, b"avant")


class Geste(Parcours):
    def test_c1_02_c1_08_tracer_relacher_coller(self):
        p = self.selectionner()
        self.banc.tirer((200, 150), (699, 449))
        self.banc.trace(p, "vignette")
        self.meme(self.banc.coller(), self.zone(200, 150, 500, 300))
        self.assertIsNone(p.poll(), "la vignette est encore là")

    def test_c1_05_c1_09_reste_collable_apres_la_fin(self):
        p = self.selectionner()
        self.banc.tirer((200, 150), (699, 449))
        self.banc.trace(p, "vignette")
        self.assertEqual(self.fin(p), 0)        # la vignette s'efface, le gestionnaire garde l'image
        self.meme(self.banc.coller(), self.zone(200, 150, 500, 300))

    def test_c1_09_vignette_reste_sous_la_souris_puis_disparait(self):
        p = self.selectionner()
        self.banc.tirer((200, 150), (699, 449))
        x, y, l, h = (int(v) for v in self.banc.trace(p, "vignette")[2:])
        self.banc.aller(x + l // 2, y + h // 2)
        time.sleep(5)
        self.assertEqual(self.banc.traces(p, "vignette-retiree"), [])
        debut = time.time()
        self.banc.aller(100, 100)
        self.banc.trace(p, "vignette-retiree", 8)
        self.assertAlmostEqual(time.time() - debut, 4, delta=0.6)

    def test_c1_03_echap_et_clic_droit_annulent(self):
        for annuler in (lambda: self.banc.touche("Escape"), lambda: self.banc.clic(400, 300, 3)):
            p = self.selectionner()
            self.banc.aller(100, 100)
            annuler()
            self.assertEqual(self.fin(p), 0)
            self.assertEqual(self.banc.traces(p, "offert"), [])
            self.presse_intacte()

    def test_c1_03_moins_de_3_px_on_recommence(self):
        p = self.selectionner()
        self.banc.tirer((100, 100), (101, 300))
        time.sleep(0.2)
        self.assertEqual((p.poll(), self.banc.traces(p, "offert")), (None, []))
        self.banc.tirer((100, 100), (102, 102))
        self.banc.trace(p, "offert")
        self.meme(self.banc.coller(), self.zone(100, 100, 3, 3))

    def test_c1_14_d_un_coin_a_l_autre(self):
        p = self.selectionner()
        self.banc.tirer((1599, 899), (0, 0))
        self.banc.trace(p, "offert")
        self.meme(self.banc.coller(), self.image)

    def test_c1_07_entree_impr_ecran_et_ctrl_a(self):
        for touches in (("Return",), ("Print",), ("Control_L", "a")):
            with self.subTest(touches=touches):
                p = self.selectionner()
                self.banc.aller(300, 300)
                self.banc.touche(*touches)
                self.banc.trace(p, "offert")
                self.meme(self.banc.coller(), self.image)
                self.banc.arreter(p)

    def test_c1_07_options_ecran_et_tout(self):
        for option in ("--ecran", "--tout"):
            with self.subTest(option=option):
                p = self.lancer(option)
                self.banc.trace(p, "vignette")
                self.assertEqual(self.banc.traces(p, "prise"), [], "aucune sélection")
                self.meme(self.banc.coller(), self.image)
                self.assertEqual(self.fin(p), 0)

    def test_c1_13_touche_tenue_au_lancement(self):
        for nom in ("Print", "Return"):
            with self.subTest(touche=nom):
                self.banc.enfoncer(nom)
                try:
                    p = self.selectionner()
                    time.sleep(1.5)         # la touche se répète pendant ce temps
                    self.assertEqual((p.poll(), self.banc.traces(p, "offert")), (None, []))
                finally:
                    self.banc.lacher(nom)
                time.sleep(0.2)
                self.assertEqual(self.banc.traces(p, "offert"), [])
                self.banc.touche(nom)
                self.banc.trace(p, "offert")
                self.banc.arreter(p)

    def test_c1_10_second_lancement_pendant_la_selection(self):
        premier = self.selectionner()
        second = self.lancer()
        self.assertEqual(self.fin(second), 0)
        self.assertEqual((len(self.banc.traces(second, "deja-en-selection")), self.banc.traces(second, "fige")), (1, []))
        self.banc.tirer((100, 100), (299, 199))
        self.banc.trace(premier, "offert")
        self.meme(self.banc.coller(), self.zone(100, 100, 200, 100))

    def test_c1_10_la_vignette_precedente_n_est_pas_capturee(self):
        premier = self.selectionner()
        self.banc.tirer((100, 100), (299, 199))
        self.banc.trace(premier, "vignette")
        second = self.lancer("--tout")
        self.banc.trace(second, "vignette")
        self.banc.trace(premier, "vignette-retiree")
        self.meme(self.banc.coller(), self.image, "la vignette précédente est dans la capture")

    def test_c1_11_clavier_deja_pris(self):
        fenetre = self.banc.racine.create_window(0, 0, 10, 10, 0, self.banc.d.screen().root_depth,
                                                 override_redirect=True)
        fenetre.map()
        self.addCleanup(self.banc.d.sync)
        self.addCleanup(fenetre.destroy)
        fenetre.grab_keyboard(False, X.GrabModeAsync, X.GrabModeAsync, X.CurrentTime)
        self.banc.d.sync()
        debut = time.time()
        p = self.lancer()
        self.assertEqual(self.fin(p), 1)
        self.assertGreater(time.time() - debut, 1.0)
        self.assertIn("pris par une autre fenêtre", self.banc.journal(p))
        self.presse_intacte()
        self.banc.d.ungrab_keyboard(X.CurrentTime)
        self.banc.d.sync()

    def test_c1_15_definition_changee_pendant_la_selection(self):
        p = self.selectionner()
        self.banc.aller(200, 200)
        self.banc.appuyer()
        self.banc.aller(400, 400)
        subprocess.run(["xrandr", "--fb", "1400x800"], env=self.banc.env, capture_output=True, timeout=10)
        self.addCleanup(subprocess.run, ["xrandr", "--fb", "1600x900"], env=self.banc.env, capture_output=True)
        try:
            self.assertEqual(self.fin(p), 0)
        finally:
            self.banc.relacher()
        self.assertEqual(self.banc.traces(p, "offert"), [])
        self.presse_intacte()

    def test_c1_16_vignette_hors_du_panneau(self):
        racine, d = self.banc.racine, self.banc.d
        zones = d.intern_atom("_NET_WORKAREA")
        connus = d.intern_atom("_NET_SUPPORTED")
        temoin = d.intern_atom("_NET_SUPPORTING_WM_CHECK")
        # Le bureau annonce une zone de travail : 40 px de panneau en bas.
        racine.change_property(connus, d.intern_atom("ATOM"), 32, [zones, temoin])
        racine.change_property(temoin, d.intern_atom("WINDOW"), 32, [racine.id])
        racine.change_property(zones, d.intern_atom("CARDINAL"), 32, [0, 0, 1600, 860])
        for atome in (zones, connus, temoin):
            self.addCleanup(d.sync)
            self.addCleanup(racine.delete_property, atome)
        d.sync()
        p = self.selectionner()
        self.banc.tirer((200, 150), (699, 449))
        x, y, l, h = (int(v) for v in self.banc.trace(p, "vignette")[2:])
        self.assertLessEqual(y + h, 860)
        self.assertEqual((x + l, y + h), (1600 - 16, 860 - 16))

    def test_c2_01_maj_au_relachement_rien_de_copie(self):
        p = self.selectionner()
        self.banc.enfoncer("Shift_L")
        self.banc.tirer((200, 150), (699, 449))
        self.banc.lacher("Shift_L")
        self.banc.trace(p, "retouche")
        time.sleep(0.3)
        self.assertEqual((self.banc.traces(p, "offert"), self.banc.traces(p, "vignette")), ([], []))
        self.presse_intacte()

    def fichiers_ecrits(self):
        """Tout fichier de l'essai, hors réglages, verrous et journaux."""
        trouves = []
        for racine_, _, noms in os.walk(self.banc.dossier):
            for n in noms:
                if not n.endswith((".verrou", ".log")) and n != "reglages.json":
                    trouves.append(os.path.relpath(os.path.join(racine_, n), self.banc.dossier))
        return sorted(trouves)

    def test_c3_06_rien_sur_le_disque_sans_enregistrement(self):
        avant = self.fichiers_ecrits()
        p = self.selectionner()
        self.banc.tirer((200, 150), (699, 449))
        self.assertEqual(self.fin(p), 0)
        nouveaux = [f for f in set(self.fichiers_ecrits()) - set(avant) if ".cache" not in f]
        self.assertEqual(nouveaux, [])

    def test_c3_04_option_fichier(self):
        dossier = os.path.join(self.banc.dossier, "images", "direct")
        self.banc.regler(dossier=dossier)
        os.makedirs(dossier)
        p = self.selectionner("--fichier")
        self.banc.tirer((200, 150), (699, 449))
        self.assertEqual(self.fin(p), 0)
        (nom,) = os.listdir(dossier)
        self.meme(Image.open(os.path.join(dossier, nom)).convert("RGB"), self.zone(200, 150, 500, 300))
        self.assertEqual(self.banc.traces(p, "offert"), [])
        self.presse_intacte()

    def test_c3_07_capture_directe_en_echec_va_au_presse_papiers(self):
        absent = os.path.join(self.banc.dossier, "images", "absent", "la-bas")
        self.banc.regler(dossier=absent)
        p = self.selectionner("--fichier")
        self.banc.tirer((200, 150), (699, 449))
        self.banc.trace(p, "vignette")
        self.meme(self.banc.coller(), self.zone(200, 150, 500, 300))
        self.assertEqual(self.fin(p), 1)
        self.assertIn(absent, self.banc.journal(p))
        self.assertFalse(os.path.exists(absent))
        self.meme(self.banc.coller(), self.zone(200, 150, 500, 300), "perdue à la fin du programme")


class SansGestionnaire(Parcours):
    PRESSE = False

    def test_c1_05_attend_d_etre_remplace(self):
        p = self.selectionner()
        self.banc.tirer((200, 150), (699, 449))
        self.banc.trace(p, "vignette-retiree", 8)
        time.sleep(0.5)
        self.assertIsNone(p.poll(), "l'image serait perdue")
        self.assertEqual(self.banc.fenetres(), [], "le programme doit être invisible")
        self.meme(self.banc.coller(), self.zone(200, 150, 500, 300))
        self.lances.append(self.banc.copier_texte("apres") or self.banc.processus[-1])
        self.assertEqual(self.fin(p), 0)


class Bruit(Parcours):
    ECRAN = (3840, 1080)

    @classmethod
    def fabriquer(cls):
        return Image.frombytes("RGB", cls.ECRAN, random.Random(17).randbytes(3840 * 1080 * 3))

    def test_c1_17_12_mo_se_collent_entiers_programme_ouvert_puis_fini(self):
        p = self.lancer("--tout")
        self.banc.trace(p, "vignette")
        octets = self.banc.coller_octets()
        self.assertGreater(len(octets), 12_000_000)
        self.meme(self.banc.coller(), self.image)
        self.assertIsNone(p.poll())
        self.assertEqual(self.fin(p, 30), 0)
        self.meme(self.banc.coller(), self.image, "tronquée après la fin")


class Durees(Parcours):
    ECRAN = (3840, 1080)

    def test_c1_04_figer_puis_proposer(self):
        figer, proposer, dessin, pire = [], [], [], []
        for _ in range(5):
            debut = time.time()
            p = self.selectionner()
            dessin.append(int(self.banc.trace(p, "premier-dessin")[1]) / 1000 - debut)
            figer.append(int(self.banc.trace(p, "fige")[1]) / 1000 - debut)
            self.banc.aller(100, 100)
            self.banc.appuyer()
            for i in range(1, 60):
                self.banc.aller(100 + i * 60, 100 + i * 15)
            self.banc.relacher()
            relache = int(self.banc.trace(p, "relache")[1])
            proposer.append((int(self.banc.trace(p, "propose")[1]) - relache) / 1000)
            pire.append(float(self.banc.trace(p, "dessins")[4]))
            self.banc.arreter(p)
        print(f"\nC1.4, 3840 x 1080, médianes sur 5 : écran figé {sorted(figer)[2] * 1000:.0f} ms, "
              f"premier dessin {sorted(dessin)[2] * 1000:.0f} ms, image proposée {sorted(proposer)[2] * 1000:.0f} ms, "
              f"pire redessin du tracé {max(pire):.1f} ms")
        self.assertLess(sorted(dessin)[2], 0.2, "écran figé, lancement compris")
        self.assertLess(sorted(proposer)[2], 0.1, "image proposée, vignette comprise")


class Echelle2(Parcours):
    ECHELLE = 2

    def test_c1_08_gdk_scale_2_au_pixel_pres(self):
        p = self.selectionner()
        self.banc.tirer((201, 151), (700, 450))
        x, y, l, h = (int(v) for v in self.banc.trace(p, "vignette")[2:])
        self.meme(self.banc.coller(), self.zone(201, 151, 500, 300))
        self.assertEqual((l, h), (212, 72), "la vignette garde sa taille logique")
        self.banc.arreter(p)

    def test_c2_01_retouche_a_l_echelle_2(self):
        p = self.lancer()
        self.banc.trace(p, "prise")
        self.banc.enfoncer("Shift_L")
        self.banc.tirer((201, 151), (700, 450))
        self.banc.lacher("Shift_L")
        self.banc.trace(p, "retouche")


if __name__ == "__main__":
    unittest.main()
