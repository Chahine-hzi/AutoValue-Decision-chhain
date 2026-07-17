from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

GEARBOX_REGEX = re.compile(
    r"\b(EAT\d|DSG\d?|EDC\d?|PDK\d?|BVA\d?|BVM\d?|BV\d|CVT|"
    r"TIPTRONIC|S-TRONIC|STEPTRONIC|AUTOMATIQUE|MANUELLE|AUTO)\b",
    re.IGNORECASE,
)

TECH_TOKENS = {
    "S&S", "SS", "STOP", "START", "CV", "CH", "BLUE", "BLUEMOTION",
    "TECHNOLOGY", "4X2", "4X4", "5P", "3P", "2WD", "AWD", "FWD",
}

GENERATION_PREFIX = re.compile(
    r"^\s*(?:(?:\([0-9]+\)|[IVX]{1,5})(?:\s+\([0-9]+\))?)\s+",
    re.IGNORECASE,
)


@dataclass
class ParsedVersion:
    version_brute: str
    motorisation_normalisee: str
    finition_normalisee: str
    boite_detail: str
    parsing_confidence: float


def _clean_space(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip(" -_/,")


def parse_version(
    version: object,
    *,
    puissance_ch: int | float | None = None,
    boite: str = "",
) -> ParsedVersion:
    raw = "" if version is None or pd.isna(version) else _clean_space(str(version))
    if not raw:
        return ParsedVersion("", "", "", boite, 0.0)

    work = GENERATION_PREFIX.sub("", raw)
    gearbox_match = GEARBOX_REGEX.search(work)
    gearbox_detail = gearbox_match.group(1).upper() if gearbox_match else boite

    power = None
    if puissance_ch is not None and not pd.isna(puissance_ch):
        try:
            power = int(round(float(puissance_ch)))
        except (TypeError, ValueError):
            power = None

    power_match = None
    if power:
        power_match = re.search(rf"\b{power}\b", work)

    if power_match:
        engine = _clean_space(work[: power_match.end()])
        suffix = _clean_space(work[power_match.end():])
        confidence = 0.84
    else:
        # Secours : on prend la première partie jusqu'à une boîte identifiable.
        end = gearbox_match.start() if gearbox_match else len(work)
        engine = _clean_space(work[:end])
        suffix = _clean_space(work[end:])
        confidence = 0.55

    # Retire la boîte et les marqueurs techniques du suffixe pour isoler la finition.
    suffix = GEARBOX_REGEX.sub(" ", suffix)
    tokens = [
        token
        for token in re.split(r"\s+", suffix)
        if token and token.upper() not in TECH_TOKENS
        and not re.fullmatch(r"\d+CV", token.upper())
    ]
    trim = _clean_space(" ".join(tokens))

    # Évite de considérer comme finition une chaîne purement numérique.
    if trim and not re.search(r"[A-Za-zÀ-ÿ]", trim):
        trim = ""

    return ParsedVersion(
        version_brute=raw,
        motorisation_normalisee=engine,
        finition_normalisee=trim,
        boite_detail=gearbox_detail or boite,
        parsing_confidence=confidence,
    )


def enrich_versions_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()
    parsed = [
        parse_version(
            row.get("motorisation"),
            puissance_ch=row.get("puissance_ch"),
            boite=row.get("boite", ""),
        )
        for _, row in result.iterrows()
    ]

    result["version_brute"] = [item.version_brute for item in parsed]
    result["motorisation_normalisee"] = [
        item.motorisation_normalisee for item in parsed
    ]
    result["finition_normalisee"] = [
        item.finition_normalisee for item in parsed
    ]
    result["boite_detail"] = [item.boite_detail for item in parsed]
    result["parsing_confidence"] = [
        item.parsing_confidence for item in parsed
    ]
    return result
