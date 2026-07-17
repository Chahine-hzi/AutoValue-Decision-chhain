from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

from .cleaning import normalize_brand, normalize_model_for_brand, normalize_spaces
from .config import (
    ADEME_REFERENCE_PATH,
    DB_PATH,
    RAPPELCONSO_EXPORT_URL,
    SOURCE_CATALOG_PATH,
)
from .database import get_connection, initialize_database
from .version_parser import enrich_versions_dataframe


def _numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(
        series.astype(str)
        .str.replace("\u202f", "", regex=False)
        .str.replace(" ", "", regex=False)
        .str.replace(",", ".", regex=False)
        .replace({"nan": np.nan, "": np.nan}),
        errors="coerce",
    )


def _pick(df: pd.DataFrame, *names: str) -> pd.Series:
    normalized = {
        re.sub(r"\W+", " ", str(column).replace("\ufeff", "")).strip().casefold(): column
        for column in df.columns
    }
    for name in names:
        key = re.sub(r"\W+", " ", name).strip().casefold()
        if key in normalized:
            return df[normalized[key]]
    return pd.Series([np.nan] * len(df), index=df.index)


def load_ademe_technical_reference(
    csv_path: Path = ADEME_REFERENCE_PATH,
    *,
    db_path: Path = DB_PATH,
) -> int:
    if not csv_path.exists():
        return 0

    initialize_database(db_path)
    frame = pd.read_csv(
        csv_path,
        sep=None,
        engine="python",
        dtype=str,
        encoding_errors="replace",
    )

    imported_at = datetime.now().isoformat(timespec="seconds")
    out = pd.DataFrame(
        {
            "source": "ADEME Car Labelling",
            "marque": _pick(frame, "Marque"),
            "libelle_modele": _pick(frame, "Libellé modèle", "Libelle modele"),
            "modele": _pick(frame, "Modèle", "Modele"),
            "groupe": _pick(frame, "Groupe"),
            "description_commerciale": _pick(frame, "Description Commerciale"),
            "energie": _pick(frame, "Energie", "Énergie"),
            "carrosserie": _pick(frame, "Carrosserie"),
            "cylindree_cm3": _numeric(_pick(frame, "Cylindrée", "Cylindree")),
            "gamme": _pick(frame, "Gamme"),
            "puissance_fiscale": _numeric(_pick(frame, "Puissance fiscale")),
            "puissance_kw": _numeric(_pick(frame, "Puissance maximale")),
            "puissance_electrique_kw": _numeric(
                _pick(frame, "Puissance nominale électrique")
            ),
            "poids_vide_kg": _numeric(_pick(frame, "Poids à vide")),
            "type_boite": _pick(frame, "Type de boite", "Type de boîte"),
            "nombre_rapports": _numeric(_pick(frame, "Nombre rapports")),
            "conso_mixte_min": _numeric(_pick(frame, "Conso vitesse mixte Min")),
            "conso_mixte_max": _numeric(_pick(frame, "Conso vitesse mixte Max")),
            "conso_electrique_min": _numeric(_pick(frame, "Conso elec Min")),
            "conso_electrique_max": _numeric(_pick(frame, "Conso elec Max")),
            "autonomie_electrique_min": _numeric(_pick(frame, "Autonomie elec Min")),
            "autonomie_electrique_max": _numeric(_pick(frame, "Autonomie elec Max")),
            "co2_mixte_min": _numeric(_pick(frame, "CO2 vitesse mixte Min")),
            "co2_mixte_max": _numeric(_pick(frame, "CO2 vitesse mixte Max")),
            "bonus_malus": _pick(frame, "Bonus-Malus"),
            "bareme_bonus_malus": _numeric(_pick(frame, "Barème Bonus-Malus")),
            "prix_neuf_eur": _numeric(_pick(frame, "Prix véhicule")),
            "imported_at": imported_at,
        }
    )

    out["marque"] = out["marque"].map(normalize_brand)
    for column in [
        "libelle_modele", "modele", "groupe", "description_commerciale",
        "energie", "carrosserie", "gamme", "type_boite", "bonus_malus",
    ]:
        out[column] = out[column].map(normalize_spaces)

    out = out[out["marque"].ne("")].reset_index(drop=True)

    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM vehicle_technical_reference")
        out.to_sql(
            "vehicle_technical_reference",
            conn,
            if_exists="append",
            index=False,
        )
        conn.commit()

    return len(out)


def load_source_catalog(
    csv_path: Path = SOURCE_CATALOG_PATH,
    *,
    db_path: Path = DB_PATH,
) -> int:
    if not csv_path.exists():
        return 0

    initialize_database(db_path)
    frame = pd.read_csv(csv_path).fillna("")

    expected = [
        "nom", "categorie", "organisme", "couverture", "champs_utiles",
        "acces", "cout", "licence_conditions", "url", "priorite",
        "integration_status", "notes",
    ]
    missing = [column for column in expected if column not in frame.columns]
    if missing:
        raise ValueError(
            "Colonnes manquantes dans source_catalog.csv : " + ", ".join(missing)
        )

    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM data_source_catalog")
        frame[expected].to_sql(
            "data_source_catalog",
            conn,
            if_exists="append",
            index=False,
        )
        conn.commit()

    return len(frame)


