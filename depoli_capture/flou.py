"""Flou : mosaïque fondue. Calcul pur, sans GTK ni numpy.

La sortie ne dépend que de l'état de la zone (palette, parts par grand carreau) et d'un tirage.
"""
import colorsys
import math
import random

from PIL import Image, ImageChops, ImageFilter, ImageMath

PAS = 51            # tri des couleurs à 6 valeurs par canal
FIN = 17            # arrondi de la couleur montrée quand la surface n'est pas unie
COTE = 52           # côté minimal d'un grand carreau
G = 3               # grands carreaux par côté, au plus
MINI = 0.25         # part à partir de laquelle un carreau retient une couleur
CRANS = 2           # parts arrondies par moitiés
PLEIN = 9           # côté minimal, en pixels, d'une surface retenue
PLUS_LARGE = 3      # et au moins cette fraction du petit côté de la zone
ETENDUE = 0.08      # part de la zone qu'une surface doit couvrir
LOIN = 80 ** 2      # écart au carré à partir duquel deux couleurs sont distinctes
TEINTES = ((204, 51, 51), (204, 204, 51), (51, 204, 51), (51, 204, 204), (51, 51, 204), (204, 51, 204))


def _ecart(p, q):
    return sum((i - j) ** 2 for i, j in zip(p, q))


