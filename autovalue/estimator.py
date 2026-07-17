from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any
from pathlib import Path

from .config import DB_PATH

import numpy as np
import pandas as pd

from .database import get_connection, initialize_database
from .scoring import confidence_score, opportunity_score, price_score, verdict


@dataclass
class VehicleQuery:
    marque: str
    modele: str
    generation: str = ""
    annee: int = 2020
    motorisation: str = ""
    puissance_ch: int | None = None
    boite: str = ""
    finition: str = ""
    kilometrage: int = 100_000
    prix_demande: float = 10_000.0
    departement: str = ""
    source_type: str = "real"
    data_kind: str = ""
    source_name: str = ""


def _weighted_quantile(
    values: np.ndarray,
    weights: np.ndarray,
    quantile: float,
) -> float:
    order = np.argsort(values)
    sorted_values = values[order]
    sorted_weights = weights[order]
    cumulative = np.cumsum(sorted_weights)
    cutoff = quantile * sorted_weights.sum()
    index = min(np.searchsorted(cumulative, cutoff), len(sorted_values) - 1)
    return float(sorted_values[index])


def _text_match(series: pd.Series, target: str) -> pd.Series:
    if not target.strip():
        return pd.Series(True, index=series.index)
    return series.fillna("").str.casefold().eq(target.strip().casefold())


def _load_base_candidates(conn, query: VehicleQuery) -> pd.DataFrame:
    sql = """
        SELECT
            id_annonce, source, source_type, data_kind, source_dataset,
            source_date, date_collecte, date_publication,
            marque, modele, generation, annee,
            COALESCE(NULLIF(motorisation_normalisee, ''), motorisation, '') AS motorisation,
            carburant, puissance_ch,
            COALESCE(NULLIF(boite_detail, ''), boite, '') AS boite,
            COALESCE(NULLIF(finition_normalisee, ''), finition, '') AS finition,
            kilometrage, prix, ville, departement, type_vendeur, url,
            garantie_mois
        FROM fact_annonce
        WHERE lower(marque) = lower(?)
          AND lower(modele) = lower(?)
          AND source_type = ?
          AND prix > 0
          AND kilometrage >= 0
    """
    params: list[object] = [query.marque, query.modele, query.source_type]

    if query.data_kind.strip():
        sql += " AND data_kind = ?"
        params.append(query.data_kind.strip())

    if query.source_name.strip():
        sql += " AND source = ?"
        params.append(query.source_name.strip())

    return pd.read_sql_query(sql, conn, params=tuple(params))


def _build_comparable_pool(
    df: pd.DataFrame,
    query: VehicleQuery,
    min_target: int = 12,
) -> tuple[pd.DataFrame, int]:
    if df.empty:
        return df, 0

    levels = [
        dict(year=1, km_pct=0.20, power=0, generation=True, engine=True, gearbox=True),
        dict(year=1, km_pct=0.30, power=10, generation=True, engine=False, gearbox=True),
        dict(year=2, km_pct=0.40, power=20, generation=True, engine=False, gearbox=False),
        dict(year=3, km_pct=0.55, power=30, generation=False, engine=False, gearbox=False),
    ]

    best = df.iloc[0:0].copy()
    chosen = 0

    for level_index, level in enumerate(levels, start=1):
        mask = (
            df["annee"].between(
                query.annee - level["year"],
                query.annee + level["year"],
            )
            & df["kilometrage"].between(
                max(0, int(query.kilometrage * (1 - level["km_pct"]))),
                int(query.kilometrage * (1 + level["km_pct"])),
            )
        )

        if level["generation"] and query.generation.strip():
            mask &= _text_match(df["generation"], query.generation)
        if level["engine"] and query.motorisation.strip():
            mask &= _text_match(df["motorisation"], query.motorisation)
        if level["gearbox"] and query.boite.strip():
            mask &= _text_match(df["boite"], query.boite)

        if query.puissance_ch is not None and df["puissance_ch"].notna().any():
            power = pd.to_numeric(df["puissance_ch"], errors="coerce")
            mask &= power.between(
                query.puissance_ch - level["power"],
                query.puissance_ch + level["power"],
            )

        current = df[mask].copy()
        if len(current) > len(best):
            best, chosen = current, level_index

        if len(current) >= min_target:
            return current, level_index

    return best, chosen


