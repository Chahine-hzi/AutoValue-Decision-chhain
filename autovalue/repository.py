from __future__ import annotations

from typing import Any

import pandas as pd

from .database import get_connection, initialize_database


LISTING_COLUMNS = """
    id_annonce, source, source_type, data_kind, source_dataset, source_date,
    date_collecte, date_publication, marque, modele, generation, annee,
    COALESCE(NULLIF(motorisation_normalisee, ''), motorisation, '') AS motorisation,
    carburant, puissance_ch,
    COALESCE(NULLIF(boite_detail, ''), boite, '') AS boite,
    COALESCE(NULLIF(finition_normalisee, ''), finition, '') AS finition,
    kilometrage, prix, ville, departement, type_vendeur, url, garantie_mois
"""


def _scope_where(
    source_type: str = "real",
    data_kind: str = "",
    source: str = "",
) -> tuple[str, list[object]]:
    clauses = ["source_type = ?"]
    params: list[object] = [source_type]

    if data_kind:
        clauses.append("data_kind = ?")
        params.append(data_kind)

    if source:
        clauses.append("source = ?")
        params.append(source)

    return " AND ".join(clauses), params


def get_scope_options() -> dict[str, list[str]]:
    initialize_database()
    with get_connection() as conn:
        source_types = pd.read_sql_query(
            "SELECT DISTINCT source_type FROM fact_annonce ORDER BY source_type",
            conn,
        )["source_type"].dropna().astype(str).tolist()

        kinds = pd.read_sql_query(
            "SELECT DISTINCT data_kind FROM fact_annonce ORDER BY data_kind",
            conn,
        )["data_kind"].dropna().astype(str).tolist()

        sources = pd.read_sql_query(
            "SELECT DISTINCT source FROM fact_annonce ORDER BY source",
            conn,
        )["source"].dropna().astype(str).tolist()

    return {
        "source_types": source_types,
        "data_kinds": kinds,
        "sources": sources,
    }


def get_sources_for_scope(
    source_type: str,
    data_kind: str,
) -> list[str]:
    sql = """
        SELECT DISTINCT source
        FROM fact_annonce
        WHERE source_type = ? AND data_kind = ?
        ORDER BY source
    """
    with get_connection() as conn:
        return pd.read_sql_query(
            sql,
            conn,
            params=(source_type, data_kind),
        )["source"].astype(str).tolist()


def get_brands(
    source_type: str,
    data_kind: str,
    source: str = "",
) -> list[str]:
    where, params = _scope_where(source_type, data_kind, source)
    sql = f"""
        SELECT marque
        FROM fact_annonce
        WHERE {where}
        GROUP BY marque
        ORDER BY COUNT(*) DESC, marque
    """
    with get_connection() as conn:
        return pd.read_sql_query(sql, conn, params=params)["marque"].tolist()


def get_models(
    source_type: str,
    data_kind: str,
    source: str,
    marque: str,
) -> list[str]:
    where, params = _scope_where(source_type, data_kind, source)
    sql = f"""
        SELECT modele
        FROM fact_annonce
        WHERE {where} AND marque = ?
        GROUP BY modele
        ORDER BY COUNT(*) DESC, modele
    """
    params.append(marque)
    with get_connection() as conn:
        return pd.read_sql_query(sql, conn, params=params)["modele"].tolist()