def rebuild_market_summary(*, db_path: Path = DB_PATH) -> int:
    initialize_database(db_path)
    with get_connection(db_path) as conn:
        frame = pd.read_sql_query(
            """
            SELECT
                source_type, data_kind, source, marque, modele, annee,
                COALESCE(carburant, '') AS carburant,
                COALESCE(NULLIF(boite_detail, ''), boite, '') AS boite,
                prix, kilometrage
            FROM fact_annonce
            """,
            conn,
        )

        conn.execute("DELETE FROM fact_market_summary")

        if frame.empty:
            conn.commit()
            return 0

        group_columns = [
            "source_type", "data_kind", "source", "marque", "modele",
            "annee", "carburant", "boite",
        ]
        summary = (
            frame.groupby(group_columns, dropna=False)
            .agg(
                annonces=("prix", "size"),
                prix_moyen=("prix", "mean"),
                prix_median=("prix", "median"),
                prix_p25=("prix", lambda values: values.quantile(0.25)),
                prix_p75=("prix", lambda values: values.quantile(0.75)),
                kilometrage_median=("kilometrage", "median"),
            )
            .reset_index()
        )

        summary.to_sql(
            "fact_market_summary",
            conn,
            if_exists="append",
            index=False,
        )
        conn.commit()

    return len(summary)


def normalize_existing_listings(
    *,
    db_path: Path = DB_PATH,
    chunk_size: int = 20_000,
) -> int:
    """Nettoie les marques historiques et parse les versions existantes."""

    initialize_database(db_path)
    updated = 0

    with get_connection(db_path) as conn:
        # Corrections de marques issues de colonnes séparées.
        brand_rules = [
            ("Alfa", "Alfa Romeo", "ROMEO "),
            ("Aston", "Aston Martin", "MARTIN "),
            ("Land", "Land Rover", "ROVER "),
            ("Lynk", "Lynk & Co", "& CO "),
            ("Rolls", "Rolls-Royce", "ROYCE "),
        ]
        for old_brand, new_brand, model_prefix in brand_rules:
            rows = conn.execute(
                "SELECT id_annonce, modele FROM fact_annonce WHERE marque = ?",
                (old_brand,),
            ).fetchall()
            for row in rows:
                model = str(row["modele"] or "")
                if model.upper().startswith(model_prefix):
                    model = model[len(model_prefix):].strip()
                conn.execute(
                    """
                    UPDATE fact_annonce
                    SET marque = ?, modele = ?
                    WHERE id_annonce = ?
                    """,
                    (new_brand, model, row["id_annonce"]),
                )
                updated += 1

        simple_brand_map = {
            "Ds": "DS Automobiles",
            "Mg": "MG",
            "Gmc": "GMC",
            "Man": "MAN",
            "Mclaren": "McLaren",
            "Mercedes-Amg": "Mercedes-AMG",
            "Ssangyong": "SsangYong",
        }
        for old, new in simple_brand_map.items():
            cursor = conn.execute(
                "UPDATE fact_annonce SET marque = ? WHERE marque = ?",
                (new, old),
            )
            updated += max(cursor.rowcount, 0)

        conn.commit()

        last_id = 0
        while True:
            chunk = pd.read_sql_query(
                """
                SELECT
                    id_annonce, motorisation, puissance_ch, boite
                FROM fact_annonce
                WHERE id_annonce > ?
                ORDER BY id_annonce
                LIMIT ?
                """,
                conn,
                params=(last_id, chunk_size),
            )
            if chunk.empty:
                break

            parsed = enrich_versions_dataframe(chunk)
            updates = [
                (
                    row["version_brute"],
                    row["motorisation_normalisee"],
                    row["finition_normalisee"],
                    row["boite_detail"],
                    float(row["parsing_confidence"]),
                    int(row["id_annonce"]),
                )
                for _, row in parsed.iterrows()
            ]
            conn.executemany(
                """
                UPDATE fact_annonce
                SET version_brute = ?,
                    motorisation_normalisee = ?,
                    finition_normalisee = ?,
                    boite_detail = ?,
                    parsing_confidence = ?
                WHERE id_annonce = ?
                """,
                updates,
            )
            conn.commit()
            updated += len(updates)
            last_id = int(chunk["id_annonce"].max())

    return updated


