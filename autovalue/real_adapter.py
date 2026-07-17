from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd

from .config import NORMALIZED_DIR, REQUIRED_LISTING_COLUMNS, OPTIONAL_LISTING_COLUMNS, ensure_directories


COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "id_annonce": (
        "id_annonce", "listing_id", "ad_id", "annonce_id", "id", "reference",
        "reference_id", "vehicle_id", "offer_id", "uuid",
    ),
    "marque": (
        "marque", "brand", "make", "manufacturer", "constructeur",
        "vehicle_make", "model1", "modell",
    ),
    "modele": (
        "modele", "modèle", "model", "model2", "car_model",
        "vehicle_model", "model_name",
    ),
    "generation": (
        "generation", "génération", "series", "serie", "série",
        "phase", "model_generation",
    ),
    "annee": (
        "annee", "année", "year", "model_year", "registration_year",
        "first_registration_year", "year_of_registration",
        "mise_en_circulation_annee",
    ),
    "motorisation": (
        "motorisation", "engine", "engine_name", "engine_type", "motor",
        "version_engine", "engine_description", "variant_engine",
    ),
    "carburant": (
        "carburant", "fuel", "fuel_type", "energy", "energie", "énergie",
        "motorisation_type",
    ),
    "puissance_ch": (
        "puissance_ch", "power_hp", "hp", "horsepower", "HorseP", "power",
        "din_power", "puissance", "engine_power", "cv_din",
    ),
    "boite": (
        "boite", "boîte", "transmission", "gearbox", "Gearbox_auto",
        "gear_box", "transmission_type",
    ),
    "finition": (
        "finition", "trim", "version", "variant", "grade",
        "equipment_level",
    ),
    "kilometrage": (
        "kilometrage", "kilométrage", "mileage", "km", "kms",
        "kilometers", "kilometres", "kilomètres", "odometer", "distance",
    ),
    "prix": (
        "prix", "price", "selling_price", "asking_price", "price_eur",
        "amount", "cost",
    ),
    "ville": (
        "ville", "city", "town", "location_city", "locality",
    ),
    "departement": (
        "departement", "département", "department", "dept", "dep",
        "postal_code", "postcode", "zip", "zipcode",
        "location_postal_code",
    ),
    "type_vendeur": (
        "type_vendeur", "seller_type", "vendor_type", "seller",
        "professional", "is_professional",
    ),
    "url": (
        "url", "link", "href", "listing_url", "ad_url", "offer_url",
    ),
    "date_collecte": (
        "date_collecte", "collected_at", "scraped_at", "retrieved_at",
        "crawl_date", "scrape_date",
    ),
    "date_publication": (
        "date_publication", "published_at", "publication_date",
        "posted_at", "created_at", "date_posted",
    ),
    "garantie_mois": (
        "garantie_mois", "warranty_months", "warranty_month",
        "warranty", "garantie",
    ),
    "nombre_proprietaires": (
        "nombre_proprietaires", "owners", "owner_count",
        "number_of_owners",
    ),
    "historique_entretien": (
        "historique_entretien", "service_history",
        "maintenance_history",
    ),
    "controle_technique": (
        "controle_technique", "technical_inspection", "inspection", "CT",
    ),
}

TITLE_ALIASES = (
    "title", "titre", "name", "nom", "vehicle", "vehicle_name", "car_name", "libelle", "libellé",
    "description", "designation", "désignation", "full_name", "model_full_name",
)

KNOWN_BRANDS = [
    "Alfa Romeo", "Aston Martin", "Land Rover", "Mercedes-Benz", "Mercedes Benz",
    "DS Automobiles", "Rolls-Royce", "Great Wall", "Lynk & Co", "Cupra", "Abarth",
    "Audi", "BMW", "Citroën", "Citroen", "Dacia", "Fiat", "Ford", "Honda", "Hyundai",
    "Jaguar", "Jeep", "Kia", "Lancia", "Lexus", "Mazda", "Mini", "Mitsubishi", "Nissan",
    "Opel", "Peugeot", "Porsche", "Renault", "Seat", "Skoda", "Smart", "Subaru", "Suzuki",
    "Tesla", "Toyota", "Volkswagen", "Volvo", "Chevrolet", "Chrysler", "Dodge", "Infiniti",
    "Maserati", "Saab", "SsangYong", "MG", "BYD", "Polestar", "Genesis", "Alpine",
]

