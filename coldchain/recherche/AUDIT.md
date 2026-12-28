# Audit du projet (version du 23 décembre)

Fait le 27 décembre 2026, après la recherche ([NOTES_RECHERCHE.md](NOTES_RECHERCHE.md)). Chaque défaut a été vérifié par une
expérience, dans des topics, bases et checkpoints séparés. Un soupçon non confirmé est dans « Ce qui tient ».

## Verdict

**Les fondations sont bonnes, le cœur est à refaire.** Le transport et le calcul par fenêtres (Kafka, Spark, checkpoints,
écritures idempotentes, lettres mortes) résistent aux tests. Mais la partie qui répond au sujet, *détecter un incident et aider à
décider*, repose sur un simulateur faux et n'a jamais été évaluée honnêtement. « Porte détectée en 3 minutes » ne prouvait
rien : dans mon simulateur, un congélateur porte ouverte prenait 24 °C en 5 minutes.

## Défauts graves

| # | Défaut | Preuve |
|---|---|---|
| G1 | **Une seule mesure datée du futur rend le système aveugle.** Elle avance le watermark ; tout ce qui suit est « en retard » et jeté. | 1 message daté du lendemain, puis 12 000 mesures normales : **12 000 jetées**. Rien ne le signale. |
| G2 | **Le simulateur est physiquement faux.** | Porte ouverte 5 min : +9 à +24 °C simulés, contre +0,4 à +1,6 °C mesurés. Humidité : **-10 à -18 points** simulés dans R3 et R4, **+15 à +20** mesurés. Panne : +4 °C en 5 min, alors que l'OMS demande de tenir 8 h sous 10 °C. |
| G3 | **Aucune mesure des fausses alertes.** Seul le délai est donné ; un système qui sonne tout le temps aurait la note maximale. | Ni dégivrage dans le simulateur, ni compteur de fausses alertes. |
| G4 | **L'alerte précoce n'est pas reproductible.** Elle est calculée dans l'écriture, sur le dernier état de la base. | Mêmes messages relus depuis Kafka : **2 alertes précoces au lieu de 794**. J'avais écrit « un rejeu ne change rien » : faux pour cette table. Pendant un rattrapage, elle ne voit rien. |
| G5 | **Il manque la réponse à la question du sujet** : « hors plage *trop longtemps*, on jette ». | Aucune durée de sortie de plage, aucune exposition cumulée, aucun conseil d'action. |

## Défauts sérieux

