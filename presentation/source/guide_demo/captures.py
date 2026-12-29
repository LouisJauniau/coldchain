"""Découpe et numérote les captures du guide. Usage : python captures.py <dossier des captures brutes>"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

SRC, OUT = Path(sys.argv[1]), Path(__file__).parent / "images"
FONT = ImageFont.truetype("arialbd.ttf", 40)


def shot(src, dst, box, marks=(), frames=()):
    """marks : (numéro, x, y) et frames : (x0, y0, x1, y1), en pixels de l'image d'origine."""
    im = Image.open(SRC / src).convert("RGB")
    d = ImageDraw.Draw(im)
    for f in frames:
        d.rounded_rectangle(f, 10, outline="#ffd400", width=6)
    for n, x, y in marks:
        d.ellipse((x - 32, y - 32, x + 32, y + 32), fill="#ffd400", outline="#000000", width=3)
        d.text((x, y), str(n), font=FONT, fill="#000000", anchor="mm")
    im.crop(box).save(OUT / dst, optimize=True)


W = 2250
shot("normal.png", "normal.png", (0, 0, W, 1100), [(1, 400, 128), (2, 1420, 583), (3, 300, 755), (4, 600, 47)])
shot("warning.png", "warning.png", (20, 160, 1600, 480), frames=[(38, 318, 1575, 371)])
shot("alerte.png", "alerte.png", (20, 160, 1600, 480), frames=[(38, 318, 1575, 371)])
shot("courbe.png", "courbe.png", (30, 80, W - 10, 1010), [(1, 780, 235), (2, 780, 720)])
shot("doublons.png", "doublons.png", (360, 440, W, 890), frames=[(1610, 502, 2130, 685)])
shot("retard.png", "retard.png", (20, 545, W - 15, 720), frames=[(1498, 549, 1860, 713)])
shot("fige.png", "fige.png", (20, 545, W - 15, 720), frames=[(22, 549, 752, 713)])
shot("repris.png", "repris.png", (20, 545, W - 15, 720), frames=[(22, 549, 752, 713)])
shot("dlq.png", "dlq.png", (360, 440, W, 860))
shot("froid.png", "froid.png", (30, 80, W - 10, 565))
shot("froid_table.png", "froid_table.png", (20, 160, 1600, 480), frames=[(38, 264, 1575, 317)])
