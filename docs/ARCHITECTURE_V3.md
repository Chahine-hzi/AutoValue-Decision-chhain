# Architecture V3

```text
Sources historiques / live / manuelles / références
                    ↓
Adaptateurs spécifiques + adaptateur générique
                    ↓
Nettoyage et normalisation
                    ↓
SQLite local complet
        ├── référentiel technique
        ├── annonces et historique de prix
        ├── catalogue de sources
        ├── rappels et sécurité
        └── agrégats de marché
                    ↓
Moteur de comparables robuste
                    ↓
Streamlit / Power BI / snapshot cloud
```

## Principes

1. Ne jamais mélanger silencieusement données actuelles et historiques.
2. Conserver la provenance de chaque ligne.
3. Séparer la chaîne brute de la version normalisée.
4. Afficher le volume de comparables et la confiance.
5. Préférer les quartiles et la médiane aux seules moyennes.
6. Traiter les valeurs aberrantes avant l'estimation.
