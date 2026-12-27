"""Octets écrits, mise en place des fichiers, réglages."""
import os
import struct
import pathlib
import tempfile
import unittest
from io import BytesIO
from unittest import mock

from PIL import Image

from depoli_capture import reglages, sortie


def bavarde():
    image = Image.effect_noise((91, 57), 70).convert("RGB")
    image.info.update(comment=b"secret", dpi=(72, 72), exif=b"Exif\0\0secret", icc_profile=b"x" * 200)
    return image


class Encodage(unittest.TestCase):
    def test_c3_01_png_sans_metadonnee_bloc_par_bloc(self):
        image = bavarde()
        octets = sortie.png(image)
        self.assertEqual(octets[:8], b"\x89PNG\r\n\x1a\n")
        i, blocs = 8, []
        while i < len(octets):
            n, nom = struct.unpack(">I4s", octets[i:i + 8])
            blocs.append(nom)
            i += 12 + n
        self.assertEqual(i, len(octets), "rien après la fin")
        self.assertEqual((blocs[0], blocs[-1], set(blocs[1:-1])), (b"IHDR", b"IEND", {b"IDAT"}))
        self.assertEqual(Image.open(BytesIO(octets)).tobytes(), image.tobytes())

    def test_c3_01_jpeg_sans_metadonnee_segment_par_segment_en_444(self):
        octets = sortie.jpeg(bavarde(), 80)
        self.assertEqual(octets[:2], b"\xff\xd8")
        i, segments, echantillons = 2, [], []
        while True:
            self.assertEqual(octets[i], 0xff)
            genre = octets[i + 1]
            segments.append(genre)
            n = int.from_bytes(octets[i + 2:i + 4], "big")
            if genre == 0xc0:
                corps = octets[i + 4:i + 2 + n]
                echantillons = [corps[7 + 3 * k] for k in range(corps[5])]
            i += 2 + n
            if genre == 0xda:
                break
        # Ni APPn (0xe0 à 0xef) ni commentaire (0xfe) : tables, image et balayage seuls.
        self.assertEqual(set(segments), {0xdb, 0xc0, 0xc4, 0xda})
        self.assertEqual(echantillons, [0x11, 0x11, 0x11])
        self.assertEqual(octets[-2:], b"\xff\xd9")
        self.assertEqual(octets.count(b"\xff\xd9"), 1)
        self.assertNotIn(b"secret", octets)
        self.assertEqual(Image.open(BytesIO(octets)).size, (91, 57))


class Fichiers(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)

    def test_c3_02_aucun_fichier_ecrase(self):
        d = os.path.join(self.t.name, "Captures")
        chemins = [sortie.enregistrer(bytes([k]), d, "Capture x", ".png") for k in range(4)]
        self.assertEqual([os.path.basename(c) for c in chemins],
                         ["Capture x.png", "Capture x (2).png", "Capture x (3).png", "Capture x (4).png"])
        self.assertEqual([pathlib.Path(c).read_bytes() for c in chemins], [bytes([k]) for k in range(4)])
        self.assertEqual(len(os.listdir(d)), 4, "aucun brouillon laissé")

    def test_c3_02_sans_lien_dur(self):
        with mock.patch("os.link", side_effect=OSError(95, "non géré")):
            a = sortie.enregistrer(b"a", self.t.name, "n", ".png")
            b = sortie.enregistrer(b"b", self.t.name, "n", ".png")
        self.assertEqual((pathlib.Path(a).read_bytes(), pathlib.Path(b).read_bytes()), (b"a", b"b"))
        self.assertEqual(sorted(os.listdir(self.t.name)), ["n (2).png", "n.png"])

    def test_c3_07_dossier_absent_ou_protege_rien_de_commence(self):
        absent = os.path.join(self.t.name, "partage", "absent")
        with self.assertRaises(OSError):
            sortie.enregistrer(b"x", absent, "n", ".png", creer=False)
        self.assertEqual(os.listdir(self.t.name), [])
        protege = os.path.join(self.t.name, "protege")
        os.mkdir(protege, 0o500)
        with self.assertRaises(PermissionError):
            sortie.enregistrer(b"x", protege, "n", ".png")
        self.assertEqual(os.listdir(protege), [])

    def test_c3_07_disque_plein_rien_de_commence(self):
        with mock.patch("os.fsync", side_effect=OSError(28, "plus de place")):
            with self.assertRaises(OSError):
                sortie.enregistrer(b"x" * 1000, self.t.name, "n", ".png")
        self.assertEqual(os.listdir(self.t.name), [])


class Reglages(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        p = mock.patch.dict(os.environ, XDG_CONFIG_HOME=t.name)
        p.start()
        self.addCleanup(p.stop)

    def ecrire_brut(self, texte):
        os.makedirs(os.path.dirname(reglages.chemin()), exist_ok=True)
        with open(reglages.chemin(), "wb") as f:
            f.write(texte)

    def test_c3_08_fichier_abime_jamais_bloquant(self):
        for brut in (b"", b"{", b"[1,2]", b"null", b"\xff\xfe\0", b"[" * 50000, b'{"grain": "10"}',
                     b'{"grain": 999, "police": "x", "contour_cadre": [1], "gras": 1}'):
            self.ecrire_brut(brut)
            with self.subTest(brut=brut[:20]):
                self.assertEqual(reglages.lire(), reglages.DEFAUTS)

    def test_c3_08_deux_fenetres_chacune_ses_changements(self):
        reglages.ecrire({"grain": 20})
        reglages.ecrire({"taille": 40})
        lu = reglages.lire()
        self.assertEqual((lu["grain"], lu["taille"]), (20, 40))

    def test_c2_12_premier_lancement(self):
        lu = reglages.lire()
        self.assertEqual((lu["interieur_cadre"], lu["contour_cadre"], lu["epaisseur_cadre"]), ("flou", None, 0))
        self.assertEqual((lu["interieur_dessin"], lu["grain"]), ("vide", 10))


if __name__ == "__main__":
    unittest.main()
