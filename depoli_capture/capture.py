"""Figer l'écran. Tout est en pixels physiques ; GDK compte en pixels logiques (facteur d'échelle)."""
import ctypes

from gi.repository import Gdk


def figer():
    """(pixbuf de tous les écrans, sans le pointeur ; écrans [(x, y, l, h)] ; facteur d'échelle)."""
    racine = Gdk.get_default_root_window()
    facteur = racine.get_scale_factor()
    image = Gdk.pixbuf_get_from_window(racine, 0, 0, racine.get_width(), racine.get_height())
    return image, moniteurs(facteur), facteur


def moniteurs(facteur):
    """Les écrans [(x, y, l, h)], en pixels physiques."""
    affichage = Gdk.Display.get_default()
    ecrans = []
    for i in range(affichage.get_n_monitors()):
        g = affichage.get_monitor(i).get_geometry()
        ecrans.append((g.x * facteur, g.y * facteur, g.width * facteur, g.height * facteur))
    return ecrans


def ecran_au_point(ecrans, p):
    """L'écran qui contient le point, sinon le plus proche."""
    def distance(e):
        x, y, l, h = e
        return max(x - p[0], 0, p[0] - x - l + 1) + max(y - p[1], 0, p[1] - y - h + 1)

    return min(ecrans, key=distance)


def souris(facteur):
    pointeur = Gdk.Display.get_default().get_default_seat().get_pointer()
    _, x, y = pointeur.get_position()
    return x * facteur, y * facteur


def decouper(image, rect):
    """Une copie de la zone : la capture entière peut alors être rendue."""
    x, y, l, h = rect
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(image.get_width(), x + l), min(image.get_height(), y + h)
    return image.new_subpixbuf(x0, y0, x1 - x0, y1 - y0).copy()


def touches_enfoncees():
    """Codes des touches tenues en ce moment (XQueryKeymap, que GDK n'expose pas)."""
    try:
        x11 = ctypes.CDLL("libX11.so.6")
    except OSError:
        return set()
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XQueryKeymap.argtypes = [ctypes.c_void_p, ctypes.c_char * 32]
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    affichage = x11.XOpenDisplay(None)
    if not affichage:
        return set()
    carte = (ctypes.c_char * 32)()
    x11.XQueryKeymap(affichage, carte)
    x11.XCloseDisplay(affichage)
    octets = carte.raw
    return {i for i in range(256) if octets[i // 8] >> (i % 8) & 1}
