# Sources automobiles et stratégie d'enrichissement

Le fichier `data/reference/source_catalog.csv` contient le catalogue exploitable dans le dashboard.

## Priorité 1 — Sources publiques françaises

- ADEME Car Labelling : caractéristiques techniques et environnementales des véhicules neufs.
- SDES : immatriculations, parc, motorisations, géographie et marché d'occasion.
- RappelConso : rappels de produits et véhicules.
- UTAC-OTC : statistiques de contrôle technique par famille.
- HistoVec : historique officiel à consulter par le propriétaire, non prévu pour une collecte massive.

## Priorité 2 — Sécurité et identification internationale

- Euro NCAP : notes et sous-scores de sécurité.
- EU Safety Gate : alertes européennes.
- NHTSA vPIC : décodage VIN et référentiel international, surtout utile pour le marché nord-américain.
- NHTSA Recalls : rappels américains.
- Wikidata : identifiants et relations marque/modèle, à utiliser avec validation.

## Priorité 3 — Fournisseurs professionnels

- JATO : spécifications, versions, équipements de série, options, packs, couleurs et prix.
- L'Argus API : qualification et cote automobile en France.
- Autovista/Eurotax : valorisation, décote, maintenance et réparation.
- AutoUncle : valorisation fondée sur des annonces actives.
- TecDoc : pièces, compatibilités et données après-vente.
- DataOne : spécifications/options, principalement États-Unis et Canada.

## Annonces de marché

- Connecteur live facultatif Piloterr/Leboncoin.
- Datasets historiques Kaggle et Zenodo pour apprentissage et tendances.
- Exports manuels autorisés déposés dans `data/inbox/`.

## Règle d'or

Pour connaître la valeur actuelle, donner plus de poids aux annonces live récentes. Les historiques servent surtout à la décote, au machine learning et à l'analyse des facteurs de prix.
