# Notes de recherche

Recherche faite le 27 décembre 2026. But : trouver ce qui peut rendre le projet meilleur (mesures réelles, normes,
méthodes de détection, dépôts comparables), puis s'en servir pour juger ce qui existe (voir [AUDIT.md](AUDIT.md)).

Niveau de lecture, indiqué pour chaque source : **[lu]** texte ou données ouverts et lus, **[résumé]** seul le résumé
ou la page de présentation a été lu, **[secondaire]** information rapportée par un tiers, à vérifier avant de la citer.

## 1. Ce que la recherche change pour nous, en bref

| Constat | Source | Conséquence pour le projet |
|---|---|---|
| Des mesures réelles de chambre froide existent, avec le journal des ouvertures de porte | Henrichs et al. (A1) | calibrer le simulateur et tester le détecteur sur autre chose que nos propres données |
| Porte ouverte : l'humidité grimpe vers 100 % en quelques minutes, la température ne prend que 4 °C en 30 min | mesuré sur A1 | notre simulateur est faux : bien trop rapide, et l'humidité y va dans le mauvais sens |
| Un dégivrage toutes les 6 h fait monter la température d'environ 1 °C | mesuré sur A1 | l'événement normal qui crée des fausses alertes ; il manque dans le simulateur |
| Une alarme porte sur une durée : plus de 8 °C pendant 10 h, moins de -0,5 °C pendant 1 h | OMS (B1, B2) | il manque la durée de sortie de plage, qui décide du sort des produits |
| Une chambre à vaccins doit rester sous 10 °C pendant 8 h après une coupure | OMS (B3) | une panne de froid est lente : la voir tôt a une vraie valeur, mais pas en 3 minutes |
| On juge un détecteur par incident : délai **et** fausses alertes par jour | C1, C2, D1 | nous ne mesurions que le délai |
| Les méthodes simples tiennent tête aux réseaux de neurones sur les séries temporelles | TSB-AD (C2) | comparer avant de choisir ; pas de réseau de neurones pour faire joli |

## 2. Données réelles

**A1. Temperature and Humidity Time Series of Cold Storage Room Monitoring** [lu, données analysées].
Henrichs, Stoll, Krupitzer (Université de Hohenheim), Zenodo, 2025, licence CC BY 4.0.
<https://zenodo.org/records/15130001>. 9 capteurs DHT22, une mesure toutes les 5 s du 2 au 11 septembre 2024, et un
journal de 56 ouvertures de porte (1 à 30 min). C'est la trouvaille la plus utile. Ce que j'y ai mesuré :

- **Porte** : partant d'une chambre à 6 °C, une ouverture de 30 min donne +0,4 à +1,6 °C après 5 min et +2,5 à +4,2 °C
  à la fin. L'humidité passe de 75-87 % à 93-96 % en 3 min, puis plafonne à 98-100 %.
- **Dégivrage** : pendant le week-end fermé, dix pics espacés de 6,0 h ; +0,5 à +0,8 °C sur la médiane de la chambre,
  +1,4 à +1,8 °C sur le capteur le plus exposé, +6 à +14 points d'humidité.
- **Compresseur** : l'humidité oscille d'environ 10 points toutes les 8 à 10 min, la température de 0,3 °C.
- **Capteurs** : écarts permanents à la médiane de -0,7 à +3,5 °C selon l'emplacement. Un capteur est mort en pleine
  nuit (S04, 11 septembre à 3 h 32), deux autres ont de longs trous : le **silence** est la panne la plus fréquente ici.
- Limites : une seule chambre, capteurs bas de gamme, expérience de 9 jours, pas de panne de froid.

**A2. Labelled dataset for Ultra-Low Temperature Freezer** [résumé]. Scientific Data, 2023.
<https://doi.org/10.1038/s41597-023-02808-6>. 53 congélateurs, jusqu'à 10 ans, 46 rapports de réparation. Vraies pannes, mais
appareils à -80 °C : physique trop différente des nôtres pour s'en servir directement.

**A3. Dataset of low-GWP refrigerant refrigeration system for fault detection** [lu en partie]. ORNL, Scientific Data, 2021.
<https://www.nature.com/articles/s41597-021-00927-6>. Vitrines de supermarché, six pannes provoquées (porte, givre,
ventilateur, vanne...). Demande les pressions du circuit frigorifique, que nous n'avons pas.

**A4. Vaccins, 500 réfrigérateurs dans 32 pays** [lu]. Bonkoungou et al., preprint 2026.
<https://doi.org/10.21203/rs.3.rs-9341655/v1>. Données et code non publics. À retenir : ouverture médiane 0,2 min, 95e centile
3,3 min ; au-delà de 10 min, le retour à la normale devient long. Une porte ouverte plus de 5 min est donc anormale.

