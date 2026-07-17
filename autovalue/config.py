from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
REFERENCE_DIR = DATA_DIR / "reference"
EXPORT_DIR = DATA_DIR / "exports"
EXTERNAL_DIR = DATA_DIR / "external"
NORMALIZED_DIR = DATA_DIR / "normalized"
INBOX_DIR = DATA_DIR / "inbox"
CLOUD_DIR = DATA_DIR / "cloud"

FULL_DB_PATH = DATA_DIR / "autovalue.db"
CLOUD_DB_PATH = CLOUD_DIR / "autovalue_cloud.db"

_env_db = os.getenv("AUTOVALUE_DB_PATH", "").strip()
if _env_db:
    DB_PATH = Path(_env_db).expanduser().resolve()
elif FULL_DB_PATH.exists():
    DB_PATH = FULL_DB_PATH
else:
    DB_PATH = CLOUD_DB_PATH

SCHEMA_PATH = PROJECT_ROOT / "sql" / "schema.sql"
SOURCE_CATALOG_PATH = REFERENCE_DIR / "source_catalog.csv"
ADEME_REFERENCE_PATH = REFERENCE_DIR / "ademe_car_labelling.csv"

REAL_LISTINGS_PATH = RAW_DIR / "annonces_reelles.csv"
REAL_TEMPLATE_PATH = RAW_DIR / "annonces_reelles_template.csv"

DATA_GOUV_ADEME_API = "https://www.data.gouv.fr/api/1/datasets/ademe-car-labelling/"
DATA_GOUV_SDES_API = "https://www.data.gouv.fr/api/1/datasets/immatriculations-de-vehicules-routiers/"
DATA_GOUV_LEBONCOIN_HISTORICAL_API = (
    "https://www.data.gouv.fr/api/1/datasets/"
    "analysis-of-used-car-listings-posted-to-leboncoin-com/"
)
RAPPELCONSO_EXPORT_URL = (
    "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/"
    "rappelconso-v2-gtin-espaces/exports/csv"
)

KAGGLE_DATASETS = {
    "kaggle_french_second_hand": "spicemix/french-second-hand-car",
    "kaggle_lacentrale_historical": "bozzabb/data-of-second-hand-vehicles",
}

ZENODO_AUTOSCOUT24_RECORD_API = "https://zenodo.org/api/records/17643343"

PILOTERR_BASE_URL = "https://api.piloterr.com"
PILOTERR_LEBONCOIN_SEARCH_ENDPOINT = "/v2/leboncoin/search"

REQUIRED_LISTING_COLUMNS = [
    "source", "id_annonce", "marque", "modele", "generation", "annee",
    "motorisation", "carburant", "puissance_ch", "boite", "finition",
    "kilometrage", "prix", "ville", "departement", "type_vendeur", "url",
]

OPTIONAL_LISTING_COLUMNS = [
    "date_collecte", "date_publication", "garantie_mois",
    "nombre_proprietaires", "historique_entretien", "controle_technique",
    "data_kind", "source_dataset", "source_date", "raw_json",
]


def ensure_directories() -> None:
    for directory in [
        DATA_DIR, RAW_DIR, REFERENCE_DIR, EXPORT_DIR, EXTERNAL_DIR,
        NORMALIZED_DIR, INBOX_DIR, CLOUD_DIR,
    ]:
        directory.mkdir(parents=True, exist_ok=True)
