from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

from autovalue.config import CLOUD_DB_PATH, FULL_DB_PATH
from autovalue.database import initialize_database


def build_cloud_snapshot(
    source_db: Path = FULL_DB_PATH,
    target_db: Path = CLOUD_DB_PATH,
) -> Path:
    if not source_db.exists():
        raise FileNotFoundError(f"Base complète introuvable : {source_db}")

    target_db.parent.mkdir(parents=True, exist_ok=True)
    for path in [target_db, Path(str(target_db) + "-wal"), Path(str(target_db) + "-shm")]:
        if path.exists():
            path.unlink()

    initialize_database(target_db)

    conn = sqlite3.connect(target_db, timeout=120)
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("ATTACH DATABASE ? AS src", (str(source_db),))

        conn.execute("DELETE FROM fact_annonce")
        conn.execute(
            """
            INSERT INTO fact_annonce (
                id_annonce, source, id_annonce_source, source_type, id_version,
                date_collecte, date_publication, data_kind, source_dataset,
                source_date, raw_json, marque, modele, generation, annee,
                motorisation, carburant, puissance_ch, boite, finition,
                kilometrage, prix, ville, departement, type_vendeur, url,
                garantie_mois, nombre_proprietaires, historique_entretien,
                controle_technique, version_brute, motorisation_normalisee,
                finition_normalisee, boite_detail, parsing_confidence, created_at
            )
            SELECT
                id_annonce, source, id_annonce_source, source_type, NULL,
                date_collecte, date_publication, data_kind, source_dataset,
                source_date, NULL, marque, modele, generation, annee,
                motorisation, carburant, puissance_ch, boite, finition,
                kilometrage, prix, ville, departement, type_vendeur, url,
                garantie_mois, nombre_proprietaires, historique_entretien,
                controle_technique, version_brute, motorisation_normalisee,
                finition_normalisee, boite_detail, parsing_confidence, created_at
            FROM src.fact_annonce
            """
        )

        for table in [
            "source_registry",
            "import_log",
            "vehicle_technical_reference",
            "fact_recall",
            "fact_safety_rating",
            "data_source_catalog",
            "fact_market_summary",
            "fact_analyse_achat",
        ]:
            exists = conn.execute(
                "SELECT 1 FROM src.sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()
            if not exists:
                continue
            conn.execute(f"DELETE FROM {table}")
            source_columns = {
                row[1] for row in conn.execute(f"PRAGMA src.table_info({table})")
            }
            target_columns = [
                row[1] for row in conn.execute(f"PRAGMA main.table_info({table})")
                if row[1] in source_columns
            ]
            if target_columns:
                columns = ", ".join(target_columns)
                conn.execute(
                    f"INSERT INTO {table} ({columns}) SELECT {columns} FROM src.{table}"
                )

        conn.commit()
        conn.execute("DETACH DATABASE src")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.commit()
        conn.execute("VACUUM")
    finally:
        conn.close()

    return target_db


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=FULL_DB_PATH)
    parser.add_argument("--target", type=Path, default=CLOUD_DB_PATH)
    args = parser.parse_args()
    path = build_cloud_snapshot(args.source, args.target)
    print(f"Snapshot cloud créé : {path}")
    print(f"Taille : {path.stat().st_size / 1024 / 1024:.1f} Mo")


if __name__ == "__main__":
    main()
