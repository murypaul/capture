"""Rotation, miroirs, rognage : la vue est un rectangle de la capture et l'une de ses huit orientations.

Vue = (x, y, l, h, k, m) : rectangle dans la capture d'origine, miroir gauche-droite si m, puis k quarts de tour
vers la droite. Rien n'est rééchantillonné et rien ne s'accumule : quatre rotations redonnent la même vue.
"""
from PIL import Image

QUARTS = {1: Image.Transpose.ROTATE_270, 2: Image.Transpose.ROTATE_180, 3: Image.Transpose.ROTATE_90}


def entiere(largeur, hauteur):
    return 0, 0, largeur, hauteur, 0, 0


def dimensions(vue):
    _, _, l, h, k, _ = vue
    return (h, l) if k % 2 else (l, h)


def image(origine, vue):
    """La capture dans la vue (Pillow), pixel pour pixel."""
    x, y, l, h, k, m = vue
    sortie = origine if (x, y, l, h) == (0, 0, *origine.size) else origine.crop((x, y, x + l, y + h))
    if m:
        sortie = sortie.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return sortie.transpose(QUARTS[k]) if k else sortie


def point(operation, p, largeur, hauteur):
    """Un point de l'image affichée (largeur x hauteur) après l'opération."""
    x, y = p
    if operation == "droite":
        return hauteur - y, x
    if operation == "gauche":
        return y, largeur - x
    if operation == "miroir_h":
        return largeur - x, y
    return x, hauteur - y


def tourner(vue, operation):
    x, y, l, h, k, m = vue
    if operation == "droite":
        k += 1
    elif operation == "gauche":
        k -= 1
    elif operation == "miroir_h":
        k, m = -k, 1 - m
    else:
        k, m = 2 - k, 1 - m
    return x, y, l, h, k % 4, m


def vers_origine(vue, p):
    """Un point de l'image affichée, dans le repère de la capture d'origine."""
    x, y, l, h, k, m = vue
    large, haut = dimensions(vue)
    for _ in range(k):
        p = point("gauche", p, large, haut)
        large, haut = haut, large
    px, py = p
    return x + (large - px if m else px), y + py


def rogner(vue, rect):
    """rect = (x, y, l, h) dans l'image affichée."""
    rx, ry, rl, rh = rect
    coins = vers_origine(vue, (rx, ry)), vers_origine(vue, (rx + rl, ry + rh))
    x0, x1 = sorted(c[0] for c in coins)
    y0, y1 = sorted(c[1] for c in coins)
    return x0, y0, x1 - x0, y1 - y0, vue[4], vue[5]
