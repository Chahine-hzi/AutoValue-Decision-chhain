from __future__ import annotations

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

from .cleaning import clean_listings, normalize_spaces
from .config import DB_PATH
from .database import get_connection, initialize_database
from .version_parser import enrich_versions_dataframe


VALID_SOURCE_TYPES = {"real", "demo"}
VALID_DATA_KINDS = {"live", "historical", "manual", "demo", "reference"}


def _get_or_create(
    conn: sqlite3.Connection,
    select_sql: str,
    select_params: tuple,
    insert_sql: str,
    insert_params: tuple,
) -> int:
    row = conn.execute(select_sql, select_params).fetchone()
    if row:
        return int(row[0])
    cursor = conn.execute(insert_sql, insert_params)
    return int(cursor.lastrowid)


def _upsert_dimensions(conn: sqlite3.Connection, row: pd.Series) -> int:
    brand = normalize_spaces(row["marque"])
    model = normalize_spaces(row["modele"])
    generation = normalize_spaces(row["generation"]) or "Non précisée"
    engine = (
        normalize_spaces(row.get("motorisation_normalisee"))
        or normalize_spaces(row["motorisation"])
        or "Non précisée"
    )
    fuel = normalize_spaces(row["carburant"]) or "Non précisé"
    power = None if pd.isna(row["puissance_ch"]) else int(row["puissance_ch"])
    trim = (
        normalize_spaces(row.get("finition_normalisee"))
        or normalize_spaces(row["finition"])
    )
    gearbox = normalize_spaces(row.get("boite_detail")) or normalize_spaces(row["boite"])

    id_marque = _get_or_create(
        conn,
        "SELECT id_marque FROM dim_marque WHERE nom_marque = ?",
        (brand,),
        "INSERT INTO dim_marque(nom_marque) VALUES (?)",
        (brand,),
    )
    id_modele = _get_or_create(
        conn,
        "SELECT id_modele FROM dim_modele WHERE id_marque = ? AND nom_modele = ?",
        (id_marque, model),
        "INSERT INTO dim_modele(id_marque, nom_modele) VALUES (?, ?)",
        (id_marque, model),
    )
    id_generation = _get_or_create(
        conn,
        """
        SELECT id_generation
        FROM dim_generation
        WHERE id_modele = ? AND nom_generation = ?
        """,
        (id_modele, generation),
        """
        INSERT INTO dim_generation(id_modele, nom_generation)
        VALUES (?, ?)
        """,
        (id_modele, generation),
    )

    motor_row = conn.execute(
        """
        SELECT id_motorisation
        FROM dim_motorisation
        WHERE nom_moteur = ?
          AND carburant = ?
          AND ((puissance_ch IS NULL AND ? IS NULL) OR puissance_ch = ?)
        """,
        (engine, fuel, power, power),
    ).fetchone()

    if motor_row:
        id_motorisation = int(motor_row[0])
    else:
        cursor = conn.execute(
            """
            INSERT INTO dim_motorisation(nom_moteur, carburant, puissance_ch)
            VALUES (?, ?, ?)
            """,
            (engine, fuel, power),
        )
        id_motorisation = int(cursor.lastrowid)

    return _get_or_create(
        conn,
        """
        SELECT id_version
        FROM dim_version
        WHERE id_generation = ?
          AND id_motorisation = ?
          AND finition = ?
          AND boite = ?
        """,
        (id_generation, id_motorisation, trim, gearbox),
        """
        INSERT INTO dim_version(id_generation, id_motorisation, finition, boite)
        VALUES (?, ?, ?, ?)
        """,
        (id_generation, id_motorisation, trim, gearbox),
    )


def _register_source(
    conn: sqlite3.Connection,
    *,
    source_name: str,
    source_type: str,
    data_kind: str,
    dataset_or_endpoint: str = "",
    access_mode: str = "",
    source_url: str = "",
    license_or_terms: str = "",
    retrieved_at: str = "",
    records_imported: int = 0,
    notes: str = "",
) -> None:
    conn.execute(
        """
        INSERT INTO source_registry(
            source_name, source_type, data_kind, dataset_or_endpoint,
            access_mode, source_url, license_or_terms, retrieved_at,
            records_imported, notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source_name) DO UPDATE SET
            source_type = excluded.source_type,
            data_kind = excluded.data_kind,
            dataset_or_endpoint = excluded.dataset_or_endpoint,
            access_mode = excluded.access_mode,
            source_url = excluded.source_url,
            license_or_terms = excluded.license_or_terms,
            retrieved_at = excluded.retrieved_at,
            records_imported = excluded.records_imported,
            notes = CASE
                WHEN excluded.notes <> '' THEN excluded.notes
                ELSE source_registry.notes
            END
        """,
        (
            source_name, source_type, data_kind, dataset_or_endpoint,
            access_mode, source_url, license_or_terms, retrieved_at,
            records_imported, notes,
        ),
    )


