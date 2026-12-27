"""Images d'essai : textes à flouter, et mesures partagées."""
import math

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
