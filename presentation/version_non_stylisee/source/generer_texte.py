"""Texte de l'oral : texte_oral.json + questions.json -> texte_oral.tex, minuté par diapositive. Puis : pdflatex texte_oral.tex (deux fois)"""
import json
from pathlib import Path

ICI = Path(__file__).resolve().parent
MOTS_MIN = 135  # rythme d'un oral posé en français
lire = lambda f: json.loads((ICI / f).read_text(encoding="utf-8"))
oral, questions = lire("texte_oral.json"), lire("questions.json")


def tex(t):
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"), ("_", r"\_"), ("« ", r"\og{}"), (" »", r"\fg{}"), ("'", "’")):
        t = t.replace(a, b)
    return t


mmss = lambda s: f"{round(s) // 60} min {round(s) % 60:02d}"
compte = lambda d: len(" ".join(d["paragraphes"]).split())
lignes, cumul, bilan = [], 0, {}
for i, d in enumerate(oral, 1):
    debut, cumul = cumul, cumul + compte(d) / MOTS_MIN * 60 + (d.get("demo_min", 0) * 60 - compte(d) / MOTS_MIN * 60 if "demo_min" in d else 0)
    if "personne" in d:
        qui = d["personne"]
        lignes.append(f"\\personne{{{tex(qui)}}}")
    bilan[qui] = bilan.get(qui, 0) + cumul - debut
    print(f"{i:2d} {compte(d):4d} mots  fin {mmss(cumul)}  {d['titre']}")
    lignes.append(f"\\diapo{{{i}}}{{{tex(d['titre'])}}}{{{mmss(debut)}}}{{{mmss(cumul)}}}")
    lignes += [tex(p) + "\n" for p in d["paragraphes"]]
    if "demo_min" in d:
        lignes.append(r"\textit{La démo dure cinq minutes. Toutes les commandes sont dans \texttt{Guide\_demo.pdf}. Si elle échoue, montrer la diapositive 14, avec la démo filmée (vidéo muette : la commenter en direct).}" + "\n")
print("total", sum(map(compte, oral)), "mots", mmss(cumul), {k[:10]: mmss(v) for k, v in bilan.items()})

(ICI / "texte_oral.tex").write_text(r"""\documentclass[12pt,a4paper]{article}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage[french]{babel}
\usepackage{lmodern,microtype,xcolor,needspace}
\usepackage[margin=2.3cm]{geometry}
\definecolor{nuit}{HTML}{0B2A5C}
\definecolor{bande}{HTML}{16588C}
\setlength{\parindent}{0pt}
\setlength{\parskip}{7pt}
\linespread{1.12}
\newcommand{\personne}[1]{\par\needspace{9\baselineskip}\vspace{12pt}{\Large\bfseries\color{bande}#1\par}}
\newcommand{\diapo}[4]{\par\needspace{5\baselineskip}\vspace{6pt}\noindent\colorbox{nuit}{\parbox{\dimexpr\linewidth-2\fboxsep}{\color{white}\bfseries\strut Diapositive #1 : #2\hfill\mdseries #3 $\rightarrow$ #4}}\par\nopagebreak}
\begin{document}
\begin{center}{\LARGE\bfseries\color{nuit} Texte de l’oral : Coldchain}\\[4pt] Version non stylisée de la présentation\end{center}
""" + f"\\textbf{{Repères.}} Environ {round(cumul / 60)} minutes à {MOTS_MIN} mots par minute, dont 5 minutes de démo. Les temps indiquent le début et la fin de chaque diapositive. " +
    "Temps de parole : " + ", ".join(f"{k.split(' :')[0].lower()}, {mmss(v)}" for k, v in bilan.items()) + ".\n\n" + "\n".join(lignes) +
    "\n\\personne{Questions probables}\n" + "\n".join(f"\\needspace{{3\\baselineskip}}\\textbf{{{tex(q)}}} {tex(r)}\n" for q, r in questions) + "\n\\end{document}\n", encoding="utf-8")
