# Package Power BI

1. Exécuter `python export_powerbi_v3.py`.
2. Dans Power BI Desktop, choisir **Obtenir les données > Texte/CSV**.
3. Importer les fichiers de `powerbi/data/`.
4. Charger `theme_autovalue.json` via **Affichage > Thèmes > Parcourir les thèmes**.
5. Créer les relations décrites dans `MODELE_DONNEES.md`.
6. Ajouter les mesures de `MESURES_DAX.md`.

Un fichier `.pbix` n'est pas généré automatiquement : il dépend de Power BI Desktop, qui n'est pas disponible dans l'environnement de construction. Tous les éléments nécessaires à sa création sont fournis.
