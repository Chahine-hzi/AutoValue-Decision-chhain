from __future__ import annotations

import csv
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from .config import (
    DATA_GOUV_ADEME_API,
    DATA_GOUV_SDES_API,
    REFERENCE_DIR,
    ensure_directories,
)
from .database import get_connection, initialize_database


def _safe_filename(value: str, fallback: str = "resource") -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("_")
    return value or fallback


def _dataset_metadata(api_url: str, timeout: int = 30) -> dict[str, Any]:
    response = requests.get(api_url, timeout=timeout)
    response.raise_for_status()
    return response.json()


def discover_latest_ademe_csv(timeout: int = 30) -> str:
    resources = _dataset_metadata(DATA_GOUV_ADEME_API, timeout=timeout).get("resources", [])
    csv_resources = [
        resource
        for resource in resources
        if str(resource.get("format", "")).lower() == "csv"
    ]
    if not csv_resources:
        raise RuntimeError("Aucune ressource CSV ADEME trouvée.")
    csv_resources.sort(key=lambda item: item.get("last_modified") or "", reverse=True)
    resource = csv_resources[0]
    return resource.get("latest") or resource.get("url")


def download_ademe_reference(
    destination: Path | None = None,
    timeout: int = 60,
) -> Path:
    ensure_directories()
    destination = destination or REFERENCE_DIR / "ademe_car_labelling.csv"
    url = discover_latest_ademe_csv(timeout=timeout)
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    destination.write_bytes(response.content)
    return destination


def load_ademe_to_sqlite(csv_path: Path, max_rows: int | None = None) -> int:
    initialize_database()
    sample = csv_path.read_bytes()[:10000].decode("utf-8", errors="replace")
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        delimiter = ";"

    df = pd.read_csv(
        csv_path,
        sep=delimiter,
        dtype=str,
        nrows=max_rows,
        encoding_errors="replace",
    )
    imported_at = datetime.now().isoformat(timespec="seconds")
    source_url = discover_latest_ademe_csv()
    records = df.fillna("").to_dict(orient="records")

    with get_connection() as conn:
        conn.execute("DELETE FROM ademe_vehicle_reference")
        conn.executemany(
            """
            INSERT INTO ademe_vehicle_reference(imported_at, source_url, raw_json)
            VALUES (?, ?, ?)
            """,
            [
                (imported_at, source_url, json.dumps(record, ensure_ascii=False))
                for record in records
            ],
        )
        conn.commit()
    return len(records)


def download_and_load_ademe(max_rows: int | None = None) -> tuple[Path, int]:
    path = download_ademe_reference()
    return path, load_ademe_to_sqlite(path, max_rows=max_rows)


def download_sdes_reference_files(
    *,
    max_files: int = 10,
    timeout: int = 120,
) -> list[Path]:
    """Download recent tabular SDES road-registration resources.

    These are reference/market-volume data, not individual classified listings.
    They are intentionally kept separate from fact_annonce.
    """

    ensure_directories()
    target_dir = REFERENCE_DIR / "sdes_immatriculations"
    target_dir.mkdir(parents=True, exist_ok=True)

    metadata = _dataset_metadata(DATA_GOUV_SDES_API, timeout=30)
    resources = metadata.get("resources", [])

    tabular = []
    for resource in resources:
        url = resource.get("latest") or resource.get("url")
        fmt = str(resource.get("format") or "").lower().strip(".")
        suffix = Path((url or "").split("?")[0]).suffix.lower().strip(".")
        if url and (fmt in {"csv", "zip", "xlsx", "xls"} or suffix in {"csv", "zip", "xlsx", "xls"}):
            tabular.append(resource)

    tabular.sort(key=lambda item: item.get("last_modified") or "", reverse=True)
    downloaded: list[Path] = []

    for index, resource in enumerate(tabular[:max_files], start=1):
        url = resource.get("latest") or resource.get("url")
        title = resource.get("title") or resource.get("id") or f"sdes_{index}"
        suffix = Path(url.split("?")[0]).suffix
        if not suffix:
            suffix = f".{str(resource.get('format') or 'csv').lower().strip('.')}"
        filename = _safe_filename(title, f"sdes_{index}")
        if not filename.lower().endswith(suffix.lower()):
            filename += suffix
        destination = target_dir / filename

        try:
            with requests.get(url, stream=True, timeout=timeout) as response:
                response.raise_for_status()
                with destination.open("wb") as handle:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            handle.write(chunk)
            downloaded.append(destination)
        except Exception:
            continue

    manifest = {
        "downloaded_at": datetime.now().isoformat(timespec="seconds"),
        "dataset_api": DATA_GOUV_SDES_API,
        "files": [str(path) for path in downloaded],
        "note": (
            "Données de volume d'immatriculations neuves et d'occasion. "
            "Elles ne contiennent pas les prix individuels des annonces."
        ),
    }
    (target_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return downloaded


if __name__ == "__main__":
    path, count = download_and_load_ademe()
    print(f"ADEME téléchargé : {path}")
    print(f"{count} lignes chargées.")
    sdes_files = download_sdes_reference_files()
    print(f"{len(sdes_files)} fichier(s) SDES téléchargé(s).")
