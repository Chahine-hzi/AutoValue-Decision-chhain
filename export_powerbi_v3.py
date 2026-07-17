from __future__ import annotations

from pathlib import Path

import pandas as pd

from autovalue.config import DB_PATH, PROJECT_ROOT
from autovalue.database import get_connection, initialize_database


OUTPUT_DIR = PROJECT_ROOT / "powerbi" / "data"


def export_powerbi_v3() -> list[Path]:
    initialize_database(DB_PATH)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    exported: list[Path] = []

    with get_connection(DB_PATH) as conn:
        queries = {
            "fact_annonce.csv": """
                SELECT
                    id_annonce, source, source_type, data_kind,
                    source_dataset, source_date, date_collecte,
                    date_publication, marque, modele, generation, annee,
                    COALESCE(NULLIF(motorisation_normalisee, ''), motorisation, '') AS motorisation,
                    carburant, puissance_ch,
                    COALESCE(NULLIF(boite_detail, ''), boite, '') AS boite,
                    COALESCE(NULLIF(finition_normalisee, ''), finition, '') AS finition,
                    kilometrage, prix, ville, departement, type_vendeur,
                    garantie_mois, nombre_proprietaires,
                    historique_entretien, controle_technique,
                    parsing_confidence
                FROM fact_annonce
            """,
            "fact_analyse_achat.csv": "SELECT * FROM fact_analyse_achat",
            "fact_market_summary.csv": "SELECT * FROM fact_market_summary",
            "vehicle_technical_reference.csv": "SELECT * FROM vehicle_technical_reference",
            "fact_recall.csv": "SELECT * FROM fact_recall",
            "source_registry.csv": "SELECT * FROM source_registry",
            "data_source_catalog.csv": "SELECT * FROM data_source_catalog",
            "import_log.csv": "SELECT * FROM import_log",
        }

        for filename, query in queries.items():
            frame = pd.read_sql_query(query, conn)
            path = OUTPUT_DIR / filename
            frame.to_csv(path, index=False, encoding="utf-8-sig")
            exported.append(path)

        years = pd.read_sql_query(
            "SELECT MIN(annee) AS min_year, MAX(annee) AS max_year FROM fact_annonce",
            conn,
        ).iloc[0]
        min_year = int(years["min_year"] or 1950)
        max_year = int(years["max_year"] or pd.Timestamp.now().year)
        dim_year = pd.DataFrame({"annee": list(range(min_year, max_year + 1))})
        dim_year["decennie"] = (dim_year["annee"] // 10) * 10
        dim_year["age_reference_2026"] = 2026 - dim_year["annee"]
        path = OUTPUT_DIR / "dim_annee.csv"
        dim_year.to_csv(path, index=False, encoding="utf-8-sig")
        exported.append(path)

        quality = pd.read_sql_query(
            """
            SELECT
                source_type, data_kind, source,
                COUNT(*) AS annonces,
                COUNT(DISTINCT marque) AS marques,
                COUNT(DISTINCT marque || '|' || modele) AS modeles,
                SUM(CASE WHEN generation IS NOT NULL AND TRIM(generation) <> '' THEN 1 ELSE 0 END) AS generation_renseignee,
                SUM(CASE WHEN motorisation_normalisee IS NOT NULL AND TRIM(motorisation_normalisee) <> '' THEN 1 ELSE 0 END) AS moteur_parse,
                SUM(CASE WHEN finition_normalisee IS NOT NULL AND TRIM(finition_normalisee) <> '' THEN 1 ELSE 0 END) AS finition_parse,
                SUM(CASE WHEN puissance_ch IS NOT NULL THEN 1 ELSE 0 END) AS puissance_renseignee,
                SUM(CASE WHEN departement IS NOT NULL AND TRIM(departement) <> '' THEN 1 ELSE 0 END) AS departement_renseigne,
                SUM(CASE WHEN url IS NOT NULL AND TRIM(url) <> '' THEN 1 ELSE 0 END) AS url_renseignee
            FROM fact_annonce
            GROUP BY source_type, data_kind, source
            """,
            conn,
        )
        path = OUTPUT_DIR / "data_quality_summary.csv"
        quality.to_csv(path, index=False, encoding="utf-8-sig")
        exported.append(path)

    return exported


if __name__ == "__main__":
    for file in export_powerbi_v3():
        print(file)
