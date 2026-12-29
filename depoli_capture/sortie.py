"""Encodage sans métadonnée et mise en place d'un fichier sans rien écraser."""
import os
import tempfile
import time
from io import BytesIO

from PIL import Image

from . import textes


def image_de_pixbuf(pixbuf):
    """Pixbuf GDK vers Pillow RGB, pixel pour pixel."""
    l, h, pas = pixbuf.get_width(), pixbuf.get_height(), pixbuf.get_rowstride()
    mode = "RGBA" if pixbuf.get_n_channels() == 4 else "RGB"
    donnees = pixbuf.get_pixels()
    donnees += bytes(pas * h - len(donnees))
    image = Image.frombytes(mode, (l, h), donnees, "raw", mode, pas)
    return image.convert("RGB") if mode == "RGBA" else image


def _nue(image):
    """Une image neuve depuis les seuls pixels : rien ne suit de la source."""
    image = image.convert("RGB")
    image.info.clear()
    return image


def png(image):
    tampon = BytesIO()
    _nue(image).save(tampon, "PNG", compress_level=1)
    return tampon.getvalue()


def jpeg(image, qualite):
    """JPEG 4:4:4, sans l'en-tête d'application que libjpeg ajoute."""
    tampon = BytesIO()
    _nue(image).save(tampon, "JPEG", quality=qualite, subsampling=0)
    octets = tampon.getvalue()
    if octets[2:4] == b"\xff\xe0":
        octets = octets[:2] + octets[4 + int.from_bytes(octets[4:6], "big"):]
    return octets


def encoder(image, format_, qualite):
    """(octets, extension)."""
    if format_ == "jpeg":
        return jpeg(image, qualite), ".jpg"
    return png(image), ".png"


def dossier(reglage=""):
    """Le dossier réglé, sinon Captures dans le dossier Images."""
    if reglage:
        return os.path.expanduser(reglage)
    from gi.repository import GLib

    images = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
    return os.path.join(images or os.path.expanduser("~"), textes.DOSSIER)


def nom(instant=None):
    return textes.FICHIER_NOM.format(date=time.strftime("%Y-%m-%d %H.%M.%S", instant or time.localtime()))


def _noms(dossier_, base, extension):
    yield os.path.join(dossier_, base + extension)
    n = 2
    while True:
        yield os.path.join(dossier_, f"{base} ({n}){extension}")
        n += 1


def _brouillon(octets, dossier_):
    """Les octets, complets et sur le disque, dans un fichier temporaire du dossier."""
    descripteur, brouillon = tempfile.mkstemp(prefix=".depoli-capture-", suffix=".tmp", dir=dossier_)
    try:
        with os.fdopen(descripteur, "wb") as f:
            masque = os.umask(0)
            os.umask(masque)
            try:
                os.fchmod(f.fileno(), 0o666 & ~masque)
            except OSError:
                pass
            f.write(octets)
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        os.unlink(brouillon)
        raise
    return brouillon


def enregistrer(octets, dossier_, base, extension, creer=True):
    """Fichier temporaire dans le même dossier, puis mise en place sans écraser. Rend le chemin."""
    # Un dossier choisi qui manque (disque ou partage absent) n'est pas recréé : l'image irait ailleurs.
    if creer:
        os.makedirs(dossier_, exist_ok=True)
    brouillon = _brouillon(octets, dossier_)
    try:
        for cible in _noms(dossier_, base, extension):
            try:
                os.link(brouillon, cible)
                return cible
            except FileExistsError:
                continue
            except OSError:
                # Système de fichiers sans lien : le nom est réservé, puis le brouillon prend sa place.
                try:
                    os.close(os.open(cible, os.O_WRONLY | os.O_CREAT | os.O_EXCL))
                except FileExistsError:
                    continue
                try:
                    os.replace(brouillon, cible)
                except OSError:
                    os.unlink(cible)
                    raise
                return cible
    finally:
        if os.path.exists(brouillon):
            os.unlink(brouillon)


class OrigineRestee(OSError):
    """Le nouveau fichier est en place, mais celui qu'il remplaçait n'a pas pu être retiré."""

    def __init__(self, nouveau, ancien, cause):
        super().__init__(cause.errno, cause.strerror)
        self.nouveau, self.ancien = nouveau, ancien


def intact(chemin, octets):
    """Le fichier est encore, à l'octet près, celui qui avait été écrit."""
    try:
        if os.path.islink(chemin) or os.path.getsize(chemin) != len(octets):
            return False
        with open(chemin, "rb") as f:
            return f.read() == octets
    except OSError:
        return False


def remplacer(octets, ancien, octets_anciens, extension):
    """Met les octets à la place du fichier ancien ; None s'il a changé depuis, et rien n'est alors touché.

    Le nouveau est complet et en place avant que l'ancien disparaisse.
    """
    if not intact(ancien, octets_anciens):
        return None
    dossier_ = os.path.dirname(ancien)
    base, ancienne = os.path.splitext(os.path.basename(ancien))
    if ancienne == extension:
        brouillon = _brouillon(octets, dossier_)
        try:
            os.replace(brouillon, ancien)
        finally:
            if os.path.exists(brouillon):
                os.unlink(brouillon)
        return ancien
    nouveau = enregistrer(octets, dossier_, base, extension, creer=False)
    try:
        os.unlink(ancien)
    except FileNotFoundError:
        pass
    except OSError as erreur:
        raise OrigineRestee(nouveau, ancien, erreur) from erreur
    return nouveau
