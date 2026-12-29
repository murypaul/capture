"""La retouche sans fenêtre : gestes, sélection, saisie, vue, annulation. Coordonnées en pixels de l'image affichée."""
import math
import secrets

from . import geometrie
from . import objets as ob
from .reglages import EPAISSEUR, ROUGE

SEUIL_CLIC = 4      # éloignement du départ, en pixels d'écran, sous lequel un geste est un clic
PRISE_POIGNEE = 10  # pixels d'écran
RESTE = 4           # pixels d'image qu'un objet déplacé garde dans l'image
PROPRES = ("interieur", "contour", "couleur", "epaisseur")     # réglages gardés par outil
FORMES = ("cadre", "dessin")


def cle_reglage(genre, nom):
    if nom in PROPRES:
        return f"{nom}_{genre}"
    return "fond_texte" if nom == "fond" else nom


def _quart(v):
    """Coordonnées au quart de pixel : les transformations restent exactes."""
    return round(v * 4) / 4


class Editeur:
    def __init__(self, largeur, hauteur, reglages):
        self.vue = geometrie.entiere(largeur, hauteur)
        self.reglages = reglages
        self.objets = ()
        self.outil = "cadre"
        self.selection = None
        self.pris = None            # l'objet sélectionné d'un clic : il se tire de partout
        self.saisie = None
        self.curseur = 0
        self.geste = None
        self._passe, self._futur = [], []
        self._avant_saisie = None
        self._continu = None
        self._dernier = 0

    # Lecture

    @property
    def largeur(self):
        return geometrie.dimensions(self.vue)[0]

    @property
    def hauteur(self):
        return geometrie.dimensions(self.vue)[1]

    def etat(self):
        """Ce qui détermine la sortie."""
        return self.vue, self.objets

    def objet(self, ident):
        return next((o for o in self.objets if o.ident == ident), None)

    @property
    def choisi(self):
        return self.objet(self.selection)

    def valeur(self, nom):
        """La valeur montrée dans la barre : celle de l'objet sélectionné, sinon celle de l'outil."""
        o = self.choisi
        if o is not None:
            return getattr(o, nom)
        return self.reglages.get(cle_reglage(self.outil, nom))

    def epaisseur_minimale(self):
        """0 ôte le contour d'un cadre ou d'un dessin ; vide ou flèche, l'objet serait invisible."""
        genre = self.choisi.genre if self.choisi else self.outil
        return 0 if genre in FORMES and self.valeur("interieur") != "vide" else 1

    def visibles(self):
        """Les objets à dessiner, tracé en cours compris."""
        g = self.geste
        if g and g["mode"] == "trace" and g["nouveau"] is not None:
            return self.objets + (g["nouveau"],)
        return self.objets

    def rognage(self):
        """Le rectangle du rognage en cours de tracé, ou None."""
        g = self.geste
        return g["rect"] if g and g["mode"] == "rogne" else None

    @property
    def peut_annuler(self):
        return bool(self._passe) or self.saisie is not None

    @property
    def peut_retablir(self):
        return bool(self._futur)

    # Historique

    def _noter(self, avant):
        if avant != self.etat():
            self._passe.append(avant)
            self._futur.clear()

    def _remplacer(self, o):
        self.objets = tuple(o if a.ident == o.ident else a for a in self.objets)

    def _reprendre(self, source, cible):
        if source:
            cible.append(self.etat())
            self.vue, self.objets = source.pop()
            self.selection = self._continu = None

    def annuler(self):
        if self.geste:
            return
        if self.saisie is not None:          # la saisie en cours est abandonnée
            self.vue, self.objets = self._avant_saisie
            self.saisie = self.selection = None
            return
        self._reprendre(self._passe, self._futur)

    def retablir(self):
        if not self.geste and self.saisie is None:
            self._reprendre(self._futur, self._passe)

    def supprimer(self):
        if self.selection is None or self.saisie is not None or self.geste:
            return
        avant = self.etat()
        self.objets = tuple(o for o in self.objets if o.ident != self.selection)
        self.selection = self._continu = None
        self._noter(avant)

    def interrompre(self):
        """Geste abandonné (Échap, clavier ou souris perdus) : tout revient comme avant l'appui."""
        if not self.geste:
            return False
        self.vue, self.objets = self.geste["avant"]
        if self.geste["mode"] != "rogne":
            self.selection = None
        self.geste = None
        return True

    def abandonner(self):
        """Échap : le geste, la saisie, le rognage ou la sélection en cours. Faux s'il n'y avait rien."""
        if self.interrompre():
            return True
        if self.saisie is not None:
            self.terminer_saisie()
        elif self.outil == "rogner":
            self.outil = "cadre"
        elif self.selection is not None:
            self.selection = None
        else:
            return False
        return True

    def pousser(self, dx, dy):
        """Flèches du clavier : l'objet sélectionné bouge ; une rafale compte pour une annulation."""
        o = self.choisi
        if o is None or self.geste or self.saisie is not None:
            return
        avant = self.etat()
        dx, dy = self._retenir(o, dx, dy)
        self._remplacer(o.avec(pts=tuple((x + dx, y + dy) for x, y in o.pts)))
        cle = (o.ident, "fleches")
        if cle != self._continu:
            self._noter(avant)
        self._continu = cle

    def _retenir(self, o, dx, dy):
        x, y, l, h = ob.boite(o)
        return (round(max(min(0, RESTE - l - x), min(max(0, self.largeur - RESTE - x), dx))),
                round(max(min(0, RESTE - h - y), min(max(0, self.hauteur - RESTE - y), dy))))

    # Vue

    def transformer(self, operation):
        """"gauche", "droite", "miroir_h", "miroir_v". Les objets suivent ; un texte reste droit."""
        if self.geste:
            return
        self.terminer_saisie()
        self._continu = None
        avant = self.etat()
        l, h = self.largeur, self.hauteur

        def suivre(o):
            if o.genre == "texte":
                _, _, tl, th = ob.boite(o)
                x, y = o.pts[0]
                cx, cy = geometrie.point(operation, (x + tl / 2, y + th / 2), l, h)
                return o.avec(pts=((cx - tl / 2, cy - th / 2),))
            points = tuple(geometrie.point(operation, p, l, h) for p in o.pts)
            return o.avec(pts=_ordonnes(points) if o.genre == "cadre" else points)

        self.objets = tuple(suivre(o) for o in self.objets)
        self.vue = geometrie.tourner(self.vue, operation)
        self.selection = None
        self._noter(avant)

    def rogner(self, rect):
        self.terminer_saisie()
        avant = self.etat()
        x, y = rect[0], rect[1]
        self.objets = tuple(o.avec(pts=tuple((px - x, py - y) for px, py in o.pts)) for o in self.objets)
        self.vue = geometrie.rogner(self.vue, rect)
        self.selection = self._continu = None
        self._noter(avant)

    # Réglages

    def choisir_outil(self, outil):
        if self.geste:
            return
        self.terminer_saisie()
        self.outil = outil
        self.selection = self._continu = None

    def _contour(self, genre, nom, valeur):
        """Couleur et épaisseur d'un contour vont ensemble : 0 px et « aucun » sont le même état."""
        r = self.reglages
        couleur, epaisseur = self.valeur("contour"), self.valeur("epaisseur")
        interieur = valeur if nom == "interieur" else self.valeur("interieur")
        if couleur:
            r[f"avant_contour_{genre}"] = couleur
        if epaisseur:
            r[f"avant_epaisseur_{genre}"] = epaisseur
        if nom == "contour":
            couleur = valeur
            epaisseur = (epaisseur or r.get(f"avant_epaisseur_{genre}", EPAISSEUR)) if valeur else 0
        elif nom == "epaisseur":
            epaisseur = valeur
            couleur = (couleur or r.get(f"avant_contour_{genre}", ROUGE)) if valeur else None
        if interieur == "vide" and not (couleur and epaisseur):     # ni contour ni intérieur : il revient
            couleur = couleur or r.get(f"avant_contour_{genre}", ROUGE)
            epaisseur = epaisseur or r.get(f"avant_epaisseur_{genre}", EPAISSEUR)
        if couleur:
            r[f"avant_contour_{genre}"] = couleur
        if epaisseur:
            r[f"avant_epaisseur_{genre}"] = epaisseur
        changes = {"contour": couleur, "epaisseur": epaisseur}
        if nom == "interieur":
            changes["interieur"] = valeur
        return changes

    def regler(self, nom, valeur, continu=False):
        """Change le réglage de l'outil et l'objet sélectionné. continu : un glissement de curseur = une annulation."""
        o = self.choisi
        genre = o.genre if o else self.outil
        if self.geste or genre == "rogner" or (nom == "interieur" and genre not in FORMES):
            return
        if genre in FORMES and nom in ("interieur", "contour", "epaisseur"):
            changes = self._contour(genre, nom, valeur)
        else:
            changes = {nom: max(1, valeur) if nom == "epaisseur" else valeur}
        for n, v in changes.items():
            self.reglages[cle_reglage(genre, n)] = v
        if o is None:
            return
        avant = self.etat()
        self._remplacer(o.avec(**changes))
        if self.saisie is not None:
            return
        cle = (o.ident, nom) if continu else None
        if cle is None or cle != self._continu:
            self._noter(avant)
        self._continu = cle

    def fin_reglage(self):
        self._continu = None

    # Gestes

    def _neuf(self, outil, p):
        self._dernier += 1
        r = self.reglages
        commun = dict(genre=outil, ident=self._dernier, graine=secrets.randbits(128))
        for nom in ("remplissage", "grain", "taille", "gras", "italique", "police"):
            commun[nom] = r[nom]
        for nom in PROPRES:
            if cle_reglage(outil, nom) in r:
                commun[nom] = r[cle_reglage(outil, nom)]
        if outil == "texte":
            commun["fond"] = r["fond_texte"]
            return ob.Objet(pts=((round(p[0]), round(p[1])),), **commun)
        if outil in FORMES:
            if not (commun["contour"] and commun["epaisseur"]):
                if commun["interieur"] == "vide":
                    commun["contour"] = commun["contour"] or r["avant_contour_" + outil]
                    commun["epaisseur"] = commun["epaisseur"] or r["avant_epaisseur_" + outil]
                else:
                    commun.update(contour=None, epaisseur=0)
        p = (_quart(p[0]), _quart(p[1]))
        return ob.Objet(pts=(p, p), **commun)

    def _borner(self, p):
        return min(max(p[0], 0), self.largeur), min(max(p[1], 0), self.hauteur)

    def _sous(self, p, tolerance):
        return next((o for o in reversed(self.objets) if ob.touche(o, p, tolerance)), None)

    def appuyer(self, p, echelle=1.0, double=False):
        """p : pixels de l'image ; echelle : pixels d'écran par pixel d'image.

        Seul l'objet sélectionné se tire : de partout s'il l'a été d'un clic ; juste tracé, par son bord
        s'il est rempli ou flouté, pour qu'un second tracé n'emporte pas le cache. Ailleurs on trace, et un
        clic sélectionne.
        """
        tolerance = 6 / echelle
        if double:
            o = self._sous(p, tolerance)
            if o is not None and o.genre == "texte" and self.saisie != o.ident:
                self.geste = None
                self.terminer_saisie()
                self.commencer_saisie(o.ident)
            return
        if self.geste:
            return
        self._continu = None
        if self.saisie is not None:
            if not ob.touche(self.objet(self.saisie), p, tolerance):
                self.terminer_saisie()
                self.selection = None
            return
        geste = dict(depart=p, loin=0.0, echelle=echelle, avant=self.etat(), nouveau=None)
        if self.outil == "rogner":
            geste.update(mode="rogne", rect=None)
            self.geste = geste
            return
        o = self.choisi
        if o is not None:
            for i, q in enumerate(ob.poignees(o, echelle)):
                if math.hypot(q[0] - p[0] * echelle, q[1] - p[1] * echelle) <= PRISE_POIGNEE:
                    geste.update(mode="poignee", indice=i, origine=o)
                    self.geste = geste
                    return
        if o is not None and self._tirable(o, p, echelle):
            geste.update(mode="bouge", origine=o)
        else:
            geste.update(mode="trace")
            if self.outil != "texte":
                geste["nouveau"] = self._neuf(self.outil, self._borner(p))
        self.geste = geste

    def deplacable(self, p, echelle):
        """Tirer depuis p déplacerait l'objet sélectionné."""
        o = self.choisi
        return o is not None and self.saisie is None and self._tirable(o, p, echelle)

    def _tirable(self, o, p, echelle):
        return ob.prise(o, p, echelle) or (o.ident == self.pris and ob.touche(o, p, 6 / echelle))

    def bouger(self, p, maj=False):
        g = self.geste
        if not g:
            return
        d = g["depart"]
        g["loin"] = max(g["loin"], math.hypot(p[0] - d[0], p[1] - d[1]) * g["echelle"])
        mode, n = g["mode"], g["nouveau"]
        if mode == "rogne":
            (x0, y0), (x1, y1) = _ordonnes(self._coins(self._borner(d), p, maj))
            g["rect"] = (x0, y0, x1 - x0, y1 - y0)
        elif mode == "trace":
            if n is None:
                return
            if n.genre == "dessin":
                q = tuple(_quart(v) for v in self._borner(p))
                if q != n.pts[-1]:
                    g["nouveau"] = n.avec(pts=n.pts + (q,))
            elif n.genre == "fleche":
                q = self._borner(_quarante_cinq(n.pts[0], p) if maj else p)
                g["nouveau"] = n.avec(pts=(n.pts[0], (_quart(q[0]), _quart(q[1]))))
            else:
                g["nouveau"] = n.avec(pts=_ordonnes(self._coins(self._borner(d), p, maj)))
        elif g["loin"] < SEUIL_CLIC:
            return
        elif mode == "bouge":
            o = g["origine"]
            dx, dy = self._retenir(o, p[0] - d[0], p[1] - d[1])
            self._remplacer(o.avec(pts=tuple((px + dx, py + dy) for px, py in o.pts)))
        else:
            self._remplacer(self._redimensionner(g, p, maj))

    def _coins(self, a, b, maj):
        """Deux coins entiers, depuis l'ancre a vers le point b ; maj : carré."""
        if maj:
            dx, dy = b[0] - a[0], b[1] - a[1]
            x = math.floor(a[0]) if dx >= 0 else math.ceil(a[0])
            y = math.floor(a[1]) if dy >= 0 else math.ceil(a[1])
            cote = max(0, min(round(max(abs(dx), abs(dy))),
                              self.largeur - x if dx >= 0 else x, self.hauteur - y if dy >= 0 else y))
            return (x, y), (x + (cote if dx >= 0 else -cote), y + (cote if dy >= 0 else -cote))
        bx, by = self._borner(b)
        return ((math.floor(min(a[0], bx)), math.floor(min(a[1], by))),
                (math.ceil(max(a[0], bx)), math.ceil(max(a[1], by))))

    def _redimensionner(self, g, p, maj):
        o, i = g["origine"], g["indice"]
        d = g["depart"]
        dx, dy = p[0] - d[0], p[1] - d[1]
        if o.genre == "fleche":
            autre = o.pts[1 - i]
            q = (o.pts[i][0] + dx, o.pts[i][1] + dy)
            q = self._borner(_quarante_cinq(autre, q) if maj else q)
            q = (_quart(q[0]), _quart(q[1]))
            if q == autre:
                return o
            return o.avec(pts=(q, autre) if i == 0 else (autre, q))
        x, y, l, h = ob.boite(o)
        coin = [(x, y), (x + l, y), (x, y + h), (x + l, y + h)][i]
        ancre = [(x + l, y + h), (x, y + h), (x + l, y), (x, y)][i]
        q = (round(coin[0] + dx), round(coin[1] + dy))
        (x0, y0), (x1, y1) = _ordonnes(self._coins(ancre, q, maj))
        if x1 == x0:        # un objet réduit garde 1 px
            x0, x1 = (x0, x0 + 1) if x0 < self.largeur else (x0 - 1, x0)
        if y1 == y0:
            y0, y1 = (y0, y0 + 1) if y0 < self.hauteur else (y0 - 1, y0)
        return o.avec(pts=((x0, y0), (x1, y1)))

    def relacher(self, p, maj=False):
        if not self.geste:
            return
        self.bouger(p, maj)
        g, self.geste = self.geste, None
        clic = g["loin"] < SEUIL_CLIC
        if g["mode"] == "rogne":
            rect = g["rect"]
            if not clic and rect and rect[2] >= 1 and rect[3] >= 1:
                self.outil = "cadre"
                self.rogner(rect)
            return
        if g["mode"] == "trace":
            n = g["nouveau"]
            if clic:
                o = self._sous(p, 6 / g["echelle"])
                if o is not None and (self.outil != "texte" or o.genre == "texte"):
                    self.selection, self.outil = o.ident, o.genre
                    self.pris = o.ident
                elif self.outil == "texte":
                    self._avant_saisie = self.etat()
                    n = self._neuf("texte", self._borner(p))
                    self.objets += (n,)
                    self.commencer_saisie(n.ident, neuf=True)
                else:
                    self.selection = None
                return
            self.selection = None
            if n is None or not self._visible(n):
                return
            self.objets += (n,)
            self.selection = n.ident
        elif clic:
            self.pris = self.selection
        self._noter(g["avant"])

    def _visible(self, n):
        if n.genre == "fleche" and n.pts[0] == n.pts[1]:
            return False
        xs, ys = [p[0] for p in n.pts], [p[1] for p in n.pts]
        if n.genre == "cadre" and (max(xs) - min(xs) < 1 or max(ys) - min(ys) < 1):
            return False
        return not (max(xs) <= 0 or min(xs) >= self.largeur or max(ys) <= 0 or min(ys) >= self.hauteur)

    # Saisie de texte : dans le repère de l'image, le zoom n'y change rien

    def commencer_saisie(self, ident, neuf=False):
        if not neuf:
            self._avant_saisie = self.etat()
        self.selection = self.saisie = ident
        self.outil = "texte"
        self.curseur = len(self.objet(ident).texte)

    def terminer_saisie(self):
        if self.saisie is None:
            return
        o = self.objet(self.saisie)
        self.saisie = None
        if not o.texte.strip():
            self.objets = tuple(a for a in self.objets if a.ident != o.ident)
            self.selection = None
        self._noter(self._avant_saisie)

    def inserer(self, ajout):
        o = self.objet(self.saisie)
        texte = o.texte[:self.curseur] + ajout + o.texte[self.curseur:]
        self.curseur += len(ajout)
        self._remplacer(o.avec(texte=texte))

    def touche_saisie(self, nom):
        """Touches de déplacement et d'effacement pendant la saisie."""
        o = self.objet(self.saisie)
        t, c = o.texte, self.curseur
        debut = t.rfind("\n", 0, c) + 1
        fin = t.find("\n", c)
        fin = len(t) if fin < 0 else fin
        if nom == "BackSpace" and c:
            t, c = t[:c - 1] + t[c:], c - 1
        elif nom == "Delete":
            t = t[:c] + t[c + 1:]
        elif nom == "Left":
            c = max(0, c - 1)
        elif nom == "Right":
            c = min(len(t), c + 1)
        elif nom == "Home":
            c = debut
        elif nom == "End":
            c = fin
        elif nom == "Up" and debut:
            avant = t.rfind("\n", 0, debut - 1) + 1
            c = min(avant + c - debut, debut - 1)
        elif nom == "Down" and fin < len(t):
            suite = t.find("\n", fin + 1)
            c = min(fin + 1 + c - debut, len(t) if suite < 0 else suite)
        self.curseur = c
        self._remplacer(o.avec(texte=t))


def _ordonnes(coins):
    (ax, ay), (bx, by) = coins
    return (min(ax, bx), min(ay, by)), (max(ax, bx), max(ay, by))


def _quarante_cinq(a, b):
    """b ramené sur la direction multiple de 45 degrés la plus proche depuis a."""
    angle = round(math.atan2(b[1] - a[1], b[0] - a[0]) / (math.pi / 4)) * (math.pi / 4)
    ux, uy = math.cos(angle), math.sin(angle)
    longueur = (b[0] - a[0]) * ux + (b[1] - a[1]) * uy
    return a[0] + longueur * ux, a[1] + longueur * uy
