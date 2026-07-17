from __future__ import annotations

import re
import unicodedata
from datetime import date

import numpy as np
import pandas as pd

from .config import OPTIONAL_LISTING_COLUMNS, REQUIRED_LISTING_COLUMNS


BRAND_ALIASES = {
    "vw": "Volkswagen",
    "volkswagen": "Volkswagen",
    "peugeot": "Peugeot",
    "renault": "Renault",
    "citroen": "Citroën",
    "citroën": "Citroën",
    "bmw": "BMW",
    "mercedes": "Mercedes-Benz",
    "mercedes benz": "Mercedes-Benz",
    "mercedes-benz": "Mercedes-Benz",
    "mercedes amg": "Mercedes-AMG",
    "mercedes-amg": "Mercedes-AMG",
    "audi": "Audi",
    "dacia": "Dacia",
    "toyota": "Toyota",
    "ford": "Ford",
    "ds": "DS Automobiles",
    "ds automobiles": "DS Automobiles",
    "mg": "MG",
    "gmc": "GMC",
    "man": "MAN",
    "mclaren": "McLaren",
    "ssangyong": "SsangYong",
    "lynk & co": "Lynk & Co",
    "rolls-royce": "Rolls-Royce",
    "alfa romeo": "Alfa Romeo",
    "aston martin": "Aston Martin",
    "land rover": "Land Rover",
}


def normalize_spaces(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def normalize_key(value: object) -> str:
    text = normalize_spaces(value).lower()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", text).strip()


def normalize_brand(value: object) -> str:
    brand = normalize_spaces(value)
    key = normalize_key(brand)
    return BRAND_ALIASES.get(key, brand.title())


def normalize_model_for_brand(brand: str, model: object) -> str:
    value = normalize_spaces(model)
    upper = value.upper()

    prefixes = {
        "Alfa Romeo": "ROMEO ",
        "Aston Martin": "MARTIN ",
        "Land Rover": "ROVER ",
        "Lynk & Co": "& CO ",
        "Rolls-Royce": "ROYCE ",
    }

    prefix = prefixes.get(brand)
    if prefix and upper.startswith(prefix):
        value = value[len(prefix):].strip()

    return value


def clean_listings(df: pd.DataFrame) -> pd.DataFrame:
    missing = [column for column in REQUIRED_LISTING_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(
            "Colonnes obligatoires manquantes : " + ", ".join(missing)
        )

    cleaned = df.copy()

    for column in OPTIONAL_LISTING_COLUMNS:
        if column not in cleaned.columns:
            cleaned[column] = np.nan

    text_columns = [
        "source", "id_annonce", "marque", "modele", "generation",
        "motorisation", "carburant", "boite", "finition", "ville",
        "departement", "type_vendeur", "url", "data_kind",
        "source_dataset", "source_date",
    ]
    for column in text_columns:
        cleaned[column] = cleaned[column].map(normalize_spaces)

    # Fusion des marques parfois séparées en deux mots dans des sources historiques.
    combined_brand_rules = {
        "Alfa": "Alfa Romeo",
        "Aston": "Aston Martin",
        "Land": "Land Rover",
        "Lynk": "Lynk & Co",
        "Rolls": "Rolls-Royce",
    }
    cleaned["marque"] = cleaned["marque"].replace(combined_brand_rules)
    cleaned["marque"] = cleaned["marque"].map(normalize_brand)
    cleaned["modele"] = [
        normalize_model_for_brand(brand, model)
        for brand, model in zip(cleaned["marque"], cleaned["modele"])
    ]

    cleaned["carburant"] = cleaned["carburant"].str.title()
    cleaned["type_vendeur"] = cleaned["type_vendeur"].str.title()

    numeric_columns = [
        "annee", "puissance_ch", "kilometrage", "prix", "garantie_mois",
        "nombre_proprietaires", "historique_entretien", "controle_technique",
    ]
    for column in numeric_columns:
        cleaned[column] = pd.to_numeric(cleaned[column], errors="coerce")

    current_year = date.today().year
    cleaned = cleaned.dropna(
        subset=["marque", "modele", "annee", "kilometrage", "prix"]
    )

    cleaned = cleaned[
        cleaned["marque"].ne("")
        & cleaned["modele"].ne("")
        & cleaned["annee"].between(1950, current_year + 1)
        & cleaned["kilometrage"].between(0, 1_500_000)
        & cleaned["prix"].between(300, 1_500_000)
    ]

    cleaned = cleaned.drop_duplicates(
        subset=["source", "id_annonce"],
        keep="last",
    )

    now = pd.Timestamp.now().isoformat(timespec="seconds")
    if "date_collecte" not in cleaned or cleaned["date_collecte"].isna().all():
        cleaned["date_collecte"] = now
    else:
        cleaned["date_collecte"] = cleaned["date_collecte"].fillna(now)

    cleaned["date_publication"] = cleaned["date_publication"].where(
        cleaned["date_publication"].astype(str).str.strip().ne(""),
        np.nan,
    )
    cleaned["data_kind"] = (
        cleaned["data_kind"].replace("", np.nan).fillna("manual")
    )
    cleaned["source_dataset"] = cleaned["source_dataset"].fillna("")
    cleaned["source_date"] = cleaned["source_date"].fillna("")
    cleaned["raw_json"] = cleaned["raw_json"].fillna("")

    return cleaned.reset_index(drop=True)
