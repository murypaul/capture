"""Une seule sélection à la fois ; la vignette précédente se retire avant la capture suivante.

Les verrous flock tombent avec le processus : un arrêt brutal ne coince rien.
Les fenêtres de retouche ne tiennent aucun verrou.
"""
import fcntl
import os
import re
import signal
import time

from gi.repository import GLib


def _dossier():
    base = os.environ.get("XDG_RUNTIME_DIR")
    chemin = os.path.join(base, "depoli-capture") if base else f"/tmp/depoli-capture-{os.getuid()}"
    os.makedirs(chemin, mode=0o700, exist_ok=True)
    if os.stat(chemin).st_uid != os.getuid():
        raise PermissionError(chemin)
    return chemin


class Verrou:
    def __init__(self, nom):
        ecran = re.sub(r"[^A-Za-z0-9]", "_", os.environ.get("DISPLAY", ""))
        self.chemin = os.path.join(_dossier(), f"{nom}{ecran}.verrou")
        self.fichier = None

    def prendre(self):
        if self.fichier:
            return True
        f = open(self.chemin, "a+")
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        f.truncate(0)
        f.write(str(os.getpid()))
        f.flush()
        self.fichier = f
        return True

    def rendre(self):
        if self.fichier:
            self.fichier.close()
            self.fichier = None

    def tenant(self):
        try:
            with open(self.chemin) as f:
                return int(f.read())
        except (OSError, ValueError):
            return None


class Instance:
    def __init__(self):
        self.selection = Verrou("selection")
        self.vignette = Verrou("vignette")
        self.retirer = None
        # Posé avant tout verrou : le signal reçu tôt ne tue pas le processus.
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR1, self._signal)

    def _signal(self):
        if self.retirer:
            self.retirer()
        return True

    def montrer_vignette(self, retirer):
        self.retirer = retirer
        return self.vignette.prendre()

    def vignette_retiree(self):
        self.retirer = None
        self.vignette.rendre()

    def retirer_vignette_precedente(self, delai=1.0):
        """Vrai si la vignette d'un autre lancement était là et qu'on lui a demandé de se retirer."""
        fin = time.monotonic() + delai
        demande = False
        while not self.vignette.prendre():
            pid = self.vignette.tenant()
            if pid and not demande:
                try:
                    os.kill(pid, signal.SIGUSR1)
                    demande = True
                except OSError:
                    pass
            if time.monotonic() > fin:
                break
            time.sleep(0.003)
        self.vignette.rendre()
        return demande