| # | Défaut | Preuve |
|---|---|---|
| S1 | **Une sonde cassée déclenche une fausse alerte de chambre** : l'alerte utilise la moyenne des capteurs. | 1 sonde sur 4 bloquée à 35 °C : 29 fenêtres en alerte, « 12,5 °C » dans une chambre à 5 °C. |
| S2 | **Un capteur muet n'est jamais signalé.** Or c'est la panne la plus fréquente dans les données réelles. | Capteur R4-S01 coupé 30 min : `v_suspect_sensors` vide. |
| S3 | **La vue principale relit tout l'historique.** | 90 jours de données : **5,5 s** par lecture, pour un écran rafraîchi toutes les 5 s. |
| S4 | **`verify` ne compare que des comptes**, ni les températures, ni les incidents. | Lecture du code. |
| S5 | **Le seuil « capteur suspect » (1 °C d'écart) serait toujours dépassé en vrai.** | Données réelles : un capteur sain est à +3,5 °C en permanence. |

## Défauts mineurs

- Les tables grossissent sans fin : ni rétention, ni compression.
- PostgreSQL seul n'est ni NoSQL ni analytique, alors que la consigne le demande.
- Deux façons de lancer le projet (Windows natif et Docker), donc deux fois plus d'occasions d'écart. L'image Docker périmée du
  23 décembre en est un exemple.
- Les tests ne couvrent ni les fenêtres, ni les doublons, ni la reprise.

## Ce qui tient, et que je garde

- **Reconstruction des fenêtres** : 137 000 messages relus en 30 s environ, aucune mesure perdue par le watermark. Seules 3 lignes sur
  4 620 diffèrent : des mesures très en retard, comptées car lues dans le même lot. Le risque E2 des notes ne s'est pas produit.
- **Arrêt brutal, doublons, lettres mortes** : déjà testés, toujours justes.
- **Le détecteur de tendance n'était pas si mauvais** : sur la vraie chambre, 1 fausse alerte en 57 h de fermeture, et une porte
  ouverte 30 min vue en 3 à 6 min. Son défaut est ailleurs (G4).
- Kafka, Spark, Grafana, la jointure avec la table des plages, le format des messages, l'injection de problèmes.

## Décision

1. **Refaire** le simulateur, calibré sur les mesures réelles, avec dégivrages, humidité physique et temps accéléré déclaré.
2. **Refaire** la détection comme opérateur à état de Spark, sur des minutes définitives : même journal, mêmes incidents.
3. **Ajouter** la durée hors plage, l'exposition (MKT) et une action conseillée par incident.
4. **Ajouter** une évaluation : délai et fausses alertes, en simulation et sur la vraie chambre, contre des méthodes de référence.
5. **Corriger** G1, S1, S2, S3, S4, S5 ; passer à TimescaleDB ; ne garder que Docker.
6. **Garder** le reste.

## Ce qui a été fait, et ce que ça donne

Refonte du 27 décembre. L'ancienne version est dans `Projet/archives/`.

| # | Avant | Après |
|---|---|---|
| G1 | 12 000 mesures jetées sur 12 000 | Message refusé, avec sa raison. Le reste continue, et le capteur est signalé muet en 5 min. |
| G2 | Porte 5 min : +9 à +24 °C | Physique ajustée sur 2 jours réels, vérifiée sur 2 autres : 0,75 °C et 4 points d'humidité d'erreur ([figure](calage_validation.png)). |
| G3 | Aucune mesure | 0,34 fausse alerte par chambre et par jour (2,41 pour l'ancienne règle), dégivrages compris. |
| G4 | 2 alertes au lieu de 794 après relecture | 27 incidents sur 27 et 10 990 minutes décidées sur 10 990, identiques. |
| G5 | Rien | Minutes hors plage, MKT sur 24 h, quarantaine au-delà de la tolérance, une consigne par chambre. |
| S1 | Fausse alerte de chambre | Sonde écartée et nommée en 14 min, aucune alerte de température. |
| S2 | Jamais signalé | 5 min. Vérifié aussi sur la vraie panne du capteur S04. |
| S3 | 5,5 s | 7 ms, pour les mêmes 90 jours. Stockage : 415 Mo, puis 68 Mo compressés. |
| S4 | Comptes seulement | Comptes, moyennes et incidents, recalculés sans Spark. |
| S5 | Seuil fixe de 1 °C | Chaque capteur est comparé à son propre décalage habituel. |

La chaîne entière (Kafka, Spark, base) a aussi traité les 617 613 mesures réelles : 56 incidents sur 56 identiques au calcul séparé.

### Erreurs trouvées en route

- Le modèle de porte, bon sur le réel, donnait 9 fausses alertes par jour en simulation. Mon bruit d'humidité simulé était trop lent, et
  le modèle appris à 6 °C n'a pas de sens dans un congélateur.
- Une panne de la chambre à vaccins est restée 2 h 40 sans alerte pendant un essai. La moyenne toutes chambres le cachait : les résultats sont
  maintenant donnés chambre par chambre.
- Ma première correction était parfaite en simulation et mauvaise sur le réel (6 fausses pannes au lieu de 3). La version gardée en donne 4.

### Ce qui reste faible

- Aucune vraie panne de froid ni aucun vrai congélateur dans les données : ces résultats-là viennent du simulateur seulement.
- Congélateur A : la panne n'est annoncée avant la limite que 13 fois sur 20, avec parfois 2 minutes de marge.
- Une panne de froid sur quatre (20 sur 80) est aussi annoncée, à un moment, comme une porte ouverte : sans froid, l'air devient humide
  aussi. C'est surtout vrai de la chambre à vaccins (12 sur 16).
- Les tolérances des aliments sont des hypothèses.

Le document `docs/chambres_froides.pdf` et la vidéo ont été refaits ensuite pour cette version. Les anciens sont gardés dans
`docs/ancienne_version_2026-12-23` et `../video/ancienne_version_2026-12-27`.
