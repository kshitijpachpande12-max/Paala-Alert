import json
from pathlib import Path

import pytest

from backend.frost_score import (
    FrostAssessment,
    FrostConfigError,
    assess_frost_risk,
    load_config,
    validate_config,
)


CONFIG_PATH = Path("config/frost_thresholds.json")


def test_load_config_has_required_indicators_and_sources():
    config = load_config(CONFIG_PATH)
    assert set(config["indicators"].keys()) == {
        "min_temperature_c",
        "dew_point_c",
        "wind_speed_kmh",
        "cloud_cover_pct",
    }
    # Every threshold and band must carry a source field (rule: no unsourced thresholds).
    for name, indicator in config["indicators"].items():
        for t in indicator["thresholds"]:
            assert "source" in t and str(t["source"]).strip()
            assert "points" in t
    for band in config["bands"].values():
        assert "source" in band and str(band["source"]).strip()


def test_missing_data_returns_unknown_no_score():
    config = load_config(CONFIG_PATH)
    result = assess_frost_risk(1.0, None, 2.0, 10.0, config=config)
    assert result.band == "unknown"
    assert result.score == 0
    assert result.missing_fields == ["dew_point_c"]
    assert "missing_weather_data" in result.reasons


def test_all_missing_data_reports_all_fields():
    config = load_config(CONFIG_PATH)
    result = assess_frost_risk(None, None, None, None, config=config)
    assert result.band == "unknown"
    assert set(result.missing_fields) == {
        "min_temperature_c",
        "dew_point_c",
        "wind_speed_kmh",
        "cloud_cover_pct",
    }


def test_high_risk_calm_clear_freezing_night():
    # Uses the current config values as an executable spec; agronomic correctness
    # depends on confirmed thresholds in config/frost_thresholds.json.
    config = load_config(CONFIG_PATH)
    result = assess_frost_risk(
        min_temperature_c=-1.0,
        dew_point_c=-3.0,
        wind_speed_kmh=1.0,
        cloud_cover_pct=5.0,
        config=config,
    )
    assert isinstance(result, FrostAssessment)
    assert result.band == "frost_likely"
    assert result.score == 100
    assert result.missing_fields == []


def test_safe_warm_cloudy_windy_night():
    config = load_config(CONFIG_PATH)
    result = assess_frost_risk(
        min_temperature_c=8.0,
        dew_point_c=5.0,
        wind_speed_kmh=12.0,
        cloud_cover_pct=90.0,
        config=config,
    )
    assert result.band == "safe"
    assert result.score == 0


def test_watch_boundary_condition():
    config = load_config(CONFIG_PATH)
    # Pick values that land in the middle band based on configured points.
    result = assess_frost_risk(
        min_temperature_c=2.0,   # <=2 gives configured points
        dew_point_c=1.0,         # <=2 gives configured points
        wind_speed_kmh=5.0,      # <=8 gives configured points
        cloud_cover_pct=30.0,    # <=50 gives configured points
    )
    # This asserts the band is computed consistently from config bands.
    safe_max = config["bands"]["safe_max_score"]["value"]
    watch_max = config["bands"]["watch_max_score"]["value"]
    assert safe_max < result.score <= watch_max
    assert result.band == "watch"


def test_out_of_range_raises():
    config = load_config(CONFIG_PATH)
    with pytest.raises(ValueError):
        assess_frost_risk(999, 0, 1, 1, config=config)


def test_invalid_config_rejected():
    bad = {"indicators": {}, "bands": {}}
    with pytest.raises(FrostConfigError):
        validate_config(bad)


def test_config_threshold_ops_are_evaluated():
    # Minimal config to prove evaluation logic independent of agronomic values.
    config = {
        "bands": {
            "safe_max_score": {"value": 1, "source": "test"},
            "watch_max_score": {"value": 2, "source": "test"},
        },
        "indicators": {
            "min_temperature_c": {"thresholds": [{"op": "<=", "value": 0, "points": 1, "source": "test"}, {"op": ">", "value": 0, "points": 0, "source": "test"}]},
            "dew_point_c": {"thresholds": [{"op": "<=", "value": 0, "points": 1, "source": "test"}, {"op": ">", "value": 0, "points": 0, "source": "test"}]},
            "wind_speed_kmh": {"thresholds": [{"op": "<=", "value": 3, "points": 1, "source": "test"}, {"op": ">", "value": 3, "points": 0, "source": "test"}]},
            "cloud_cover_pct": {"thresholds": [{"op": "<=", "value": 20, "points": 1, "source": "test"}, {"op": ">", "value": 20, "points": 0, "source": "test"}]},
        },
    }
    result = assess_frost_risk(0, 0, 3, 20, config=config)
    assert result.score == 4
    assert result.band == "frost_likely"
