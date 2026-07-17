from __future__ import annotations

import argparse
import json

from autovalue.powerbi_export import export_powerbi
from autovalue.providers.piloterr_leboncoin import fetch_normalize_and_import


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Récupère des annonces Leboncoin récentes via l'API tierce Piloterr."
    )
    parser.add_argument(
        "--search-url",
        required=True,
        help="URL complète d'une recherche automobile Leboncoin déjà configurée dans ton navigateur.",
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=1,
        choices=range(1, 21),
        metavar="1-20",
        help="Nombre de pages/API calls. Par défaut 1 pour éviter de consommer trop de crédits.",
    )
    args = parser.parse_args()

    result = fetch_normalize_and_import(
        args.search_url,
        pages=args.pages,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    exported = export_powerbi()
    print(f"{len(exported)} export(s) Power BI mis à jour.")
    return 0 if result.get("rows_imported", 0) > 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
