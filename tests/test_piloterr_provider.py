import pandas as pd

from autovalue.providers.piloterr_leboncoin import (
    _find_best_record_list,
    _flatten_attributes,
)
from autovalue.real_adapter import adapt_real_dataframe


def test_piloterr_payload_detection_and_normalization():
    payload = {
        "meta": {"ok": True},
        "results": [
            {
                "id": "abc123",
                "title": "Peugeot 3008 1.5 BlueHDi 130 ch 2019",
                "price": "13 900 €",
                "link": "https://example.test/abc123",
                "location": {"city": "Lille", "zipcode": "59000"},
                "attributes": [
                    {"key": "mileage", "value": "120 000 km"},
                    {"key": "fuel_type", "value": "Diesel"},
                    {"key": "transmission", "value": "Manuelle"},
                ],
            },
            {
                "id": "abc124",
                "title": "Peugeot 3008 1.5 BlueHDi 130 ch 2020",
                "price": "14 500 €",
                "link": "https://example.test/abc124",
                "location": {"city": "Roubaix", "zipcode": "59100"},
                "attributes": [
                    {"key": "mileage", "value": "105 000 km"},
                    {"key": "fuel_type", "value": "Diesel"},
                    {"key": "transmission", "value": "Manuelle"},
                ],
            },
        ],
    }

    records = _find_best_record_list(payload)
    assert len(records) == 2

    flattened = [_flatten_attributes(record) for record in records]
    df = pd.DataFrame(flattened)
    adapted = adapt_real_dataframe(
        df,
        source_name="PILOTERR_LEBONCOIN_LIVE",
        data_kind="live",
        source_dataset="unit-test",
    )

    assert len(adapted) == 2
    assert adapted.iloc[0]["marque"] == "Peugeot"
    assert adapted.iloc[0]["modele"] == "3008"
    assert adapted.iloc[0]["kilometrage"] == 120000
    assert adapted.iloc[0]["prix"] == 13900
    assert adapted.iloc[0]["departement"] == "59"