def get_vehicle_choices(
    source_type: str,
    data_kind: str,
    source: str,
    marque: str,
    modele: str,
) -> dict[str, list[Any]]:
    where, params = _scope_where(source_type, data_kind, source)
    params.extend([marque, modele])
    sql = f"""
        SELECT
            generation,
            annee,
            COALESCE(NULLIF(motorisation_normalisee, ''), motorisation, '') AS motorisation,
            puissance_ch,
            COALESCE(NULLIF(boite_detail, ''), boite, '') AS boite,
            COALESCE(NULLIF(finition_normalisee, ''), finition, '') AS finition
        FROM fact_annonce
        WHERE {where}
          AND marque = ?
          AND modele = ?
    """
    with get_connection() as conn:
        df = pd.read_sql_query(sql, conn, params=params)

    def strings(column: str) -> list[str]:
        values = (
            df[column]
            .fillna("")
            .astype(str)
            .str.strip()
        )
        return sorted([value for value in values.unique() if value])

    years = sorted(
        pd.to_numeric(df["annee"], errors="coerce")
        .dropna()
        .astype(int)
        .unique()
        .tolist(),
        reverse=True,
    )
    powers = sorted(
        pd.to_numeric(df["puissance_ch"], errors="coerce")
        .dropna()
        .astype(int)
        .unique()
        .tolist()
    )

    return {
        "generations": strings("generation"),
        "annees": years,
        "motorisations": strings("motorisation"),
        "puissances": powers,
        "boites": strings("boite"),
        "finitions": strings("finition"),
    }


def get_scope_summary(
    source_type: str,
    data_kind: str,
    source: str = "",
) -> dict[str, float | int]:
    where, params = _scope_where(source_type, data_kind, source)
    sql = f"""
        SELECT
            COUNT(*) AS annonces,
            COUNT(DISTINCT marque) AS marques,
            COUNT(DISTINCT marque || '|' || modele) AS modeles,
            AVG(prix) AS prix_moyen,
            AVG(kilometrage) AS km_moyen,
            MIN(annee) AS annee_min,
            MAX(annee) AS annee_max
        FROM fact_annonce
        WHERE {where}
    """
    with get_connection() as conn:
        row = pd.read_sql_query(sql, conn, params=params).iloc[0].to_dict()

        prices = pd.read_sql_query(
            f"SELECT prix FROM fact_annonce WHERE {where}",
            conn,
            params=params,
        )["prix"]
        kms = pd.read_sql_query(
            f"SELECT kilometrage FROM fact_annonce WHERE {where}",
            conn,
            params=params,
        )["kilometrage"]

    row["prix_median"] = float(prices.median()) if not prices.empty else 0
    row["km_median"] = float(kms.median()) if not kms.empty else 0
    return row


def get_market_sample(
    source_type: str,
    data_kind: str,
    source: str = "",
    *,
    marque: str = "",
    modele: str = "",
    limit: int = 5000,
) -> pd.DataFrame:
    where, params = _scope_where(source_type, data_kind, source)
    clauses = [where]

    if marque:
        clauses.append("marque = ?")
        params.append(marque)
    if modele:
        clauses.append("modele = ?")
        params.append(modele)

    sql = f"""
        SELECT {LISTING_COLUMNS}
        FROM fact_annonce
        WHERE {' AND '.join(clauses)}
        ORDER BY RANDOM()
        LIMIT ?
    """
    params.append(limit)
    with get_connection() as conn:
        return pd.read_sql_query(sql, conn, params=params)


def get_top_models(
    source_type: str,
    data_kind: str,
    source: str = "",
    limit: int = 20,
) -> pd.DataFrame:
    where, params = _scope_where(source_type, data_kind, source)
    sql = f"""
        SELECT
            marque,
            modele,
            COUNT(*) AS annonces,
            ROUND(AVG(prix), 0) AS prix_moyen,
            ROUND(AVG(kilometrage), 0) AS km_moyen,
            MIN(annee) AS annee_min,
            MAX(annee) AS annee_max
        FROM fact_annonce
        WHERE {where}
        GROUP BY marque, modele
        ORDER BY annonces DESC
        LIMIT ?
    """
    params.append(limit)
    with get_connection() as conn:
        return pd.read_sql_query(sql, conn, params=params)


