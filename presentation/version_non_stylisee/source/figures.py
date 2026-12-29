"""Découpe les captures d'écran du projet, sans les retoucher. Usage : python figures.py <dossier coldchain/docs/figures> figures"""
import sys
from pathlib import Path

from PIL import Image

SRC, OUT = Path(sys.argv[1]), Path(sys.argv[2])
FIGURES = {  # sortie : (capture, (x0, y0, x1, y1) en pixels)
    "ecran_warning.png": ("etat_warning.png", (0, 62, 720, 292)),
    "ecran_alert.png": ("etat_alert.png", (0, 62, 720, 292)),
    "message_refuse.png": ("kafka_dlq.png", (116, 430, 890, 566)),
}
OUT.mkdir(exist_ok=True)
for nom, (f, zone) in FIGURES.items():
    im = Image.open(SRC / f).convert("RGB").crop(zone)
    im.save(OUT / nom)
    print(nom, im.size, f"ratio {im.width / im.height:.2f}")
