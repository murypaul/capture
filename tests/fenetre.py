"""La retouche ouverte pour de vrai dans l'écran d'essai : tracer avec Maj, puis agir et relire."""
import math
import random
import time
import unittest

from PIL import Image, ImageChops

from tests.outils import Banc

COULEURS = ("aucun", "noir", "blanc", "rouge", "orange", "jaune", "vert", "bleu", "violet")


def fond(largeur, hauteur):
    """Des pixels tous situables : une découpe décalée d'un seul pixel se voit."""
    hasard = random.Random(largeur * 7919 + hauteur)
    grain = Image.frombytes("L", (largeur, hauteur), hasard.randbytes(largeur * hauteur))
    degrade = Image.linear_gradient("L")
    vers = lambda motif: motif.resize((largeur, hauteur), Image.BILINEAR)
    return Image.merge("RGB", (vers(degrade.transpose(Image.Transpose.ROTATE_90)), vers(degrade), grain))


def identiques(a, b):
    return a.size == b.size and ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox() is None


class Essai(unittest.TestCase):
    ECRAN = (1600, 900)
    PRESSE = False

    @classmethod
    def setUpClass(cls):
        cls.banc = Banc(*cls.ECRAN, depart=60, presse=cls.PRESSE)
        cls.addClassCleanup(cls.banc.fermer)        # même si la préparation échoue ensuite
        cls.image = fond(*cls.ECRAN)
        cls.banc.peindre(cls.image)

    def setUp(self):
        self.p = None
        self.lances = []
        self.banc.regler()
        self.addCleanup(self.arreter)

    def arreter(self):
        for p in self.lances:
            self.banc.arreter(p)
        self.lances.clear()

    # Ouvrir

    def lancer(self, *options):
        self.p = self.banc.pilote(*options)
        self.lances.append(self.p)
        return self.p

    def tracer_ecran(self, x, y, l, h, maj):
        self.banc.trace(self.p, "prise")
        if maj:
            self.banc.enfoncer("Shift_L")
        self.banc.tirer((x, y), (x + l - 1, y + h - 1))
        if maj:
            self.banc.lacher("Shift_L")

    def ouvrir(self, l=800, h=480, origine=(100, 100)):
        """Maj au relâchement : la retouche, sans rien copier."""
        self.arreter()
        self.zone = (*origine, l, h)
        self.lancer()
        self.tracer_ecran(*self.zone, True)
        self.banc.trace(self.p, "retouche")
        self.attendre(lambda e: e["toile"][2] > 1 and (e["ferme"] is False), "fenêtre prête")
        time.sleep(0.2)

    def original(self):
        x, y, l, h = self.zone
        return self.image.crop((x, y, x + l, y + h))

    # Lire

    def lire(self, expression):
        return self.banc.lire(self.p, expression)

    def etat(self):
        time.sleep(0.06)
        return self.lire("etat()")

    def attendre(self, condition, quoi, delai=8):
        def voir():
            e = self.lire("etat()")
            return (e,) if condition(e) else None
        try:
            return self.banc.attendre(voir, quoi, delai)[0]
        except AssertionError as erreur:
            raise AssertionError(f"{erreur}\n{self.lire('etat()')}") from None

    def objets(self):
        return self.etat()["objets"]

    # Agir

    def pt(self, x, y):
        """Un point de l'image, sur l'écran."""
        ox, oy, z = self.etat()["image"]
        return ox + x * z, oy + y * z

    def clic(self, x, y, bouton=1):
        self.banc.clic(*self.pt(x, y), bouton=bouton)

    def tirer(self, *points, bouton=1):
        self.banc.tirer(*(self.pt(*p) for p in points), bouton=bouton)

    def milieu(self, expression):
        time.sleep(0.05)
        x, y, l, h = self.lire(f"rect({expression})")
        return x + l // 2, y + h // 2

    def cliquer(self, nom):
        """Une commande des barres, par son nom."""
        time.sleep(0.05)
        x, y, l, h = self.lire("commandes()")[nom]
        self.banc.clic(x + l // 2, y + h // 2)

    def couleur(self, palette, nom):
        """palette : "trait" ou "remplissage"."""
        self.banc.clic(*self.milieu(f"fenetre().haute.{palette}.bouton"))
        time.sleep(0.15)
        self.banc.clic(*self.milieu(f"fenetre().haute.{palette}.choix[{COULEURS.index(nom)}]"))
        time.sleep(0.15)

    def police(self, code):
        self.cliquer("police")
        time.sleep(0.15)
        self.banc.clic(*self.milieu(f"fenetre().haute.polices['{code}']"))
        time.sleep(0.15)

    def touche(self, *noms):
        self.banc.touche(*noms)

    def ctrl(self, *noms):
        self.banc.touche("Control_L", *noms)

    def taper(self, texte):
        noms = {" ": "space", ",": "comma", ".": "period", "-": "minus"}
        for c in texte:
            self.banc.touche(noms.get(c, c), pause=0.02)

    def nombre(self, nom, texte, fin="Return"):
        """Écrire dans la case d'un réglage chiffré : "epaisseur", "grain" ou "taille"."""
        self.banc.clic(*self.milieu(f"fenetre().haute.{nom}.champ"))
        self.ctrl("a")
        self.taper(texte)
        if fin:
            self.touche(fin)
        time.sleep(0.1)

    def redimensionner(self, largeur, hauteur):
        fenetre = self.banc.d.create_resource_object("window", self.lire("fenetre().get_window().get_xid()"))
        fenetre.configure(width=largeur, height=hauteur)
        self.banc.d.sync()
        self.attendre(lambda e: e["taille"] == [largeur, hauteur], f"fenêtre en {largeur} x {hauteur}")
        time.sleep(0.25)

    # Sortie

    def copie(self):
        """Ce qu'un autre programme colle après « Copier »."""
        self.cliquer("copier")
        time.sleep(0.15)
        return self.banc.coller()

    def presse(self):
        time.sleep(0.25)
        return self.banc.coller()

    def meme_image(self, a, b, message=""):
        self.assertIsNotNone(a, message or "presse-papiers vide")
        self.assertEqual(a.size, b.size, message)
        self.assertTrue(identiques(a, b), message or "images différentes")

    def autre_image(self, a, b, message=""):
        self.assertFalse(identiques(a, b), message or "images identiques")

    def aligne(self, v):
        return math.floor(v + 0.5)
