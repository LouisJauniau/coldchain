"""Visuels de la présentation, calculés depuis donnees/. Usage : python visuels.py"""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ICI = Path(__file__).resolve().parent
OUT, DATA = ICI / "images", ICI / "donnees"
OUT.mkdir(exist_ok=True)
BAND, CYAN, RED, SOFT, WHITE = "#16588C", "#38D1F7", "#E8344E", "#9FB6D3", "#FFFFFF"
plt.rcParams.update({"font.family": "Cambria", "text.color": "white", "axes.labelcolor": SOFT,
                     "xtick.color": SOFT, "ytick.color": SOFT, "font.size": 15})
rgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
mix = lambda a, b, t: tuple(int(x + (y - x) * t) for x, y in zip(rgb(a), rgb(b)))


def fond():
    y, x = np.mgrid[0:900, 0:1600] / np.array([900, 1600])[:, None, None]
    t = np.clip(1.15 - np.hypot((x - .82) * 1.1, y - .25) * 1.25, 0, 1)[..., None] ** 1.6
    im = np.array(rgb("#051838")) * (1 - t) + np.array(rgb("#12427A")) * t
    im += np.random.default_rng(0).normal(0, 1.1, im.shape[:2])[..., None]
    Image.fromarray(im.clip(0, 255).astype("uint8")).save(OUT / "fond.jpg", quality=92)


def calme(n, graine=1, bas=.10, haut=.34):
    """La petite variation des cases ordinaires est un décor, sans signification."""
    return [mix(BAND, SOFT, t) for t in np.random.default_rng(graine).uniform(bas, haut, n)]