FUEL_PATTERNS = {
    "Diesel": ("diesel", "gazole", "gasoil", "bluehdi", "dci", "tdi", "hdi", "cdti", "crdi"),
    "Essence": ("essence", "petrol", "gasoline", "tsi", "tce", "puretech", "tfsi", "ecoboost"),
    "Électrique": ("electric", "électrique", "electrique", "bev", "ev"),
    "Hybride rechargeable": ("plug-in hybrid", "plug in hybrid", "phev", "hybride rechargeable"),
    "Hybride": ("hybrid", "hybride", "mhev", "hev"),
    "GPL": ("gpl", "lpg"),
    "E85": ("e85", "éthanol", "ethanol", "flexfuel", "flex fuel"),
}

GEARBOX_PATTERNS = {
    "Automatique": ("automatic", "automatique", "auto", "dsg", "edc", "eat6", "eat8", "bva", "cvt"),
    "Manuelle": ("manual", "manuelle", "bvm"),
}


def normalize_colname(name: object) -> str:
    text = str(name).strip().lower()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text


def _normalized_lookup(columns: Iterable[object]) -> dict[str, str]:
    return {normalize_colname(column): str(column) for column in columns}


def _find_column(df: pd.DataFrame, aliases: Iterable[str]) -> str | None:
    lookup = _normalized_lookup(df.columns)
    for alias in aliases:
        key = normalize_colname(alias)
        if key in lookup:
            return lookup[key]

    # Fuzzy fallback: exact token inclusion, only for aliases long enough to avoid accidents.
    for alias in aliases:
        key = normalize_colname(alias)
        if len(key) < 4:
            continue
        for normalized, original in lookup.items():
            if normalized == key or normalized.endswith(f"_{key}") or normalized.startswith(f"{key}_"):
                return original
    return None


def _series_or_empty(df: pd.DataFrame, aliases: Iterable[str]) -> pd.Series:
    column = _find_column(df, aliases)
    if column is None:
        return pd.Series([np.nan] * len(df), index=df.index, dtype="object")
    return df[column]


def _parse_numeric(value: Any) -> float | None:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    if isinstance(value, (int, float, np.integer, np.floating)):
        return float(value)

    text = str(value).strip().lower()
    if not text:
        return None

    # Remove currencies, units, non-breaking spaces and normal spaces.
    text = text.replace("\u202f", " ").replace("\xa0", " ")
    text = re.sub(r"(?i)(eur|euro|euros|€|km|kms|kilometers|kilometres|kilomètres|miles|mi|ch|cv|hp)", "", text)
    text = text.strip()

    # Keep digits, separators and minus sign.
    text = re.sub(r"[^0-9,.-]", "", text)
    if not text:
        return None

    # If both comma and dot exist, infer decimal separator from last occurrence.
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        parts = text.split(",")
        if len(parts[-1]) in {1, 2} and len(parts) == 2:
            text = text.replace(",", ".")
        else:
            text = text.replace(",", "")
    elif text.count(".") > 1:
        text = text.replace(".", "")
    elif "." in text:
        left, right = text.rsplit(".", 1)
        if len(right) == 3 and left.replace("-", "").isdigit():
            text = left + right

    try:
        return float(text)
    except ValueError:
        return None


def _parse_year(value: Any, fallback_text: str = "") -> int | None:
    numeric = _parse_numeric(value)
    if numeric is not None:
        year = int(numeric)
        if 1950 <= year <= datetime.now().year + 1:
            return year

    for text in (str(value or ""), fallback_text):
        match = re.search(r"\b(19[5-9]\d|20[0-3]\d)\b", text)
        if match:
            year = int(match.group(1))
            if year <= datetime.now().year + 1:
                return year
    return None


def _parse_power(value: Any, fallback_text: str = "") -> int | None:
    numeric = _parse_numeric(value)
    if numeric is not None and 20 <= numeric <= 2000:
        return int(round(numeric))

    text = f"{value or ''} {fallback_text}".lower()
    hp = re.search(r"\b(\d{2,4})\s*(?:ch|cv|hp)\b", text)
    if hp:
        return int(hp.group(1))

    kw = re.search(r"\b(\d{2,4}(?:[.,]\d+)?)\s*kw\b", text)
    if kw:
        return int(round(float(kw.group(1).replace(",", ".")) * 1.35962))
    return None


def _normalize_fuel(value: Any, fallback_text: str = "") -> str:
    text = f"{value or ''} {fallback_text}".strip().lower()
    for normalized, patterns in FUEL_PATTERNS.items():
        if any(pattern in text for pattern in patterns):
            return normalized
    return str(value or "").strip().title()


