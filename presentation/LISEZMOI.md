# Présentation Coldchain

- `Presentation_coldchain.pptx` : 13 slides (15 minutes, démo comprise), puis une slide de secours avec la démo filmée. Le texte à dire est dans les notes.
- `Presentation_coldchain.pdf` : la même chose en PDF, sans la vidéo.
- `Guide_demo.pdf` : comment faire la démo de A à Z, avec un aide-mémoire en dernière page. Source : `source/guide_demo/`.
- Chaque personne parle d'une seule traite : personne 1, slides 1 à 3 ; personne 2, slides 4 à 7 ; personne 3, slides 8 à 10 ; personne 4, slides 11 à 13.
- `ancienne_version_2026-12-28/` : le premier ordre des slides.
- `source/` : ce qui fabrique le fichier. Les chiffres des images viennent de `source/donnees/`.

Refaire le fichier, depuis `source/` :

```
npm install
python visuels.py
node deck.js ../Presentation_coldchain.pptx
powershell -ExecutionPolicy Bypass -File export.ps1 <chemin complet du .pptx> <chemin complet du .pdf>
python controle.py ../Presentation_coldchain.pptx ../Presentation_coldchain.pdf
```

## Photos (recadrées et teintées)

| Image | Titre | Auteur | Licence |
|---|---|---|---|
| photo_entrepot | [Refrigeration Warehouse](https://commons.wikimedia.org/w/index.php?curid=95725140) | Walmart Corporate | CC BY 2.0 |
| photo_armoires | [Jacmel Depot-Dometics](https://commons.wikimedia.org/w/index.php?curid=52359957) | CDC Global | CC BY 2.0 |
| photo_vaccins | [Vaccine in cold storage](https://commons.wikimedia.org/w/index.php?curid=98965928) | Governo do Estado de São Paulo | CC BY 2.0 |
| photo_groupe_froid | Chambre froide de stockage de semences | USDA NRCS, Flickr | domaine public |

## Version non stylisée

Dans `version_non_stylisee/` : la même présentation, avec des panneaux, des schémas et des graphiques modifiables dans PowerPoint. Les fichiers ci-dessus n'ont pas été touchés.

- `Presentation_coldchain_non_stylisee.pptx` et `.pdf` : 13 slides, puis en slide 14 la démo filmée en secours : l'écran seul, sans son ni commentaire, à commenter en direct. Pas de notes dans les slides.
- `texte_oral.pdf` : le texte à dire, minuté par slide et par personne, avec les questions probables.
- Personne 1, slides 1 à 3 ; personne 2, slides 4 à 7 ; personne 3, slides 8 à 10 ; personne 4, slides 11 à 13.
- `Guide_demo.pdf`, dans le dossier au-dessus : les commandes de la démo et comment partager son écran sur Zoom.
- `source/` : `npm install`, puis `node deck.js sortie.pptx`. Ne pas écraser le fichier livré s'il a été modifié à la main. Texte : `python generer_texte.py`, puis `pdflatex texte_oral.tex`.
- Photos : Walmart Corporate et Governo do Estado de São Paulo, comme dans le tableau ci-dessus.
