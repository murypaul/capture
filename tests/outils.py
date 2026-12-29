"""Banc des essais : un Xephyr isolé, le programme lancé dedans, souris et clavier simulés par XTEST.

Il se loge dans le serveur X désigné par DISPLAY : tout essai qui l'emploie doit n'être lancé que sur
demande (DEPOLI_CAPTURE_ESSAIS_X=1), jamais par la seule suite « discover ».
"""
import json
import os
import select
import shutil
import signal
import subprocess
import tempfile
import time

from PIL import Image
from Xlib import X, XK, display
from Xlib.ext import xtest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANCEUR = os.path.join(RACINE, "depoli-capture")
PYTHON = "/usr/bin/python3"


def numero_libre(depart):
    for n in range(depart, depart + 40):
        if not os.path.exists(f"/tmp/.X11-unix/X{n}") and not os.path.exists(f"/tmp/.X{n}-lock"):
            return n
    raise RuntimeError("aucun affichage libre")


class Banc:
    """Un écran X à part, avec sa configuration, son dossier d'exécution et ses images."""

    def __init__(self, largeur=1600, hauteur=900, depart=20, presse=False, echelle=1):
        self.largeur, self.hauteur, self.echelle = largeur, hauteur, echelle
        self.dossier = tempfile.mkdtemp(prefix="dc-essai-")
        for d in ("config", "runtime", "images", "home"):
            os.makedirs(os.path.join(self.dossier, d), mode=0o700)
        n = numero_libre(depart)
        self.nom = f":{n}"
        assert self.nom != ":0", "jamais le bureau réel"
        self.processus = []
        commande = ["Xephyr", self.nom, "-screen", f"{largeur}x{hauteur}", "-noreset", "-ac"]
        # Xephyr -parent peut afficher lui-même la fenêtre qu'on lui donne : on lui donne donc l'enfant
        # d'une fenêtre jamais affichée. Affiché ou non, un tel enfant n'apparaît pas à l'écran, et la
        # souris réelle ne peut pas s'inviter dans les essais.
        self.hote = display.Display(os.environ.get("DISPLAY"))
        ecran_hote = self.hote.screen()
        self.abri = ecran_hote.root.create_window(0, 0, largeur, hauteur, 0, ecran_hote.root_depth,
                                                  override_redirect=True)
        self.parent = self.abri.create_window(0, 0, largeur, hauteur, 0, ecran_hote.root_depth)
        self.hote.sync()
        self.serveur = self._lancer(commande + ["-parent", hex(self.parent.id)], env=dict(os.environ))
        fin = time.time() + 10
        while True:
            try:
                self.d = display.Display(self.nom)
                break
            except Exception:
                if time.time() > fin:
                    raise
                time.sleep(0.05)
        if self.parent.get_attributes().map_state == X.IsViewable:
            self.serveur.kill()
            raise RuntimeError("Xephyr s'affiche sur le bureau : essais abandonnés")
        self.racine = self.d.screen().root
        self.env = {k: v for k, v in os.environ.items()
                    if k not in ("WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "XAUTHORITY")}
        self.env.update(DISPLAY=self.nom, XDG_SESSION_TYPE="x11", NO_AT_BRIDGE="1",
                        HOME=os.path.join(self.dossier, "home"),
                        XDG_CONFIG_HOME=os.path.join(self.dossier, "config"),
                        XDG_RUNTIME_DIR=os.path.join(self.dossier, "runtime"),
                        DEPOLI_CAPTURE_TRACE="1", GDK_SCALE=str(echelle), GDK_BACKEND="x11",
                        GVFS_DISABLE_FUSE="1", GTK_IM_MODULE="gtk-im-context-simple", XMODIFIERS="@im=none")
        self.gestionnaire = None
        if presse:
            self.lancer_presse()

    def _lancer(self, commande, env=None, **options):
        options.setdefault("stdout", subprocess.DEVNULL)
        options.setdefault("stderr", subprocess.DEVNULL)
        p = subprocess.Popen(commande, env=env or self.env, start_new_session=True, **options)
        self.processus.append(p)
        return p

    def lancer_presse(self):
        self.gestionnaire = self._lancer(["dbus-run-session", "--", "csd-clipboard"])
        atome = self.d.intern_atom("CLIPBOARD_MANAGER")
        self.attendre(lambda: self.d.get_selection_owner(atome) != X.NONE, "gestionnaire de presse-papiers")

    def fermer(self):
        # Chaque programme lancé ici mène son propre groupe : eux seuls sont arrêtés.
        self.d.close()
        for p in reversed(self.processus):
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(p.pid, sig)
                except ProcessLookupError:
                    break
                try:
                    p.wait(2)
                except subprocess.TimeoutExpired:
                    continue
            for flux in (p.stdin, p.stdout, p.stderr):
                if flux:
                    flux.close()
        self.hote.close()
        shutil.rmtree(self.dossier, ignore_errors=True)

    # Programme

    def programme(self, *options, env=None):
        journal = tempfile.NamedTemporaryFile("w+", dir=self.dossier, suffix=".log", delete=False)
        p = self._lancer([PYTHON, LANCEUR, *options], env={**self.env, **(env or {})}, stderr=journal)
        p.journal = journal.name
        return p

    def traces(self, p, evenement=None):
        with open(p.journal) as f:
            lignes = [l.split()[1:] for l in f if l.startswith("trace ")]
        return [l for l in lignes if evenement in (None, l[0])]

    def journal(self, p):
        with open(p.journal) as f:
            return f.read()

    def pilote(self, *options, env=None):
        """Le programme avec son guichet d'observation (tests/pilote.py)."""
        journal = tempfile.NamedTemporaryFile("w+", dir=self.dossier, suffix=".log", delete=False)
        p = self._lancer([PYTHON, "-B", os.path.join(RACINE, "tests", "pilote.py"), *options],
                         env={**self.env, **(env or {})}, stderr=journal, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE)
        p.journal = journal.name
        return p

    def lire(self, p, expression):
        p.stdin.write(expression.encode() + b"\n")
        p.stdin.flush()
        if not select.select([p.stdout], [], [], 15)[0]:
            raise AssertionError(f"pas de réponse à {expression} :\n{self.journal(p)}")
        ligne = p.stdout.readline()
        if not ligne:
            raise AssertionError(f"programme fini ({p.poll()}) :\n{self.journal(p)}")
        reponse = json.loads(ligne)
        if "erreur" in reponse:
            raise AssertionError(reponse["erreur"])
        return reponse["ok"]

    def trace(self, p, evenement, delai=10, nombre=1):
        def voir():
            t = self.traces(p, evenement)
            if len(t) >= nombre:
                return t[nombre - 1]
            if p.poll() is not None:
                raise AssertionError(f"programme fini ({p.returncode}) sans « {evenement} » :\n{self.journal(p)}")
            return None
        return self.attendre(voir, evenement, delai)

    def attendre(self, condition, quoi, delai=10):
        fin = time.time() + delai
        while True:
            r = condition()
            if r:
                return r
            if time.time() > fin:
                raise AssertionError(f"attente dépassée : {quoi}")
            time.sleep(0.01)

    # Écran

    def peindre(self, image):
        """L'image devient le fond de l'écran d'essai : c'est elle qui sera capturée."""
        if getattr(self, "_fond", None) is None:
            self._fond = self.racine.create_pixmap(self.largeur, self.hauteur, self.d.screen().root_depth)
            self._pinceau = self._fond.create_gc()
        donnees = image.convert("RGB").tobytes("raw", "BGRX")
        pas = image.width * 4
        for y in range(0, image.height, 32):
            h = min(32, image.height - y)
            self._fond.put_image(self._pinceau, 0, y, image.width, h, X.ZPixmap, 24, 0,
                                 donnees[y * pas:(y + h) * pas])
        self.racine.change_attributes(background_pixmap=self._fond)
        self.racine.clear_area(0, 0, self.largeur, self.hauteur)
        self.d.sync()

    def ecran(self):
        r = self.racine.get_image(0, 0, self.largeur, self.hauteur, X.ZPixmap, 0xffffffff)
        return Image.frombytes("RGB", (self.largeur, self.hauteur), r.data, "raw", "BGRX")

    # Souris et clavier

    def _envoyer(self, genre, detail=0, x=0, y=0):
        assert self.d.get_display_name() != ":0" and self.nom != ":0", "XTEST interdit sur le bureau réel"
        xtest.fake_input(self.d, genre, detail, x=x, y=y)
        self.d.sync()

    def aller(self, x, y):
        self._envoyer(X.MotionNotify, x=int(x), y=int(y))
        time.sleep(0.008)

    def appuyer(self, bouton=1):
        self._envoyer(X.ButtonPress, bouton)
        time.sleep(0.02)

    def relacher(self, bouton=1):
        self._envoyer(X.ButtonRelease, bouton)
        time.sleep(0.02)

    def clic(self, x, y, bouton=1):
        self.aller(x, y)
        self.appuyer(bouton)
        self.relacher(bouton)
        time.sleep(0.05)

    def tirer(self, depart, *points, bouton=1, pas=6):
        self.aller(*depart)
        self.appuyer(bouton)
        ax, ay = depart
        for bx, by in points:
            for i in range(1, pas + 1):
                self.aller(ax + (bx - ax) * i / pas, ay + (by - ay) * i / pas)
            ax, ay = bx, by
        self.relacher(bouton)
        time.sleep(0.08)

    def code(self, nom):
        symbole = XK.string_to_keysym(nom)
        assert symbole, nom
        return self.d.keysym_to_keycode(symbole)

    def enfoncer(self, nom):
        self._envoyer(X.KeyPress, self.code(nom))

    def lacher(self, nom):
        self._envoyer(X.KeyRelease, self.code(nom))

    def touche(self, *noms, pause=0.05):
        """touche("Control_L", "z") : enfoncées dans l'ordre, relâchées à l'envers."""
        for n in noms:
            self.enfoncer(n)
        for n in reversed(noms):
            self.lacher(n)
        time.sleep(pause)

    # Fenêtres

    def fenetres(self):
        """Fenêtres visibles : (fenêtre, x, y, largeur, hauteur)."""
        trouvees = []
        for f in self.racine.query_tree().children:
            try:
                if f.get_attributes().map_state == X.IsViewable:
                    g = f.get_geometry()
                    trouvees.append((f, g.x, g.y, g.width, g.height))
            except Exception:
                pass
        return trouvees