## 3. Normes et règles du métier

**B1. OMS, PQS E006/TR06.4** (enregistreur 30 jours) [lu].
<https://extranet.who.int/prequal/sites/default/files/document_files/PQS_E006_TR06.4.pdf>.
Alarmes : réfrigérateur, 8 °C ou plus pendant 10 h, -0,5 °C ou moins pendant 60 min ; congélateur, -15 °C ou plus pendant 60 min.

**B2. OMS, PQS E006/TR03.2** (télésurveillance programmable) [lu].
<https://extranet.who.int/prequal/sites/default/files/document_files/WHO_PQS_E006_TR03%202_20160209.pdf>.
Presque le cahier des charges de notre sujet : durée tolérée par type d'écart, capteurs regroupés par équipement pour ne pas
multiplier les alarmes, alarme qui dit quoi faire (« écart depuis 5 h »), rattrapage des données après une coupure, calcul
de la température cinétique moyenne (MKT), rapport des durées d'écart par équipement.

**B3. OMS, PQS E01/CR-FR01.1** (chambres froides) [lu] : 8 h sans courant, chambre vide, entre +2 et +10 °C.
<https://extranet.who.int/prequal/sites/default/files/document_files/WHO_PQS_E01_CR-FR01.1.pdf>.
Chambre vide, à la température extérieure maximale : rester entre +2 et +10 °C au moins 8 h après une panne de courant.

**B4. USP <1079.2>, MKT** [secondaire, via <https://eupry.com/regulations-temperature-compliance/usp1079.2/>].
Produits à 2-8 °C : jamais plus de 15 °C, écart de 24 h au plus, MKT sur 24 h au plus 8 °C. La MKT ne sert pas à effacer
un écart en refroidissant ensuite. Énergie d'activation usuelle : 83,144 kJ/mol.

**B5. Gestion d'alarmes, ISA-18.2 et EEMUA 191** [secondaire]. Une alarme par 10 min et par opérateur est acceptable, deux est
le maximum. Contre les alarmes qui clignotent : délai avant l'alarme, délai avant le retour, bande morte.

**B6. Règlement (CE) 37/2005** [secondaire], <https://eur-lex.europa.eu/eli/reg/2005/37/oj/eng>. Surgelés : températures
enregistrées, relevés datés et gardés au moins un an.

## 4. Détection : ce que disent les articles

**C1. Wu et Keogh, « Current Time Series Anomaly Detection Benchmarks are Flawed »** [résumé]. <https://arxiv.org/abs/2009.13807>.
Jeux de test trop faciles, étiquettes fausses : une partie des progrès annoncés est une illusion. Notre risque est pire :
écrire à la fois le simulateur et le détecteur.

**C2. Liu et Paparrizos, « The Elephant in the Room » (TSB-AD), NeurIPS 2024** [lu, résultats et discussion].
<https://proceedings.neurips.cc/paper_files/paper/2024/file/c3f3c690b7a99fba16d0efd35cb83b2c-Paper-Datasets_and_Benchmarks_Track.pdf>.
40 méthodes, 1 070 séries : les méthodes statistiques sont solides, les réseaux de neurones n'ont pas la supériorité qu'on leur prête.

**C3. Xie et al., « Sequential (Quickest) Change Detection »** [résumé]. <https://arxiv.org/abs/2104.04186>. La théorie exacte de notre
problème : détecter au plus vite à taux de fausses alertes fixé. CUSUM est optimal au sens de Lorden. Un seuil plus haut
réduit les fausses alertes et allonge le délai : on doit donc toujours donner les deux.

**C4. Alghamdi et al., Sustainability 18(23), 2026** [lu]. <https://www.mdpi.com/2071-1050/18/23/12001>. Très proche de nous (simulation,
porte et panne). Isolation Forest : tous les incidents vus, mais 7 % de minutes en fausse alerte, soit environ 100 min par jour.
Prévision Prophet : 49 min d'avance, sur un seul incident. À retenir : annoncer l'avance obtenue, pas l'erreur de prévision.

**C5. Taguta et al., LSTM-GRU en chambre froide réelle** [lu en partie]. <https://arxiv.org/abs/2609.14036>. Erreur 0,2 °C à 5 min.
L'article signale lui-même un point faible unique : quand le capteur se tait, le système ne voit plus rien.

**C6. Ni et al., « Sensor Network Data Fault Types », 2009** [résumé]. <https://escholarship.org/uc/item/1rb4285n>. Pannes de capteurs :
valeur aberrante, figée, décalée, dérivante, bruitée, absente. Nous n'en traitions que deux (dérive, valeur figée).

