from __future__ import annotations
import json
import pandas as pd
from .config import EXPORT_DIR, ensure_directories
from .database import get_connection, initialize_database

def export_powerbi() -> list[str]:
    ensure_directories()
    initialize_database()
    exported = []
    with get_connection() as conn:
        tables = [
            "fact_annonce", "dim_marque", "dim_modele", "dim_generation",
            "dim_motorisation", "dim_version", "fact_historique_prix",
            "fact_analyse_achat", "source_registry", "import_log",
        ]
        for table in tables:
            df = pd.read_sql_query(f"SELECT * FROM {table}", conn)
            path = EXPORT_DIR / f"{table}.csv"
            df.to_csv(path, index=False, encoding="utf-8-sig")
            exported.append(str(path))

        ademe = pd.read_sql_query(
            "SELECT imported_at, source_url, raw_json FROM ademe_vehicle_reference", conn
        )
        if not ademe.empty:
            records = [json.loads(v) for v in ademe["raw_json"]]
            flat = pd.json_normalize(records)
            path = EXPORT_DIR / "ademe_vehicle_reference.csv"
            flat.to_csv(path, index=False, encoding="utf-8-sig")
            exported.append(str(path))
    return exported

if __name__ == "__main__":
    print("\n".join(export_powerbi()))
