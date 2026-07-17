# Modèle Power BI recommandé

## Tables principales

- `fact_annonce.csv` : grain = une annonce.
- `fact_market_summary.csv` : grain = source, modèle, année, carburant et boîte.
- `fact_analyse_achat.csv` : historique des simulations.
- `vehicle_technical_reference.csv` : caractéristiques ADEME.
- `fact_recall.csv` : rappels.
- `data_source_catalog.csv` : catalogue des sources.
- `dim_annee.csv` : dimension temporelle simple.
- `data_quality_summary.csv` : complétude par source.

## Relations conseillées

Créer dans Power Query une clé :

```text
VehicleKey = UPPER(TRIM([marque])) & "|" & UPPER(TRIM([modele]))
```

Puis relier les tables de référence à une dimension véhicule dédiée. Éviter les relations plusieurs-à-plusieurs directes entre les faits.

## Pages du rapport

1. **Executive overview** : volume, marques, modèles, médiane, live/historique.
2. **Estimation** : paramètres, fourchette P25-P75, score et confiance.
3. **Marché** : prix/kilométrage, tendances, carte et distributions.
4. **Fiche modèle** : année, énergie, technique, rappels et décote.
5. **Qualité** : valeurs manquantes, fraîcheur, sources et rejets.
6. **Rentabilité** : prix d'achat, frais, travaux, prix de revente, ROI.
