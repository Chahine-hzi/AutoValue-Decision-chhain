from __future__ import annotations
import math

def clamp(value: float, minimum: float = 0.0, maximum: float = 100.0) -> float:
    return max(minimum, min(maximum, value))

def price_score(price_asked: float, market_price: float) -> float:
    if market_price <= 0:
        return 0.0
    gap = (market_price - price_asked) / market_price
    return round(clamp(50 + 250 * gap), 1)

def confidence_score(n_comparables: int, avg_similarity: float, coefficient_of_variation: float) -> float:
    volume = clamp((math.log1p(max(n_comparables, 0)) / math.log1p(100)) * 100)
    similarity = clamp(avg_similarity * 100)
    dispersion = clamp(100 - coefficient_of_variation * 180)
    result = 0.45 * volume + 0.35 * similarity + 0.20 * dispersion
    return round(clamp(result), 1)

def opportunity_score(score_price: float, score_confidence: float) -> float:
    confidence_factor = 0.55 + 0.45 * (score_confidence / 100)
    return round(clamp(score_price * confidence_factor), 1)

def verdict(score: float, confidence: float) -> str:
    if confidence < 45:
        return "Données insuffisantes"
    if score >= 90: return "Affaire exceptionnelle"
    if score >= 80: return "Très bonne affaire"
    if score >= 70: return "Bonne affaire"
    if score >= 60: return "Achat intéressant"
    if score >= 50: return "Prix correct"
    if score >= 40: return "Négociation recommandée"
    if score >= 25: return "Achat peu intéressant"
    return "À éviter"
