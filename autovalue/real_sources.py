from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Iterable

import pandas as pd
import requests

from .config import (
    DATA_GOUV_LEBONCOIN_HISTORICAL_API,
    EXTERNAL_DIR,
    INBOX_DIR,
    KAGGLE_DATASETS,
    NORMALIZED_DIR,
    ZENODO_AUTOSCOUT24_RECORD_API,
    ensure_directories,
)
from .importer import import_dataframe
from .real_adapter import adapt_file_to_autovalue, adapt_real_dataframe, normalize_colname, read_tabular_file


SUPPORTED_EXTENSIONS = {".csv", ".json", ".jsonl", ".ndjson", ".xlsx", ".xls"}


@dataclass
class SourceImportResult:
    source_name: str
    source_type: str
    data_kind: str
    status: str
    files_found: int = 0
    rows_normalized: int = 0
    rows_imported: int = 0
    message: str = ""


def _safe_filename(value: str, fallback: str = "resource") -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("_")
    return value or fallback


def _download_file(url: str, destination: Path, timeout: int = 120) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=timeout) as response:
        response.raise_for_status()
        with destination.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    handle.write(chunk)
    return destination


def _extract_archives(directory: Path) -> None:
    for path in list(directory.rglob("*")):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        try:
            if suffix == ".zip":
                shutil.unpack_archive(str(path), str(path.with_suffix("")))
            elif suffix in {".gz", ".bz2", ".xz"}:
                shutil.unpack_archive(str(path), str(path.parent))
        except Exception:
            # Keep archive even when it is not supported; another adapter may be added later.
            continue


def _tabular_files(directory: Path) -> list[Path]:
    return [
        path
        for path in directory.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    ]


def download_datagouv_dataset(
    api_url: str,
    *,
    target_name: str,
    preferred_formats: tuple[str, ...] = ("csv", "json", "zip", "xlsx"),
    timeout: int = 60,
) -> list[Path]:
    ensure_directories()
    target_dir = EXTERNAL_DIR / target_name
    target_dir.mkdir(parents=True, exist_ok=True)

    metadata_response = requests.get(api_url, timeout=timeout)
    metadata_response.raise_for_status()
    metadata = metadata_response.json()

    resources = metadata.get("resources", [])
    selected = []
    for resource in resources:
        url = resource.get("latest") or resource.get("url")
        fmt = str(resource.get("format") or "").lower().strip(".")
        if url and (fmt in preferred_formats or Path(url.split("?")[0]).suffix.lower().strip(".") in preferred_formats):
            selected.append(resource)

    downloaded: list[Path] = []
    for index, resource in enumerate(selected, start=1):
        url = resource.get("latest") or resource.get("url")
        title = resource.get("title") or resource.get("id") or f"resource_{index}"
        suffix = Path(url.split("?")[0]).suffix
        if not suffix:
            fmt = str(resource.get("format") or "csv").lower().strip(".")
            suffix = f".{fmt}"
        filename = _safe_filename(title, f"resource_{index}")
        if not filename.lower().endswith(suffix.lower()):
            filename += suffix
        destination = target_dir / filename
        try:
            downloaded.append(_download_file(url, destination, timeout=max(timeout, 120)))
        except Exception:
            continue

    _extract_archives(target_dir)
    return downloaded


def download_kaggle_dataset(handle: str, *, target_name: str) -> list[Path]:
    ensure_directories()
    try:
        import kagglehub
    except ImportError as exc:
        raise RuntimeError(
            "kagglehub n'est pas installé. Lance : pip install -r requirements.txt"
        ) from exc

    downloaded_path = Path(kagglehub.dataset_download(handle))
    target_dir = EXTERNAL_DIR / target_name
    target_dir.mkdir(parents=True, exist_ok=True)

    # Keep a local copy in the project so the pipeline is reproducible even if the cache moves.
    if downloaded_path.is_dir():
        for source in downloaded_path.rglob("*"):
            if source.is_file():
                relative = source.relative_to(downloaded_path)
                destination = target_dir / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                if not destination.exists() or source.stat().st_mtime > destination.stat().st_mtime:
                    shutil.copy2(source, destination)
    else:
        shutil.copy2(downloaded_path, target_dir / downloaded_path.name)

    _extract_archives(target_dir)
    return _tabular_files(target_dir)


