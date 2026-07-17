from pathlib import Path

import pandas as pd

from autovalue.database import reset_database, get_connection
from autovalue.estimator import VehicleQuery, estimate_vehicle
from autovalue.importer import import_dataframe
from autovalue.real_adapter import adapt_real_dataframe


def test_adapter_recognizes_french_english_aliases():
    raw = pd.DataFrame(
        [
            {
                "title": "Peugeot 3008 1.5 BlueHDi 130 ch 2019",
                "price": "13 490 €",
                "mileage": "124 500 km",
                "fuel_type": "diesel",
                "transmission": "manual",
                "city": "Lille",
                "postal_code": "59000",
            }
        ]
    )

    adapted = adapt_real_dataframe(
        raw,
        source_name="TEST_REAL_SOURCE",
        data_kind="live",
        source_dataset="unit-test",
    )

    row = adapted.iloc[0]
    assert row["marque"] == "Peugeot"
    assert row["modele"] == "3008"
    assert row["annee"] == 2019
    assert row["prix"] == 13490
    assert row["kilometrage"] == 124500
    assert row["carburant"] == "Diesel"
    assert row["boite"] == "Manuelle"
    assert row["puissance_ch"] == 130
    assert row["departement"] == "59"
    assert row["data_kind"] == "live"


def test_import_provenance_and_data_kind_filter(tmp_path: Path):
    db_path = tmp_path / "test.db"
    reset_database(db_path)

    raw_live = pd.DataFrame(
        [
            {
                "title": f"Peugeot 3008 1.5 BlueHDi 130 ch 2019 annonce {i}",
                "price": 13000 + i * 100,
                "mileage": 100000 + i * 2000,
                "fuel_type": "diesel",
                "transmission": "manual",
                "id": f"live-{i}",
            }
            for i in range(8)
        ]
    )
    live = adapt_real_dataframe(
        raw_live,
        source_name="LIVE_TEST",
        data_kind="live",
        source_dataset="unit-test-live",
    )
    imported = import_dataframe(
        live,
        source_type="real",
        data_kind="live",
        dataset_or_endpoint="unit-test-live",
        db_path=db_path,
    )
    assert imported == 8

    raw_hist = raw_live.copy()
    raw_hist["id"] = [f"hist-{i}" for i in range(8)]
    raw_hist["price"] = 5000
    historical = adapt_real_dataframe(
        raw_hist,
        source_name="HIST_TEST",
        data_kind="historical",
        source_dataset="unit-test-historical",
    )
    import_dataframe(
        historical,
        source_type="real",
        data_kind="historical",
        dataset_or_endpoint="unit-test-historical",
        db_path=db_path,
    )

    result = estimate_vehicle(
        VehicleQuery(
            marque="Peugeot",
            modele="3008",
            annee=2019,
            motorisation="",
            puissance_ch=130,
            kilometrage=106000,
            prix_demande=12000,
            source_type="real",
            data_kind="live",
        ),
        db_path=db_path,
    )

    assert result["nombre_comparables"] >= 3
    assert result["prix_estime"] > 12000

    with get_connection(db_path) as conn:
        kinds = {
            row[0]
            for row in conn.execute("SELECT DISTINCT data_kind FROM fact_annonce").fetchall()
        }
        sources = conn.execute("SELECT COUNT(*) FROM source_registry").fetchone()[0]
    assert kinds == {"live", "historical"}
    assert sources == 2