def rebuild_dimensions(*, db_path: Path = DB_PATH) -> dict[str, int]:
    """Reconstruit les dimensions à partir des annonces nettoyées."""

    initialize_database(db_path)
    with get_connection(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        for table in [
            "dim_version", "dim_motorisation", "dim_generation",
            "dim_modele", "dim_marque",
        ]:
            conn.execute(f"DELETE FROM {table}")

        brands = pd.read_sql_query(
            "SELECT DISTINCT marque FROM fact_annonce ORDER BY marque",
            conn,
        )
        brands.to_sql("dim_marque", conn, if_exists="append", index=False)

        brand_ids = pd.read_sql_query(
            "SELECT id_marque, nom_marque FROM dim_marque",
            conn,
        )
        brand_map = dict(zip(brand_ids["nom_marque"], brand_ids["id_marque"]))

        models = pd.read_sql_query(
            "SELECT DISTINCT marque, modele FROM fact_annonce",
            conn,
        )
        model_rows = pd.DataFrame(
            {
                "id_marque": models["marque"].map(brand_map),
                "nom_modele": models["modele"],
            }
        ).dropna()
        model_rows.to_sql("dim_modele", conn, if_exists="append", index=False)

        model_ids = pd.read_sql_query(
            """
            SELECT dm.id_modele, dm.nom_modele, dmar.nom_marque
            FROM dim_modele dm
            JOIN dim_marque dmar ON dmar.id_marque = dm.id_marque
            """,
            conn,
        )
        model_map = {
            (row.nom_marque, row.nom_modele): row.id_modele
            for row in model_ids.itertuples()
        }

        generations = pd.read_sql_query(
            """
            SELECT DISTINCT marque, modele,
                   COALESCE(NULLIF(generation, ''), 'Non précisée') AS generation
            FROM fact_annonce
            """,
            conn,
        )
        generation_rows = pd.DataFrame(
            {
                "id_modele": [
                    model_map.get((brand, model))
                    for brand, model in zip(
                        generations["marque"], generations["modele"]
                    )
                ],
                "nom_generation": generations["generation"],
            }
        ).dropna()
        generation_rows.to_sql(
            "dim_generation", conn, if_exists="append", index=False
        )

        # Les dimensions moteur/version sont recréées lors des prochains imports.
        conn.execute("UPDATE fact_annonce SET id_version = NULL")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.commit()

        return {
            "marques": len(brands),
            "modeles": len(model_rows),
            "generations": len(generation_rows),
        }


def download_rappelconso_automotive(
    *,
    db_path: Path = DB_PATH,
    timeout: int = 120,
) -> int:
    """Télécharge les rappels publics et conserve les lignes automobiles."""

    initialize_database(db_path)
    response = requests.get(
        RAPPELCONSO_EXPORT_URL,
        params={
            "lang": "fr",
            "timezone": "Europe/Paris",
            "use_labels": "true",
            "delimiter": ";",
        },
        timeout=timeout,
    )
    response.raise_for_status()

    from io import BytesIO

    frame = pd.read_csv(
        BytesIO(response.content),
        sep=";",
        dtype=str,
        encoding_errors="replace",
    )

    category = _pick(
        frame,
        "Catégorie de produit",
        "Categorie de produit",
        "Sous-catégorie de produit",
        "Sous categorie de produit",
    ).fillna("")
    mask = category.str.contains(
        "Automobile|moto|scooter|véhicule|vehicule",
        case=False,
        regex=True,
    )
    automotive = frame[mask].copy()

    if automotive.empty:
        return 0

    def field(*names: str) -> pd.Series:
        return _pick(automotive, *names).fillna("")

    out = pd.DataFrame(
        {
            "source": "RappelConso",
            "recall_id": field(
                "Identifiant de la fiche",
                "Identifiant unique",
                "Référence fiche",
            ),
            "date_publication": field("Date de publication"),
            "marque": field("Marque de produit", "Marque"),
            "modele": field(
                "Noms des modèles ou références",
                "Noms des modèles",
                "Modèles",
            ),
            "produit": field("Nom de la fiche", "Produit"),
            "motif": field("Motif du rappel"),
            "risques": field("Risques encourus"),
            "description": field(
                "Description complémentaire du risque",
                "Description",
            ),
            "url": field(
                "Liens vers la fiche rappelconso",
                "Lien vers la fiche de rappelconso",
            ),
        }
    )
    out["raw_json"] = [
        json.dumps(row, ensure_ascii=False, default=str)
        for row in automotive.to_dict(orient="records")
    ]
    out["marque"] = out["marque"].map(normalize_brand)

    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM fact_recall WHERE source = 'RappelConso'")
        out.to_sql("fact_recall", conn, if_exists="append", index=False)
        conn.commit()

    return len(out)


def run_enrichment(*, db_path: Path = DB_PATH, download_recalls: bool = False) -> dict[str, int]:
    initialize_database(db_path)
    result = {
        "source_catalog": load_source_catalog(db_path=db_path),
        "technical_specs": load_ademe_technical_reference(db_path=db_path),
        "normalized_listings": normalize_existing_listings(db_path=db_path),
        "market_summary": rebuild_market_summary(db_path=db_path),
    }

    if download_recalls:
        try:
            result["recalls"] = download_rappelconso_automotive(db_path=db_path)
        except Exception:
            result["recalls"] = 0

    return result