def _normalize_gearbox(value: Any, fallback_text: str = "") -> str:
    if value is None or pd.isna(value):
        value_text = ""
    else:
        value_text = str(value).strip()

    # Dataset La Centrale : 0 = manuelle, 1 = automatique.
    if value_text in {"0", "0.0"}:
        return "Manuelle"
    if value_text in {"1", "1.0"}:
        return "Automatique"

    text = f"{value_text} {fallback_text}".strip().lower()
    for normalized, patterns in GEARBOX_PATTERNS.items():
        if any(
            re.search(rf"\b{re.escape(pattern)}\b", text)
            for pattern in patterns
        ):
            return normalized
    return value_text.title()


def _extract_brand_and_model(title: str) -> tuple[str, str]:
    clean = re.sub(r"\s+", " ", str(title or "")).strip()
    if not clean:
        return "", ""

    lower = clean.lower()
    for brand in sorted(KNOWN_BRANDS, key=len, reverse=True):
        pattern = re.escape(brand.lower())
        match = re.search(rf"(?:^|\b){pattern}(?:\b|$)", lower)
        if not match:
            continue

        after = clean[match.end():].strip(" -|:/,")
        # Stop model parsing at year, fuel, power, mileage or obvious trim separators.
        stop = re.search(
            r"\b(?:19[5-9]\d|20[0-3]\d|diesel|essence|hybride|electric|électrique|"
            r"\d{2,4}\s*(?:ch|cv|hp|kw)|\d[.,]\d(?:\s*(?:l|litre))?|"
            r"bluehdi|hdi|dci|tdi|tsi|tce|tfsi|puretech|ecoboost|cdti|crdi)\b",
            after,
            flags=re.IGNORECASE,
        )
        model_text = after[: stop.start()].strip() if stop else after
        model_tokens = re.findall(r"[A-Za-zÀ-ÿ0-9][A-Za-zÀ-ÿ0-9+.-]*", model_text)
        model = " ".join(model_tokens[:3]).strip()
        return brand.replace("Mercedes Benz", "Mercedes-Benz"), model

    tokens = re.findall(r"[A-Za-zÀ-ÿ0-9][A-Za-zÀ-ÿ0-9+.-]*", clean)
    if not tokens:
        return "", ""
    return tokens[0], " ".join(tokens[1:3])