def cases(couleurs, colonnes, nom, w=30, h=42, gx=14, gy=16, halo=9):
    """Une case par élément, dans l'ordre des données. couleurs = [(rgb, lumineuse)]."""
    rows = -(-len(couleurs) // colonnes)
    size = (colonnes * (w + gx) + 2 * gx, rows * (h + gy) + 2 * gy)
    net, lueur = (Image.new("RGBA", size, (0, 0, 0, 0)) for _ in range(2))
    a, b = ImageDraw.Draw(net), ImageDraw.Draw(lueur)
    for i, (c, vif) in enumerate(couleurs):
        x, y = gx + i % colonnes * (w + gx) + gx // 2, gy + i // colonnes * (h + gy) + gy // 2
        a.rectangle((x, y, x + w - 1, y + h - 1), fill=c + (255,))
        if vif:
            b.rectangle((x - 5, y - 5, x + w + 5, y + h + 5), fill=c + (170,))
    im = Image.alpha_composite(lueur.filter(ImageFilter.GaussianBlur(halo)), net) if halo else net
    im.save(OUT / nom, optimize=True)
    print(nom, size, len(couleurs), "cases")


def axes(a):
    a.tick_params(length=0, labelsize=14)
    a.spines[["top", "right"]].set_visible(False)
    a.spines[["left", "bottom"]].set_color("#4C86BD")
    a.patch.set_alpha(0)


def panne():
    """Une case = une minute de la chambre des légumes, à partir de la coupure du froid (cinq heures)."""
    L = [r for r in csv.DictReader(open(DATA / "panne_froid.csv")) if r["minute"] >= "2026-12-27 02:06"][:300]
    c, n = [], dict(calme=0, porte=0, annonce=0, hors=0)
    for (r, bleu) in zip(L, calme(300)):
        k = ("hors" if float(r["temp"]) > float(r["temp_max"]) else "calme" if r["status"] == "OK" else
             "porte" if r["minute"] < "2026-12-27 03:05" else "annonce")
        n[k] += 1
        c.append({"hors": (rgb(RED), 1), "calme": (bleu, 0), "porte": (rgb(WHITE), 0), "annonce": (rgb(CYAN), 1)}[k])
    print(n)
    assert n["annonce"] == 172 and n["porte"] == 8 and sum(n.values()) == 300      # 172 min = 2 h 52
    cases(c, 60, "panne.png", w=30, h=66, gx=12, gy=26)


def preuve():
    """Une case = une moyenne d'une minute d'un capteur, dans l'ordre du temps. Une seule diffère du recalcul."""
    N, FAUSSE = 53261, 40163                     # rang de R1-S03, 00:47 UTC (lu dans la base)
    col, pas, cote = 400, 10, 8                  # joint peu contrasté : évite les bandes parasites à l'écran
    rows = -(-N // col)
    im = Image.new("RGBA", (col * pas, rows * pas), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, im.width, (rows - 1) * pas - 1), fill=mix(BAND, "#0B2A5C", .25) + (255,))
    for i, c in enumerate(calme(N, bas=0, haut=.5)):
        x, y = i % col * pas, i // col * pas
        d.rectangle((x, y, x + cote - 1, y + cote - 1), fill=c + (255,))
    x, y = (FAUSSE - 1) % col * pas, (FAUSSE - 1) // col * pas
    halo = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(halo).ellipse((x - 46, y - 46, x + 54, y + 54), fill=rgb(RED) + (235,))
    im = Image.alpha_composite(im, halo.filter(ImageFilter.GaussianBlur(16)))
    ImageDraw.Draw(im).rectangle((x - 12, y - 12, x + 20, y + 20), fill=rgb(RED) + (255,))
    im.save(OUT / "preuve.png", optimize=True)
    print("preuve.png", im.size, N, "cases, centre de la fausse :", round((x + 4) / im.width, 4), round((y + 4) / im.height, 4))


def fausses():
    """Une case = une fausse alerte sur les 150 journées calmes simulées."""
    for nom, taux, col in (("fausses_v1.png", 2.413, 30), ("fausses_v2.png", .340, 30)):
        n = round(taux * 150)
        assert n == {"fausses_v1.png": 362, "fausses_v2.png": 51}[nom]
        cases([(rgb(RED), 1)] * n, col, nom)


def calage():
    d = json.load(open(DATA / "calage.json", encoding="utf-8"))
    h = np.arange(len(d["mesure"])) * d["pas_min"] / 60
    f, a = plt.subplots(figsize=(8.4, 4.9))
    a.plot(h, d["mesure"], color=SOFT, lw=3.2)
    a.plot(h, d["modele"], color=CYAN, lw=1.9)
    a.text(13.2, 11.5, "Vraie chambre froide", color=SOFT, fontsize=18, fontweight="bold")
    a.text(13.2, 10.65, "Simulateur", color=CYAN, fontsize=18, fontweight="bold")
    a.set_xlim(0, 48); a.set_ylim(5.5, 13.2); a.set_xticks(range(0, 49, 12)); a.set_yticks((6, 8, 10, 12))
    a.set_xticklabels([f"{x} h" for x in range(0, 49, 12)]); a.set_yticklabels([f"{x} °C" for x in (6, 8, 10, 12)])
    axes(a); f.tight_layout(); f.savefig(OUT / "calage.png", dpi=220, transparent=True); plt.close(f)


def ouverture():
    d = json.load(open(DATA / "ouverture.json", encoding="utf-8"))
    f, ax = plt.subplots(2, 1, figsize=(8.4, 5.5), sharex=True, gridspec_kw=dict(hspace=.28))
    for a, y, c, nom, lim, tk, u in ((ax[0], d["hum"], CYAN, "Humidité", (65, 104), (70, 85, 100), " %"),
                                     (ax[1], d["temp"], WHITE, "Température", (5, 11.6), (6, 8, 10), " °C")):
        a.axvspan(0, d["duree"], color=BAND, alpha=.55, lw=0)
        a.plot(d["t"], y, color=c, lw=3)
        a.text(-29, lim[1] - .1 * (lim[1] - lim[0]), nom, color=c, fontsize=18, fontweight="bold", va="top")
        a.set_ylim(*lim); a.set_yticks(tk); a.set_yticklabels([f"{v}{u}" for v in tk]); axes(a)
    ax[0].text(d["duree"] / 2, 67.5, "porte ouverte", color=WHITE, fontsize=16, ha="center")
    ax[1].set_xlim(-30, 60); ax[1].set_xticks((-30, 0, 30, 60)); ax[1].set_xticklabels(("– 30 min", "0", "30 min", "60 min"))
    f.savefig(OUT / "ouverture.png", dpi=220, transparent=True, bbox_inches="tight"); plt.close(f)


def memoire():
    """Requête monitor : mesures lues depuis le début, et lignes gardées en mémoire, à la même échelle."""
    L = list(csv.DictReader(open(DATA / "requete_monitor.csv")))
    from datetime import datetime
    t = [datetime.fromisoformat(r["ts"].replace("+00", "+00:00")) for r in L]
    m = np.array([(x - t[0]).total_seconds() / 60 for x in t])
    lu, etat = np.cumsum([int(r["num_input_rows"]) for r in L]), np.array([int(r["state_rows"]) for r in L])
    k = m > 1.05                                    # après la relecture de l'historique
    print("mémoire :", etat[k].min(), np.median(etat[k]), etat[k].max(), "pointe de départ", etat.max(), "lues", lu[k][0], lu[-1])
    f, a = plt.subplots(figsize=(8.4, 5.3))
    trou = np.flatnonzero(np.diff(m[k]) > .5) + 1    # l'arrêt brutal : pas de point pendant que Spark est tué
    assert len(trou) == 1
    for i, (x, y) in enumerate(zip(np.split(m[k], trou), np.split(np.c_[lu[k], etat[k]], trou))):
        a.plot(x, y[:, 0], color=SOFT, lw=4)
        a.plot(x, y[:, 1], color=CYAN, lw=5, clip_on=False, solid_capstyle="butt")
    g = m[k][trou[0] - 1:trou[0] + 1]
    a.axvspan(*g, color=RED, alpha=.28, lw=0)
    a.text(g.mean(), 250000, "Spark tué", color=WHITE, fontsize=15, ha="center", rotation=90, va="center")
    a.text(1.2, 545000, "Mesures lues", color=SOFT, fontsize=18, fontweight="bold")
    a.text(33.4, lu[-1] + 18000, "677 000", color=WHITE, fontsize=18, fontweight="bold", ha="right")
    a.text(1.2, 38000, "Lignes en mémoire", color=CYAN, fontsize=18, fontweight="bold")
    a.text(33.4, 38000, "1 700", color=CYAN, fontsize=18, fontweight="bold", ha="right")
    a.set_xlim(0, 34); a.set_ylim(0, 740000); a.set_xticks((0, 10, 20, 30)); a.set_xticklabels(("0", "10 min", "20 min", "30 min"))
    a.set_yticks([]); axes(a); a.spines["left"].set_visible(False)
    f.tight_layout(); f.savefig(OUT / "memoire.png", dpi=220, transparent=True); plt.close(f)


if __name__ == "__main__":
    fond(); panne(); preuve(); fausses(); calage(); ouverture(); memoire()
