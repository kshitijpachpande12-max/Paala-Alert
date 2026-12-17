from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

RISK_SAFE = "safe"
RISK_WATCH = "watch"
RISK_FROST_LIKELY = "frost_likely"


class FrostConfigError(ValueError):
    pass


@dataclass(frozen=True)
class FrostInput:
    min_temperature_c: float
    dew_point_c: float
    wind_speed_kmh: float
    cloud_cover_pct: float


@dataclass(frozen=True)
class FrostAssessment:
    score: int
    band: str
    reasons: List[str]
    missing_fields: List[str]


def load_config(config_path: Optional[Path] = None) -> Dict[str, Any]:
    path = config_path or Path(__file__).resolve().parents[2] / "config" / "frost_thresholds.json"
    with path.open("r", encoding="utf-8") as f:
        config = json.load(f)
    validate_config(config)
    return config


def validate_config(config: Dict[str, Any]) -> None:
    required_indicators = {"min_temperature_c", "dew_point_c", "wind_speed_kmh", "cloud_cover_pct"}
    indicators = config.get("indicators")
    bands = config.get("bands")
    if not isinstance(indicators, dict) or not required_indicators.issubset(indicators.keys()):
        raise FrostConfigError("Config must define indicators for min_temperature_c, dew_point_c, wind_speed_kmh, cloud_cover_pct")
    if not isinstance(bands, dict) or "safe_max_score" not in bands or "watch_max_score" not in bands:
        raise FrostConfigError("Config must define bands.safe_max_score and bands.watch_max_score")

    for name in required_indicators:
        thresholds = indicators[name].get("thresholds")
        if not isinstance(thresholds, list) or not thresholds:
            raise FrostConfigError(f"Indicator {name} must have a non-empty thresholds list")
        for t in thresholds:
            if t.get("op") not in {"<=", ">", "<", ">=", "=="}:
                raise FrostConfigError(f"Indicator {name} has invalid op: {t.get('op')}")
            if not isinstance(t.get("value"), (int, float)):
                raise FrostConfigError(f"Indicator {name} has non-numeric threshold value")
            if not isinstance(t.get("points"), int):
                raise FrostConfigError(f"Indicator {name} has non-integer points")
            if "source" not in t or not str(t["source"]).strip():
                raise FrostConfigError(f"Indicator {name} threshold missing source")

    for band_name in ("safe_max_score", "watch_max_score"):
        band = bands[band_name]
        if not isinstance(band.get("value"), int):
            raise FrostConfigError(f"Band {band_name} must have integer value")
        if "source" not in band or not str(band["source"]).strip():
            raise FrostConfigError(f"Band {band_name} missing source")

    if bands["safe_max_score"]["value"] >= bands["watch_max_score"]["value"]:
        raise FrostConfigError("safe_max_score must be less than watch_max_score")


def _compare(value: float, op: str, threshold: float) -> bool:
    if op == "<=":
        return value <= threshold
    if op == ">":
        return value > threshold
    if op == "<":
        return value < threshold
    if op == ">=":
        return value >= threshold
    if op == "==":
        return value == threshold
    raise FrostConfigError(f"Unsupported op: {op}")


def _score_indicator(name: str, value: float, config: Dict[str, Any]) -> tuple[int, str]:
    thresholds = config["indicators"][name]["thresholds"]
    for t in thresholds:
        if _compare(value, t["op"], t["value"]):
            return t["points"], f"{name} {t['op']} {t['value']} -> +{t['points']}"
    raise FrostConfigError(f"No threshold matched for {name}={value}")


def assess_frost_risk(
    min_temperature_c: Optional[float],
    dew_point_c: Optional[float],
    wind_speed_kmh: Optional[float],
    cloud_cover_pct: Optional[float],
    config: Optional[Dict[str, Any]] = None,
) -> FrostAssessment:
    """Pure scoring function. Returns no-alert-friendly assessment when data is missing.

    Missing data does not produce a risk band for alerting; callers must check missing_fields.
    """
    cfg = config or load_config()
    values = {
        "min_temperature_c": min_temperature_c,
        "dew_point_c": dew_point_c,
        "wind_speed_kmh": wind_speed_kmh,
        "cloud_cover_pct": cloud_cover_pct,
    }
    missing = [k for k, v in values.items() if v is None]
    if missing:
        return FrostAssessment(score=0, band="unknown", reasons=["missing_weather_data"], missing_fields=missing)

    # Basic range sanity checks; out-of-range values are treated as invalid input.
    if not (-60 <= min_temperature_c <= 60):
        raise ValueError("min_temperature_c out of expected range")
    if not (-60 <= dew_point_c <= 60):
        raise ValueError("dew_point_c out of expected range")
    if not (0 <= wind_speed_kmh <= 200):
        raise ValueError("wind_speed_kmh out of expected range")
    if not (0 <= cloud_cover_pct <= 100):
        raise ValueError("cloud_cover_pct out of expected range")

    score = 0
    reasons: List[str] = []
    for name, value in values.items():
        points, reason = _score_indicator(name, float(value), cfg)
        score += points
        reasons.append(reason)

    safe_max = cfg["bands"]["safe_max_score"]["value"]
    watch_max = cfg["bands"]["watch_max_score"]["value"]
    if score <= safe_max:
        band = RISK_SAFE
    elif score <= watch_max:
        band = RISK_WATCH
    else:
        band = RISK_FROST_LIKELY

    return FrostAssessment(score=score, band=band, reasons=reasons, missing_fields=[])
