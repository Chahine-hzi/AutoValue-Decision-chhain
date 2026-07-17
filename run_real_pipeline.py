from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path

import pandas as pd

from autovalue.config import (
    DB_PATH,
    REAL_LISTINGS_PATH,
    DATA_DIR,
    ensure_directories,
)
from autovalue.database import get_connection, initialize_database, reset_database
from autovalue.importer import import_listings
from autovalue.powerbi_export import export_powerbi
from autovalue.public_data import download_and_load_ademe, download_sdes_reference_files
from autovalue.real_sources import (
    SourceImportResult,
    import_datagouv_leboncoin_historical,
    import_inbox_files,
    import_kaggle_french_datasets,
    import_zenodo_autoscout24_france,
    write_import_report,
)


def file_has_data(path: Path) -> bool:
    if not path.exists() or path.stat().st_size == 0:
        return False
    try:
        return not pd.read_csv(path, nrows=1).empty
    except Exception:
        return False


def backup_database() -> Path | None:
    if not DB_PATH.exists():
        return None
    backup_dir = DATA_DIR / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    destination = backup_dir / f"autovalue_before_real_{timestamp}.db"
    shutil.copy2(DB_PATH, destination)
    return destination


def _result_from_manual(source_name: str, imported: int, message: str = "") -> SourceImportResult:
    return SourceImportResult(
        source_name=source_name,
        source_type="real",
        data_kind="manual",
        status="success" if imported else "empty_after_cleaning",
        files_found=1,
        rows_normalized=imported,
        rows_imported=imported,
        message=message,
    )


