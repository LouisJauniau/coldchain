"""Usage : python controle.py deck.pptx deck.pdf   -> problèmes trouvés + planche_1.png, planche_2.png..."""
import re
import sys

import pymupdf
from PIL import Image, ImageFont
from pptx import Presentation

POLICE, PT_MIN = "Cambria", 14
FICHIERS = {False: "C:/Windows/Fonts/cambria.ttc", True: "C:/Windows/Fonts/cambriab.ttf"}  # à adapter à la police
pb = []


def largeur(t, pt, gras):
    return ImageFont.truetype(FICHIERS[gras], 100).getlength(t) * pt / 100 / 72


def lignes(t, pt, gras, w):
    """Nombre de lignes estimé, en coupant aux espaces ordinaires."""
    n, cur = 1, ""
    for mot in t.split(" "):
        essai = (cur + " " + mot).strip(" ")
        if cur and largeur(essai, pt, gras) > w:
            n, cur = n + 1, mot
        else:
            cur = essai
    return n


prs = Presentation(sys.argv[1])
W, H = prs.slide_width, prs.slide_height
for k, s in enumerate(prs.slides, 1):
    titres = [x for x in s.placeholders if x.placeholder_format.type in (1, 3)]
    if len(titres) != 1 or not titres[0].text_frame.text.strip():
        pb.append(f"slide {k} : il faut un seul titre, non vide")
    if s.has_notes_slide and s.notes_slide.notes_text_frame and s.notes_slide.notes_text_frame.text.strip(): pb.append(f"slide {k} : notes d'orateur à retirer")
    for x in s.shapes:
        if x.left is not None and (x.left < 0 or x.top < 0 or x.left + x.width > W + 9525 or x.top + x.height > H + 9525):
            pb.append(f"slide {k} : « {x.name} » sort de la slide")
        if (x.shape_type == 13 or x.has_chart) and not x._element.xpath(".//p:cNvPr")[0].get("descr"):
            pb.append(f"slide {k} : « {x.name} » n'a pas de texte alternatif")
        if not x.has_text_frame or not x.text_frame.text.strip():
            continue
        haut = 0
        for p in x.text_frame.paragraphs:
            t = "".join(q.text for q in p.runs)
            pts = [q.font.size.pt for q in p.runs if q.font.size]
            if not pts and x.is_placeholder:  # taille héritée du modèle de slide
                m = [e for e in s.slide_layout.placeholders if e.placeholder_format.idx == x.placeholder_format.idx]
                pts = [int(z) / 100 for e in m for z in re.findall(r'sz="(\d+)"', e._element.xml if hasattr(e._element, "xml") else "")]
            pt = max(pts, default=18)
            if t.strip() and min(pts, default=18) < PT_MIN and x.name != "Crédit" and not x.name.startswith("Nœud"):
                pb.append(f"slide {k} : texte de {min(pts):g} points, « {t[:40]} »")
            haut += lignes(t, pt, any(q.font.bold for q in p.runs), x.width / 914400) * pt * 1.17 / 72
        if haut > x.height / 914400 * 1.08:
            pb.append(f"slide {k} : débordement probable ({haut:.2f} pour {x.height / 914400:.2f} po), « {x.text_frame.text[:40]} »")
        for m in re.findall(r"fictif|Décrire ici|Prénom Nom|Auteur,", x.text_frame.text):
            pb.append(f"slide {k} : texte d'exemple oublié, « {m} »")

pdf = pymupdf.open(sys.argv[2])
autres = {f[3].split("+")[-1] for p in pdf for f in p.get_fonts() if POLICE.lower() not in f[3].lower()}
if autres:
    pb.append(f"autres polices dans le PDF : {sorted(autres)}")
if len(pdf) != len(prs.slides):
    pb.append(f"{len(pdf)} pages dans le PDF pour {len(prs.slides)} slides")

vues = []
for p in pdf:
    x = p.get_pixmap(dpi=80)
    vues.append(Image.frombytes("RGB", (x.width, x.height), x.samples))
w, h = vues[0].size
for d in range(0, len(vues), 6):  # 6 slides par planche, sur 2 colonnes
    lot = vues[d:d + 6]
    m = Image.new("RGB", (2 * (w + 10), -(-len(lot) // 2) * (h + 10)))
    for i, v in enumerate(lot):
        m.paste(v, (i % 2 * (w + 10), i // 2 * (h + 10)))
    m.save(f"planche_{d // 6 + 1}.png")
print("\n".join(pb) or "Aucun problème détecté", f"\n{len(vues)} slides")
