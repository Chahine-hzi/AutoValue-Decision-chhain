# AutoValue Decision V3

AutoValue Decision est un outil décisionnel automobile qui estime la valeur d'un véhicule d'occasion à partir d'annonces comparables, documente la qualité de l'estimation et centralise des sources techniques, réglementaires et commerciales.

## Nouveautés V3

- dashboard Streamlit entièrement repensé ;
- pages Vue d'ensemble, Estimation, Exploration, Fiche modèle, Qualité et Power BI ;
- correction et normalisation du dataset La Centrale ;
- parsing des versions, motorisations, finitions et boîtes ;
- filtres `live`, `historical`, `manual` et par source ;
- estimation robuste avec suppression des valeurs aberrantes et pondération par similarité ;
- référentiel technique ADEME ;
- catalogue de 25 sources automobiles ;
- préparation RappelConso ;
- exports Power BI documentés ;
- base cloud compacte et scripts de partage réseau/public ;
- protection facultative par mot de passe.

## Démarrage local

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python migrate_v3.py
streamlit run app.py
```

Ou utiliser `init_project.bat`, puis `start_dashboard.bat`.

## Partager avec un autre ordinateur

- même réseau : `start_dashboard_network.bat` ;
- lien public temporaire : `start_dashboard_public.bat` ;
- lien permanent : package cloud + Streamlit Community Cloud.

Consulter `deploy/PARTAGE_LIEN.md`.

## Données et limites

Les prix historiques sont des prix affichés, pas nécessairement les prix finaux de transaction. Une estimation utilisant uniquement des données historiques est explicitement présentée comme telle et sa confiance est plafonnée. Pour une valeur actuelle précise, importer régulièrement des annonces `live`.

## Power BI

Lancer :

```powershell
python export_powerbi_v3.py
```

Puis importer les CSV du dossier `powerbi/data/`. Le thème, le modèle de données et les mesures DAX sont fournis dans `powerbi/`.