def print_result(result: SourceImportResult) -> None:
    marker = "OK" if result.status == "success" else "INFO" if result.status in {"no_file", "empty_after_cleaning"} else "WARN"
    print(
        f"[{marker}] {result.source_name}: status={result.status}, "
        f"fichiers={result.files_found}, normalisées={result.rows_normalized}, "
        f"importées={result.rows_imported}"
    )
    if result.message:
        print(f"       {result.message[:500]}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Alimente AutoValue Decision avec des données réelles uniquement."
    )
    parser.add_argument("--no-reset", action="store_true", help="Conserve la base existante et ajoute les nouvelles données.")
    parser.add_argument("--skip-kaggle", action="store_true", help="Ignore les jeux historiques français Kaggle.")
    parser.add_argument("--skip-zenodo", action="store_true", help="Ignore le snapshot AutoScout24 européen Zenodo filtré sur la France.")
    parser.add_argument("--skip-datagouv", action="store_true", help="Ignore le petit jeu Leboncoin historique data.gouv.fr.")
    parser.add_argument("--skip-ademe", action="store_true", help="Ignore la base technique ADEME.")
    parser.add_argument("--skip-sdes", action="store_true", help="Ignore les fichiers de volumes d'immatriculations SDES.")
    parser.add_argument(
        "--max-rows-per-file",
        type=int,
        default=None,
        help="Limite facultative pour tester les gros jeux externes.",
    )
    args = parser.parse_args()

    ensure_directories()
    print("=" * 76)
    print("AUTOVALUE DECISION — PHASE DONNÉES RÉELLES V2")
    print("=" * 76)

    if args.no_reset:
        initialize_database()
        print("[OK] Base existante conservée.")
    else:
        backup = backup_database()
        if backup:
            print(f"[OK] Sauvegarde de l'ancienne base : {backup}")
        reset_database(DB_PATH)
        print(f"[OK] Nouvelle base réelle créée : {DB_PATH}")

    results: list[SourceImportResult] = []

    # 1) CSV réel standard de la V1, s'il a été rempli.
    if file_has_data(REAL_LISTINGS_PATH):
        try:
            imported = import_listings(
                REAL_LISTINGS_PATH,
                "real",
                data_kind="manual",
                dataset_or_endpoint="data/raw/annonces_reelles.csv",
                access_mode="manual_csv",
                notes="Annonces réelles fournies manuellement au format AutoValue standard.",
            )
            result = _result_from_manual("MANUAL_STANDARD_CSV", imported)
            results.append(result)
            print_result(result)
        except Exception as exc:
            result = SourceImportResult(
                source_name="MANUAL_STANDARD_CSV",
                source_type="real",
                data_kind="manual",
                status="failed",
                message=str(exc),
            )
            results.append(result)
            print_result(result)

    # 2) Tout fichier déposé dans data/inbox est adapté automatiquement.
    inbox_results = import_inbox_files(max_rows_per_file=args.max_rows_per_file)
    for result in inbox_results:
        results.append(result)
        print_result(result)

    # 3) Petit jeu historique réel data.gouv.fr.
    if not args.skip_datagouv:
        result = import_datagouv_leboncoin_historical(
            max_rows_per_file=args.max_rows_per_file
        )
        results.append(result)
        print_result(result)

    # 4) Snapshot AutoScout24 public sur Zenodo, filtré sur la France.
    if not args.skip_zenodo:
        result = import_zenodo_autoscout24_france(max_rows=args.max_rows_per_file)
        results.append(result)
        print_result(result)

    # 5) Deux jeux français historiques plus volumineux via KaggleHub.
    if not args.skip_kaggle:
        for result in import_kaggle_french_datasets(
            max_rows_per_file=args.max_rows_per_file
        ):
            results.append(result)
            print_result(result)

    # 6) Référentiel technique ADEME.
    if not args.skip_ademe:
        try:
            path, count = download_and_load_ademe()
            print(f"[OK] ADEME : {count:,} lignes techniques chargées depuis {path}".replace(",", " "))
        except Exception as exc:
            print(f"[WARN] ADEME non chargé : {exc}")

    # 7) Statistiques officielles du marché neuf/occasion SDES, conservées comme référence.
    if not args.skip_sdes:
        try:
            files = download_sdes_reference_files(max_files=10)
            print(f"[OK] SDES : {len(files)} fichier(s) de référence téléchargé(s).")
        except Exception as exc:
            print(f"[WARN] SDES non chargé : {exc}")

    report_path = write_import_report(results)
    print(f"[OK] Rapport d'import : {report_path}")

    exported = export_powerbi()
    print(f"[OK] {len(exported)} export(s) Power BI généré(s).")

    with get_connection() as conn:
        summary = pd.read_sql_query(
            """
            SELECT
                source_type,
                data_kind,
                source,
                COUNT(*) AS annonces,
                COUNT(DISTINCT marque) AS marques,
                COUNT(DISTINCT modele) AS modeles,
                MIN(annee) AS annee_min,
                MAX(annee) AS annee_max,
                ROUND(AVG(prix), 0) AS prix_moyen
            FROM fact_annonce
            GROUP BY source_type, data_kind, source
            ORDER BY annonces DESC
            """,
            conn,
        )
        total_real = conn.execute(
            "SELECT COUNT(*) FROM fact_annonce WHERE source_type='real'"
        ).fetchone()[0]
        total_demo = conn.execute(
            "SELECT COUNT(*) FROM fact_annonce WHERE source_type='demo'"
        ).fetchone()[0]

    print("\n--- COUVERTURE FINALE ---")
    print(f"Annonces réelles : {total_real:,}".replace(",", " "))
    print(f"Annonces synthétiques : {total_demo:,}".replace(",", " "))
    if not summary.empty:
        print(summary.to_string(index=False))

    if total_real == 0:
        print("\n[ATTENTION] Aucune annonce réelle n'a pu être importée.")
        print("Vérifie ta connexion Internet, KaggleHub, ou dépose un CSV/JSON/XLSX dans data/inbox.")
        return 2

    print("\nPhase réelle terminée.")
    print("Dashboard : streamlit run app.py")
    print("Pour du live Leboncoin via API : python fetch_live_leboncoin.py --search-url \"URL_DE_RECHERCHE\"")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
