"""Flou : mosaïque fondue. Calcul pur, sans GTK ni numpy.

La sortie ne dépend que de l'état de la zone (palette, parts par grand carreau) et d'un tirage.
"""
import math
import random

from PIL import Image, ImageMath

PAS = 51            # palette arrondie à 6 valeurs par canal
COTE = 52           # côté minimal d'un grand carreau
G = 3               # grands carreaux par côté, au plus
MINI = 0.25         # part à partir de laquelle un carreau retient une couleur
CRANS = 2           # parts arrondies par moitiés
UNIQUES = 40000     # au-delà, le décompte passe par ImageMath


def _ecart(p, q):
    return sum((i - j) ** 2 for i, j in zip(p, q))


def palette(zone, seuil=0.08, accent=0.008, maxi=4):
    """Fond, accent le plus éloigné du fond, puis au plus deux couleurs étendues et distinctes."""
    reduite = zone.point([min(255, PAS * round(v / PAS)) for v in range(256)] * 3)
    n = zone.width * zone.height
    c = sorted(((v / n, k) for v, k in reduite.getcolors(216)), reverse=True)
    p = [c[0][1]]
    loin = max((k for v, k in c if v >= accent), key=lambda k: (_ecart(k, p[0]), k))
    if _ecart(loin, p[0]) >= 80 ** 2:
        p.append(loin)
    for v, k in c:
        if len(p) < maxi and v >= seuil and min(_ecart(k, q) for q in p) >= 80 ** 2:
            p.append(k)
    return tuple(sorted(p))


def _comptes(carreau, p):
    """Nombre de pixels le plus proche de chaque couleur de la palette (à égalité : la première)."""
    comptes = [0] * len(p)
    uniques = carreau.getcolors(min(UNIQUES, carreau.width * carreau.height))
    if uniques is not None:
        indices = range(1, len(p))
        for n, (r, v, b) in uniques:
            k0, k1, k2 = p[0]
            meilleur, choix = (r - k0) ** 2 + (v - k1) ** 2 + (b - k2) ** 2, 0
            for i in indices:
                k0, k1, k2 = p[i]
                d = (r - k0) ** 2 + (v - k1) ** 2 + (b - k2) ** 2
                if d < meilleur:
                    meilleur, choix = d, i
            comptes[choix] += n
        return comptes
    r, v, b = carreau.split()
    meilleur = choix = None
    for i, (k0, k1, k2) in enumerate(p):
        d = ImageMath.eval(f"(r-{k0})*(r-{k0})+(v-{k1})*(v-{k1})+(b-{k2})*(b-{k2})", r=r, v=v, b=b)
        if meilleur is None:
            meilleur, choix = d, ImageMath.eval("convert(r,'I')*0", r=r)
            continue
        choix = ImageMath.eval(f"choix*(1-(d<m))+(d<m)*{i}", choix=choix, d=d, m=meilleur)
        meilleur = ImageMath.eval("min(d,m)", d=d, m=meilleur)
    return choix.convert("L").histogram()[: len(p)]


def parts(zone, p):
    """Par grand carreau : les couleurs de la palette qui le couvrent à un quart au moins, par moitiés."""
    l, h = zone.size
    nx = max(1, min(G, l // COTE))
    ny = max(1, min(G, h // COTE))
    r = []
    for j in range(ny):
        for i in range(nx):
            carreau = zone.crop((i * l // nx, j * h // ny, (i + 1) * l // nx, (j + 1) * h // ny))
            total = carreau.width * carreau.height
            s = [c / total for c in _comptes(carreau, p)]
            w = [round(v * CRANS) / CRANS if v >= MINI else 0 for v in s]
            t = sum(w)
            if t:
                r.append(tuple(v / t for v in w))
            else:
                r.append(tuple(float(k == s.index(max(s))) for k in range(len(p))))
    return nx, ny, tuple(r)


def etat(zone):
    """Tout ce que le flou retient d'une zone (image Pillow RGB)."""
    p = palette(zone)
    return p, parts(zone, p)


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