## 5. Traitement de flux

**E1. Vogel et al., reprise après panne** (Flink, Kafka Streams, Spark) [lu en partie]. <https://arxiv.org/abs/2404.06203>. Spark
Structured Streaming reprend vite et de façon stable quand une faible latence n'est pas exigée ; Flink est meilleur en
« exactement une fois ». Notre choix de Spark reste bon : la chambre évolue en minutes, pas en millisecondes.

**E2. Watermark et rattrapage** [lu]. <https://github.com/HuLaxx/Sentinance/pull/45>. Avec `maxOffsetsPerTrigger`, le watermark peut
dépasser les partitions en retard et faire jeter leurs lignes. À tester chez nous.

**E3. `transformWithState`, Spark 4** [lu en partie]. <https://spark.apache.org/docs/4.2.0/streaming/structured-streaming-transform-with-state.html>.
Un état et des minuteries par clé : ce qu'il faut pour repérer une **absence** de messages, ce qu'une fenêtre ne sait pas faire.
Essayé ici avec Spark 4.3 en Python : fonctionne à la suite d'une fenêtre ; demande pandas, pyarrow et protobuf.

**E4. Kafka KIP-32 et KIP-937** [résumé]. `LogAppendTime` fait dater le message par le broker : une heure d'arrivée que le capteur
ne peut pas fausser, donc une référence pour refuser une mesure datée du futur.

## 6. Dépôts

| Dépôt | Utile pour | Verdict |
|---|---|---|
| **D1** [Praruj/refrigeration-fdd](https://github.com/Praruj/refrigeration-fdd) (MIT) [README lu] | évaluation par incident, délai, fausses alertes par jour normal, masque de dégivrage, contrôle des capteurs avant l'alarme | **la meilleure référence** : on reprend la méthode, pas le code |
| [vishnubabu-dev/coldchain-sentinel](https://github.com/vishnubabu-dev/coldchain-sentinel) (MIT) [README lu] | EWMA, cycle de vie d'une alerte (ouverte, prise en charge, close) | bonne idée du cycle de vie ; évalué sur ses propres données seulement |
| [Vais2006/real-time-cold-chain-medicine-monitoring](https://github.com/Vais2006/real-time-cold-chain-medicine-monitoring) [README lu] | même pile que nous | seuils simples, rien à reprendre |
| [ajabreuqadev/ColdChain-PoC](https://github.com/ajabreuqadev/ColdChain-PoC) [README lu] | même pile, avec Airflow | encore à l'état d'infrastructure |
| [online-ml/river](https://github.com/online-ml/river) (BSD-3) | apprentissage en ligne, CUSUM, ADWIN | bonne bibliothèque, mais notre logique tient en quelques lignes : pas de dépendance de plus |
| [TheDatumOrg/TSB-AD](https://github.com/TheDatumOrg/TSB-AD) (Apache-2.0), [numenta/NAB](https://github.com/numenta/NAB) (MIT) | bancs d'essai | trop généraux ; on garde le principe |
| [timescale/timescaledb](https://github.com/timescale/timescaledb) | séries temporelles dans PostgreSQL : découpage par jour, compression, rétention | à prendre : la consigne demande une base NoSQL ou **analytique**, et nos tables grossissent sans fin |

## 7. Cherché et écarté

- **LSTM, Prophet, modèles de fondation** : pas assez de pannes réelles pour les entraîner honnêtement, gain non démontré (C2).
- **Flink** : meilleur en latence, sans intérêt pour des phénomènes de plusieurs minutes.
- **MQTT, Iceberg, Airflow, Kubernetes** : vus dans des dépôts voisins ; ajoutent des pièces sans répondre à une question du sujet.
- **Capteur de porte** : le plus simple dans la réalité, mais absent de notre message ; l'humidité donne déjà l'information.

## 8. Essai du 28 décembre sur un vrai congélateur, non gardé

La partie A3 écartait à tort le jeu de l'ORNL : la température de l'air y est. Nous avons donc essayé les règles sur ce congélateur de
supermarché (<https://doi.org/10.6084/m9.figshare.13232627>, CC BY 4.0).

- **Limite connue des règles du projet** : elles y donnent environ 103 fausses portes et une fausse panne par jour. L'air y oscille de 3 à 4 °C, et le
  dégivrage vient une fois par jour, pas toutes les six heures.
- Des règles modifiées descendent à 0,1 par jour. Elles ne sont pas gardées : plus complexes, sans gain sur nos cinq chambres, et avec de fausses
  portes au démarrage des congélateurs (61 sur 80 essais de 30 h, contre 0).
- Tout est conservé dans `Projet/archives/version_congelateur_2026-12-28/`.
