"""Images d'essai : textes à flouter, et mesures partagées."""
import math

import cairo
from PIL import Image, ImageDraw, ImageFont

POLICE = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
ZONE = (136, 40, 130, 26)       # là où le mot de passe est écrit


def page(mot, fond=(255, 255, 255), encre=(20, 20, 20)):
    image = Image.new("RGB", (420, 110), fond)
    d, police = ImageDraw.Draw(image), ImageFont.truetype(POLICE, 15)
    d.text((20, 14), "Identifiant : marie.dupont", font=police, fill=encre)
    d.text((20, 44), "Mot de passe :", font=police, fill=encre)
    d.text((140, 44), mot, font=police, fill=encre)
    d.text((20, 76), "Serveur : 192.168.1.20", font=police, fill=encre)
    return image


def decoupe(image, zone=ZONE):
    x, y, l, h = zone
    return image.crop((x, y, x + l, y + h))


def bits(comptes):
    """Entropie de l'état sur des textes tirés au hasard : ce que la sortie en apprend au plus."""
    n = sum(comptes.values())
    return -sum(c / n * math.log2(c / n) for c in comptes.values())


def _mise_en_page(cr, texte, police, sous_pixels):
    import gi

    gi.require_version("Pango", "1.0")
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo

    options = cairo.FontOptions()
    options.set_hint_style(cairo.HINT_STYLE_SLIGHT)
    options.set_antialias(cairo.ANTIALIAS_SUBPIXEL if sous_pixels else cairo.ANTIALIAS_GRAY)
    if sous_pixels:
        options.set_subpixel_order(cairo.SUBPIXEL_ORDER_RGB)
    contexte = PangoCairo.create_context(cr)
    PangoCairo.context_set_font_options(contexte, options)
    PangoCairo.context_set_resolution(contexte, 96)
    mise = Pango.Layout(contexte)
    mise.set_font_description(Pango.FontDescription(police))
    mise.set_text(texte, -1)
    return PangoCairo, mise


def taille_texte(textes, police, sous_pixels=True):
    """La plus grande largeur et la plus grande hauteur, rendu du bureau."""
    cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 1, 1))
    tailles = [_mise_en_page(cr, t, police, sous_pixels)[1].get_pixel_size() for t in textes]
    return max(t[0] for t in tailles), max(t[1] for t in tailles)


def texte_pango(texte, police, fond, encre, taille, position, sous_pixels=True):
    """Un texte dessiné comme le fait le bureau."""
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, *taille)
    cr = cairo.Context(s)
    cr.set_source_rgb(*fond)
    cr.paint()
    cr.set_source_rgb(*encre)
    cr.move_to(*position)
    pango, mise = _mise_en_page(cr, texte, police, sous_pixels)
    pango.show_layout(cr, mise)
    s.flush()
    return Image.frombytes("RGB", taille, bytes(s.get_data()), "raw", "BGRX", s.get_stride())