def _log_import(
    conn: sqlite3.Connection,
    *,
    source_name: str,
    source_file: str,
    source_type: str,
    data_kind: str,
    rows_read: int,
    rows_normalized: int,
    rows_imported: int,
    status: str,
    message: str = "",
) -> None:
    conn.execute(
        """
        INSERT INTO import_log(
            imported_at, source_name, source_file, source_type, data_kind,
            rows_read, rows_normalized, rows_imported, status, message
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            datetime.now().isoformat(timespec="seconds"),
            source_name, source_file, source_type, data_kind,
            rows_read, rows_normalized, rows_imported, status, message,
        ),
    )


def import_dataframe(
    df: pd.DataFrame,
    *,
    source_type: str,
    data_kind: str = "manual",
    db_path: Path = DB_PATH,
    source_file: str = "",
    dataset_or_endpoint: str = "",
    access_mode: str = "",
    source_url: str = "",
    license_or_terms: str = "",
    notes: str = "",
) -> int:
    if source_type not in VALID_SOURCE_TYPES:
        raise ValueError(f"source_type doit appartenir à {sorted(VALID_SOURCE_TYPES)}.")
    if data_kind not in VALID_DATA_KINDS:
        raise ValueError(f"data_kind doit appartenir à {sorted(VALID_DATA_KINDS)}.")

    initialize_database(db_path)
    rows_read = len(df)

    working = df.copy()
    working["data_kind"] = working.get("data_kind", data_kind)
    working["data_kind"] = working["data_kind"].fillna(data_kind).replace("", data_kind)
    if "source_dataset" not in working.columns:
        working["source_dataset"] = dataset_or_endpoint
    if "source_date" not in working.columns:
        working["source_date"] = ""
    if "raw_json" not in working.columns:
        working["raw_json"] = ""

    cleaned = clean_listings(working)
    cleaned = enrich_versions_dataframe(cleaned)
    rows_normalized = len(cleaned)
    imported = 0

    with get_connection(db_path) as conn:
        for _, row in cleaned.iterrows():
            id_version = _upsert_dimensions(conn, row)

            values = (
                row["source"], str(row["id_annonce"]), source_type, id_version,
                str(row["date_collecte"]),
                None if pd.isna(row["date_publication"]) else str(row["date_publication"]),
                normalize_spaces(row.get("data_kind", data_kind)) or data_kind,
                normalize_spaces(row.get("source_dataset", dataset_or_endpoint)),
                normalize_spaces(row.get("source_date", "")),
                "" if pd.isna(row.get("raw_json", "")) else str(row.get("raw_json", "")),
                row["marque"], row["modele"], row["generation"], int(row["annee"]),
                row["motorisation"], row["carburant"],
                None if pd.isna(row["puissance_ch"]) else int(row["puissance_ch"]),
                row["boite"], row["finition"], int(row["kilometrage"]), float(row["prix"]),
                row["ville"], row["departement"], row["type_vendeur"], row["url"],
                None if pd.isna(row["garantie_mois"]) else int(row["garantie_mois"]),
                None if pd.isna(row["nombre_proprietaires"]) else int(row["nombre_proprietaires"]),
                None if pd.isna(row["historique_entretien"]) else int(row["historique_entretien"]),
                None if pd.isna(row["controle_technique"]) else int(row["controle_technique"]),
                row["version_brute"], row["motorisation_normalisee"],
                row["finition_normalisee"], row["boite_detail"],
                float(row["parsing_confidence"]),
            )

            conn.execute(
                """
                INSERT INTO fact_annonce (
                    source, id_annonce_source, source_type, id_version,
                    date_collecte, date_publication,
                    data_kind, source_dataset, source_date, raw_json,
                    marque, modele, generation, annee,
                    motorisation, carburant, puissance_ch,
                    boite, finition, kilometrage, prix,
                    ville, departement, type_vendeur, url,
                    garantie_mois, nombre_proprietaires,
                    historique_entretien, controle_technique,
                    version_brute, motorisation_normalisee,
                    finition_normalisee, boite_detail, parsing_confidence
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?
                )
                ON CONFLICT(source, id_annonce_source) DO UPDATE SET
                    source_type = excluded.source_type,
                    id_version = excluded.id_version,
                    date_collecte = excluded.date_collecte,
                    date_publication = excluded.date_publication,
                    data_kind = excluded.data_kind,
                    source_dataset = excluded.source_dataset,
                    source_date = excluded.source_date,
                    raw_json = excluded.raw_json,
                    marque = excluded.marque,
                    modele = excluded.modele,
                    generation = excluded.generation,
                    annee = excluded.annee,
                    motorisation = excluded.motorisation,
                    carburant = excluded.carburant,
                    puissance_ch = excluded.puissance_ch,
                    boite = excluded.boite,
                    finition = excluded.finition,
                    kilometrage = excluded.kilometrage,
                    prix = excluded.prix,
                    ville = excluded.ville,
                    departement = excluded.departement,
                    type_vendeur = excluded.type_vendeur,
                    url = excluded.url,
                    version_brute = excluded.version_brute,
                    motorisation_normalisee = excluded.motorisation_normalisee,
                    finition_normalisee = excluded.finition_normalisee,
                    boite_detail = excluded.boite_detail,
                    parsing_confidence = excluded.parsing_confidence
                """,
                values,
            )

            db_row = conn.execute(
                """
                SELECT id_annonce
                FROM fact_annonce
                WHERE source = ? AND id_annonce_source = ?
                """,
                (row["source"], str(row["id_annonce"])),
            ).fetchone()

            if db_row:
                conn.execute(
                    """
                    INSERT INTO fact_historique_prix(
                        id_annonce, date_observation, prix_observe
                    )
                    VALUES (?, ?, ?)
                    ON CONFLICT(id_annonce, date_observation)
                    DO UPDATE SET prix_observe = excluded.prix_observe
                    """,
                    (int(db_row[0]), str(row["date_collecte"]), float(row["prix"])),
                )
            imported += 1

        source_names = cleaned["source"].dropna().astype(str).unique().tolist()
        for source_name in source_names:
            source_count = int((cleaned["source"].astype(str) == source_name).sum())
            _register_source(
                conn,
                source_name=source_name,
                source_type=source_type,
                data_kind=data_kind,
                dataset_or_endpoint=dataset_or_endpoint,
                access_mode=access_mode,
                source_url=source_url,
                license_or_terms=license_or_terms,
                retrieved_at=datetime.now().isoformat(timespec="seconds"),
                records_imported=source_count,
                notes=notes,
            )

        _log_import(
            conn,
            source_name=source_names[0] if source_names else "UNKNOWN",
            source_file=source_file,
            source_type=source_type,
            data_kind=data_kind,
            rows_read=rows_read,
            rows_normalized=rows_normalized,
            rows_imported=imported,
            status="success" if imported else "empty_after_cleaning",
        )
        conn.commit()

    return imported


def import_listings(
    csv_path: Path,
    source_type: str,
    db_path: Path = DB_PATH,
    *,
    data_kind: str | None = None,
    dataset_or_endpoint: str = "",
    access_mode: str = "manual_csv",
    source_url: str = "",
    license_or_terms: str = "",
    notes: str = "",
) -> int:
    if not csv_path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {csv_path}")

    inferred_kind = data_kind or ("demo" if source_type == "demo" else "manual")
    df = pd.read_csv(csv_path, dtype={"departement": "string"}, low_memory=False)

    return import_dataframe(
        df,
        source_type=source_type,
        data_kind=inferred_kind,
        db_path=db_path,
        source_file=str(csv_path),
        dataset_or_endpoint=dataset_or_endpoint,
        access_mode=access_mode,
        source_url=source_url,
        license_or_terms=license_or_terms,
        notes=notes,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_path", type=Path)
    parser.add_argument("--source-type", required=True, choices=sorted(VALID_SOURCE_TYPES))
    parser.add_argument("--data-kind", choices=sorted(VALID_DATA_KINDS))
    args = parser.parse_args()

    count = import_listings(
        args.csv_path,
        args.source_type,
        data_kind=args.data_kind,
    )
    print(f"{count} annonces importées.")


if __name__ == "__main__":
    main()