def _import_tabular_files(
    files: Iterable[Path],
    *,
    source_name: str,
    data_kind: str,
    source_dataset: str,
    source_date: str = "",
    max_rows_per_file: int | None = None,
    source_url: str = "",
    license_or_terms: str = "",
    access_mode: str = "dataset_download",
    notes: str = "",
) -> SourceImportResult:
    files = list(files)
    if not files:
        return SourceImportResult(
            source_name=source_name,
            source_type="real",
            data_kind=data_kind,
            status="no_file",
            message="Aucun fichier tabulaire exploitable trouvé.",
        )

    normalized_frames: list[pd.DataFrame] = []
    errors: list[str] = []

    for file in files:
        try:
            frame = adapt_file_to_autovalue(
                file,
                source_name=source_name,
                data_kind=data_kind,
                source_dataset=source_dataset,
                source_date=source_date,
                max_rows=max_rows_per_file,
                save_normalized=True,
            )
            if not frame.empty:
                normalized_frames.append(frame)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{file.name}: {exc}")

    if not normalized_frames:
        return SourceImportResult(
            source_name=source_name,
            source_type="real",
            data_kind=data_kind,
            status="failed",
            files_found=len(files),
            message=" | ".join(errors)[:2000],
        )

    merged = pd.concat(normalized_frames, ignore_index=True)
    before = len(merged)

    imported = import_dataframe(
        merged,
        source_type="real",
        data_kind=data_kind,
        source_file=";".join(str(path) for path in files[:10]),
        dataset_or_endpoint=source_dataset,
        access_mode=access_mode,
        source_url=source_url,
        license_or_terms=license_or_terms,
        notes=notes,
    )

    return SourceImportResult(
        source_name=source_name,
        source_type="real",
        data_kind=data_kind,
        status="success" if imported else "empty_after_cleaning",
        files_found=len(files),
        rows_normalized=before,
        rows_imported=imported,
        message=" | ".join(errors)[:2000],
    )


def import_datagouv_leboncoin_historical(
    *,
    max_rows_per_file: int | None = None,
) -> SourceImportResult:
    source_name = "DATA_GOUV_LEBONCOIN_MONTPELLIER_2016"
    try:
        download_datagouv_dataset(
            DATA_GOUV_LEBONCOIN_HISTORICAL_API,
            target_name="datagouv_leboncoin_montpellier_2016",
        )
        directory = EXTERNAL_DIR / "datagouv_leboncoin_montpellier_2016"
        files = _tabular_files(directory)
        return _import_tabular_files(
            files,
            source_name=source_name,
            data_kind="historical",
            source_dataset="data.gouv.fr - Analysis of Used Car Listings Posted to Leboncoin.com",
            source_date="2016-04-07/2016-05-24",
            max_rows_per_file=max_rows_per_file,
            source_url="https://www.data.gouv.fr/datasets/analysis-of-used-car-listings-posted-to-leboncoin-com",
            license_or_terms="Licence non spécifiée sur la fiche data.gouv.fr ; vérifier avant réutilisation publique/commerciale.",
            access_mode="open_dataset_download",
            notes="Jeu historique local Montpellier, utile pour tester l'ingestion de vraies annonces mais pas pour estimer le marché actuel.",
        )
    except Exception as exc:  # noqa: BLE001
        return SourceImportResult(
            source_name=source_name,
            source_type="real",
            data_kind="historical",
            status="failed",
            message=str(exc),
        )



def import_zenodo_autoscout24_france(
    *,
    max_rows: int | None = None,
) -> SourceImportResult:
    """Download and import the France slice of a public Zenodo AutoScout24 snapshot.

    The referenced record describes roughly 120k listings across multiple European
    markets and includes a country code field. Only French rows are imported when
    that field is present, preventing cross-country price contamination.
    """

    source_name = "ZENODO_AUTOSCOUT24_FRANCE_2025_11_08"
    target_dir = EXTERNAL_DIR / "zenodo_autoscout24_20251108"
    target_dir.mkdir(parents=True, exist_ok=True)

    try:
        response = requests.get(ZENODO_AUTOSCOUT24_RECORD_API, timeout=60)
        response.raise_for_status()
        metadata = response.json()

        files_meta = metadata.get("files", [])
        csv_meta = [
            item
            for item in files_meta
            if str(item.get("key") or item.get("filename") or "").lower().endswith(".csv")
        ]
        if not csv_meta:
            raise RuntimeError("Aucun fichier CSV trouvé dans le record Zenodo.")

        item = max(csv_meta, key=lambda value: int(value.get("size") or 0))
        filename = item.get("key") or item.get("filename") or "autoscout24_dataset_20251108.csv"
        links = item.get("links") or {}
        file_url = links.get("content") or links.get("self")
        if not file_url:
            raise RuntimeError("Lien de téléchargement Zenodo introuvable.")

        destination = target_dir / _safe_filename(filename, "autoscout24_dataset_20251108.csv")
        if not destination.exists() or destination.stat().st_size == 0:
            _download_file(file_url, destination, timeout=300)

        raw = read_tabular_file(destination)
        if raw.empty:
            raise RuntimeError("Le fichier Zenodo téléchargé est vide.")

        country_column = None
        for column in raw.columns:
            if normalize_colname(column) in {"country", "country_code", "countrycode", "pays"}:
                country_column = column
                break

        if country_column is not None:
            country = raw[country_column].fillna("").astype(str).str.strip().str.lower()
            france_mask = country.isin({"fr", "fra", "france", "français", "francais"})
            if france_mask.any():
                raw = raw[france_mask].copy()
            else:
                return SourceImportResult(
                    source_name=source_name,
                    source_type="real",
                    data_kind="historical",
                    status="no_french_rows",
                    files_found=1,
                    message=(
                        f"La colonne pays '{country_column}' a été détectée mais aucune ligne France "
                        "n'a été trouvée. Import annulé pour éviter de mélanger des marchés nationaux."
                    ),
                )

        if max_rows is not None:
            raw = raw.head(max_rows).copy()

        normalized = adapt_real_dataframe(
            raw,
            source_name=source_name,
            data_kind="historical",
            source_dataset="Zenodo 17643343 - AutoScout24 snapshot",
            source_date="2025-11-08",
        )

        license_meta = (metadata.get("metadata") or {}).get("license")
        if isinstance(license_meta, dict):
            license_text = str(license_meta.get("id") or license_meta.get("title") or "")
        else:
            license_text = str(license_meta or "")

        imported = import_dataframe(
            normalized,
            source_type="real",
            data_kind="historical",
            source_file=str(destination),
            dataset_or_endpoint="Zenodo record 17643343",
            access_mode="open_dataset_download",
            source_url="https://zenodo.org/doi/10.5281/zenodo.17643343",
            license_or_terms=license_text or "Vérifier la licence sur le record Zenodo avant réutilisation publique/commerciale.",
            notes=(
                "Snapshot AutoScout24 du 8 novembre 2025. Seules les lignes France sont importées "
                "lorsqu'une colonne pays est disponible. Données historiques, pas live 2026."
            ),
        )

        return SourceImportResult(
            source_name=source_name,
            source_type="real",
            data_kind="historical",
            status="success" if imported else "empty_after_cleaning",
            files_found=1,
            rows_normalized=len(normalized),
            rows_imported=imported,
            message=f"Lignes brutes retenues avant normalisation : {len(raw)}",
        )
    except Exception as exc:  # noqa: BLE001
        return SourceImportResult(
            source_name=source_name,
            source_type="real",
            data_kind="historical",
            status="failed",
            message=str(exc),
        )

