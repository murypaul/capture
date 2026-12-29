"""Le premier enregistrement depuis la retouche prend la place du fichier brut (C2.35). Sans affichage."""
import errno
import os
import tempfile
import types
import unittest
from io import BytesIO
from unittest import mock

import gi
from PIL import Image

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib  # noqa: E402

from depoli_capture import app, reglages, sortie  # noqa: E402
from depoli_capture.retouche import Retouche  # noqa: E402
from tests.test_editeur import neuf, tirer  # noqa: E402

SECRET, CACHE = (200, 30, 30), (253, 216, 53)


class Doublure:
    enregistrer = Retouche.enregistrer
    _fin_confirmation = Retouche._fin_confirmation

    def __init__(self, editeur, brut):
        self.editeur, self.brut = editeur, brut
        self.enregistre = None
        self._retour = None
        self.avertissements = []
        bouton = types.SimpleNamespace(set_text=lambda _t: None)
        self.haute = types.SimpleNamespace(enregistrer=types.SimpleNamespace(get_child=lambda: bouton))

    def _rendu_de(self, vue):
        from depoli_capture import objets as ob

        return ob.Rendu(Image.new("RGB", (900, 480), SECRET))

    def rafraichir(self):
        pass

    def _avertir(self, texte):
        self.avertissements.append(texte)


class Remplacement(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dossier = os.path.join(t.name, "captures")
        os.makedirs(self.dossier)
        p = mock.patch.dict(os.environ, XDG_CONFIG_HOME=t.name)
        p.start()
        self.addCleanup(p.stop)
        self.octets = sortie.png(Image.new("RGB", (900, 480), SECRET))
        self.brut = sortie.enregistrer(self.octets, self.dossier, "Capture A", ".png")

    def retouche(self, format_="png"):
        e = neuf(interieur_cadre="couleur", remplissage="#fdd835", dossier=self.dossier, format=format_)
        tirer(e, (100, 100), (400, 300))
        return Doublure(e, (self.brut, self.octets))

    def pixel(self, nom):
        with Image.open(os.path.join(self.dossier, nom)) as i:
            return i.convert("RGB").getpixel((200, 200))

    def test_c2_35_meme_format_meme_nom(self):
        r = self.retouche()
        r.enregistrer()
        self.assertEqual(os.listdir(self.dossier), ["Capture A.png"])
        self.assertEqual(self.pixel("Capture A.png"), CACHE)
        self.assertIsNone(r.brut)

    def test_c2_35_seul_le_premier_remplace(self):
        r = self.retouche()
        r.enregistrer()
        r.enregistrer()
        self.assertEqual(len(os.listdir(self.dossier)), 2)

    def test_c2_35_autre_format_le_brut_disparait(self):
        self.retouche("jpeg").enregistrer()
        self.assertEqual(os.listdir(self.dossier), ["Capture A.jpg"])

    def test_c2_35_autre_format_nom_deja_pris(self):
        with open(os.path.join(self.dossier, "Capture A.jpg"), "wb") as f:
            f.write(b"a un autre")
        self.retouche("jpeg").enregistrer()
        self.assertEqual(sorted(os.listdir(self.dossier)), ["Capture A (2).jpg", "Capture A.jpg"])
        with open(os.path.join(self.dossier, "Capture A.jpg"), "rb") as f:
            self.assertEqual(f.read(), b"a un autre")

    def test_c2_35_brut_change_depuis_il_reste(self):
        autre = self.octets[:-1] + b"x"          # même taille, autre contenu
        with open(self.brut, "wb") as f:
            f.write(autre)
        self.retouche().enregistrer()
        self.assertEqual(len(os.listdir(self.dossier)), 2)
        with open(self.brut, "rb") as f:
            self.assertEqual(f.read(), autre)

    def test_c2_35_brut_devenu_un_lien_il_reste(self):
        cible = os.path.join(os.path.dirname(self.dossier), "ailleurs.png")
        os.rename(self.brut, cible)
        os.symlink(cible, self.brut)
        self.retouche().enregistrer()
        self.assertTrue(os.path.islink(self.brut))
        self.assertEqual(len(os.listdir(self.dossier)), 2)

    def test_c2_35_brut_supprime_depuis(self):
        os.unlink(self.brut)
        r = self.retouche()
        r.enregistrer()
        self.assertEqual(len(os.listdir(self.dossier)), 1)
        self.assertEqual(r.avertissements, [])

    def test_c2_35_le_nouveau_est_en_place_avant_que_l_ancien_disparaisse(self):
        retirer = os.unlink
        vus = []

        def surveiller(chemin, *a, **k):
            if chemin == self.brut:
                vus.append(os.path.getsize(os.path.join(self.dossier, "Capture A.jpg")))
            retirer(chemin, *a, **k)

        with mock.patch("os.unlink", surveiller):
            self.retouche("jpeg").enregistrer()
        self.assertEqual(len(vus), 1)
        self.assertGreater(vus[0], 100)

    def test_c3_07_disque_plein_le_brut_reste_entier(self):
        for format_ in ("png", "jpeg"):
            with self.subTest(format_=format_):
                r = self.retouche(format_)
                plein = OSError(errno.ENOSPC, "Plus de place")
                with mock.patch("os.fsync", side_effect=plein):
                    r.enregistrer()
                self.assertEqual(os.listdir(self.dossier), ["Capture A.png"])
                with open(self.brut, "rb") as f:
                    self.assertEqual(f.read(), self.octets)
                self.assertIn("Plus de place", r.avertissements[0])
                self.assertIn(self.dossier, r.avertissements[0])
                self.assertIsNone(r.enregistre)
                self.assertIsNotNone(r.brut)

    def test_c2_35_brut_impossible_a_retirer_est_signale(self):
        retirer = os.unlink

        def refuser(chemin, *a, **k):
            if chemin == self.brut:
                raise PermissionError(errno.EACCES, "Permission non accordée")
            retirer(chemin, *a, **k)

        r = self.retouche("jpeg")
        with mock.patch("os.unlink", refuser):
            r.enregistrer()
        self.assertEqual(sorted(os.listdir(self.dossier)), ["Capture A.jpg", "Capture A.png"])
        self.assertIn(self.brut, r.avertissements[0])

    def test_c2_35_le_lancement_retient_le_fichier_brut(self):
        image = Image.new("RGB", (30, 20), SECRET)
        pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(image.tobytes()), GdkPixbuf.Colorspace.RGB,
                                                 False, 8, 30, 20, 90)
        choix = {**reglages.DEFAUTS, "dossier": self.dossier}
        chemin, octets = app.Application._enregistrer(None, pixbuf, choix)
        self.assertEqual(os.path.dirname(chemin), self.dossier)
        self.assertTrue(sortie.intact(chemin, octets))
        with Image.open(BytesIO(octets)) as i:
            self.assertEqual(i.size, (30, 20))


if __name__ == "__main__":
    unittest.main()
