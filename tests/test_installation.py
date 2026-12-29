"""installer.sh et la touche Impr. écran, dans un dossier personnel jetable et des réglages en fichier."""
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

RACINE = pathlib.Path(__file__).resolve().parent.parent
CINNAMON = "org.cinnamon.desktop.keybindings"
PERSO = CINNAMON + ".custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/{}/"


def cinnamon():
    if not shutil.which("gsettings"):
        return False
    liste = subprocess.run(["gsettings", "list-schemas"], capture_output=True, text=True).stdout.split()
    return CINNAMON + ".media-keys" in liste


class Poste(unittest.TestCase):
    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.racine = pathlib.Path(dossier.name)
        self.home = self.racine / "Mon dossier"
        self.home.mkdir()
        self.sources = self.racine / "sources"
        shutil.copytree(RACINE, self.sources, ignore=shutil.ignore_patterns(".*", "__pycache__", "tests"))
        self.env = {"HOME": str(self.home), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8",
                    "GSETTINGS_BACKEND": "keyfile"}
        self.app = self.home / ".local/share/depoli-capture"
        self.commande = self.home / ".local/bin/depoli-capture"
        self.etat = self.home / ".local/state/depoli-capture/touche.json"

    def lancer(self, *commande, **env):
        return subprocess.run([str(c) for c in commande], env={**self.env, **env}, capture_output=True, text=True,
                              timeout=60)

    def installer(self, *options, code=0, **env):
        r = self.lancer("bash", self.sources / "installer.sh", *options, **env)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r

    def lire(self, schema, cle):
        r = self.lancer("gsettings", "get", schema, cle)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip().removeprefix("@as ")

    def ecrire(self, schema, cle, valeur):
        r = self.lancer("gsettings", "set", schema, cle, valeur)
        self.assertEqual(r.returncode, 0, r.stderr)


class Installation(Poste):
    def test_c4_installer_puis_mettre_a_jour(self):
        self.installer()
        self.assertEqual(self.lancer(self.commande, "--version").returncode, 0)
        self.assertFalse(self.etat.exists(), "la touche ne change pas sans --touche")
        (self.sources / "depoli_capture/__init__.py").write_text(
            (RACINE / "depoli_capture/__init__.py").read_text().replace('__version__ = "', '__version__ = "9'))
        r = self.installer()
        self.assertTrue(self.lancer(self.commande, "--version").stdout.startswith("9"))
        self.assertIn("Versions précédentes", r.stdout)
        self.assertEqual(len(list((self.app / "versions").iterdir())), 2)

    def test_c4_version_defectueuse_ne_remplace_rien(self):
        self.installer()
        avant = os.readlink(self.app / "courante")
        (self.sources / "depoli_capture/__main__.py").write_text("raise SystemExit(3)\n")
        r = self.installer(code=1)
        self.assertIn("Version en place inchangée", r.stderr)
        self.assertEqual(os.readlink(self.app / "courante"), avant)

    def test_c4_ne_touche_pas_ce_qui_n_est_pas_a_lui(self):
        self.commande.parent.mkdir(parents=True)
        self.commande.write_text("#!/bin/sh\n")
        self.installer(code=1)
        self.assertEqual(self.commande.read_text(), "#!/bin/sh\n")
        self.commande.unlink()
        self.app.mkdir(parents=True)
        (self.app / "a").write_text("a")
        self.installer(code=1)
        self.assertEqual([p.name for p in self.app.iterdir()], ["a"])

    def test_c4_retirer_liste_sans_supprimer(self):
        self.installer()
        r = self.installer("--retirer")
        for chemin in (self.app, self.commande):
            self.assertIn(str(chemin), r.stdout)
            self.assertTrue(chemin.exists())


@unittest.skipUnless(cinnamon(), "réglages de Cinnamon absents")
class Touche(Poste):
    SYSTEME = CINNAMON + ".media-keys"

    def test_c4_prise_puis_rendue(self):
        self.ecrire(CINNAMON, "custom-list", "['custom0', 'custom2']")
        self.ecrire(self.SYSTEME, "screenshot", "['Print', 'F9']")
        self.installer("--touche")
        self.assertEqual(self.lire(self.SYSTEME, "screenshot"), "['F9']")
        self.assertEqual(self.lire(self.SYSTEME, "area-screenshot"), "['<Shift>Print']")
        self.assertEqual(self.lire(CINNAMON, "custom-list"), "['custom0', 'custom2', 'custom1']")
        perso = PERSO.format("custom1")
        self.assertEqual(self.lire(perso, "binding"), "['Print']")
        commande = self.lire(perso, "command")
        self.assertIn("Mon\\\\ dossier", commande)      # une ligne de commande, chemin à espace protégé

        avant = self.etat.read_text()
        self.installer("--touche")                      # une mise à jour ne perd pas l'état d'origine
        self.assertEqual(self.etat.read_text(), avant)
        self.assertEqual(self.lire(CINNAMON, "custom-list"), "['custom0', 'custom2', 'custom1']")

        self.installer("--retirer")
        self.assertEqual(self.lire(self.SYSTEME, "screenshot"), "['Print', 'F9']")
        self.assertEqual(self.lire(CINNAMON, "custom-list"), "['custom0', 'custom2']")
        self.assertEqual(self.lire(perso, "binding"), "[]")
        self.assertFalse(self.etat.exists())

    def test_c4_raccourci_efface_a_la_main_puis_repris(self):
        self.installer("--touche")
        self.ecrire(CINNAMON, "custom-list", "[]")
        self.installer("--touche")
        self.assertEqual(json.loads(self.etat.read_text())["systeme"], {"screenshot": ["Print"]})
        self.installer("--retirer")
        self.assertEqual(self.lire(self.SYSTEME, "screenshot"), "['Print']")

    def test_c4_reglage_change_depuis_garde(self):
        self.installer("--touche")
        self.ecrire(self.SYSTEME, "screenshot", "['F8']")
        self.installer("--retirer")
        self.assertEqual(self.lire(self.SYSTEME, "screenshot"), "['F8']")

    def test_c4_touche_deja_prise_par_un_autre_raccourci(self):
        self.ecrire(CINNAMON, "custom-list", "['custom0']")
        self.ecrire(PERSO.format("custom0"), "name", "autre")
        self.ecrire(PERSO.format("custom0"), "binding", "['Print']")
        r = self.installer("--touche", code=1)
        self.assertIn("autre", r.stderr)
        self.assertEqual(self.lire(CINNAMON, "custom-list"), "['custom0']")
        self.assertEqual(self.lire(self.SYSTEME, "screenshot"), "['Print']")
        self.assertFalse(self.etat.exists())
