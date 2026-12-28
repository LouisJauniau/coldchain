# Présentation Coldchain

- `Presentation_coldchain.pptx` : 13 slides (15 minutes, démo comprise), puis une slide de secours avec la démo filmée. Le texte à dire est dans les notes.
- `Presentation_coldchain.pdf` : la même chose en PDF, sans la vidéo.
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