def get_model_year_summary(
    source_type: str,
    data_kind: str,
    source: str,
    marque: str,
    modele: str,
) -> pd.DataFrame:
    where, params = _scope_where(source_type, data_kind, source)
    params.extend([marque, modele])

    sql = f"""
        SELECT
            annee,
            COUNT(*) AS annonces,
            ROUND(AVG(prix), 0) AS prix_moyen,
            ROUND(AVG(kilometrage), 0) AS km_moyen
        FROM fact_annonce
        WHERE {where}
          AND marque = ?
          AND modele = ?
        GROUP BY annee
        ORDER BY annee
    """
    with get_connection() as conn:
        df = pd.read_sql_query(sql, conn, params=params)

        # Médiane calculée séparément pour SQLite standard.
        medians = pd.read_sql_query(
            f"""
            SELECT annee, prix, kilometrage
            FROM fact_annonce
            WHERE {where} AND marque = ? AND modele = ?
            """,
            conn,
            params=params,
        )
    if not medians.empty:
        grouped = medians.groupby("annee").agg(
            prix_median=("prix", "median"),
            km_median=("kilometrage", "median"),
        ).reset_index()
        df = df.merge(grouped, on="annee", how="left")
    return df


def get_technical_specs(marque: str, modele: str, limit: int = 50) -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql_query(
            """
            SELECT *
            FROM vehicle_technical_reference
            WHERE lower(marque) LIKE lower(?)
              AND (
                    lower(modele) LIKE lower(?)
                 OR lower(libelle_modele) LIKE lower(?)
                 OR lower(description_commerciale) LIKE lower(?)
              )
            ORDER BY prix_neuf_eur DESC
            LIMIT ?
            """,
            conn,
            params=(
                f"%{marque}%",
                f"%{modele}%",
                f"%{modele}%",
                f"%{modele}%",
                limit,
            ),
        )


def get_recalls(marque: str, modele: str, limit: int = 100) -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql_query(
            """
            SELECT *
            FROM fact_recall
            WHERE lower(marque) LIKE lower(?)
              AND (
                    lower(modele) LIKE lower(?)
                 OR lower(produit) LIKE lower(?)
                 OR lower(description) LIKE lower(?)
              )
            ORDER BY date_publication DESC
            LIMIT ?
            """,
            conn,
            params=(
                f"%{marque}%",
                f"%{modele}%",
                f"%{modele}%",
                f"%{modele}%",
                limit,
            ),
        )


def get_source_registry() -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql_query(
            "SELECT * FROM source_registry ORDER BY retrieved_at DESC, source_name",
            conn,
        )


def get_source_catalog() -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql_query(
            """
            SELECT *
            FROM data_source_catalog
            ORDER BY priorite, categorie, nom
            """,
            conn,
        )


def get_import_log(limit: int = 100) -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql_query(
            """
            SELECT *
            FROM import_log
            ORDER BY imported_at DESC
            LIMIT ?
            """,
            conn,
            params=(limit,),
        )


def get_data_quality(
    source_type: str,
    data_kind: str,
    source: str = "",
) -> pd.DataFrame:
    where, params = _scope_where(source_type, data_kind, source)
    fields = [
        "generation", "motorisation", "carburant", "puissance_ch", "boite",
        "finition", "ville", "departement", "type_vendeur", "url",
        "garantie_mois",
    ]
    expressions = [
        "COUNT(*) AS total",
    ]
    for field in fields:
        expressions.append(
            f"""
            SUM(
                CASE
                    WHEN {field} IS NULL OR TRIM(CAST({field} AS TEXT)) = ''
                    THEN 0 ELSE 1
                END
            ) AS {field}_renseigne
            """
        )

    with get_connection() as conn:
        row = pd.read_sql_query(
            f"SELECT {', '.join(expressions)} FROM fact_annonce WHERE {where}",
            conn,
            params=params,
        ).iloc[0]

    total = int(row["total"] or 0)
    records = []
    for field in fields:
        count = int(row[f"{field}_renseigne"] or 0)
        records.append(
            {
                "champ": field,
                "renseigne": count,
                "total": total,
                "completude_pct": round(count / total * 100, 1) if total else 0,
            }
        )
    return pd.DataFrame(records)