def _cote_plein(zone):
    """Côté de la plus petite surface retenue : plus large que le trait d'un caractère qui remplirait la zone."""
    return max(PLEIN, min(zone.size) // PLUS_LARGE) | 1


def _pleines(masque, cote):
    """Ne garde d'un masque (0 ou 255) que ses surfaces pleines d'au moins cote x cote : ouverture tolérante au bruit.

    Les traits d'un texte disparaissent, quelle que soit la quantité d'encre.
    """
    flou = ImageFilter.BoxBlur(cote // 2)
    coeur = masque.filter(flou).point([255 if v >= 230 else 0 for v in range(256)])
    return coeur.filter(flou).point([255 if v else 0 for v in range(256)])


def _proches(zone, p):
    """Pour chaque couleur de p, le masque des pixels dont elle est la plus proche (à égalité : la première)."""
    r, v, b = (c.convert("I") for c in zone.split())
    ecarts = [ImageMath.eval(f"(r-{i})*(r-{i})+(v-{j})*(v-{j})+(b-{k})*(b-{k})", r=r, v=v, b=b) for i, j, k in p]
    mini = ecarts[0]
    for d in ecarts[1:]:
        mini = ImageMath.eval("min(d,m)", d=d, m=mini)
    libres, masques = None, []
    for d in ecarts:
        m = ImageMath.eval("(d==m)*255", d=d, m=mini).convert("L")
        if libres is not None:
            m = ImageChops.darker(m, libres)
        masques.append(m)
        libres = ImageChops.invert(m) if libres is None else ImageChops.subtract(libres, m)
    return masques


def _encre(fond, loin):
    """Couleur d'accent : noire, blanche ou l'une de six teintes, d'après la direction moyenne de l'encre."""
    neutre = (51, 51, 51) if sum(fond) > 382 else (204, 204, 204)
    if not loin:
        return neutre
    ecart = [sum(n * (k[i] - fond[i]) for n, k in loin) for i in range(3)]
    ampleur = max(map(abs, ecart))
    if not ampleur:
        return neutre
    q = [max(0, min(255, fond[i] + 204 * e / ampleur)) for i, e in enumerate(ecart)]
    if max(q) - min(q) <= 130:
        return neutre
    return TEINTES[round(colorsys.rgb_to_hsv(*(v / 255 for v in q))[0] * 6) % 6]


def _vraie(zone, reduite, k):
    """Couleur montrée pour la couleur triée k : celle de la surface si elle est unie, sinon sa moyenne arrondie.

    La valeur la plus fréquente d'une surface unie ne dépend pas de ce qui est écrit dessus.
    """
    masque = None
    for canal, valeur in zip(reduite.split(), k):
        m = canal.point([255 if v == valeur else 0 for v in range(256)])
        masque = m if masque is None else ImageChops.darker(masque, m)
    h = zone.histogram(masque)
    canaux = [h[i:i + 256] for i in (0, 256, 512)]
    n = sum(canaux[0])
    if all(2 * max(c) >= n for c in canaux):
        return tuple(c.index(max(c)) for c in canaux)
    return tuple(FIN * round(sum(v * q for v, q in enumerate(c)) / n / FIN) for c in canaux)


def analyser(zone):
    """(palette, (nx, ny, parts)). La palette : fond, accent, puis au plus deux couleurs de grandes surfaces."""
    n = zone.width * zone.height
    reduite = zone.point([PAS * round(v / PAS) for v in range(256)] * 3)
    c = sorted(reduite.getcolors(216), reverse=True)
    fond = c[0][1]
    loin = [(v, k) for v, k in c if _ecart(k, fond) >= LOIN]
    etendues = [fond]
    for v, k in loin:
        if len(etendues) < 6 and v >= ETENDUE * n and min(_ecart(k, q) for q in etendues) >= LOIN:
            etendues.append(k)
    cote = _cote_plein(zone)
    masques = _proches(zone, etendues) if len(etendues) > 1 else [None]
    gardees = []
    for k, m in zip(etendues[1:], masques[1:]):
        m = _pleines(m, cote)
        surface = m.histogram()[255]
        if surface >= ETENDUE * n:
            gardees.append((surface, k, m))
    gardees = sorted(gardees, key=lambda g: g[:2], reverse=True)[:2]
    # l'accent est toujours là : sa présence ne dit rien ; il ne compte dans aucune part
    accent = _encre(fond, loin)
    p = (_vraie(zone, reduite, fond), accent, *(_vraie(zone, reduite, k) for _, k, _ in gardees))

    l, h = zone.size
    nx, ny = max(1, min(G, l // COTE)), max(1, min(G, h // COTE))
    parts = []
    for j in range(ny):
        for i in range(nx):
            boite = (i * l // nx, j * h // ny, (i + 1) * l // nx, (j + 1) * h // ny)
            total = (boite[2] - boite[0]) * (boite[3] - boite[1])
            s = [m.crop(boite).histogram()[255] / total for _, _, m in gardees]
            w = [round(v * CRANS) / CRANS if v >= MINI else 0 for v in s]
            t = max(1, sum(w))
            parts.append((1 - sum(w) / t, 0.0, *(v / t for v in w)))
    return p, (nx, ny, tuple(parts))


def etat(zone):
    """Tout ce que le flou retient d'une zone (image Pillow RGB)."""
    return analyser(zone)


def blocs(etat_zone, l, h, grain, graine):
    """La mosaïque de l x h pixels, calculée sans rien lire de la zone que son état."""
    p, (nx, ny, poids) = etat_zone
    r = random.Random(graine)
    hasard, uniforme, choisir = r.random, r.uniform, r.choice
    n, m = -(-l // grain), -(-h // grain)
    couleurs = range(len(p))
    colonnes = []
    for i in range(n):
        u = min(max((i + 0.5) / n * nx - 0.5, 0), nx - 1)
        i0 = int(u)
        colonnes.append((i0, min(i0 + 1, nx - 1), u - i0))
    octets = bytearray(n * m * 3)
    position = 0
    for j in range(m):
        v = min(max((j + 0.5) / m * ny - 0.5, 0), ny - 1)
        j0 = int(v)
        j1 = min(j0 + 1, ny - 1)
        fv = v - j0
        prof = math.sin(math.pi * (j + 0.5) / m) ** 1.5 if ny == 1 and m > 2 else 0.6
        for i0, i1, fu in colonnes:
            a, b = poids[j0 * nx + i0], poids[j0 * nx + i1]
            c, d = poids[j1 * nx + i0], poids[j1 * nx + i1]
            base0 = base1 = base2 = 0.0
            for k in couleurs:
                w = (a[k] * (1 - fu) + b[k] * fu) * (1 - fv) + (c[k] * (1 - fu) + d[k] * fu) * fv
                q = p[k]
                base0 += w * q[0]
                base1 += w * q[1]
                base2 += w * q[2]
            autres = [q for q in p if (q[0] - base0) ** 2 + (q[1] - base1) ** 2 + (q[2] - base2) ** 2 > 3600]
            if autres:
                q = choisir(autres)
                t = 0.14 + 0.3 * hasard()
                c0 = base0 + (q[0] - base0) * prof * t
                c1 = base1 + (q[1] - base1) * prof * t
                c2 = base2 + (q[2] - base2) * prof * t
            else:
                c0, c1, c2 = base0, base1, base2
            e = uniforme(-5, 5)
            c0 += e
            c1 += e
            c2 += e
            octets[position] = 0 if c0 < 0 else 255 if c0 > 255 else round(c0)
            octets[position + 1] = 0 if c1 < 0 else 255 if c1 > 255 else round(c1)
            octets[position + 2] = 0 if c2 < 0 else 255 if c2 > 255 else round(c2)
            position += 3
    petite = Image.frombytes("RGB", (n, m), bytes(octets))
    return petite.resize((n * grain, m * grain), Image.NEAREST).crop((0, 0, l, h))


def flouter(zone, grain, graine):
    return blocs(etat(zone), zone.width, zone.height, grain, graine)