def import_kaggle_french_datasets(
    *,
    max_rows_per_file: int | None = None,
) -> list[SourceImportResult]:
    results: list[SourceImportResult] = []

    metadata = {
        "kaggle_french_second_hand": {
            "source_name": "KAGGLE_FRENCH_SECOND_HAND_CARS",
            "source_date": "",
            "source_url": "https://www.kaggle.com/datasets/spicemix/french-second-hand-car",
            "notes": "Annonces d'occasion françaises réelles historiques ; date exacte et licence à vérifier sur la fiche Kaggle.",
        },
        "kaggle_lacentrale_historical": {
            "source_name": "KAGGLE_LACENTRALE_HISTORICAL",
            "source_date": "",
            "source_url": "https://www.kaggle.com/datasets/bozzabb/data-of-second-hand-vehicles",
            "notes": "Jeu historique annoncé comme issu de La Centrale ; ne pas le confondre avec des prix live actuels.",
        },
    }

    for key, handle in KAGGLE_DATASETS.items():
        info = metadata.get(key, {})
        source_name = info.get("source_name", key.upper())
        try:
            files = download_kaggle_dataset(handle, target_name=key)
            result = _import_tabular_files(
                files,
                source_name=source_name,
                data_kind="historical",
                source_dataset=f"Kaggle dataset: {handle}",
                source_date=info.get("source_date", ""),
                max_rows_per_file=max_rows_per_file,
                source_url=info.get("source_url", ""),
                license_or_terms="Respecter la licence et les conditions indiquées sur la fiche Kaggle du jeu de données.",
                access_mode="kagglehub_public_dataset",
                notes=info.get("notes", ""),
            )
            results.append(result)
        except Exception as exc:  # noqa: BLE001
            results.append(
                SourceImportResult(
                    source_name=source_name,
                    source_type="real",
                    data_kind="historical",
                    status="failed",
                    message=str(exc),
                )
            )

    return results


def import_inbox_files(
    *,
    max_rows_per_file: int | None = None,
) -> list[SourceImportResult]:
    ensure_directories()
    results: list[SourceImportResult] = []

    for path in _tabular_files(INBOX_DIR):
        source_name = f"INBOX_{_safe_filename(path.stem).upper()}"
        result = _import_tabular_files(
            [path],
            source_name=source_name,
            data_kind="manual",
            source_dataset=f"User inbox file: {path.name}",
            max_rows_per_file=max_rows_per_file,
            access_mode="manual_file_drop",
            notes="Fichier ajouté manuellement dans data/inbox. Vérifier l'origine et les droits de réutilisation.",
        )
        results.append(result)

    return results


def write_import_report(results: Iterable[SourceImportResult]) -> Path:
    ensure_directories()
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "results": [asdict(result) for result in results],
    }
    path = NORMALIZED_DIR / "real_sources_import_report.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