def _remove_price_outliers(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    if len(df) < 8:
        return df, 0

    prices = df["prix"].astype(float)
    q1, q3 = prices.quantile([0.25, 0.75])
    iqr = q3 - q1
    if iqr <= 0:
        return df, 0

    lower = max(300.0, q1 - 1.5 * iqr)
    upper = q3 + 1.5 * iqr
    filtered = df[prices.between(lower, upper)].copy()

    if len(filtered) < 5:
        return df, 0
    return filtered, len(df) - len(filtered)


def _compute_similarity(df: pd.DataFrame, query: VehicleQuery) -> pd.Series:
    similarity = pd.Series(1.0, index=df.index, dtype=float)
    similarity *= np.exp(-(df["annee"] - query.annee).abs() / 2.0)
    similarity *= np.exp(
        -(df["kilometrage"] - query.kilometrage).abs() / 55_000.0
    )

    if query.generation.strip():
        similarity *= np.where(
            _text_match(df["generation"], query.generation), 1.0, 0.80
        )
    if query.motorisation.strip():
        similarity *= np.where(
            _text_match(df["motorisation"], query.motorisation), 1.0, 0.82
        )
    if query.boite.strip():
        similarity *= np.where(
            _text_match(df["boite"], query.boite), 1.0, 0.90
        )
    if query.finition.strip():
        similarity *= np.where(
            _text_match(df["finition"], query.finition), 1.0, 0.94
        )
    if query.puissance_ch is not None:
        power = pd.to_numeric(df["puissance_ch"], errors="coerce")
        similarity *= np.exp(
            -(power - query.puissance_ch).abs().fillna(25) / 25.0
        )
    if query.departement.strip():
        similarity *= np.where(
            df["departement"].fillna("").astype(str).eq(
                str(query.departement)
            ),
            1.0,
            0.96,
        )

    # Les annonces professionnelles avec garantie ont une légère prime,
    # mais l'effet reste volontairement faible.
    if "garantie_mois" in df.columns:
        warranty = pd.to_numeric(df["garantie_mois"], errors="coerce").fillna(0)
        similarity *= np.where(warranty > 0, 1.015, 1.0)

    return pd.Series(np.clip(similarity, 0.03, 1.05), index=df.index)


def estimate_vehicle(
    query: VehicleQuery,
    save_analysis: bool = True,
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    initialize_database(db_path)

    with get_connection(db_path) as conn:
        base = _load_base_candidates(conn, query)
        comparable, level = _build_comparable_pool(base, query)

        if len(comparable) < 3:
            raise ValueError(
                "Pas assez de comparables : il faut au moins 3 annonces "
                "pour cette marque et ce modèle dans le périmètre sélectionné."
            )

        comparable, outliers_removed = _remove_price_outliers(comparable)
        comparable["similarity"] = _compute_similarity(comparable, query)

        prices = comparable["prix"].astype(float).to_numpy()
        weights = comparable["similarity"].astype(float).to_numpy()

        market = _weighted_quantile(prices, weights, 0.50)
        p25 = _weighted_quantile(prices, weights, 0.25)
        p75 = _weighted_quantile(prices, weights, 0.75)
        median = float(np.median(prices))

        mean_price = float(np.mean(prices))
        coefficient_of_variation = (
            float(np.std(prices, ddof=0) / mean_price)
            if mean_price > 0
            else 1.0
        )

        s_price = price_score(query.prix_demande, market)
        confidence = confidence_score(
            len(comparable),
            float(comparable["similarity"].mean()),
            coefficient_of_variation,
        )

        # Une estimation historique reste utile, mais sa confiance est plafonnée
        # pour éviter de la présenter comme un prix de marché actuel.
        if query.data_kind == "historical":
            confidence = min(confidence, 78.0)

        opportunity = opportunity_score(s_price, confidence)
        verdict_text = verdict(opportunity, confidence)
        gap_eur = market - query.prix_demande
        gap_pct = gap_eur / market * 100 if market else 0.0

        result = {
            "query": asdict(query),
            "search_level": level,
            "nombre_comparables": int(len(comparable)),
            "outliers_ecartes": int(outliers_removed),
            "prix_min": round(float(prices.min()), 2),
            "prix_p25": round(p25, 2),
            "prix_estime": round(market, 2),
            "prix_median": round(median, 2),
            "prix_p75": round(p75, 2),
            "prix_max": round(float(prices.max()), 2),
            "ecart_euros": round(gap_eur, 2),
            "ecart_pourcentage": round(gap_pct, 2),
            "score_prix": s_price,
            "score_confiance": round(confidence, 1),
            "score_opportunite": opportunity,
            "verdict": verdict_text,
            "comparables": comparable.sort_values(
                ["similarity", "prix"],
                ascending=[False, True],
            ).to_dict(orient="records"),
        }

        if save_analysis:
            conn.execute(
                """
                INSERT INTO fact_analyse_achat (
                    date_analyse, marque, modele, generation, annee,
                    motorisation, puissance_ch, boite, finition,
                    kilometrage, prix_demande, prix_estime,
                    prix_p25, prix_median, prix_p75, nb_comparables,
                    ecart_euros, ecart_pct, score_prix,
                    score_confiance, score_opportunite, verdict,
                    source_type, data_kind, source_name
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    datetime.now().isoformat(timespec="seconds"),
                    query.marque, query.modele, query.generation, query.annee,
                    query.motorisation, query.puissance_ch,
                    query.boite, query.finition,
                    query.kilometrage, query.prix_demande, market,
                    p25, median, p75, len(comparable),
                    gap_eur, gap_pct, s_price, confidence,
                    opportunity, verdict_text, query.source_type,
                    query.data_kind, query.source_name,
                ),
            )
            conn.commit()

        return result
