"""Le flou du programme : ce qu'il lit, ce qu'il laisse fuir, ce qu'il couvre."""
import collections
import random
import string
import unittest

import cairo
import numpy as np
from PIL import Image

from depoli_capture import flou, geometrie, objets as ob
from tests.images import ZONE, bits, decoupe, page, taille_texte, texte_pango

ALPHABET = "abcdefghijkmnpqrstuvwxyz23456789"
JEUX = ((("white"), (20, 20, 20)), ((32, 34, 38), (225, 225, 225)),
        ("white", (200, 0, 0)), ((236, 236, 240), (0, 70, 180)))
FORME = ((30.25, 20.5), (200.75, 31), (180, 90.25), (90.5, 60.75), (41, 88))


def mots(n, longueur, graine=1, alphabet=ALPHABET):
    r = random.Random(graine)
    return ["".join(r.choices(alphabet, k=longueur)) for _ in range(n)]


def jumelles():
    """Deux pages au contenu différent, de même état dans la zone donnée."""
    return page(mots(1, 18, 5)[0]), page(mots(1, 18, 9)[0])


class Flou(unittest.TestCase):
    def test_c2_05_meme_etat_meme_tirage_memes_octets(self):
        reference = decoupe(page("k7xq2mzp4w"))
        for grain in (4, 10, 13, 64):
            attendu = flou.flouter(reference, grain, 7).tobytes()
            for mot in mots(40, 10):
                zone = decoupe(page(mot))
                self.assertEqual(flou.etat(zone), flou.etat(reference))
                self.assertEqual(flou.flouter(zone, grain, 7).tobytes(), attendu)

    def test_c2_05_fuite_mesuree_sur_le_programme(self):
        alphabet = string.ascii_letters + string.digits
        for fond, encre in JEUX:
            for longueur, limite in ((4, 0.0), (10, 0.0), (16, 0.0)):
                r = random.Random(longueur)
                etats = collections.Counter(
                    flou.etat(decoupe(page("".join(r.choices(alphabet, k=longueur)), fond, encre)))
                    for _ in range(400))
                fuite = bits(etats)
                with self.subTest(fond=fond, encre=encre, longueur=longueur, bits=round(fuite, 2)):
                    self.assertLessEqual(fuite, limite + 1e-9)

    def test_c2_05_attaque_par_200_mots_de_passe(self):
        essais = mots(200, 10)
        pages = [decoupe(page(m)) for m in essais]

        def retrouves(sorties_essais, cibles):
            tableau = np.stack([np.asarray(s, np.int32).ravel() for s in sorties_essais])
            return sum(int(((tableau - np.asarray(c, np.int32).ravel()) ** 2).sum(1).argmin() == k)
                       for k, c in enumerate(cibles))

        for grain in (5, 8, 13):
            # Témoin : la même attaque vient à bout d'une mosaïque ordinaire.
            def ordinaire(z):
                return z.resize((-(-z.width // grain), -(-z.height // grain)), Image.BOX)

            temoin = [ordinaire(z) for z in pages]
            aveugle = [flou.flouter(z, grain, 0) for z in pages]
            cibles = [flou.flouter(z, grain, 1000 + k) for k, z in enumerate(pages)]
            with self.subTest(grain=grain):
                self.assertGreater(retrouves(temoin, temoin), 150)
                self.assertLessEqual(retrouves(aveugle, cibles), 4)

    def test_c2_05_aucune_fuite_du_texte_quelles_que_soient_police_longueur_et_marges(self):
        """Le rendu du poste (Pango, sous-pixels) et des rectangles serrés, là où la quantité d'encre varie."""
        jeux = (("Ubuntu 10", (1, 1, 1), (0.45, 0.45, 0.45), string.digits),
                ("DejaVu Sans 11", (1, 1, 1), (0.13, 0.13, 0.13), string.ascii_letters + string.digits),
                ("Ubuntu Bold 10", (0.13, 0.13, 0.15), (0.88, 0.88, 0.88), string.ascii_letters + string.digits),
                ("DejaVu Sans Mono 10", (1, 1, 1), (0.1, 0.35, 0.8), string.digits))
        for police, fond, encre, alphabet in jeux:
            for sous_pixels in (True, False):
                for longueur in (4, 16):
                    essais = mots(60, longueur, 3, alphabet)
                    large, haut = taille_texte(essais, police, sous_pixels)
                    pages = [texte_pango(t, police, fond, encre, (large + 140, haut + 50), (60, 25), sous_pixels)
                             for t in essais]
                    for mx, my in ((0, -3), (3, 0), (20, 8), (50, 20)):
                        zone = (60 - mx, 25 - my, 60 + large + mx, 25 + haut + my)
                        with self.subTest(police=police, sous_pixels=sous_pixels, longueur=longueur, marges=(mx, my)):
                            self.assertEqual(len({flou.etat(im.crop(zone)) for im in pages}), 1)

    def test_c2_05_deux_reponses_de_longueur_differente(self):
        for paire in (("oui", "non"), ("Positif", "Négatif"), ("true", "false"), ("Favorable", "Défavorable")):
            for largeur in (40, 80, 160):
                for haut in (18, 30):
                    etats = {flou.etat(texte_pango(t, "Ubuntu 10", (1, 1, 1), (0.13, 0.13, 0.13), (260, 60), (16, 20))
                                       .crop((10, 14, 10 + largeur, 14 + haut))) for t in paire}
                    with self.subTest(paire=paire, largeur=largeur, haut=haut):
                        self.assertEqual(len(etats), 1)

    def test_c2_05_gros_chiffres(self):
        for corps in (30, 60, 120, 240):
            for gras in ("", "Bold "):
                pages = {flou.etat(texte_pango(f"{k:02}", f"DejaVu Sans {gras}{corps * 72 // 96}", (1, 1, 1),
                                               (0.08, 0.08, 0.08), (int(corps * 1.44) + 20, int(corps * 1.2)), (10, 0)))
                         for k in range(0, 100, 3)}
                with self.subTest(corps=corps, gras=gras):
                    self.assertEqual(len(pages), 1)

    def test_le_fond_garde_sa_couleur(self):
        for fond in ((20, 27, 36), (27, 36, 48), (38, 49, 63), (250, 246, 235), (12, 40, 12)):
            zone = Image.new("RGB", (240, 60), fond)
            self.assertEqual(flou.etat(zone)[0][0], fond)
            moyenne = np.asarray(flou.flouter(zone, 10, 1)).reshape(-1, 3).mean(0)
            teinte = moyenne - moyenne.mean() - (np.array(fond) - np.mean(fond))
            self.assertLess(abs(teinte).max(), 6, fond)

    def test_une_grande_surface_donne_sa_couleur(self):
        """Le flou suit les couleurs du dessous : un aplat étendu y paraît, à sa place."""
        im = Image.new("RGB", (300, 120), "white")
        im.paste((255, 230, 0), (150, 0, 300, 120))
        sortie = np.asarray(flou.flouter(im, 10, 1), float)
        self.assertGreater(sortie[:, :60, 2].mean(), 200)
        self.assertLess(sortie[:, 240:, 2].mean(), 110)


class Couverture(unittest.TestCase):
    """C2.28 : un pixel touché par la forme est remplacé en entier."""

    def rendus(self, genre, points, **champs):
        a, b = jumelles()
        o = ob.Objet(genre, points, 1, interieur="flou", grain=6, graine=11, contour=None, epaisseur=0, **champs)
        ra, rb = ob.Rendu(a), ob.Rendu(b)
        zone = ra.zone(o)
        self.assertEqual(flou.etat(decoupe(a, zone)), flou.etat(decoupe(b, zone)), "jeu d'essai mal choisi")
        return a, b, np.asarray(ra.aplatir([o])), np.asarray(rb.aplatir([o]))

    def couverture(self, points, largeur, hauteur):
        """Couverture anticrénelée de la forme : au-dessus de 0, le pixel est touché."""
        s = cairo.ImageSurface(cairo.FORMAT_A8, largeur, hauteur)
        cr = cairo.Context(s)
        ob._chemin(cr, points)
        cr.close_path()
        cr.fill()
        s.flush()
        return np.frombuffer(s.get_data(), np.uint8).reshape(hauteur, s.get_stride())[:, :largeur] > 0

    def test_c2_28_trace_libre_aucun_pixel_touche_ne_depend_du_contenu(self):
        r = random.Random(4)
        formes = [FORME] + [tuple((r.randrange(4, 1600) / 4, r.randrange(4, 420) / 4) for _ in range(6))
                            for _ in range(12)]
        formes.append(((10, 40.0), (300, 40.5), (10, 41.0)))       # plus mince qu'un pixel
        for forme in formes:
            with self.subTest(forme=forme[:2]):
                try:
                    a, b, sa, sb = self.rendus("dessin", forme)
                except AssertionError as erreur:
                    if "mal choisi" in str(erreur):
                        continue
                    raise
                touche = self.couverture(forme, 420, 110)
                self.assertTrue(np.array_equal(sa[touche], sb[touche]))
                # Ailleurs, les images restent ce qu'elles étaient : remplacé ou intact, jamais mêlé.
                intact = (sa == np.asarray(a)).all(2) & (sb == np.asarray(b)).all(2)
                self.assertTrue((intact | (sa == sb).all(2)).all())

    def test_c2_28_cadre_bords_compris(self):
        a, b, sa, sb = self.rendus("cadre", ((20, 36), (330, 72)))
        self.assertTrue(np.array_equal(sa[36:72, 20:330], sb[36:72, 20:330]))
        self.assertFalse(np.array_equal(np.asarray(a)[36:72, 20:330], np.asarray(b)[36:72, 20:330]))


class Rendu(unittest.TestCase):
    def test_c2_19_apres_rotation_miroir_rognage_le_flou_est_recalcule(self):
        original = page("k7xq2mzp4w")
        vue = geometrie.entiere(*original.size)
        for op in ("droite", "miroir_h"):
            vue = geometrie.tourner(vue, op)
        vue = geometrie.rogner(vue, (5, 30, 100, 300))
        image = geometrie.image(original, vue)
        o = ob.Objet("cadre", ((10, 20), (80, 220)), 1, interieur="flou", grain=9, graine=3, contour=None,
                     epaisseur=0)
        sortie = ob.Rendu(image).aplatir([o])
        self.assertEqual(sortie.crop((10, 20, 80, 220)).tobytes(),
                         flou.flouter(image.crop((10, 20, 80, 220)), 9, 3).tobytes())

    def test_c2_03_aucun_contour_le_long_de_la_corde(self):
        image = Image.new("RGB", (300, 200), (255, 255, 255))
        trace = ((20, 100), (60, 20), (240, 20), (280, 100))
        for interieur in ("vide", "couleur", "flou"):
            with self.subTest(interieur=interieur):
                o = ob.Objet("dessin", trace, 1, interieur=interieur, contour="#e53935", epaisseur=5,
                             remplissage="#43a047", graine=1)
                sortie = np.asarray(ob.Rendu(image).aplatir([o])).astype(int)
                corde = sortie[96:105, 60:240]
                rouge = (corde == (229, 57, 53)).all(2)
                self.assertFalse(rouge.any())
                self.assertTrue((sortie[18:23, 100:200] == (229, 57, 53)).all(2).any())

    def test_c2_17_vues_exactes(self):
        image = Image.effect_noise((37, 23), 80).convert("RGB")
        vue = geometrie.entiere(37, 23)
        for suite in (["droite"] * 4, ["gauche"] * 4, ["miroir_h"] * 2, ["miroir_v"] * 2, ["droite", "gauche"]):
            v = vue
            for op in suite:
                v = geometrie.tourner(v, op)
            self.assertEqual(v, vue, suite)
        attendus = {"droite": Image.Transpose.ROTATE_270, "gauche": Image.Transpose.ROTATE_90,
                    "miroir_h": Image.Transpose.FLIP_LEFT_RIGHT, "miroir_v": Image.Transpose.FLIP_TOP_BOTTOM}
        r = random.Random(2)
        v, suite = vue, image
        for _ in range(60):
            op = r.choice(list(attendus))
            v, suite = geometrie.tourner(v, op), suite.transpose(attendus[op])
            self.assertEqual(geometrie.image(image, v).tobytes(), suite.tobytes())
        coupe = geometrie.rogner(v, (3, 4, 11, 9))
        self.assertEqual(geometrie.image(image, coupe).tobytes(), suite.crop((3, 4, 14, 13)).tobytes())


if __name__ == "__main__":
    unittest.main()
