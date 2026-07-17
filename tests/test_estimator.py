from pathlib import Path

import pandas as pd

from autovalue.database import reset_database
from autovalue.estimator import VehicleQuery, estimate_vehicle
from autovalue.importer import import_listings
from autovalue.scoring import price_score


def test_price_score_market_price():
    assert price_score(10000, 10000) == 50.0


def test_price_score_below_market():
    assert price_score(9000, 10000) == 75.0


def test_end_to_end_real_fixture(tmp_path: Path):
    rows = []
    for index, (km, price) in enumerate(
        [(82000, 16000), (90000, 15500), (95000, 15000), (102000, 14500), (110000, 14000)],
        start=1,
    ):
        rows.append(
            {
                "source": "TEST_REAL_FIXTURE",
                "id_annonce": f"REAL-{index}",
                "marque": "Peugeot",
                "modele": "3008",
                "generation": "3008 II",
                "annee": 2020,
                "motorisation": "1.5 BlueHDi 130",
                "carburant": "Diesel",
                "puissance_ch": 130,
                "boite": "Manuelle",
                "finition": "Allure",
                "kilometrage": km,
                "prix": price,
                "ville": "Lille",
                "departement": "59",
                "type_vendeur": "Professionnel",
                "url": "",
                "data_kind": "manual",
                "source_dataset": "test fixture",
                "source_date": "2026-07-15",
                "raw_json": "{}",
            }
        )

    csv_path = tmp_path / "real_fixture.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    db_path = tmp_path / "test.db"
    reset_database(db_path)
    import_listings(csv_path, "real", data_kind="manual", db_path=db_path)

    result = estimate_vehicle(
        VehicleQuery(
            marque="Peugeot",
            modele="3008",
            generation="3008 II",
            annee=2020,
            motorisation="1.5 BlueHDi 130",
            puissance_ch=130,
            boite="Manuelle",
            finition="Allure",
            kilometrage=95000,
            prix_demande=14000,
            source_type="real",
            data_kind="manual",
        ),
        db_path=db_path,
    )

    assert result["nombre_comparables"] >= 3
    assert result["prix_estime"] > 0
    assert 0 <= result["score_opportunite"] <= 100