def _department_from_value(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""

    # French postcode -> department, including Corsica heuristic.
    digits = re.sub(r"\D", "", text)
    if len(digits) >= 5:
        postcode = digits[:5]
        if postcode.startswith("20"):
            return "2A/2B"
        return postcode[:2]
    if len(digits) in {1, 2, 3}:
        return digits.zfill(2)
    return text


def _stable_id(source_name: str, raw: dict[str, Any], index: int) -> str:
    payload = json.dumps(raw, sort_keys=True, ensure_ascii=False, default=str)
    digest = hashlib.sha1(f"{source_name}|{payload}|{index}".encode("utf-8")).hexdigest()
    return digest[:24]


def read_tabular_file(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()

    if suffix in {".json", ".jsonl", ".ndjson"}:
        try:
            return pd.read_json(path, lines=suffix in {".jsonl", ".ndjson"})
        except ValueError:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return pd.json_normalize(data)
            if isinstance(data, dict):
                for key in ("results", "items", "ads", "listings", "data"):
                    if isinstance(data.get(key), list):
                        return pd.json_normalize(data[key])
                return pd.json_normalize([data])
            raise

    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path)

    encodings = ("utf-8-sig", "utf-8", "latin-1", "cp1252")
    last_error: Exception | None = None
    for encoding in encodings:
        try:
            return pd.read_csv(path, sep=None, engine="python", encoding=encoding)
        except Exception as exc:  # noqa: BLE001
            last_error = exc
    raise RuntimeError(f"Impossible de lire {path}: {last_error}")



def _extract_model_and_generation(model_value: Any) -> tuple[str, str]:
    text = "" if value_is_missing(model_value) else str(model_value).strip()
    if not text:
        return "", ""

    match = re.match(r"^(.*?)\s*\(([^)]+)\)\s*$", text)
    if match:
        return match.group(1).strip(), match.group(2).strip()

    return text, ""


def value_is_missing(value: Any) -> bool:
    return value is None or pd.isna(value)


def adapt_kaggle_lacentrale_dataframe(
    df: pd.DataFrame,
    *,
    source_name: str,
    data_kind: str = "historical",
    source_dataset: str = "",
    source_date: str = "",
    max_rows: int | None = None,
) -> pd.DataFrame:
    """Adaptateur dédié au dataset bozzabb/data-of-second-hand-vehicles."""

    if max_rows is not None:
        df = df.head(max_rows).copy()
    else:
        df = df.copy()

    if df.empty:
        return pd.DataFrame(
            columns=REQUIRED_LISTING_COLUMNS + OPTIONAL_LISTING_COLUMNS
        )

    lookup = _normalized_lookup(df.columns)

    # Le fichier réel utilise model1 (chiffre 1).
    brand_column = lookup.get("model1") or lookup.get("modell")
    model_column = lookup.get("model2")

    if brand_column is None or model_column is None:
        raise ValueError(
            "Colonnes La Centrale introuvables. Colonnes détectées : "
            + ", ".join(sorted(lookup))
        )

    def get_value(row: pd.Series, normalized_name: str) -> Any:
        column = lookup.get(normalized_name)
        return None if column is None else row.get(column)

    output_rows: list[dict[str, Any]] = []
    collected_at = datetime.now().isoformat(timespec="seconds")

    for position, (_, raw_row) in enumerate(df.iterrows()):
        raw = raw_row.to_dict()

        brand_value = raw_row.get(brand_column)
        model_value = raw_row.get(model_column)
        version_value = get_value(raw_row, "version")

        brand = (
            ""
            if value_is_missing(brand_value)
            else str(brand_value).strip()
        )
        model, generation = _extract_model_and_generation(model_value)
        version_text = (
            ""
            if value_is_missing(version_value)
            else str(version_value).strip()
        )

        year = _parse_year(get_value(raw_row, "year"), version_text)
        price = _parse_numeric(get_value(raw_row, "price"))
        mileage = _parse_numeric(get_value(raw_row, "km"))
        power = _parse_power(get_value(raw_row, "horsep"), version_text)
        fuel = _normalize_fuel(get_value(raw_row, "fuel"), version_text)
        gearbox = _normalize_gearbox(
            get_value(raw_row, "gearbox_auto"),
            version_text,
        )

        source_id = get_value(raw_row, "id_index")
        if value_is_missing(source_id) or not str(source_id).strip():
            listing_id = _stable_id(source_name, raw, position)
        else:
            listing_id = f"LACENTRALE_HIST_{str(source_id).strip()}"

        warranty = _parse_numeric(get_value(raw_row, "warranty_month"))
        inspection = _parse_numeric(get_value(raw_row, "ct"))

        output_rows.append(
            {
                "source": source_name,
                "id_annonce": listing_id,
                "marque": brand,
                "modele": model,
                "generation": generation,
                "annee": year,
                "motorisation": version_text,
                "carburant": fuel,
                "puissance_ch": power,
                "boite": gearbox,
                "finition": "",
                "kilometrage": (
                    None if mileage is None else int(round(mileage))
                ),
                "prix": price,
                "ville": "",
                "departement": _department_from_value(
                    get_value(raw_row, "dep")
                ),
                "type_vendeur": "",
                "url": "",
                "date_collecte": collected_at,
                "date_publication": "",
                "garantie_mois": (
                    np.nan if warranty is None else int(round(warranty))
                ),
                "nombre_proprietaires": np.nan,
                "historique_entretien": np.nan,
                "controle_technique": (
                    np.nan if inspection is None else inspection
                ),
                "data_kind": data_kind,
                "source_dataset": source_dataset,
                "source_date": source_date,
                "raw_json": json.dumps(
                    raw,
                    ensure_ascii=False,
                    default=str,
                ),
            }
        )

    return pd.DataFrame(output_rows)

def adapt_real_dataframe(
    df: pd.DataFrame,
    *,
    source_name: str,
    data_kind: str = "historical",
    source_dataset: str = "",
    source_date: str = "",
    max_rows: int | None = None,
) -> pd.DataFrame:
    if source_name == "KAGGLE_LACENTRALE_HISTORICAL":
        return adapt_kaggle_lacentrale_dataframe(
            df,
            source_name=source_name,
            data_kind=data_kind,
            source_dataset=source_dataset,
            source_date=source_date,
            max_rows=max_rows,
        )

    if max_rows is not None:
        df = df.head(max_rows).copy()
    else:
        df = df.copy()

    if df.empty:
        return pd.DataFrame(columns=REQUIRED_LISTING_COLUMNS + OPTIONAL_LISTING_COLUMNS)

    title_column = _find_column(df, TITLE_ALIASES)
    titles = (
        df[title_column].fillna("").astype(str)
        if title_column is not None
        else pd.Series([""] * len(df), index=df.index)
    )

    canonical: dict[str, pd.Series] = {}
    for field, aliases in COLUMN_ALIASES.items():
        canonical[field] = _series_or_empty(df, aliases)

    output_rows: list[dict[str, Any]] = []
    collected_at = datetime.now().isoformat(timespec="seconds")

    for position, (index, raw_row) in enumerate(df.iterrows()):
        raw = raw_row.to_dict()
        title = str(titles.loc[index] if index in titles.index else "")

        brand_value = canonical["marque"].loc[index]
        model_value = canonical["modele"].loc[index]
        brand = "" if pd.isna(brand_value) else str(brand_value).strip()
        model = "" if pd.isna(model_value) else str(model_value).strip()

        if not brand or not model:
            parsed_brand, parsed_model = _extract_brand_and_model(title)
            brand = brand or parsed_brand
            model = model or parsed_model

        id_value = canonical["id_annonce"].loc[index]
        listing_id = "" if pd.isna(id_value) else str(id_value).strip()
        if not listing_id:
            listing_id = _stable_id(source_name, raw, position)

        year = _parse_year(canonical["annee"].loc[index], title)
        price = _parse_numeric(canonical["prix"].loc[index])
        mileage = _parse_numeric(canonical["kilometrage"].loc[index])

        engine_value = canonical["motorisation"].loc[index]
        engine = "" if pd.isna(engine_value) else str(engine_value).strip()
        fuel = _normalize_fuel(canonical["carburant"].loc[index], f"{title} {engine}")
        power = _parse_power(canonical["puissance_ch"].loc[index], f"{title} {engine}")
        gearbox = _normalize_gearbox(canonical["boite"].loc[index], title)

        generation_value = canonical["generation"].loc[index]
        trim_value = canonical["finition"].loc[index]
        city_value = canonical["ville"].loc[index]
        department_value = canonical["departement"].loc[index]
        seller_value = canonical["type_vendeur"].loc[index]
        url_value = canonical["url"].loc[index]
        collect_value = canonical["date_collecte"].loc[index]
        publish_value = canonical["date_publication"].loc[index]

        output_rows.append({
            "source": source_name,
            "id_annonce": listing_id,
            "marque": brand,
            "modele": model,
            "generation": "" if pd.isna(generation_value) else str(generation_value).strip(),
            "annee": year,
            "motorisation": engine,
            "carburant": fuel,
            "puissance_ch": power,
            "boite": gearbox,
            "finition": "" if pd.isna(trim_value) else str(trim_value).strip(),
            "kilometrage": None if mileage is None else int(round(mileage)),
            "prix": price,
            "ville": "" if pd.isna(city_value) else str(city_value).strip(),
            "departement": _department_from_value(department_value),
            "type_vendeur": "" if pd.isna(seller_value) else str(seller_value).strip(),
            "url": "" if pd.isna(url_value) else str(url_value).strip(),
            "date_collecte": collected_at if pd.isna(collect_value) or not str(collect_value).strip() else str(collect_value),
            "date_publication": "" if pd.isna(publish_value) else str(publish_value),
            "garantie_mois": np.nan,
            "nombre_proprietaires": np.nan,
            "historique_entretien": np.nan,
            "controle_technique": np.nan,
            "data_kind": data_kind,
            "source_dataset": source_dataset,
            "source_date": source_date,
            "raw_json": json.dumps(raw, ensure_ascii=False, default=str),
        })

    out = pd.DataFrame(output_rows)
    return out


def adapt_file_to_autovalue(
    path: Path,
    *,
    source_name: str,
    data_kind: str = "historical",
    source_dataset: str = "",
    source_date: str = "",
    max_rows: int | None = None,
    save_normalized: bool = True,
) -> pd.DataFrame:
    ensure_directories()
    df = read_tabular_file(path)
    normalized = adapt_real_dataframe(
        df,
        source_name=source_name,
        data_kind=data_kind,
        source_dataset=source_dataset,
        source_date=source_date,
        max_rows=max_rows,
    )

    if save_normalized:
        safe_source = re.sub(r"[^A-Za-z0-9_-]+", "_", source_name).strip("_").lower()
        out_path = NORMALIZED_DIR / f"{safe_source}_{path.stem}_normalized.csv"
        normalized.to_csv(out_path, index=False, encoding="utf-8-sig")

    return normalized
