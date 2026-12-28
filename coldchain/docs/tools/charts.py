"""The charts of the document, from figures/series.json (the filmed run) and from the real cold room
(figures/ouverture.json and calage.json).       python docs/tools/charts.py"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

FIG = Path(__file__).resolve().parent.parent / "figures"
BLUE, ORANGE, GREEN, INK, INK2, GRID, BAND = "#257de0", "#f47230", "#008a17", "#191919", "#666666", "#e4e4e4", "#f0f0f0"
plt.rcParams.update({"font.family": "Times New Roman", "font.size": 10, "text.color": INK, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "pdf.fonttype": 42})
S = json.loads((FIG / "series.json").read_text())


def clean(ax):
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#bbbbbb"); ax.tick_params(length=0)


def save(fig, name):
    fig.savefig(FIG / f"{name}.pdf", bbox_inches="tight"); plt.close(fig)


def marks(ax, events, top):
    for x, s, *ha in events:
        ax.axvline(x, color=INK, lw=0.9, zorder=1)
        ax.text(x, top, s, ha=ha[0] if ha else "center", va="bottom", fontsize=8.5, fontweight="bold")


def limit(ax, y, s, x, dy, ha="left"):
    ax.axhline(y, color=INK2, lw=1.2, dashes=(6, 4), zorder=2); ax.text(x, y + dy, s, color=INK2, fontsize=9, va="bottom", ha=ha)


def door(name, t, temp, hum, end, events, lim, ylim, xl):
    fig, (a, b) = plt.subplots(2, 1, figsize=(6.6, 3.8), sharex=True, gridspec_kw=dict(height_ratios=(1.15, 1), hspace=0.16))
    for ax in (a, b):
        ax.axvspan(0, end, color=BAND, lw=0, zorder=0); clean(ax)
    a.plot(t, temp, color=BLUE, lw=2.2, zorder=4); b.plot(t, hum, color=GREEN, lw=2, zorder=4)
    a.set_ylabel("température (°C)"); b.set_ylabel("humidité (%)"); b.set_xlabel(xl)
    a.set_ylim(*ylim); b.set_ylim(60, 102); a.set_xlim(min(t), max(t))
    if lim:
        limit(a, lim, f"limite haute : {lim:g} °C", max(t), 0.02 * (ylim[1] - ylim[0]), "right")
    a.text(end / 2, ylim[0] + 0.03 * (ylim[1] - ylim[0]), "porte ouverte", ha="center", color=INK2, fontsize=9)
    marks(a, events, ylim[1]); fig.align_ylabels(); save(fig, name)


p = S["porte"]
C = [r for r in p["courbe"] if -20 <= r[0] <= 110]
door("porte", [r[0] for r in C], [r[1] for r in C], [r[3] for r in C], p["fin"], [(p["warn"], "WARNING"), (p["alert"], "ALERT")], 6, (2, 9), "minutes après l'ouverture de la porte")
o = json.loads((FIG / "ouverture.json").read_text())
door("reelle", o["t"], o["temp"], o["hum"], o["duree"], [], None, (5.5, 11), "minutes après l'ouverture de la porte")

# ---- simulator against the real room
c = json.loads((FIG / "calage.json").read_text())
x = [i * c["pas_min"] / 60 for i in range(len(c["mesure"]))]
fig, ax = plt.subplots(figsize=(6.6, 2.7)); clean(ax)
for a, b in c["portes"]:
    ax.axvspan(a, b, color="#e2e2e2", lw=0, zorder=0)
ax.plot(x, c["mesure"], color=BLUE, lw=1.8, label="mesurée"); ax.plot(x, c["modele"], color=ORANGE, lw=1.4, label="simulateur")
ax.set_xlim(0, 48); ax.set_xticks([0, 12, 24, 36, 48]); ax.set_xlabel("heures (à partir du 9 septembre 2024, 7 h)"); ax.set_ylabel("température (°C)")
ax.legend(loc="upper right", frameon=False, fontsize=9.5); save(fig, "calage")

# ---- cooling failure
f = S["froid"]
C = [r for r in f["courbe"] if -60 <= r[0] <= 500]
h = lambda m: m / 60
fig, ax = plt.subplots(figsize=(6.6, 2.8)); clean(ax)
ax.axvspan(h(f["arret"]), h(f["reprise"]), color="#e6e6e6", lw=0, zorder=0)
ax.text(h((f["arret"] + f["reprise"]) / 2), 4.15, "Spark\narrêté", ha="center", color=INK2, fontsize=8.5)
ax.axvspan(h(f["fin"]), h(500), color="white", lw=0)
ax.plot([h(r[0]) for r in C], [r[2] for r in C], color=INK, lw=1.1, zorder=3, label="habituelle à ce moment")
ax.plot([h(r[0]) for r in C], [r[1] for r in C], color=BLUE, lw=2.4, zorder=4, label="mesurée")
if f["porte"]:
    y = min(C, key=lambda r: abs(r[0] - f["porte"]))[1]
    ax.plot(h(f["porte"]), y, "o", color=ORANGE, ms=7, zorder=5, mec="white")
    ax.annotate("« porte ouverte »", (h(f["porte"]), y), xytext=(h(f["porte"]) - 0.15, y + 0.75), ha="right", fontsize=9, color=INK, zorder=6, bbox=dict(fc="white", ec="none", pad=1.5))
ax.axhline(8, color=INK2, lw=1.2, dashes=(6, 4), zorder=2); ax.text(h(505), 8, "limite\nhaute", color=INK2, fontsize=9, va="center")
top = 10
marks(ax, [(0, "froid coupé", "right"), (h(f["warn"]), "panne annoncée", "left"), (h(f["limite"]), "limite franchie"), (h(f["fin"]), "froid rétabli")], top)
ax.set_ylim(4, top); ax.set_xlim(h(-60), h(500)); ax.set_xlabel("heures après le début de la panne"); ax.set_ylabel("température (°C)")
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=2, frameon=False, fontsize=9.5); save(fig, "froid")

# ---- crash
c = S["crash"]
L = [b for b in c["lots"] if -2 <= b[0] <= 3.5]
n = max(b[1] for b in L)
fig, ax = plt.subplots(figsize=(6.6, 2.5)); clean(ax)
ax.axvspan(0, c["reprise"], color=BAND, lw=0, zorder=0)
ax.bar([b[0] for b in L], [b[1] for b in L], width=0.05, color=BLUE, zorder=3)
b = max(L, key=lambda b: b[1])
ax.text(b[0] + 0.08, n * 0.97, f"{b[1]:,} messages\nd'un coup".replace(",", " "), va="top", fontsize=9)
ax.text(c["reprise"] / 2, n * 0.5, "Spark\narrêté", ha="center", va="center", color=INK2, fontsize=9.5)
ax.set_xlabel("minutes réelles après l'arrêt brutal"); ax.set_ylabel("messages lus par lot"); ax.set_xlim(-2, 3.5); save(fig, "crash")

# ---- drifting sensor
d = S["derive"]
d["courbes"] = {s: [p for p in pts if p[0] <= 130] for s, pts in d["courbes"].items()}
fig, ax = plt.subplots(figsize=(6.6, 2.7)); clean(ax)
for (s, pts), col in zip(sorted(d["courbes"].items(), key=lambda kv: kv[0] == d["capteur"]), ("#9a9a9a", "#b5b5b5", "#7d7d7d", ORANGE)):
    bad = s == d["capteur"]
    ax.plot([h(t) for t, _ in pts], [v for _, v in pts], color=col, lw=2.4 if bad else 1.8, zorder=4 if bad else 3)
    y = pts[-1][1] if bad else 0.3 * sorted((p[-1][1] for k, p in d["courbes"].items() if k != d["capteur"])).index(pts[-1][1]) - 0.42
    ax.text(h(pts[-1][0]) + 0.05, y, s, va="center", fontsize=9, fontweight="bold" if bad else "normal", color=INK if bad else INK2)
ym = max(v for pts in d["courbes"].values() for _, v in pts) * 1.1
marks(ax, [(0, "début de la dérive"), (h(d["vu"]), "signalé")], ym)
ax.set_ylim(None, ym); ax.set_xlabel("heures"); ax.set_ylabel("écart (°C)"); save(fig, "derive")
