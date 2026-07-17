from __future__ import annotations

import argparse

from autovalue.config import DB_PATH
from autovalue.database import database_info, initialize_database
from autovalue.enrichment import run_enrichment


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--with-recalls",
        action="store_true",
        help="Télécharge aussi les rappels automobiles RappelConso.",
    )
    args = parser.parse_args()

    initialize_database(DB_PATH)
    print("Base :", database_info(DB_PATH))
    result = run_enrichment(
        db_path=DB_PATH,
        download_recalls=args.with_recalls,
    )

    print("\nMigration V3 terminée :")
    for key, value in result.items():
        print(f"- {key}: {value}")


if __name__ == "__main__":
    main()
