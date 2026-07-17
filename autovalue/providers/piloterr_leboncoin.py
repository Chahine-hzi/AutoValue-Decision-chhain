from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import pandas as pd
import requests
from dotenv import load_dotenv

from ..config import (
    EXTERNAL_DIR,
    PILOTERR_BASE_URL,
    PILOTERR_LEBONCOIN_SEARCH_ENDPOINT,
    ensure_directories,
)
from ..importer import import_dataframe
from ..real_adapter import adapt_real_dataframe


SOURCE_NAME = "PILOTERR_LEBONCOIN_LIVE"


def _set_page(url: str, page: int) -> str:
    parsed = urlparse(url)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query["page"] = str(page)
    return urlunparse(parsed._replace(query=urlencode(query, doseq=True)))


def _score_record_list(records: list[Any]) -> int:
    if not records or not all(isinstance(item, dict) for item in records[:10]):
        return -1
    keys = {str(key).lower() for item in records[:10] for key in item.keys()}
    score = 0
    for group in [
        {"price", "prix", "amount"},
        {"title", "titre", "name"},
        {"url", "link", "href"},
        {"attributes", "car_attributes", "vehicle_attributes"},
        {"location", "city", "ville"},
    ]:
        if keys & group:
            score += 10
    score += min(len(records), 100)
    return score


def _find_best_record_list(payload: Any) -> list[dict[str, Any]]:
    candidates: list[list[dict[str, Any]]] = []

    def walk(value: Any) -> None:
        if isinstance(value, list):
            if value and all(isinstance(item, dict) for item in value[:10]):
                candidates.append(value)  # type: ignore[arg-type]
            for item in value[:20]:
                walk(item)
        elif isinstance(value, dict):
            for nested in value.values():
                walk(nested)

    walk(payload)
    if not candidates:
        return []
    return max(candidates, key=_score_record_list)


def _flatten_attributes(record: dict[str, Any]) -> dict[str, Any]:
    flat = dict(record)

    # Convert nested location/seller dictionaries to useful top-level fields.
    location = record.get("location")
    if isinstance(location, dict):
        for key, value in location.items():
            flat[f"location_{key}"] = value

    seller = record.get("seller")
    if isinstance(seller, dict):
        for key, value in seller.items():
            flat[f"seller_{key}"] = value

    # Leboncoin vehicle characteristics are often returned as a list of key/value pairs.
    for attr_key in ("attributes", "car_attributes", "vehicle_attributes"):
        attributes = record.get(attr_key)
        if not isinstance(attributes, list):
            continue
        for item in attributes:
            if not isinstance(item, dict):
                continue
            key = (
                item.get("key")
                or item.get("name")
                or item.get("label")
                or item.get("id")
            )
            value = (
                item.get("value")
                or item.get("value_label")
                or item.get("label_value")
                or item.get("text")
            )
            if key is not None:
                flat[str(key)] = value

    return flat


def fetch_search(
    search_url: str,
    *,
    api_key: str | None = None,
    pages: int = 1,
    timeout: int = 120,
) -> tuple[pd.DataFrame, list[Path]]:
    """Fetch public Leboncoin search results through the documented Piloterr API.

    One API request is made per page. The provider states that this endpoint costs
    one credit per successful request, so the default is intentionally one page.
    """

    ensure_directories()
    load_dotenv()
    api_key = api_key or os.getenv("PILOTERR_API_KEY")
    if not api_key:
        raise RuntimeError(
            "PILOTERR_API_KEY manquante. Copie .env.example vers .env puis ajoute ta clé."
        )

    endpoint = f"{PILOTERR_BASE_URL}{PILOTERR_LEBONCOIN_SEARCH_ENDPOINT}"
    all_records: list[dict[str, Any]] = []
    raw_paths: list[Path] = []

    for page in range(1, pages + 1):
        page_url = search_url if page == 1 else _set_page(search_url, page)
        response = requests.get(
            endpoint,
            params={"query": page_url},
            headers={"x-api-key": api_key},
            timeout=timeout,
        )
        response.raise_for_status()
        payload = response.json()

        raw_dir = EXTERNAL_DIR / "piloterr_leboncoin_live"
        raw_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        raw_path = raw_dir / f"piloterr_page_{page}_{timestamp}.json"
        raw_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        raw_paths.append(raw_path)

        records = _find_best_record_list(payload)
        all_records.extend(_flatten_attributes(record) for record in records)

    return pd.DataFrame(all_records), raw_paths


def fetch_normalize_and_import(
    search_url: str,
    *,
    api_key: str | None = None,
    pages: int = 1,
) -> dict[str, Any]:
    raw_df, raw_paths = fetch_search(
        search_url,
        api_key=api_key,
        pages=pages,
    )

    if raw_df.empty:
        return {
            "source": SOURCE_NAME,
            "rows_received": 0,
            "rows_normalized": 0,
            "rows_imported": 0,
            "raw_files": [str(path) for path in raw_paths],
            "message": "L'API a répondu mais aucune liste d'annonces exploitable n'a été détectée.",
        }

    source_date = datetime.now().date().isoformat()
    normalized = adapt_real_dataframe(
        raw_df,
        source_name=SOURCE_NAME,
        data_kind="live",
        source_dataset="Piloterr GET /v2/leboncoin/search",
        source_date=source_date,
    )

    imported = import_dataframe(
        normalized,
        source_type="real",
        data_kind="live",
        source_file=";".join(str(path) for path in raw_paths),
        dataset_or_endpoint="GET https://api.piloterr.com/v2/leboncoin/search",
        access_mode="third_party_api",
        source_url="https://docs.piloterr.com/leboncoin-search-api",
        license_or_terms="API tierce non officielle. Respecter les conditions du fournisseur et du site source.",
        notes=(
            "Annonces Leboncoin récentes récupérées par API tierce. "
            "Les prix sont des prix affichés, pas des transactions finales."
        ),
    )

    return {
        "source": SOURCE_NAME,
        "rows_received": len(raw_df),
        "rows_normalized": len(normalized),
        "rows_imported": imported,
        "raw_files": [str(path) for path in raw_paths],
        "message": "OK",
    }
